"""Tests for phone-number OTP authentication, separate admin portal isolation,
monitoring analytics, moderation audit logs, retention controls, feedback, and DB migration.
"""

from __future__ import annotations

import sqlite3
from datetime import timedelta
from unittest.mock import patch

from app.extensions import bcrypt, db
from app.migrate import migrate_sqlite_file
from app.models import Admin, AdminActivityLog, ChatSession, OTPVerification, User, utcnow
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, USER_EMAIL, USER_PASSWORD


def _capture_sms_otps():
    """Patch SMS sender to capture OTP codes in memory for test assertions without exposing via API."""
    captured: list[dict] = []

    def fake_send(phone_number, otp_code, purpose, config):
        captured.append({"phone": phone_number, "otp": otp_code, "purpose": purpose})
        return "mock_sms"

    return captured, fake_send


def test_phone_registration_otp_verification_and_no_otp_leak(app, client):
    captured, fake_send = _capture_sms_otps()
    with patch("app.services.otp.send_otp_sms", side_effect=fake_send):
        reg = client.post(
            "/api/auth/register",
            json={
                "name": "Karthik R",
                "phone_number": "9876543210",
                "password": "Password9",
                "language": "ta",
                "role": "admin",  # must be ignored
            },
        )
    assert reg.status_code == 201
    data = reg.get_json()
    assert data["success"] is True
    assert data["requires_verification"] is True
    assert data["phone_number"] == "+919876543210"
    assert len(captured) == 1
    sent_otp = captured[0]["otp"]
    # OTP must NEVER appear in API responses
    assert sent_otp not in reg.get_data(as_text=True)

    # Account must stay inactive/unverified until OTP succeeds
    login_before = client.post("/api/auth/login", json={"phone_number": "9876543210", "password": "Password9"})
    assert login_before.status_code == 403

    with app.app_context():
        u = User.query.filter_by(phone_number="+919876543210").first()
        assert u is not None and u.is_phone_verified is False and u.is_active is False and u.role == "user"
        otp_row = OTPVerification.query.filter_by(phone_number="+919876543210").first()
        assert otp_row is not None and otp_row.otp_hash != sent_otp

    # Wrong OTP rejected with remaining attempt counter
    bad = client.post(
        "/api/auth/verify-otp",
        json={"phone_number": "9876543210", "otp": "000000" if sent_otp != "000000" else "111111", "purpose": "registration"},
    )
    assert bad.status_code == 400
    assert "attempt" in bad.get_json()["message"].lower()

    # Valid OTP activates account and returns session token
    ok = client.post(
        "/api/auth/verify-otp",
        json={"phone_number": "9876543210", "otp": sent_otp, "purpose": "registration"},
    )
    assert ok.status_code == 200
    ok_data = ok.get_json()
    assert ok_data["token"]
    assert ok_data["user"]["is_phone_verified"] is True
    assert ok_data["user"]["role"] == "user"

    # Reusing consumed OTP fails
    reuse = client.post(
        "/api/auth/verify-otp",
        json={"phone_number": "9876543210", "otp": sent_otp, "purpose": "registration"},
    )
    assert reuse.status_code == 400

    # Phone + password login works after verification
    pw_login = client.post("/api/auth/login", json={"phone_number": "9876543210", "password": "Password9"})
    assert pw_login.status_code == 200
    assert pw_login.get_json()["token"]


def test_otp_cooldown_expiry_attempt_limit_and_login_flow(app, client):
    app.config["OTP_RESEND_COOLDOWN_SECONDS"] = 60
    app.config["OTP_MAX_ATTEMPTS"] = 3
    captured, fake_send = _capture_sms_otps()

    # Seed verified phone user
    with app.app_context():
        u = User(
            name="Meena S",
            phone_number="+919988776655",
            is_phone_verified=True,
            is_active=True,
            role="user",
            preferred_language="hi",
        )
        db.session.add(u)
        db.session.commit()

    with patch("app.services.otp.send_otp_sms", side_effect=fake_send):
        r1 = client.post("/api/auth/send-otp", json={"phone_number": "9988776655", "purpose": "login"})
        assert r1.status_code == 200
        # Immediate resend blocked by cooldown
        r2 = client.post("/api/auth/send-otp", json={"phone_number": "9988776655", "purpose": "login"})
        assert r2.status_code == 429

        # Exhaust attempts invalidates OTP
        otp1 = captured[0]["otp"]
        wrong = "123456" if otp1 != "123456" else "654321"
        assert client.post("/api/auth/login", json={"phone_number": "9988776655", "otp": wrong}).status_code == 400
        assert client.post("/api/auth/login", json={"phone_number": "9988776655", "otp": wrong}).status_code == 400
        assert client.post("/api/auth/login", json={"phone_number": "9988776655", "otp": wrong}).status_code == 429
        # Even real OTP now fails because it was invalidated
        assert client.post("/api/auth/login", json={"phone_number": "9988776655", "otp": otp1}).status_code == 400

        # Expired OTP rejected
        app.config["OTP_RESEND_COOLDOWN_SECONDS"] = 0
        r3 = client.post("/api/auth/send-otp", json={"phone_number": "9988776655", "purpose": "login"})
        assert r3.status_code == 200
        otp2 = captured[1]["otp"]
        with app.app_context():
            rec = OTPVerification.query.filter_by(phone_number="+919988776655", consumed=False).first()
            rec.expires_at = utcnow() - timedelta(minutes=1)
            db.session.commit()
        exp = client.post("/api/auth/login", json={"phone_number": "9988776655", "otp": otp2})
        assert exp.status_code == 400
        assert "expired" in exp.get_json()["message"].lower()

        # Successful OTP login
        r4 = client.post("/api/auth/send-otp", json={"phone_number": "9988776655", "purpose": "login"})
        assert r4.status_code == 200
        otp3 = captured[2]["otp"]
        ok = client.post("/api/auth/login", json={"phone_number": "9988776655", "otp": otp3})
        assert ok.status_code == 200
        assert ok.get_json()["token"]


