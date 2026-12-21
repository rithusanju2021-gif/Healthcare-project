"""Shared pytest fixtures for the Arogya AI backend test suite."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Ensure backend/ is on sys.path regardless of where pytest is invoked
BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app import create_app  # noqa: E402
from app.extensions import bcrypt, db  # noqa: E402
from app.models import Admin, User  # noqa: E402
from app.seed import seed_database  # noqa: E402
from app.services.nlp_engine import invalidate_nlp_index  # noqa: E402

ADMIN_EMAIL = "admin@test.local"
ADMIN_PASSWORD = "AdminPassword123"
USER_EMAIL = "user@test.local"
USER_PASSWORD = "UserPassword123"
USER2_EMAIL = "other@test.local"
USER2_PASSWORD = "OtherPassword123"


@pytest.fixture()
def app():
    application = create_app(
        "testing",
        config_overrides={
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "TESTING": True,
            "RATELIMIT_ENABLED": False,
        },
        auto_seed=False,
    )
    with application.app_context():
        db.create_all()
        seed_database(
            admin_email=ADMIN_EMAIL,
            admin_password=ADMIN_PASSWORD,
            admin_name="Test Admin",
        )
        user1 = User(
            name="Test User",
            email=USER_EMAIL,
            password_hash=bcrypt.generate_password_hash(USER_PASSWORD).decode("utf-8"),
            role="user",
            preferred_language="en",
        )
        user2 = User(
            name="Second User",
            email=USER2_EMAIL,
            password_hash=bcrypt.generate_password_hash(USER2_PASSWORD).decode("utf-8"),
            role="user",
            preferred_language="ta",
        )
        db.session.add_all([user1, user2])
        db.session.commit()
        invalidate_nlp_index()
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()
        invalidate_nlp_index()


@pytest.fixture()
def client(app):
    return app.test_client()


def _login(app, email: str, password: str, endpoint: str = "/api/login") -> str:
    with app.test_client() as login_client:
        resp = login_client.post(endpoint, json={"email": email, "password": password})
        assert resp.status_code == 200, resp.get_json()
        return resp.get_json()["token"]


@pytest.fixture()
def admin_headers(app):
    token = _login(app, ADMIN_EMAIL, ADMIN_PASSWORD, endpoint="/api/admin/login")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def user_headers(app):
    token = _login(app, USER_EMAIL, USER_PASSWORD, endpoint="/api/login")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def other_user_headers(app):
    token = _login(app, USER2_EMAIL, USER2_PASSWORD, endpoint="/api/login")
    return {"Authorization": f"Bearer {token}"}
