"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
import secrets
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
DATABASE_DIR = BASE_DIR / "database"
DATABASE_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(BASE_DIR / ".env")


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_origins(raw: str | None) -> list[str]:
    if not raw:
        return [
            "http://127.0.0.1:8000",
            "http://localhost:8000",
            "http://127.0.0.1:8001",
            "http://localhost:8001",
            "http://127.0.0.1:5500",
            "http://localhost:5500",
        ]
    return [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]


def _normalize_database_url(raw: str | None) -> str:
    if not raw:
        return f"sqlite:///{(DATABASE_DIR / 'public_health.db').as_posix()}"
    cleaned = raw.strip()
    if cleaned.startswith("sqlite:///") and not cleaned.startswith("sqlite:////"):
        rel_path = cleaned[len("sqlite:///"):]
        if rel_path == ":memory:":
            return cleaned
        path_obj = Path(rel_path)
        if not path_obj.is_absolute():
            abs_path = (BASE_DIR / path_obj).resolve()
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{abs_path.as_posix()}"
        return cleaned
    # Normalize Supabase / Render Postgres URLs to psycopg3 driver
    if cleaned.startswith("postgres://"):
        cleaned = "postgresql+psycopg://" + cleaned[len("postgres://"):]
    elif cleaned.startswith("postgresql://"):
        cleaned = "postgresql+psycopg://" + cleaned[len("postgresql://"):]
    # Enforce TLS when connecting to Supabase PostgreSQL hosts
    if ("supabase.com" in cleaned or "supabase.co" in cleaned) and "sslmode=" not in cleaned:
        sep = "&" if "?" in cleaned else "?"
        cleaned = f"{cleaned}{sep}sslmode=require"
    return cleaned


def _build_engine_options(db_uri: str) -> dict:
    opts: dict = {"future": True, "pool_pre_ping": True}
    if db_uri.startswith("postgresql"):
        opts.update(
            {
                "pool_recycle": int(os.getenv("DB_POOL_RECYCLE_SECONDS", "300")),
                "pool_size": int(os.getenv("DB_POOL_SIZE", "5")),
                "max_overflow": int(os.getenv("DB_MAX_OVERFLOW", "5")),
                "pool_timeout": int(os.getenv("DB_POOL_TIMEOUT_SECONDS", "15")),
                "connect_args": {"connect_timeout": int(os.getenv("DB_CONNECT_TIMEOUT_SECONDS", "10"))},
            }
        )
    return opts


