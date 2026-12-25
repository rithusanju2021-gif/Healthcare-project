"""Comprehensive tests for minimal auth, guest cookies, limits, emergency bypass, contacts & Super Admin."""

from __future__ import annotations

import os
import secrets
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.database import Base, configure_database
from app.main import create_app
from app.models import PasswordResetRecord, User, UserContact, utcnow
from app.security import hash_password, hash_token, rate_limiter
from app.seed import seed_platform_data


@pytest.fixture()
def client(tmp_path: Path):
    rate_limiter.reset()
    db_file = tmp_path / "test_auth_guests.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    os.environ["LOCAL_UPLOAD_DIR"] = str(tmp_path / "uploads")
    os.environ["AI_PROVIDER"] = "local"
    os.environ["SMTP_HOST"] = ""
    os.environ["SMS_PROVIDER"] = "none"
    get_settings.cache_clear()
    configure_database(f"sqlite:///{db_file.as_posix()}")

    from app import database, models  # noqa: F401

    Base.metadata.create_all(bind=database.engine)
    with database.SessionLocal() as db:
        seed_platform_data(db)
        db.add(
            User(
                full_name="Root Super Admin",
                email="root@arogya.test",
                password_hash=hash_password("RootAdmin99!"),
                role="super_admin",
                is_email_verified=True,
                consent_accepted_at=utcnow(),
            )
        )
        db.commit()

    app = create_app()
    with TestClient(app) as c:
        yield c


def test_minimal_phone_only_and_email_only_registration(client: TestClient):
    r_phone = client.post("/api/auth/register", json={
        "full_name": "Kavya Phone",
        "phone_number": "9876543211",
        "password": "Password9!",
        "role": "patient",
        "preferred_language": "ta",
        "consent_accepted": True,
    })
    assert r_phone.status_code == 201
    assert r_phone.json()["user"]["phone_number"] == "+919876543211"
    assert r_phone.json()["user"]["email"] is None

    # Phone login works independently
    client.post("/api/auth/logout")
    lp = client.post("/api/auth/login", json={"identifier": "9876543211", "password": "Password9!"})
    assert lp.status_code == 200

    # Email-only registration works independently
    client.post("/api/auth/logout")
    r_email = client.post("/api/auth/register", json={
        "full_name": "Arun Email",
        "email": "arun@test.com",
        "password": "Password9!",
        "role": "patient",
        "preferred_language": "hi",
        "consent_accepted": True,
    })
    assert r_email.status_code == 201
    assert r_email.json()["user"]["email"] == "arun@test.com"
    assert r_email.json()["user"]["phone_number"] is None


def test_guest_cookie_limits_emergency_bypass_and_consent_transfer(client: TestClient):
    # Admin lowers guest_max_messages to 2 live via DB settings!
    adm = client.post("/api/admin/login", json={"identifier": "root@arogya.test", "password": "RootAdmin99!"})
    assert adm.status_code == 200
    assert client.put("/api/admin/settings/guest_max_messages", json={"value": 2}).status_code == 200
    client.post("/api/auth/logout")

    # Start guest session — HttpOnly cookie set, zero medical data inside cookie
    gs = client.post("/api/guest/session")
    assert gs.status_code == 200
    assert "arogya_guest" in gs.cookies
    assert "httponly" in gs.headers.get("set-cookie", "").lower()
    assert gs.json()["guest"]["max_messages"] == 2
    assert "fever" not in gs.cookies["arogya_guest"].lower()

    # Message 1 & 2 succeed
    m1 = client.post("/api/chat", json={"message": "I have mild fever", "language": "en"})
    assert m1.status_code == 200
    assert m1.json()["guest"]["remaining_messages"] == 1
    m2 = client.post("/api/chat", json={"message": "Headache too", "language": "en"})
    assert m2.status_code == 200
    assert m2.json()["guest"]["limit_reached"] is True

    # Page refresh persistence works via /api/guest/conversation
    conv = client.get("/api/guest/conversation")
    assert conv.status_code == 200
    assert len(conv.json()["messages"]) == 4  # 2 user + 2 assistant

    # Message 3 (non-emergency) is BLOCKED with 429
    m3 = client.post("/api/chat", json={"message": "What about cold prevention?", "language": "en"})
    assert m3.status_code == 429
    assert m3.json()["limit_reached"] is True

    # CRITICAL: Emergency message STILL bypasses guest limit (NEVER blocked!)
    em = client.post("/api/chat", json={"message": "I have severe chest pain and cannot breathe", "language": "en"})
    assert em.status_code == 200
    assert em.json()["emergency"] is True
    assert "112" in em.json()["reply"] and "108" in em.json()["reply"]

    # Self-harm crisis helpline Tele-MANAS 14416 also bypasses guest limit!
    sh = client.post("/api/chat", json={"message": "I want to end my life", "language": "en"})
    assert sh.status_code == 200
    assert "14416" in sh.json()["reply"]

    # Register & verify transfer requires explicit consent
    reg = client.post("/api/auth/register", json={
        "full_name": "Transfer User",
        "email": "transfer@test.com",
        "password": "Password9!",
        "role": "patient",
        "consent_accepted": True,
    })
    assert reg.status_code == 201
    # Check transferable flag is true before explicit transfer
    st = client.get("/api/guest/status").json()["guest"]
    assert st["transferable_after_login"] is True

    # Refusing consent rejects transfer (NEVER auto-transfers!)
    assert client.post("/api/guest/transfer", json={"consent_transfer": False}).status_code == 400
    assert len(client.get("/api/chat/sessions").json()["sessions"]) == 0

    # Explicit consent succeeds & shows in user history search (?q=)
    tr = client.post("/api/guest/transfer", json={"consent_transfer": True})
    assert tr.status_code == 200
    hits = client.get("/api/chat/sessions?q=fever").json()["sessions"]
    assert len(hits) == 1
    assert client.get("/api/chat/sessions?q=nonexistentword").json()["sessions"] == []


