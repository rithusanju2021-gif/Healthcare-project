"""Tests for Master Upgrade: Email OTP, independent Email/Phone auth, token refresh,
password reset E2E, account management, paginated history, user dashboard,
public health library, and admin user management/date-window analytics.
"""

from __future__ import annotations

from unittest.mock import patch

from app.extensions import db
from app.models import ChatSession, OTPVerification, User
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, USER_EMAIL, USER_PASSWORD


def _capture_email_otps():
    sent: list[dict] = []

    def fake_email_otp(email_address, otp_code, purpose, config):
        sent.append({"email": email_address, "otp": otp_code, "purpose": purpose})
        return "smtp"

    return sent, fake_email_otp


def _capture_sms_otps():
    sent: list[dict] = []

    def fake_sms_otp(phone_number, otp_code, purpose, config):
        sent.append({"phone": phone_number, "otp": otp_code, "purpose": purpose})
        return "mock_sms"

    return sent, fake_sms_otp


def test_full_registration_email_and_phone_otp_independent_login(app, client):
    email_otps, fake_email = _capture_email_otps()
    sms_otps, fake_sms = _capture_sms_otps()

    with patch("app.services.otp.send_otp_email", side_effect=fake_email), patch(
        "app.services.otp.send_otp_sms", side_effect=fake_sms
    ):
        reg = client.post(
            "/api/auth/register",
            json={
                "name": "Ananya Iyer",
                "email": "ananya@example.com",
                "phone_number": "9876512345",
                "password": "SafePassword9",
                "language": "ta",
                "verify_channel": "email",
            },
        )
        assert reg.status_code == 201
        r_data = reg.get_json()
        assert r_data["verification_channel"] == "email"
        assert len(email_otps) == 1
        code1 = email_otps[0]["otp"]
        assert code1 not in reg.get_data(as_text=True)

        # Verify Email OTP activates account
        ver = client.post(
            "/api/auth/verify-otp",
            json={"channel": "email", "email": "ananya@example.com", "otp": code1, "purpose": "registration"},
        )
        assert ver.status_code == 200
        assert ver.get_json()["user"]["is_email_verified"] is True
        assert ver.get_json()["user"]["is_phone_verified"] is False
        assert ver.get_json()["refresh_token"]

        # Verify Phone OTP independently too
        send_ph = client.post(
            "/api/auth/send-otp",
            json={"channel": "phone", "phone_number": "9876512345", "purpose": "verify_phone"},
        )
        assert send_ph.status_code == 200
        ph_code = sms_otps[0]["otp"]
        ver_ph = client.post(
            "/api/auth/verify-otp",
            json={"channel": "phone", "phone_number": "9876512345", "otp": ph_code, "purpose": "verify_phone"},
        )
        assert ver_ph.status_code == 200
        assert ver_ph.get_json()["user"]["is_phone_verified"] is True

        # Check all 4 independent login methods work
        assert client.post("/api/auth/login", json={"email": "ananya@example.com", "password": "SafePassword9"}).status_code == 200
        assert client.post("/api/auth/login", json={"phone_number": "9876512345", "password": "SafePassword9"}).status_code == 200

        app.config["OTP_RESEND_COOLDOWN_SECONDS"] = 0
        assert client.post("/api/auth/send-otp", json={"channel": "email", "email": "ananya@example.com", "purpose": "login"}).status_code == 200
        assert client.post("/api/auth/login", json={"email": "ananya@example.com", "otp": email_otps[-1]["otp"]}).status_code == 200

        assert client.post("/api/auth/send-otp", json={"channel": "phone", "phone_number": "9876512345", "purpose": "login"}).status_code == 200
        assert client.post("/api/auth/login", json={"phone_number": "9876512345", "otp": sms_otps[-1]["otp"]}).status_code == 200

        # Confirm OTPs were stored hashed, never plaintext
        with app.app_context():
            for row in OTPVerification.query.all():
                assert row.otp_hash != code1
                assert row.otp_hash != ph_code


def test_email_otp_fails_honestly_when_smtp_unconfigured(app, client):
    app.config["SMTP_HOST"] = ""
    app.config["SMTP_FROM_EMAIL"] = ""
    r = client.post(
        "/api/auth/register",
        json={"name": "No Smtp", "email": "nosmtp@example.com", "password": "Password9", "verify_channel": "email"},
    )
    assert r.status_code == 503
    assert r.get_json()["otp_sent"] is False


def test_session_refresh_rotation_and_logout_all(client):
    login = client.post("/api/auth/login", json={"email": USER_EMAIL, "password": USER_PASSWORD})
    assert login.status_code == 200
    tok1 = login.get_json()["token"]
    ref1 = login.get_json()["refresh_token"]
    assert ref1

    # Session info works
    info = client.get("/api/auth/session", headers={"Authorization": f"Bearer {tok1}"})
    assert info.status_code == 200
    assert info.get_json()["session"]["active_sessions_count"] >= 1

    # Refresh rotates both access & refresh tokens
    ref = client.post("/api/auth/refresh", json={"refresh_token": ref1})
    assert ref.status_code == 200
    tok2 = ref.get_json()["token"]
    ref2 = ref.get_json()["refresh_token"]
    assert tok2 != tok1 and ref2 != ref1

    # Old refresh token can no longer be reused
    assert client.post("/api/auth/refresh", json={"refresh_token": ref1}).status_code == 401

    # Logout all revokes active token immediately
    assert client.post("/api/auth/logout-all", headers={"Authorization": f"Bearer {tok2}"}).status_code == 200
    assert client.get("/api/profile", headers={"Authorization": f"Bearer {tok2}"}).status_code == 401


