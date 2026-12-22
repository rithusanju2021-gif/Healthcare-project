"""Tests for Supabase PostgreSQL URL normalization, pooling, DB error handling, CORS regex, and Groq analytics."""

from __future__ import annotations

from sqlalchemy.exc import OperationalError

from app import create_app
from app.extensions import db
from app.models import AITelemetryLog
from config import _build_engine_options, _normalize_database_url


def test_normalize_database_url_supabase_and_sqlite():
    default_url = _normalize_database_url(None)
    assert default_url.startswith("sqlite:///")
    assert _normalize_database_url("sqlite:///:memory:") == "sqlite:///:memory:"

    pg_pooler = _normalize_database_url("postgres://u:p@aws-1-ap-south-1.pooler.supabase.com:5432/postgres")
    assert pg_pooler == "postgresql+psycopg://u:p@aws-1-ap-south-1.pooler.supabase.com:5432/postgres?sslmode=require"

    pg_existing_qs = _normalize_database_url("postgresql://u:p@db.example.supabase.co:5432/postgres?application_name=arogya")
    assert pg_existing_qs == "postgresql+psycopg://u:p@db.example.supabase.co:5432/postgres?application_name=arogya&sslmode=require"

    pg_explicit_ssl = _normalize_database_url("postgresql://u:p@db.example.supabase.co:5432/postgres?sslmode=verify-full")
    assert pg_explicit_ssl == "postgresql+psycopg://u:p@db.example.supabase.co:5432/postgres?sslmode=verify-full"

    pg_local = _normalize_database_url("postgresql://u:p@localhost:5432/dev")
    assert pg_local == "postgresql+psycopg://u:p@localhost:5432/dev"
    assert "sslmode=" not in pg_local


def test_build_engine_options_by_dialect():
    sqlite_opts = _build_engine_options("sqlite:///database/public_health.db")
    assert sqlite_opts == {"future": True, "pool_pre_ping": True}

    pg_opts = _build_engine_options("postgresql+psycopg://u:p@host:5432/postgres")
    assert pg_opts["future"] is True
    assert pg_opts["pool_pre_ping"] is True
    assert pg_opts["pool_recycle"] >= 1
    assert pg_opts["pool_size"] >= 1
    assert pg_opts["max_overflow"] >= 1
    assert pg_opts["pool_timeout"] >= 1
    assert pg_opts["connect_args"]["connect_timeout"] >= 1


def test_health_reports_dialect_without_exposing_credentials(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["database"] == "connected"
    assert data["database_dialect"] == "sqlite"
    serialized = str(data).lower()
    assert "database_url" not in serialized
    assert "supabase.com" not in serialized
    assert "password" not in serialized


def test_sqlalchemy_error_returns_safe_503_and_rolls_back(app, client, monkeypatch):
    @app.get("/api/_test_db_error")
    def _trigger_db_err():
        raise OperationalError("SELECT * FROM users", {}, Exception("internal-host-leak"))

    rolled_back = {"called": False}
    orig_rollback = db.session.rollback

    def spy_rollback():
        rolled_back["called"] = True
        return orig_rollback()

    monkeypatch.setattr(db.session, "rollback", spy_rollback)
    resp = client.get("/api/_test_db_error")
    assert resp.status_code == 503
    data = resp.get_json()
    assert data["success"] is False
    assert data["error"] == "Database unavailable"
    assert "internal-host-leak" not in str(data)
    assert rolled_back["called"] is True


def test_cors_origin_regex_allows_vercel_preview_only():
    regex_app = create_app(
        "testing",
        config_overrides={
            "CORS_ORIGINS": ["https://arogya-ai.vercel.app"],
            "CORS_ORIGIN_REGEX": r"^https://arogya-ai-[a-z0-9-]+\.vercel\.app$",
        },
        auto_seed=False,
    )
    with regex_app.test_client() as c:
        ok_resp = c.get("/api/health", headers={"Origin": "https://arogya-ai-preview12.vercel.app"})
        assert ok_resp.headers.get("Access-Control-Allow-Origin") == "https://arogya-ai-preview12.vercel.app"

        exact_resp = c.get("/api/health", headers={"Origin": "https://arogya-ai.vercel.app"})
        assert exact_resp.headers.get("Access-Control-Allow-Origin") == "https://arogya-ai.vercel.app"

        bad_resp = c.get("/api/health", headers={"Origin": "https://evil-site.example.com"})
        assert bad_resp.headers.get("Access-Control-Allow-Origin") is None

    with regex_app.app_context():
        db.session.remove()
        db.drop_all()


def test_admin_ai_performance_includes_groq_metrics(app, client, admin_headers):
    with app.app_context():
        db.session.add_all(
            [
                AITelemetryLog(engine="groq", provider_attempted="groq", status="success", latency_ms=420, language="en"),
                AITelemetryLog(engine="groq", provider_attempted="groq", status="success", latency_ms=580, language="ta"),
                AITelemetryLog(engine="groq", provider_attempted="groq", status="failure", latency_ms=1100, error_type="rate_limit", language="hi"),
                AITelemetryLog(engine="nlp", provider_attempted=None, status="fallback", latency_ms=40, language="hi"),
            ]
        )
        db.session.commit()

    resp = client.get("/api/admin/ai-performance", headers=admin_headers)
    assert resp.status_code == 200
    data = resp.get_json()
    groq = data["providers"]["groq"]
    assert groq["attempts"] == 3
    assert groq["success"] == 2
    assert groq["failure"] == 1
    assert groq["success_rate_percent"] == 66.7
    assert groq["avg_latency_ms"] == 700.0
    assert data["local_nlp_fallback_count"] == 1
    assert any(f["error_type"] == "rate_limit" and f["count"] == 1 for f in data["failure_breakdown"])
