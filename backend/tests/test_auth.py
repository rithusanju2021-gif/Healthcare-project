"""Tests for authentication, password hashing, profile, logout, and forgot password."""

from __future__ import annotations

from app.models import Admin, User
from tests.conftest import USER_EMAIL, USER_PASSWORD


def test_health_and_cors(client):
    resp = client.get("/api/health", headers={"Origin": "http://127.0.0.1:8000"})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["database"] == "connected"
    assert data["counts"]["diseases"] == 10
    assert resp.headers.get("Access-Control-Allow-Origin") == "http://127.0.0.1:8000"


def test_register_hashes_password_and_blocks_role_escalation(app, client):
    resp = client.post(
        "/api/register",
        json={
            "name": "Priya Nair",
            "email": "Priya@Example.COM",
            "password": "StrongPassword9",
            "language": "ml",
            "role": "admin",  # attempt privilege escalation
        },
    )
    assert resp.status_code == 201
    payload = resp.get_json()
    assert payload["success"] is True
    assert payload["user"]["email"] == "priya@example.com"
    assert payload["user"]["role"] == "user"
    assert "password" not in payload["user"]
    assert "password_hash" not in payload["user"]

    with app.app_context():
        saved = User.query.filter_by(email="priya@example.com").first()
        assert saved is not None
        assert saved.password_hash != "StrongPassword9"
        assert saved.password_hash.startswith("$2")
        assert saved.role == "user"
        assert Admin.query.filter_by(user_id=saved.id).first() is None


def test_register_validation_errors(client):
    assert client.post("/api/register", json={"name": "A", "email": "ok@example.com", "password": "Password1"}).status_code == 400
    assert client.post("/api/register", json={"name": "Valid", "email": "bad-email", "password": "Password1"}).status_code == 400
    assert client.post("/api/register", json={"name": "Valid", "email": "new@example.com", "password": "short"}).status_code == 400
    assert client.post("/api/register", json={"name": "Valid", "email": "new@example.com", "password": "onlyletters"}).status_code == 400
    assert client.post("/api/register", json={"name": "Valid", "email": "new@example.com", "password": "Password1", "language": "zz"}).status_code == 400
    # Duplicate email
    dup = client.post("/api/register", json={"name": "Dup", "email": USER_EMAIL, "password": "Password1"})
    assert dup.status_code == 409


def test_login_profile_update_and_logout_revokes_token(client):
    # Invalid password rejected
    bad = client.post("/api/login", json={"email": USER_EMAIL, "password": "WrongPassword1"})
    assert bad.status_code == 401

    # Valid login returns token and safe user object
    ok = client.post("/api/login", json={"email": USER_EMAIL, "password": USER_PASSWORD})
    assert ok.status_code == 200
    data = ok.get_json()
    assert data["success"] is True
    token = data["token"]
    assert "password_hash" not in data["user"]
    headers = {"Authorization": f"Bearer {token}"}

    # Profile read
    prof = client.get("/api/profile", headers=headers)
    assert prof.status_code == 200
    assert prof.get_json()["user"]["email"] == USER_EMAIL

    # Profile update cannot escalate role
    upd = client.put("/api/profile", headers=headers, json={"name": "Updated Name", "language": "hi", "role": "admin"})
    assert upd.status_code == 200
    assert upd.get_json()["user"]["name"] == "Updated Name"
    assert upd.get_json()["user"]["language"] == "hi"
    assert upd.get_json()["user"]["role"] == "user"

    # Logout revokes token server-side
    out = client.post("/api/logout", headers=headers)
    assert out.status_code == 200
    assert client.get("/api/profile", headers=headers).status_code == 401


def test_profile_requires_authentication(client):
    assert client.get("/api/profile").status_code == 401
    assert client.get("/api/profile", headers={"Authorization": "Bearer invalid-token"}).status_code == 401


def test_forgot_password_is_non_enumerating(client):
    r1 = client.post("/api/forgot-password", json={"email": USER_EMAIL})
    r2 = client.post("/api/forgot-password", json={"email": "nobody@example.com"})
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.get_json()["message"] == r2.get_json()["message"]
