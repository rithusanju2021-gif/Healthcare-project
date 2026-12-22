"""Comprehensive tests for Supabase Auth (Email OTP + Phone SMS OTP) JWT verification and security."""

from __future__ import annotations

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app import create_app
from app.extensions import bcrypt, db
from app.models import Admin, ChatSession, User
from app.services import supabase_auth as sb_auth

SUPABASE_URL = "https://example-proj.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
HS_SECRET = "super-secret-hs256-test-signing-key-32chars"


@pytest.fixture()
def rsa_keypair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    return private_key, public_key


def _make_rs256_token(private_key, claims: dict, kid: str = "test-kid-1") -> str:
    return jwt.encode(claims, private_key, algorithm="RS256", headers={"kid": kid})


def _make_hs256_token(secret: str, claims: dict) -> str:
    return jwt.encode(claims, secret, algorithm="HS256")


def _sb_app():
    return create_app(
        "testing",
        config_overrides={
            "SUPABASE_URL": SUPABASE_URL,
            "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test_only",
            "SUPABASE_JWT_SECRET": HS_SECRET,
            "SUPABASE_JWT_AUDIENCE": "authenticated",
        },
        auto_seed=False,
    )


def _mock_jwks(monkeypatch, public_key):
    class _FakeSigningKey:
        key = public_key

    class _FakeClient:
        def get_signing_key_from_jwt(self, _token):
            return _FakeSigningKey()

    monkeypatch.setattr(sb_auth, "_get_jwks_client", lambda _url, _ttl: _FakeClient())


def test_public_config_never_leaks_secret_keys():
    app = create_app(
        "testing",
        config_overrides={
            "SUPABASE_URL": SUPABASE_URL,
            "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_safe",
            "SUPABASE_SECRET_KEY": "sb_secret_NEVER_EXPOSE_THIS",
            "SUPABASE_JWT_SECRET": "jwt_secret_NEVER_EXPOSE_THIS",
        },
        auto_seed=False,
    )
    with app.test_client() as c:
        resp = c.get("/api/config/public")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["supabase_auth_enabled"] is True
        assert data["supabase_url"] == SUPABASE_URL
        assert data["supabase_publishable_key"] == "sb_publishable_safe"
        raw = str(data)
        assert "NEVER_EXPOSE" not in raw
        assert "service_role" not in raw.lower()
        assert "jwt_secret" not in raw.lower()
    with app.app_context():
        db.session.remove()
        db.drop_all()


def test_rs256_supabase_jwt_email_and_phone_sync_and_isolation(monkeypatch, rsa_keypair):
    private_key, public_key = rsa_keypair
    _mock_jwks(monkeypatch, public_key)
    app = _sb_app()
    now = int(time.time())

    # 1. Email OTP user sync (also tests client cannot assign admin role)
    email_token = _make_rs256_token(
        private_key,
        {
            "sub": "11111111-1111-1111-1111-111111111111",
            "iss": ISSUER,
            "aud": "authenticated",
            "exp": now + 3600,
            "email": "citizen@example.com",
            "email_confirmed_at": "2026-12-22T06:00:00Z",
            "app_metadata": {"provider": "email", "providers": ["email"]},
            "user_metadata": {"full_name": "Anita Rao", "preferred_language": "ta", "role": "admin"},
        },
    )
    # 2. Phone SMS OTP user (+91 E.164)
    phone_token = _make_rs256_token(
        private_key,
        {
            "sub": "22222222-2222-2222-2222-222222222222",
            "iss": ISSUER,
            "aud": "authenticated",
            "exp": now + 3600,
            "phone": "+919876543210",
            "phone_confirmed_at": "2026-12-22T06:01:00Z",
            "app_metadata": {"provider": "phone", "providers": ["phone"]},
            "user_metadata": {"full_name": "Vikram K", "preferred_language": "hi"},
        },
    )

    with app.test_client() as c:
        # Sync email user with spoofed role/user_id in body — must be ignored
        r1 = c.post(
            "/api/auth/supabase/sync",
            json={"full_name": "Anita Rao", "preferred_language": "ta", "role": "admin", "user_id": 999},
            headers={"Authorization": f"Bearer {email_token}"},
        )
        assert r1.status_code == 200
        u1 = r1.get_json()["user"]
        assert u1["role"] == "user"
        assert u1["email"] == "citizen@example.com"
        assert u1["is_email_verified"] is True
        assert u1["preferred_language"] == "ta"

        # User cannot access admin dashboard
        assert c.get("/api/admin/dashboard", headers={"Authorization": f"Bearer {email_token}"}).status_code == 403

        # User 1 creates private chat session
        chat_r = c.post(
            "/api/history/new",
            json={"session_id": "sb_private_1", "title": "Dengue check", "language": "en"},
            headers={"Authorization": f"Bearer {email_token}"},
        )
        assert chat_r.status_code == 201

        # User 2 (phone SMS OTP) syncs cleanly and CANNOT read or delete User 1's chat
        r2 = c.post(
            "/api/auth/supabase/sync",
            json={"full_name": "Vikram K"},
            headers={"Authorization": f"Bearer {phone_token}"},
        )
        assert r2.status_code == 200
        u2 = r2.get_json()["user"]
        assert u2["phone_number"] == "+919876543210"
        assert u2["is_phone_verified"] is True
        assert u2["role"] == "user"

        cross_get = c.get("/api/history/sb_private_1", headers={"Authorization": f"Bearer {phone_token}"})
        assert cross_get.status_code in (403, 404)
        cross_del = c.delete("/api/history/sb_private_1", headers={"Authorization": f"Bearer {phone_token}"})
        assert cross_del.status_code in (403, 404)

    with app.app_context():
        assert ChatSession.query.filter_by(session_id="sb_private_1").count() == 1
        db.session.remove()
        db.drop_all()


