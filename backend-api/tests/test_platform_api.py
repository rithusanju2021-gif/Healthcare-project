"""Comprehensive FastAPI platform test suite covering Phases 1–5."""

from __future__ import annotations

import io
import os
import tempfile
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.database import Base, SessionLocal, configure_database
from app.main import create_app
from app.models import User, utcnow
from app.security import hash_password, rate_limiter
from app.seed import seed_platform_data


@pytest.fixture()
def client(tmp_path: Path):
    rate_limiter.reset()
    db_file = tmp_path / "test_platform.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    os.environ["LOCAL_UPLOAD_DIR"] = str(tmp_path / "uploads")
    os.environ["AI_PROVIDER"] = "local"
    get_settings.cache_clear()
    configure_database(f"sqlite:///{db_file.as_posix()}")

    from app import database, models  # noqa: F401

    Base.metadata.create_all(bind=database.engine)
    with database.SessionLocal() as db:
        seed_platform_data(db)
        # Seed a super_admin for verification tests
        db.add(
            User(
                full_name="Test Super Admin",
                email="super@arogya.test",
                password_hash=hash_password("SuperPass99!"),
                role="super_admin",
                is_email_verified=True,
                consent_accepted_at=utcnow(),
            )
        )
        db.commit()

    app = create_app()
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, identifier: str, password: str) -> str:
    r = client.post("/api/auth/login", json={"identifier": identifier, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_health_and_eight_languages(client: TestClient):
    r = client.get("/api/health")
    assert r.status_code == 200
    d = r.json()
    assert d["database"] == "connected"
    assert len(d["supported_languages"]) == 8
    assert d["ml_service"]["status"] == "awaiting_validated_dataset"
    assert d["ml_service"]["evaluation_metrics"] is None  # Zero fake accuracy!

    langs = client.get("/api/languages").json()
    assert langs["count"] == 8
    gl = client.get("/api/languages/ta/glossary").json()
    assert gl["glossary"]["fever"] == "காய்ச்சல்"


def test_auth_rbac_consent_and_super_admin_escalation_blocked(client: TestClient):
    # Public cannot register as super_admin
    bad = client.post("/api/auth/register", json={"full_name": "Evil User", "email": "x@x.com", "password": "Password9!", "role": "super_admin", "consent_accepted": True})
    assert bad.status_code == 400

    # Consent required
    no_c = client.post("/api/auth/register", json={"full_name": "Patient User", "email": "p@test.com", "password": "Password9!", "role": "patient", "consent_accepted": False})
    assert no_c.status_code == 400

    # Patient register & phone login normalization
    reg = client.post("/api/auth/register", json={"full_name": "Ravi", "email": "ravi@test.com", "phone_number": "9876543210", "password": "Password9!", "role": "patient", "consent_accepted": True})
    assert reg.status_code == 201
    ptok = reg.json()["access_token"]
    assert _login(client, "9876543210", "Password9!")

    # Patient blocked from super_admin endpoints
    assert client.get("/api/admin/users", headers={"Authorization": f"Bearer {ptok}"}).status_code == 403
    assert client.get("/api/analytics/overview", headers={"Authorization": f"Bearer {ptok}"}).status_code == 403


def test_nlp_assessment_emergencies_and_dosage_safety(client: TestClient):
    ex = client.post("/api/symptoms/extract", json={"message": "I am feeling feverish with pain behind my eyes for 3 days"}).json()["extracted"]
    assert "fever" in ex["symptoms"] and "eye_pain" in ex["symptoms"]
    assert "eyes" in ex["body_locations"]
    assert ex["duration_days"] == 3

    # Emergency short-circuits immediately
    em = client.post("/api/chat", json={"message": "I have chest pain and difficulty breathing", "language": "en"}).json()
    assert em["emergency"] is True and em["engine"] == "safety"
    assert "112" in em["reply"] and "108" in em["reply"]

    # Multilingual Tamil chat
    ta = client.post("/api/chat", json={"message": "எனக்கு காய்ச்சல் மற்றும் தலைவலி 3 நாட்களாக உள்ளது", "language": "auto"}).json()
    assert ta["language"] == "ta"
    assert ta["assessment"]["is_diagnosis"] is False
    assert ta["assessment"]["explainability"] is not None


def test_full_hospital_doctor_verification_and_double_booking_prevention(client: TestClient):
    admin_tok = _login(client, "super@arogya.test", "SuperPass99!")
    ah = {"Authorization": f"Bearer {admin_tok}"}

    # Register hospital & doctor (both start pending / unverified!)
    hr = client.post("/api/auth/register", json={"full_name": "City Care Hospital", "email": "hosp@test.com", "password": "Password9!", "role": "hospital", "consent_accepted": True}).json()
    htok = hr["access_token"]
    hh = {"Authorization": f"Bearer {htok}"}
    client.put("/api/hospitals/portal/me", headers=hh, json={"name": "City Care Hospital", "facility_type": "private", "city": "Chennai", "specialties": ["Cardiology"], "facilities": ["ICU", "ECG"]})
    h_vr = client.post("/api/hospitals/portal/verification-request", headers=hh).json()["verification_request_id"]

    dr = client.post("/api/auth/register", json={"full_name": "Dr. Meena", "email": "doc@test.com", "password": "Password9!", "role": "doctor", "consent_accepted": True}).json()
    dtok = dr["access_token"]
    dh = {"Authorization": f"Bearer {dtok}"}
    specs = client.get("/api/specialties").json()["specialties"]
    cardio_id = next(s["id"] for s in specs if "Cardiologist" in s["name"])
    client.put("/api/doctors/portal/me", headers=dh, json={"full_name": "Dr. Meena", "qualifications": "MBBS, MD", "specialty_id": cardio_id, "experience_years": 9, "consultation_fee": 600})
    d_vr = client.post("/api/doctors/portal/verification-request", headers=dh).json()["verification_request_id"]

    # Unverified hospital/doctor MUST NOT appear publicly!
    assert client.get("/api/hospitals/verified").json()["count"] == 0
    assert client.get("/api/doctors").json()["count"] == 0

    # Super Admin verifies both
    assert client.post(f"/api/admin/verifications/{h_vr}/review", headers=ah, json={"decision": "approved"}).status_code == 200
    assert client.post(f"/api/admin/verifications/{d_vr}/review", headers=ah, json={"decision": "approved"}).status_code == 200
    h_id = client.get("/api/hospitals/verified").json()["hospitals"][0]["id"]
    d_id = client.get("/api/doctors").json()["doctors"][0]["id"]

    # Create availability & generate real slots
    tomorrow = date.today() + timedelta(days=1)
    assert client.post("/api/availability", headers=hh, json={"doctor_id": d_id, "hospital_id": h_id, "weekday": tomorrow.weekday(), "start_time": "10:00", "end_time": "11:00", "slot_minutes": 30}).status_code == 201
    gen = client.post("/api/availability/slots/generate", headers=hh, json={"doctor_id": d_id, "hospital_id": h_id, "start_date": tomorrow.isoformat(), "days": 1}).json()
    assert gen["slots_created"] == 2
    slot_id = client.get(f"/api/availability/slots?doctor_id={d_id}&hospital_id={h_id}").json()["slots"][0]["id"]

    # Patient books slot -> MUST start 'pending', NOT confirmed!
    p1 = client.post("/api/auth/register", json={"full_name": "Pat One", "email": "p1@test.com", "password": "Password9!", "role": "patient", "consent_accepted": True}).json()["access_token"]
    p2 = client.post("/api/auth/register", json={"full_name": "Pat Two", "email": "p2@test.com", "password": "Password9!", "role": "patient", "consent_accepted": True}).json()["access_token"]

    b1 = client.post("/api/appointments", headers={"Authorization": f"Bearer {p1}"}, json={"slot_id": slot_id, "reason_for_visit": "BP check"})
    assert b1.status_code == 201
    assert b1.json()["appointment"]["status"] == "pending"
    appt_id = b1.json()["appointment"]["id"]

    # Double-booking same slot by Patient 2 MUST fail with HTTP 409!
    b2 = client.post("/api/appointments", headers={"Authorization": f"Bearer {p2}"}, json={"slot_id": slot_id, "reason_for_visit": "Double book"})
    assert b2.status_code == 409

    # Hospital confirms appointment & analytics updates honestly
    conf = client.patch(f"/api/appointments/{appt_id}/status", headers=hh, json={"status": "confirmed"})
    assert conf.status_code == 200 and conf.json()["appointment"]["status"] == "confirmed"

    an = client.get("/api/analytics/overview", headers=ah).json()
    assert an["kpis"]["verified_hospitals"] == 1
    assert an["kpis"]["verified_doctors"] == 1
    assert an["appointment_status_distribution"]["confirmed"] == 1


def test_medical_report_upload_validation_signed_url_and_acl(client: TestClient):
    p1 = client.post("/api/auth/register", json={"full_name": "Alice", "email": "alice@test.com", "password": "Password9!", "role": "patient", "consent_accepted": True}).json()["access_token"]
    p2 = client.post("/api/auth/register", json={"full_name": "Bob", "email": "bob@test.com", "password": "Password9!", "role": "patient", "consent_accepted": True}).json()["access_token"]

    # Reject fake executable disguised as .pdf (magic-byte check!)
    bad = client.post("/api/reports/upload", headers={"Authorization": f"Bearer {p1}"}, files={"file": ("evil.pdf", b"MZnotapdf", "application/pdf")})
    assert bad.status_code == 400

    # Valid minimal PDF upload
    pdf_bytes = b"%PDF-1.4\n1 0 obj <<>> endobj\ntrailer <<>>\n%%EOF\n"
    ok = client.post("/api/reports/upload", headers={"Authorization": f"Bearer {p1}"}, files={"file": ("lab_report.pdf", pdf_bytes, "application/pdf")})
    assert ok.status_code == 201
    rid = ok.json()["report"]["id"]
    assert "does not replace" in ok.json()["report"]["disclaimer"].lower()

    # Cross-user access MUST be blocked (403)
    assert client.get(f"/api/reports/{rid}/signed-url", headers={"Authorization": f"Bearer {p2}"}).status_code == 403

    # Owner gets working signed URL
    su = client.get(f"/api/reports/{rid}/signed-url", headers={"Authorization": f"Bearer {p1}"})
    assert su.status_code == 200
    dl = client.get(su.json()["signed_url"])
    assert dl.status_code == 200 and dl.content.startswith(b"%PDF-")

    # Tampered signature rejected
    assert client.get(su.json()["signed_url"] + "x").status_code == 403


def test_short_human_replies_and_yes_no_quick_replies(client: TestClient):
    sid = "s_ux_yesno"
    # Turn 1: fever + headache -> short reply + quick_replies or progressive follow-up
    r1 = client.post("/api/chat", json={"message": "I have fever and headache", "language": "en", "session_id": sid}).json()
    # Keep default reply concise (under ~65 words incl. disclaimer)
    body_only = r1["reply"].split("\n\n*")[0]
    assert len(body_only.split()) <= 45, body_only
    assert r1["assessment"]["why_summary"]
    assert r1["assessment"]["when_to_seek_help"]

    # Turn 2: 'Yes' or 'No' works naturally without breaking state
    r2 = client.post("/api/chat", json={"message": "3 days", "language": "en", "session_id": sid}).json()
    assert r2["assessment"]["state"]["duration_days"] == 3
    r3 = client.post("/api/chat", json={"message": "Yes", "language": "en", "session_id": sid}).json()
    assert r3["success"] is True
    assert r3["assessment"]["is_diagnosis"] is False


def test_httponly_cookie_session_flow_for_react_spa(client: TestClient):
    reg = client.post(
        "/api/auth/register",
        json={"full_name": "Cookie User", "email": "cookie@test.com", "password": "Password9!", "role": "patient", "consent_accepted": True},
    )
    assert reg.status_code == 201
    assert "arogya_session" in reg.cookies
    assert "httponly" in reg.headers.get("set-cookie", "").lower()

    # Subsequent request authenticates purely via HttpOnly cookie (no Authorization header!)
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "cookie@test.com"

    # Logout revokes session & clears cookie
    out = client.post("/api/auth/logout")
    assert out.status_code == 200
    assert client.get("/api/auth/me").status_code == 401