def test_alternate_contacts_guards_and_honest_otp_503(client: TestClient):
    from app import database

    # User A registers
    client.post("/api/auth/register", json={"full_name": "User A", "email": "a@test.com", "password": "Password9!", "consent_accepted": True})
    # Add alternate phone -> unverified
    add = client.post("/api/auth/contacts", json={"contact_type": "phone", "value": "9876500001"})
    assert add.status_code == 201
    cid = add.json()["contact"]["id"]
    assert add.json()["contact"]["is_verified"] is False

    # Cannot switch primary to unverified contact
    assert client.post(f"/api/auth/contacts/{cid}/set-primary").status_code == 400

    # Verify-request returns honest 503 when SMS provider is unconfigured (NO fake OTP!)
    vr = client.post(f"/api/auth/contacts/{cid}/verify-request")
    assert vr.status_code == 503
    assert "no fake otp" in vr.json()["detail"].lower()

    # Mark contact verified directly in DB to test duplicate verified prevention across users
    with database.SessionLocal() as db:
        uc = db.get(UserContact, cid)
        uc.is_verified = True
        db.commit()

    # User A can now promote it to primary
    assert client.post(f"/api/auth/contacts/{cid}/set-primary").status_code == 200

    # User B cannot add User A's verified phone number
    client.post("/api/auth/logout")
    client.post("/api/auth/register", json={"full_name": "User B", "email": "b@test.com", "password": "Password9!", "consent_accepted": True})
    dup = client.post("/api/auth/contacts", json={"contact_type": "phone", "value": "+919876500001"})
    assert dup.status_code == 409

    # User B cannot delete their sole primary contact
    b_contacts = client.get("/api/auth/contacts").json()["contacts"]
    assert len(b_contacts) == 1
    assert client.delete(f"/api/auth/contacts/{b_contacts[0]['id']}").status_code == 400