class BaseConfig:
    """Shared base settings."""

    ENV = os.getenv("FLASK_ENV", "development").strip().lower()
    DEBUG = False
    TESTING = False

    SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_hex(32)
    SQLALCHEMY_DATABASE_URI = _normalize_database_url(os.getenv("DATABASE_URL"))
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = _build_engine_options(SQLALCHEMY_DATABASE_URI)

    JSON_SORT_KEYS = False
    MAX_CONTENT_LENGTH = int(float(os.getenv("MAX_AUDIO_UPLOAD_MB", "10")) * 1024 * 1024)

    # CORS (exact origins preferred; optional regex for Vercel preview URLs)
    CORS_ORIGINS = _parse_origins(os.getenv("CORS_ORIGINS"))
    CORS_ORIGIN_REGEX = os.getenv("CORS_ORIGIN_REGEX", "").strip()

    # Session and auth cookies
    TOKEN_EXPIRY_HOURS = int(os.getenv("TOKEN_EXPIRY_HOURS", "24"))
    REFRESH_TOKEN_EXPIRY_DAYS = int(os.getenv("REFRESH_TOKEN_EXPIRY_DAYS", "14"))
    PERMANENT_SESSION_LIFETIME = timedelta(hours=TOKEN_EXPIRY_HOURS)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = os.getenv("COOKIE_SAMESITE", "Lax")
    SESSION_COOKIE_SECURE = _parse_bool(os.getenv("COOKIE_SECURE"), default=False)

    # Rate limiting
    RATELIMIT_ENABLED = True
    RATELIMIT_DEFAULT = os.getenv("RATE_LIMIT_DEFAULT", "120 per minute")
    RATELIMIT_AUTH = os.getenv("RATE_LIMIT_AUTH", "15 per minute")
    RATELIMIT_OTP_SEND = os.getenv("RATE_LIMIT_OTP_SEND", "5 per minute")
    RATELIMIT_CHAT = os.getenv("RATE_LIMIT_CHAT", "30 per minute")
    RATELIMIT_VOICE = os.getenv("RATE_LIMIT_VOICE", "15 per minute")
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_HEADERS_ENABLED = True

    # Supabase Auth (Email OTP + Phone SMS OTP JWT verification)
    SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    SUPABASE_PUBLISHABLE_KEY = (
        os.getenv("SUPABASE_PUBLISHABLE_KEY")
        or os.getenv("SUPABASE_ANON_KEY")
        or ""
    ).strip()
    SUPABASE_SECRET_KEY = (
        os.getenv("SUPABASE_SECRET_KEY")
        or os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        or ""
    ).strip()
    SUPABASE_JWT_SECRET = os.getenv("SUPABASE_JWT_SECRET", "").strip()
    SUPABASE_JWT_AUDIENCE = os.getenv("SUPABASE_JWT_AUDIENCE", "authenticated").strip()
    SUPABASE_JWKS_CACHE_SECONDS = int(os.getenv("SUPABASE_JWKS_CACHE_SECONDS", "300"))

    # OTP and SMS configuration
    OTP_EXPIRY_SECONDS = int(os.getenv("OTP_EXPIRY_SECONDS", "300"))
    OTP_MAX_ATTEMPTS = int(os.getenv("OTP_MAX_ATTEMPTS", "5"))
    OTP_RESEND_COOLDOWN_SECONDS = int(os.getenv("OTP_RESEND_COOLDOWN_SECONDS", "60"))
    OTP_MAX_SENDS_PER_HOUR = int(os.getenv("OTP_MAX_SENDS_PER_HOUR", "5"))
    OTP_PEPPER = os.getenv("OTP_PEPPER", "").strip()
    DEFAULT_COUNTRY_CODE = os.getenv("DEFAULT_COUNTRY_CODE", "+91").strip()

    # SMS Provider options: twilio, fast2sms, msg91, webhook, none
    SMS_PROVIDER = os.getenv("SMS_PROVIDER", "none").strip().lower()
    SMS_TIMEOUT_SECONDS = int(os.getenv("SMS_TIMEOUT_SECONDS", "15"))
    TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
    TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    TWILIO_FROM_NUMBER = os.getenv("TWILIO_FROM_NUMBER", "").strip()
    FAST2SMS_API_KEY = os.getenv("FAST2SMS_API_KEY", "").strip()
    FAST2SMS_SENDER_ID = os.getenv("FAST2SMS_SENDER_ID", "TXTIND").strip()
    MSG91_AUTH_KEY = os.getenv("MSG91_AUTH_KEY", "").strip()
    MSG91_TEMPLATE_ID = os.getenv("MSG91_TEMPLATE_ID", "").strip()
    SMS_WEBHOOK_URL = os.getenv("SMS_WEBHOOK_URL", "").strip()
    SMS_WEBHOOK_TOKEN = os.getenv("SMS_WEBHOOK_TOKEN", "").strip()

    # Data retention default (days)
    DEFAULT_RETENTION_DAYS = int(os.getenv("DEFAULT_RETENTION_DAYS", "90"))

    # Hybrid AI engine
    AI_PROVIDER = os.getenv("AI_PROVIDER", "auto").strip().lower()
    NLP_CONFIDENCE_THRESHOLD = float(os.getenv("NLP_CONFIDENCE_THRESHOLD", "0.58"))
    NLP_CONTEXT_MIN_SCORE = float(os.getenv("NLP_CONTEXT_MIN_SCORE", "0.14"))
    MAX_HISTORY_TURNS = int(os.getenv("MAX_HISTORY_TURNS", "8"))
    AI_TIMEOUT_SECONDS = int(os.getenv("AI_TIMEOUT_SECONDS", "25"))

    # Groq API (primary LLM provider)
    GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
    GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip()
    GROQ_TIMEOUT_SECONDS = int(os.getenv("GROQ_TIMEOUT_SECONDS", "25"))

    # MedlinePlus Web Service retrieval
    MEDLINEPLUS_ENABLED = _parse_bool(os.getenv("MEDLINEPLUS_ENABLED"), default=True)
    MEDLINEPLUS_TIMEOUT_SECONDS = int(os.getenv("MEDLINEPLUS_TIMEOUT_SECONDS", "6"))

    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
    OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()

    # Translation
    TRANSLATION_PROVIDER = os.getenv("TRANSLATION_PROVIDER", "auto").strip().lower()
    LIBRETRANSLATE_URL = os.getenv("LIBRETRANSLATE_URL", "").strip().rstrip("/")
    LIBRETRANSLATE_API_KEY = os.getenv("LIBRETRANSLATE_API_KEY", "").strip()

    # Voice
    VOICE_STT_PROVIDER = os.getenv("VOICE_STT_PROVIDER", "auto").strip().lower()
    VOICE_TTS_PROVIDER = os.getenv("VOICE_TTS_PROVIDER", "auto").strip().lower()

    # Optional SMTP for email OTP verification and password reset emails
    SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USERNAME = os.getenv("SMTP_USERNAME", "").strip()
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").strip()
    SMTP_FROM_EMAIL = os.getenv("SMTP_FROM_EMAIL", "").strip()
    SMTP_USE_TLS = _parse_bool(os.getenv("SMTP_USE_TLS"), default=True)
    SMTP_USE_SSL = _parse_bool(os.getenv("SMTP_USE_SSL"), default=False)
    FRONTEND_RESET_URL = os.getenv("FRONTEND_RESET_URL", "http://127.0.0.1:8000/forgot-password.html").strip()

    # Seeding defaults
    SEED_ADMIN_NAME = os.getenv("SEED_ADMIN_NAME", "Public Health Admin").strip()
    SEED_ADMIN_EMAIL = os.getenv("SEED_ADMIN_EMAIL", "admin@arogya.local").strip().lower()
    SEED_ADMIN_PASSWORD = os.getenv("SEED_ADMIN_PASSWORD", "").strip()

    # Optional Maps / Places API for real hospital discovery (OpenStreetMap Overpass works keyless!)
    GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
    HOSPITALS_TIMEOUT_SECONDS = int(os.getenv("HOSPITALS_TIMEOUT_SECONDS", "12"))

    # Supported languages (8 languages)
    SUPPORTED_LANGUAGES = ("en", "ta", "hi", "te", "ml", "kn", "bn", "mr")