def test_supabase_jwt_rejects_expired_tampered_wrong_iss_aud_and_alg_none(monkeypatch, rsa_keypair):
    private_key, public_key = rsa_keypair
    other_private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    _mock_jwks(monkeypatch, public_key)
    app = _sb_app()
    now = int(time.time())

    bad_tokens = [
        # Expired
        _make_rs256_token(private_key, {"sub": "a1", "iss": ISSUER, "aud": "authenticated", "exp": now - 60}),
        # Wrong signature
        _make_rs256_token(other_private_key, {"sub": "a2", "iss": ISSUER, "aud": "authenticated", "exp": now + 600}),
        # Wrong issuer
        _make_rs256_token(private_key, {"sub": "a3", "iss": "https://evil.example/auth/v1", "aud": "authenticated", "exp": now + 600}),
        # Wrong audience
        _make_rs256_token(private_key, {"sub": "a4", "iss": ISSUER, "aud": "service_role", "exp": now + 600}),
        # Unsigned alg=none
        jwt.encode({"sub": "a5", "iss": ISSUER, "aud": "authenticated", "exp": now + 600}, None, algorithm="none"),
        # HS256 signed with wrong secret
        _make_hs256_token("wrong-secret-key-at-least-32-chars!!", {"sub": "a6", "iss": ISSUER, "aud": "authenticated", "exp": now + 600}),
    ]

    with app.test_client() as c:
        for tok in bad_tokens:
            resp = c.get("/api/profile", headers={"Authorization": f"Bearer {tok}"})
            assert resp.status_code == 401, (tok[:20], resp.status_code)

    with app.app_context():
        db.session.remove()
        db.drop_all()


def test_hs256_preserves_existing_admin_and_blocks_spoofed_user_metadata():
    app = _sb_app()
    now = int(time.time())
    with app.app_context():
        admin_user = User(
            name="Existing Admin",
            email="existing-admin@example.com",
            is_email_verified=True,
            password_hash=bcrypt.generate_password_hash("AdminPass123").decode("utf-8"),
            role="admin",
            preferred_language="en",
            is_active=True,
        )
        db.session.add(admin_user)
        db.session.commit()
        db.session.add(Admin(user_id=admin_user.id, title="Owner", permissions="all"))
        db.session.commit()
        orig_admin_id = admin_user.id

    # 1. Spoofed user_metadata.email_verified=true WITHOUT server-side confirmation MUST NOT hijack admin!
    spoof_tok = _make_hs256_token(
        HS_SECRET,
        {
            "sub": "99999999-9999-9999-9999-999999999999",
            "iss": ISSUER,
            "aud": "authenticated",
            "exp": now + 600,
            "email": "existing-admin@example.com",
            "user_metadata": {"email_verified": True},
        },
    )
    # 2. Server-confirmed admin email preserves admin role & integer id
    real_admin_tok = _make_hs256_token(
        HS_SECRET,
        {
            "sub": "33333333-3333-3333-3333-333333333333",
            "iss": ISSUER,
            "aud": "authenticated",
            "exp": now + 600,
            "email": "existing-admin@example.com",
            "email_confirmed_at": "2026-12-22T06:00:00Z",
            "app_metadata": {"provider": "email", "providers": ["email"]},
        },
    )

    with app.test_client() as c:
        spoof_resp = c.get("/api/admin/dashboard", headers={"Authorization": f"Bearer {spoof_tok}"})
        assert spoof_resp.status_code == 403

        admin_resp = c.get("/api/admin/dashboard", headers={"Authorization": f"Bearer {real_admin_tok}"})
        assert admin_resp.status_code == 200

        prof_resp = c.get("/api/auth/session", headers={"Authorization": f"Bearer {real_admin_tok}"})
        assert prof_resp.status_code == 200
        pdata = prof_resp.get_json()
        assert pdata["auth_provider"] == "supabase"
        assert pdata["user"]["id"] == orig_admin_id
        assert pdata["user"]["role"] == "admin"

    with app.app_context():
        db.session.remove()
        db.drop_all()