def test_lockout_forgot_reset_sessions_and_saved_hospitals(client: TestClient):
    from app import database

    client.post("/api/auth/register", json={"full_name": "Lock User", "email": "lock@test.com", "password": "Password9!", "consent_accepted": True})
    tok1 = client.get("/api/auth/sessions").json()["sessions"]
    assert len(tok1) == 1

    # Save a hospital & verify list
    sh = client.post("/api/patients/saved-hospitals", json={"hospital_name": "Govt General Hospital", "facility_type": "government", "address": "Chennai"})
    assert sh.status_code == 201
    hid = sh.json()["id"]
    assert len(client.get("/api/patients/saved-hospitals").json()["hospitals"]) == 1

    # Non-enumerating forgot-password
    fp1 = client.post("/api/auth/forgot-password", json={"identifier": "lock@test.com"}).json()
    fp2 = client.post("/api/auth/forgot-password", json={"identifier": "nobody@test.com"}).json()
    assert fp1["message"] == fp2["message"]

    # Insert known reset token directly & verify reset invalidates previous session
    raw_tok = secrets.token_urlsafe(24)
    with database.SessionLocal() as db:
        u = db.query(User).filter_by(email="lock@test.com").first()
        db.add(PasswordResetRecord(user_id=u.id, token_hash=hash_token(raw_tok), used=False, expires_at=utcnow() + timedelta(minutes=20)))
        db.commit()

    rst = client.post("/api/auth/reset-password", json={"token": raw_tok, "new_password": "NewPassword99!"})
    assert rst.status_code == 200
    assert client.get("/api/auth/me").status_code == 401  # old session revoked!
    # Single-use token cannot be reused
    assert client.post("/api/auth/reset-password", json={"token": raw_tok, "new_password": "AnotherPassword99!"}).status_code == 400

    # Brute-force lockout: 5 failed attempts -> 6th returns 429
    for _ in range(5):
        assert client.post("/api/auth/login", json={"identifier": "lock@test.com", "password": "WrongPassword"}).status_code == 401
    assert client.post("/api/auth/login", json={"identifier": "lock@test.com", "password": "NewPassword99!"}).status_code == 429

    # Cross-user hospital delete blocked
    client.post("/api/auth/register", json={"full_name": "Other User", "email": "other@test.com", "password": "Password9!", "consent_accepted": True})
    assert client.delete(f"/api/patients/saved-hospitals/{hid}").status_code == 404


def test_separate_admin_login_analytics_privacy_and_languages(client: TestClient):
    # Normal patient blocked from /api/admin/login (403!)
    client.post("/api/auth/register", json={"full_name": "Normal Pat", "email": "norm@test.com", "password": "Password9!", "consent_accepted": True})
    assert client.post("/api/admin/login", json={"identifier": "norm@test.com", "password": "Password9!"}).status_code == 403

    # Also chat once so analytics & privacy check have real messages
    secret_phrase = "MY_PRIVATE_MEDICAL_DETAIL_XYZ"
    client.post("/api/chat", json={"message": f"I have fever {secret_phrase}", "language": "en"})
    client.post("/api/auth/logout")

    # Super admin logs in via dedicated endpoint
    adm = client.post("/api/admin/login", json={"identifier": "root@arogya.test", "password": "RootAdmin99!"})
    assert adm.status_code == 200

    # Admin guest monitoring & chatbot monitoring MUST NEVER leak private message text or secrets!
    gm = client.get("/api/admin/guests")
    cm = client.get("/api/admin/chatbot-monitoring")
    al = client.get("/api/admin/auth-logs")
    us = client.get("/api/admin/users?q=Normal")
    assert gm.status_code == 200 and secret_phrase not in gm.text
    assert cm.status_code == 200 and secret_phrase not in cm.text
    assert al.status_code == 200 and "Password9!" not in al.text and "RootAdmin99!" not in al.text
    assert us.status_code == 200 and us.json()["count"] == 1 and "password_hash" not in us.text

    # Knowledge base & exact 8 languages (en, ta, hi, te, kn, ml, ar, fr)
    kb = client.get("/api/admin/knowledge-base").json()
    assert kb["counts"]["diseases"] >= 10
    langs = client.get("/api/admin/languages").json()["languages"]
    assert len(langs) == 8
    lang_codes = {l["code"] for l in langs}
    assert lang_codes == {"en", "ta", "hi", "te", "kn", "ml", "ar", "fr"}
    # Cannot disable English fallback
    assert client.put("/api/admin/languages/en", json={"enabled": False}).status_code == 400
    assert client.put("/api/admin/languages/fr", json={"enabled": False}).status_code == 200
    assert client.put("/api/admin/languages/fr", json={"enabled": True}).status_code == 200

    # Verify Arabic & French real detection, safety & curated quick-action responses!
    ar = client.post("/api/chat", json={"message": "ألم في الصدر وصعوبة في التنفس", "language": "auto"}).json()
    assert ar["language"] == "ar" and ar["emergency"] is True and "112" in ar["reply"]
    fr = client.post("/api/chat", json={"message": "Bonjour, conseils santé", "language": "fr"}).json()
    assert fr["language"] == "fr" and "eau potable" in fr["reply"].lower()
    # Curated medicine safety refusal (never prescribes)
    med = client.post("/api/chat", json={"message": "Safe medicine information and guidance", "language": "en"}).json()
    assert "cannot prescribe" in med["reply"].lower()

    # Analytics overview includes new KPIs
    ov = client.get("/api/analytics/overview").json()["kpis"]
    assert ov["backend_status"] == "online"
    assert "guest_sessions_total" in ov and "active_users" in ov