def test_password_reset_e2e_and_change_and_delete_account(app, client):
    app.config["SMTP_HOST"] = "smtp.example.test"
    app.config["SMTP_FROM_EMAIL"] = "noreply@example.test"
    captured_tokens: list[str] = []

    def fake_reset_email(recipient, raw_token, config):
        captured_tokens.append(raw_token)
        return "smtp"

    with patch("app.routes.auth.send_password_reset_email", side_effect=fake_reset_email):
        fp = client.post("/api/forgot-password", json={"email": USER_EMAIL})
        assert fp.status_code == 200
        assert len(captured_tokens) == 1
        token = captured_tokens[0]
        assert token not in fp.get_data(as_text=True)

    reset = client.post("/api/reset-password", json={"token": token, "password": "BrandNewPassword9"})
    assert reset.status_code == 200

    # Old password fails; new password works
    assert client.post("/api/auth/login", json={"email": USER_EMAIL, "password": USER_PASSWORD}).status_code == 401
    new_login = client.post("/api/auth/login", json={"email": USER_EMAIL, "password": "BrandNewPassword9"})
    assert new_login.status_code == 200
    headers = {"Authorization": f"Bearer {new_login.get_json()['token']}"}

    # Change password
    chg = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": "BrandNewPassword9", "new_password": "FinalPassword9"},
    )
    assert chg.status_code == 200

    # Delete account requires confirm + password
    assert client.delete("/api/auth/account", headers=headers, json={"confirm": False}).status_code == 400
    assert client.delete("/api/auth/account", headers=headers, json={"confirm": True, "password": "Wrong"}).status_code == 401
    assert client.delete("/api/auth/account", headers=headers, json={"confirm": True, "password": "FinalPassword9"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": USER_EMAIL, "password": "FinalPassword9"}).status_code == 401


def test_paginated_history_user_dashboard_and_health_info_library(client, user_headers):
    # Create 3 conversations
    for i, msg in enumerate(["What is dengue?", "How to prevent malaria?", "Tell me about diabetes"], start=1):
        r = client.post("/api/chat", headers=user_headers, json={"message": msg, "language": "en", "session_id": f"pg_sess_{i}"})
        assert r.status_code == 200

    # Paginated history
    p1 = client.get("/api/history?page=1&per_page=2", headers=user_headers).get_json()
    assert p1["count"] == 2
    assert p1["pagination"]["total"] == 3
    assert p1["pagination"]["total_pages"] == 2
    assert p1["pagination"]["has_next"] is True

    p2 = client.get("/api/history?page=2&per_page=2", headers=user_headers).get_json()
    assert p2["count"] == 1
    assert p2["pagination"]["has_prev"] is True

    # Search filter
    srch = client.get("/api/history?q=dengue", headers=user_headers).get_json()
    assert srch["total"] == 1
    assert srch["history"][0]["session_id"] == "pg_sess_1"

    # Message pagination
    det = client.get("/api/history/pg_sess_1?page=1&per_page=1", headers=user_headers).get_json()
    assert len(det["messages"]) == 1
    assert det["pagination"]["total"] == 2

    # User dashboard real stats
    dash = client.get("/api/user/dashboard", headers=user_headers)
    assert dash.status_code == 200
    d = dash.get_json()
    assert d["stats"]["total_conversations"] == 3
    assert d["stats"]["total_questions"] == 3
    assert d["stats"]["total_diseases_available"] == 10
    assert d["stats"]["total_articles_available"] >= 8
    assert len(d["recent_conversations"]) == 3

    # Public Health Info Library
    hi = client.get("/api/health-info")
    assert hi.status_code == 200
    assert hi.get_json()["count"] >= 8
    vac = client.get("/api/health-info?category=Vaccination")
    assert vac.status_code == 200
    assert vac.get_json()["count"] >= 1


def test_admin_user_status_toggle_refresh_and_analytics_days(app, client, user_headers, admin_headers):
    # Admin login provides refresh token too
    adm_login = client.post("/api/admin/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert adm_login.status_code == 200
    adm_rt = adm_login.get_json()["refresh_token"]
    adm_ref = client.post("/api/admin/refresh", json={"refresh_token": adm_rt})
    assert adm_ref.status_code == 200
    fresh_admin_headers = {"Authorization": f"Bearer {adm_ref.get_json()['token']}"}

    with app.app_context():
        target = User.query.filter_by(email=USER_EMAIL).first()
        uid = target.id
        admin_id = User.query.filter_by(email=ADMIN_EMAIL).first().id

    # Admin cannot disable themselves
    assert client.put(f"/api/admin/users/{admin_id}/status", headers=fresh_admin_headers, json={"is_active": False}).status_code == 400

    # Admin disables normal user -> active user session is revoked immediately
    off = client.put(
        f"/api/admin/users/{uid}/status",
        headers=fresh_admin_headers,
        json={"is_active": False, "reason": "Policy review"},
    )
    assert off.status_code == 200
    assert off.get_json()["user"]["is_active"] is False
    assert client.get("/api/profile", headers=user_headers).status_code == 401

    # Re-activate user
    on = client.put(f"/api/admin/users/{uid}/status", headers=fresh_admin_headers, json={"is_active": True})
    assert on.status_code == 200
    assert on.get_json()["user"]["is_active"] is True

    # Analytics date window parameter
    an = client.get("/api/admin/analytics?days=7", headers=fresh_admin_headers)
    assert an.status_code == 200
    assert an.get_json()["days_window"] == 7
    assert len(an.get_json()["usage"]["daily"]) == 7