def test_separate_admin_auth_and_permission_isolation(app, client):
    # Admin cannot sign in through regular user login routes
    assert client.post("/api/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}).status_code == 403
    assert client.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}).status_code == 403

    # Regular user cannot sign in through admin login portal
    assert client.post("/api/admin/login", json={"email": USER_EMAIL, "password": USER_PASSWORD}).status_code == 401

    # Valid admin login returns admin-scoped token and logs event
    adm = client.post("/api/admin/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert adm.status_code == 200
    adm_headers = {"Authorization": f"Bearer {adm.get_json()['token']}"}
    assert client.get("/api/admin/me", headers=adm_headers).status_code == 200

    # Analytics-only admin CANNOT inspect/delete private conversations
    with app.app_context():
        analyst = User(
            name="Analyst Only",
            email="analyst@test.local",
            password_hash=bcrypt.generate_password_hash("AnalystPass9").decode("utf-8"),
            role="admin",
            is_active=True,
        )
        db.session.add(analyst)
        db.session.flush()
        db.session.add(Admin(user_id=analyst.id, title="Read-only Analyst", permissions="analytics"))
        db.session.commit()

    an_login = client.post("/api/admin/login", json={"email": "analyst@test.local", "password": "AnalystPass9"})
    assert an_login.status_code == 200
    an_headers = {"Authorization": f"Bearer {an_login.get_json()['token']}"}
    assert client.get("/api/admin/analytics", headers=an_headers).status_code == 200
    assert client.get("/api/admin/moderation/conversations", headers=an_headers).status_code == 403


def test_monitoring_analytics_ai_telemetry_feedback_moderation_and_retention(app, client, user_headers, admin_headers):
    # Initially: AI API success rate & rating must be None (N/A), NOT fake 0
    ai0 = client.get("/api/admin/ai-performance", headers=admin_headers).get_json()
    assert ai0["ai_success_rate_percent"] is None
    assert ai0["avg_ai_latency_ms"] is None
    fb0 = client.get("/api/admin/feedback", headers=admin_headers).get_json()
    assert fb0["feedback_available"] is False
    assert fb0["average_rating"] is None

    # Generate real chat, search, Gemini success, OpenAI failure -> fallback, and feedback
    c1 = client.post("/api/chat", headers=user_headers, json={"message": "What are the symptoms of dengue?", "language": "en", "session_id": "mon_s1"})
    assert c1.status_code == 200
    msg_id = c1.get_json()["message_id"]

    # Multilingual Tamil chat
    assert client.post("/api/chat", json={"message": "டெங்கு அறிகுறிகள் என்ன?", "language": "auto", "session_id": "mon_s2"}).status_code == 200

    # Directory search & detail view
    assert client.get("/api/diseases/search?q=malaria").status_code == 200
    assert client.get("/api/disease/dengue?lang=en").status_code == 200

    # Simulate Gemini success and OpenAI failure -> NLP fallback telemetry
    app.config["AI_PROVIDER"] = "gemini"
    app.config["GEMINI_API_KEY"] = "fake-g"
    with patch("app.services.ai_provider.call_gemini", return_value="Verified dengue guidance."):
        assert client.post("/api/chat", json={"message": "Tell me about mosquito fever risks", "language": "en"}).status_code == 200

    app.config["AI_PROVIDER"] = "openai"
    app.config["OPENAI_API_KEY"] = "fake-o"
    with patch("app.services.ai_provider.call_openai", return_value=None):
        assert client.post("/api/chat", json={"message": "How to prevent malaria?", "language": "en"}).status_code == 200

    # Submit user feedback
    fb_res = client.post("/api/feedback", headers=user_headers, json={"rating": 4, "comment": "Very clear!", "session_id": "mon_s1", "message_id": msg_id, "language": "en"})
    assert fb_res.status_code == 201

    # Verify real analytics & disease stats
    an = client.get("/api/admin/analytics", headers=admin_headers).get_json()
    assert an["data_available"]["usage"] is True
    lang_map = {row["code"]: row["count"] for row in an["language_usage"]}
    assert lang_map["en"] >= 3 and lang_map["ta"] >= 1

    ds = client.get("/api/admin/disease-statistics", headers=admin_headers).get_json()
    assert ds["tracking_available"] is True
    assert any(item["name"] == "Dengue" for item in ds["top_diseases"])

    cs = client.get("/api/admin/chat-statistics", headers=admin_headers).get_json()
    assert cs["total_conversations"] >= 2
    assert len(cs["top_questions"]) >= 1

    ai_perf = client.get("/api/admin/ai-performance", headers=admin_headers).get_json()
    assert ai_perf["ai_api_success"] == 1
    assert ai_perf["ai_api_failure"] == 1
    assert ai_perf["ai_success_rate_percent"] == 50.0
    assert ai_perf["local_nlp_fallback_count"] == 1

    fb = client.get("/api/admin/feedback", headers=admin_headers).get_json()
    assert fb["total_feedback"] == 1
    assert fb["average_rating"] == 4.0

    # Privacy-aware moderation: list has NO raw message text
    mod_list = client.get("/api/admin/moderation/conversations", headers=admin_headers).get_json()
    entry = next(x for x in mod_list["items"] if x["session_id"] == "mon_s1")
    assert "messages" not in entry and "symptoms of dengue" not in str(entry)

    # Review requires reason >= 5 chars
    assert client.post("/api/admin/moderation/conversations/mon_s1/review", headers=admin_headers, json={"reason": "hi"}).status_code == 400
    rev = client.post("/api/admin/moderation/conversations/mon_s1/review", headers=admin_headers, json={"reason": "Quality assurance audit"})
    assert rev.status_code == 200
    assert "user_id" not in rev.get_json()["conversation"]
    assert len(rev.get_json()["conversation"]["messages"]) == 2

    # Audit log recorded the exact view_conversation event
    aud = client.get("/api/admin/audit-logs?action=view_conversation", headers=admin_headers).get_json()
    assert any(row["target_id"] == "mon_s1" and "Quality assurance" in row["reason"] for row in aud["items"])

    # Retention preview & purge
    with app.app_context():
        old_s = ChatSession.query.filter_by(session_id="mon_s2").first()
        old_s.updated_at = utcnow() - timedelta(days=120)
        db.session.commit()

    prev = client.post("/api/admin/retention/preview", headers=admin_headers, json={"retention_days": 90}).get_json()
    assert prev["matching_conversations"] == 1
    assert client.post("/api/admin/retention/purge", headers=admin_headers, json={"retention_days": 90, "reason": "Scheduled purge"}).status_code == 400
    purged = client.post("/api/admin/retention/purge", headers=admin_headers, json={"retention_days": 90, "reason": "Scheduled 90d purge", "confirm": True})
    assert purged.status_code == 200
    assert purged.get_json()["deleted_conversations"] == 1


def test_sqlite_in_place_migration_preserves_existing_rows(tmp_path):
    legacy_db = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(legacy_db))
    conn.execute(
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY,
            name VARCHAR(120) NOT NULL,
            email VARCHAR(255) NOT NULL UNIQUE,
            password_hash VARCHAR(255) NOT NULL,
            role VARCHAR(20) NOT NULL DEFAULT 'user',
            preferred_language VARCHAR(10) NOT NULL DEFAULT 'en',
            is_active BOOLEAN NOT NULL DEFAULT 1,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        )
        """
    )
    conn.execute(
        "INSERT INTO users (id, name, email, password_hash, role, preferred_language, is_active, created_at, updated_at) "
        "VALUES (1, 'Existing User', 'legacy@example.com', 'hash123', 'user', 'en', 1, '2026-01-01', '2026-01-01')"
    )
    conn.commit()
    conn.close()

    actions = migrate_sqlite_file(legacy_db)
    assert any("users" in a for a in actions)

    conn = sqlite3.connect(str(legacy_db))
    row = conn.execute("SELECT id, email, phone_number, is_phone_verified FROM users WHERE id=1").fetchone()
    cols = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
    # Confirm email is now nullable by inserting a phone-only user
    conn.execute(
        "INSERT INTO users (name, email, phone_number, is_phone_verified, password_hash, role, preferred_language, is_active, created_at, updated_at) "
        "VALUES ('Phone Only', NULL, '+919876500000', 1, NULL, 'user', 'ta', 1, '2026-01-02', '2026-01-02')"
    )
    conn.commit()
    conn.close()

    assert row == (1, "legacy@example.com", None, 0)
    assert {"phone_number", "is_phone_verified", "last_active_at"}.issubset(cols)
