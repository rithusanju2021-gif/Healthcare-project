"""Centralized Pydantic settings for the Arogya AI FastAPI backend."""

from __future__ import annotations

import os
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_API_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_API_ROOT.parent
LEGACY_BACKEND_ROOT = REPO_ROOT / "backend"


def normalize_database_url(raw_url: str) -> str:
    """Upgrade postgres:// / postgresql:// URLs to psycopg3 with SSL for Supabase."""
    url = (raw_url or "").strip()
    if not url:
        db_dir = BACKEND_API_ROOT / "data"
        db_dir.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{(db_dir / 'arogya_platform.db').as_posix()}"
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://") and not url.startswith("postgresql+"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    if url.startswith("postgresql+psycopg://") and "supabase." in url and "sslmode=" not in url:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}sslmode=require"
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_API_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = "development"
    secret_key: str = ""
    host: str = "127.0.0.1"
    port: int = 8000
    database_url: str = ""

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000,http://localhost:8000,http://127.0.0.1:8000"
    cors_origin_regex: str = ""

    supabase_url: str = ""
    supabase_publishable_key: str = ""
    supabase_secret_key: str = ""
    supabase_jwt_secret: str = ""
    supabase_storage_bucket: str = "medical-reports"
    local_upload_dir: str = str(BACKEND_API_ROOT / "data" / "private_reports")

    ai_provider: str = "auto"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    ai_timeout_seconds: float = 25.0
    medlineplus_enabled: bool = True

    google_maps_api_key: str = ""
    google_client_id: str = ""
    hospitals_timeout_seconds: float = 14.0

    rate_limit_default_per_min: int = 120
    rate_limit_chat_per_min: int = 30
    rate_limit_auth_per_min: int = 20
    rate_limit_upload_per_min: int = 10

    sms_provider: str = "none"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""

    default_timezone: str = "Asia/Kolkata"
    max_report_upload_mb: int = 10
    token_expiry_hours: int = 24
    supported_languages: tuple[str, ...] = ("en", "ta", "hi", "te", "kn", "ml", "ar", "fr")

    @property
    def normalized_db_url(self) -> str:
        return normalize_database_url(self.database_url)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    @property
    def effective_secret_key(self) -> str:
        if self.secret_key and len(self.secret_key) >= 16:
            return self.secret_key
        if self.environment.lower() == "production":
            raise RuntimeError("SECRET_KEY (>=16 chars) is required in production.")
        # Stable dev key inside process lifetime only
        return _DEV_SECRET

    @property
    def db_dialect(self) -> str:
        url = self.normalized_db_url
        if url.startswith("postgresql"):
            return "postgresql"
        if url.startswith("sqlite"):
            return "sqlite"
        return "other"


_DEV_SECRET = os.getenv("SECRET_KEY") or secrets.token_urlsafe(32)


@lru_cache
def get_settings() -> Settings:
    return Settings()