def test_google_oauth_honest_503_remember_me_feedback_and_hospital_dedupe(client: TestClient):
    from app.clinical.hospitals import _dedupe, classify_facility_type

    # Google OAuth status honest when unconfigured
    gs = client.get("/api/auth/oauth/google/status").json()
    assert gs["configured"] is False
    g_err = client.post("/api/auth/oauth/google", json={"id_token": "x" * 30})
    assert g_err.status_code == 503

    # Remember-me cookie uses 30-day Max-Age
    client.post("/api/auth/register", json={"full_name": "Rem User", "email": "rem@test.com", "password": "Password9!", "consent_accepted": True})
    client.post("/api/auth/logout")
    lg = client.post("/api/auth/login", json={"identifier": "rem@test.com", "password": "Password9!", "remember_me": True})
    assert lg.status_code == 200
    assert "max-age=2592000" in lg.headers.get("set-cookie", "").lower()

    # Chat feedback saves cleanly into UserFeedback
    fb = client.post("/api/chat/feedback", json={"session_id": "s_fb", "rating": 5, "language": "ar"})
    assert fb.status_code == 201 and fb.json()["rating"] == 5

    # Super Admin sees feedback
    client.post("/api/auth/logout")
    client.post("/api/admin/login", json={"identifier": "root@arogya.test", "password": "RootAdmin99!"})
    fbs = client.get("/api/admin/feedback").json()["feedback"]
    assert any(f["rating"] == 5 and f["language"] == "ar" for f in fbs)

    # Hospital classification stays honest ('unknown' NOT lumped into 'private'!)
    assert classify_facility_type("City Care Trust Hospital", {}) == "unknown"
    assert classify_facility_type("Government Stanley Medical College", {}) == "government"
    assert classify_facility_type("Apollo Multispeciality Hospital", {}) == "private"

    # Near-duplicate hospital entries within 120m merge & enrich missing phone
    merged = _dedupe([
        {"name": "Apollo Hospital", "lat": 13.0600, "lon": 80.2500, "phone": "", "address": "Greams Rd", "website": "", "opening_hours": "", "specialties": "", "emergency_capable": False},
        {"name": "Apollo Hospital Main", "lat": 13.0604, "lon": 80.2503, "phone": "+914428290200", "address": "", "website": "https://apollo.example", "opening_hours": "24/7", "specialties": "cardiology", "emergency_capable": True},
    ])
    assert len(merged) == 1
    assert merged[0]["phone"] == "+914428290200"
    assert merged[0]["emergency_capable"] is True


def test_specialty_aware_hospital_chat_categories_and_supabase_sync_guard(client: TestClient):
    from app.clinical.hospitals import _matches_specialty, classify_facility_type

    # Pulmonologist added (16 specialties total)
    specs = client.get("/api/specialties").json()["specialties"]
    assert any("Pulmonologist" in s["name"] for s in specs)
    assert len(specs) == 16

    # Extended free OSM categories classified honestly
    assert classify_facility_type("Anna Nagar Urban Primary Health Centre", {}) == "phc_chc"
    assert classify_facility_type("MedPlus Pharmacy", {"amenity": "pharmacy"}) == "pharmacy"
    assert classify_facility_type("Aarthi Scans & Labs", {"healthcare": "laboratory"}) == "diagnostic"
    assert classify_facility_type("Skin Care Clinic", {"amenity": "clinic"}) == "clinic"

    # Honest specialty matching
    assert _matches_specialty({"name": "Sunrise Clinic", "specialties": "dermatology"}, "dermatologist") is True
    assert _matches_specialty({"name": "City Hospital", "specialties": ""}, "dermatologist") is False

    # Combined chat query: identifies Dermatologist & asks location politely (never invents hospitals!)
    ch = client.post("/api/chat", json={"message": "I have a skin allergy. Find a nearby hospital.", "language": "en"}).json()
    assert "dermatologist" in ch["reply"].lower()
    assert ch["request_location"] is True
    assert ch["hospitals"] is None

    # Supabase sync strictly rejects missing/invalid JWTs (401)
    assert client.post("/api/auth/supabase/sync").status_code == 401
    assert client.post("/api/auth/supabase/sync", headers={"Authorization": "Bearer fake.jwt.token"}).status_code == 401