class DevelopmentConfig(BaseConfig):
    DEBUG = True


class TestingConfig(BaseConfig):
    TESTING = True
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {"future": True}
    RATELIMIT_ENABLED = False
    SECRET_KEY = "test-secret-key-not-for-production-use-only-pytest"
    AI_PROVIDER = "local"
    GROQ_API_KEY = ""
    MEDLINEPLUS_ENABLED = False
    GEMINI_API_KEY = ""
    OPENAI_API_KEY = ""
    TRANSLATION_PROVIDER = "none"
    LIBRETRANSLATE_URL = ""
    COOKIE_SECURE = False
    SUPABASE_URL = ""
    SUPABASE_PUBLISHABLE_KEY = ""
    SUPABASE_SECRET_KEY = ""
    SUPABASE_JWT_SECRET = ""


class ProductionConfig(BaseConfig):
    DEBUG = False
    SESSION_COOKIE_SECURE = _parse_bool(os.getenv("COOKIE_SECURE"), default=True)

    @classmethod
    def validate(cls) -> None:
        secret = os.getenv("SECRET_KEY", "").strip()
        if not secret or secret == "replace-with-a-long-random-secret-key" or len(secret) < 32:
            raise RuntimeError(
                "SECRET_KEY must be set to a cryptographically strong value (>= 32 chars) in production."
            )
        if "*" in cls.CORS_ORIGINS:
            raise RuntimeError("CORS_ORIGINS must not contain wildcard '*' in production.")


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def get_config(name: str | None = None) -> type[BaseConfig]:
    env_name = (name or os.getenv("FLASK_ENV") or "development").strip().lower()
    return CONFIG_MAP.get(env_name, DevelopmentConfig)
