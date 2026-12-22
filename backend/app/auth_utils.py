"""Authentication, authorization, phone normalization, and input validation helpers."""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from functools import wraps
from urllib.parse import urlparse

from flask import current_app, jsonify, request, session

from app.extensions import db
from app.models import User, UserSession, utcnow
from app.services.supabase_auth import (
    SupabaseAuthError,
    is_jwt_format,
    is_supabase_auth_configured,
    sync_supabase_user,
    verify_supabase_jwt,
)

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
E164_RE = re.compile(r"^\+[1-9]\d{7,14}$")
SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_\-]{3,100}$")
SUPPORTED_LANGS = ("en", "ta", "hi", "te", "ml", "kn", "bn", "mr")


def json_error(message: str, status: int = 400, **extra):
    payload = {"success": False, "message": message, "error": message}
    payload.update(extra)
    return jsonify(payload), status


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def normalize_email(email: str | None) -> str:
    return (email or "").strip().lower()


def validate_email(email: str | None) -> tuple[bool, str]:
    cleaned = normalize_email(email)
    if not cleaned:
        return False, "Email address is required."
    if len(cleaned) > 254 or not EMAIL_RE.match(cleaned):
        return False, "Please enter a valid email address."
    return True, cleaned


def validate_phone_number(raw: str | None, default_country_code: str = "+91") -> tuple[bool, str]:
    """Validate and normalize a mobile number to E.164 format (e.g. +919876543210)."""
    if not isinstance(raw, str) or not raw.strip():
        return False, "Mobile number is required."
    stripped = re.sub(r"[\s\-().]", "", raw.strip())
    if stripped.startswith("00"):
        stripped = "+" + stripped[2:]

    if stripped.startswith("+"):
        candidate = stripped
    elif len(stripped) == 10 and stripped.isdigit():
        # Indian mobile numbers start with 6-9 when default country is +91
        if default_country_code == "+91" and stripped[0] not in "6789":
            return False, "Enter a valid 10-digit Indian mobile number starting with 6, 7, 8, or 9."
        candidate = f"{default_country_code}{stripped}"
    elif len(stripped) == 11 and stripped.startswith("0") and stripped[1:].isdigit():
        local = stripped[1:]
        if default_country_code == "+91" and local[0] not in "6789":
            return False, "Enter a valid 10-digit Indian mobile number starting with 6, 7, 8, or 9."
        candidate = f"{default_country_code}{local}"
    elif len(stripped) == 12 and stripped.startswith("91") and stripped.isdigit():
        candidate = f"+{stripped}"
    else:
        return False, "Enter a valid mobile number (e.g., 9876543210 or +919876543210)."

    if not E164_RE.match(candidate):
        return False, "Enter a valid international mobile number in E.164 format."
    return True, candidate


def validate_password(password: str | None) -> tuple[bool, str]:
    if not isinstance(password, str) or not password:
        return False, "Password is required."
    if len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if len(password) > 128:
        return False, "Password must be 128 characters or fewer."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return False, "Password must include at least one letter and one number."
    return True, ""


def validate_name(name: str | None) -> tuple[bool, str]:
    cleaned = (name or "").strip()
    if len(cleaned) < 2:
        return False, "Name must be at least 2 characters long."
    if len(cleaned) > 120:
        return False, "Name must be 120 characters or fewer."
    return True, cleaned


def validate_language(lang: str | None, default: str = "en", allow_auto: bool = False) -> tuple[bool, str]:
    if lang is None or not str(lang).strip():
        return True, default
    code = str(lang).strip().lower()
    if allow_auto and code == "auto":
        return True, "auto"
    if code not in SUPPORTED_LANGS:
        return False, f"Unsupported language '{code}'. Supported: {', '.join(SUPPORTED_LANGS)}."
    return True, code


def validate_session_id(raw_id: str | None) -> tuple[bool, str]:
    if raw_id is None or not str(raw_id).strip():
        return True, f"session_{secrets.token_hex(8)}"
    cleaned = str(raw_id).strip()
    if not SESSION_ID_RE.match(cleaned):
        return False, "Invalid session_id format. Use 3-100 alphanumeric, underscore, or hyphen characters."
    return True, cleaned


def is_safe_http_url(url: str | None) -> bool:
    if not url or not isinstance(url, str):
        return False
    parsed = urlparse(url.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def create_session_token(user: User, auth_scope: str = "user") -> tuple[str, str, UserSession]:
    """Create a DB-backed opaque access + refresh token pair with explicit scope."""
    raw_token = secrets.token_urlsafe(32)
    raw_refresh = secrets.token_urlsafe(36)
    expiry_hours = int(current_app.config.get("TOKEN_EXPIRY_HOURS", 24))
    refresh_days = int(current_app.config.get("REFRESH_TOKEN_EXPIRY_DAYS", 14))
    now = utcnow()
    user_session = UserSession(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        refresh_token_hash=hash_token(raw_refresh),
        auth_scope=auth_scope if auth_scope in {"user", "admin"} else "user",
        user_agent=(request.headers.get("User-Agent") or "")[:255],
        ip_address=(request.remote_addr or "")[:64],
        expires_at=now + timedelta(hours=expiry_hours),
        refresh_expires_at=now + timedelta(days=refresh_days),
    )
    user.last_active_at = now
    db.session.add(user_session)
    db.session.commit()
    return raw_token, raw_refresh, user_session


def rotate_session_tokens(raw_refresh_token: str, required_scope: str | None = None) -> tuple[str, str, UserSession, User] | None:
    """Validate a refresh token and rotate both access and refresh tokens."""
    if not raw_refresh_token or not isinstance(raw_refresh_token, str):
        return None
    digest = hash_token(raw_refresh_token.strip())
    user_session = UserSession.query.filter_by(refresh_token_hash=digest, revoked=False).first()
    if user_session is None or user_session.refresh_expires_at is None or _is_expired(user_session.refresh_expires_at):
        return None
    if required_scope and user_session.auth_scope != required_scope:
        return None
    user = db.session.get(User, user_session.user_id)
    if user is None or not user.is_active:
        return None

    new_access = secrets.token_urlsafe(32)
    new_refresh = secrets.token_urlsafe(36)
    now = utcnow()
    expiry_hours = int(current_app.config.get("TOKEN_EXPIRY_HOURS", 24))
    refresh_days = int(current_app.config.get("REFRESH_TOKEN_EXPIRY_DAYS", 14))
    user_session.token_hash = hash_token(new_access)
    user_session.refresh_token_hash = hash_token(new_refresh)
    user_session.expires_at = now + timedelta(hours=expiry_hours)
    user_session.refresh_expires_at = now + timedelta(days=refresh_days)
    user.last_active_at = now
    db.session.commit()
    return new_access, new_refresh, user_session, user


def extract_raw_token() -> str | None:
    auth_header = request.headers.get("Authorization", "").strip()
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        return token or None
    cookie_token = session.get("session_token")
    if isinstance(cookie_token, str) and cookie_token.strip():
        return cookie_token.strip()
    return None


def _is_expired(expires_at: datetime) -> bool:
    now = utcnow()
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return expires_at <= now


def _resolve_session_and_user() -> tuple[User | None, UserSession | None]:
    if getattr(request, "_auth_checked", False):
        return getattr(request, "_current_user", None), getattr(request, "_current_session", None)

    request._auth_checked = True
    request._current_user = None
    request._current_session = None
    request._auth_provider = None
    request._supabase_claims = None

    raw_token = extract_raw_token()
    if not raw_token:
        return None, None

    # 1. Server-side Supabase Auth JWT verification (Email OTP + Phone SMS OTP)
    if is_jwt_format(raw_token) and is_supabase_auth_configured(current_app.config):
        try:
            claims = verify_supabase_jwt(raw_token, current_app.config)
            user = sync_supabase_user(claims)
            if user is None or not user.is_active:
                return None, None
            request._current_user = user
            request._auth_provider = "supabase"
            request._supabase_claims = claims
            return user, None
        except SupabaseAuthError:
            return None, None

    # 2. Existing opaque DB-backed Bearer/cookie session token
    token_digest = hash_token(raw_token)
    user_session = UserSession.query.filter_by(token_hash=token_digest, revoked=False).first()
    if user_session is None or _is_expired(user_session.expires_at):
        return None, None

    user = db.session.get(User, user_session.user_id)
    if user is None or not user.is_active:
        return None, None

    # Update last_active_at at most once per minute to keep writes light
    now = utcnow()
    last = user.last_active_at
    if last is None or (now - (last.replace(tzinfo=timezone.utc) if last.tzinfo is None else last)).total_seconds() > 60:
        user.last_active_at = now
        db.session.commit()

    request._current_user = user
    request._current_session = user_session
    request._auth_provider = "local"
    return user, user_session


def get_current_auth_provider() -> str | None:
    _resolve_session_and_user()
    return getattr(request, "_auth_provider", None)


def get_current_supabase_claims() -> dict | None:
    _resolve_session_and_user()
    return getattr(request, "_supabase_claims", None)


def get_current_user(optional: bool = False) -> User | None:
    """Resolve and cache the authenticated user strictly for the current HTTP request."""
    user, _ = _resolve_session_and_user()
    return user


def get_current_session() -> UserSession | None:
    _, user_session = _resolve_session_and_user()
    return user_session


def revoke_current_session() -> bool:
    """Revoke the active Bearer/cookie session server-side."""
    raw_token = extract_raw_token()
    revoked = False
    if raw_token:
        token_digest = hash_token(raw_token)
        user_session = UserSession.query.filter_by(token_hash=token_digest, revoked=False).first()
        if user_session is not None:
            user_session.revoked = True
            db.session.commit()
            revoked = True
    session.clear()
    request._auth_checked = True
    request._current_user = None
    request._current_session = None
    return revoked


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if user is None:
            return json_error("Authentication required. Please log in.", 401)
        return fn(*args, **kwargs)

    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user, user_session = _resolve_session_and_user()
        if user is None:
            return json_error("Administrator authentication required.", 401)
        if user.role != "admin" or user.admin_profile is None:
            return json_error("Admin access required. You do not have permission to perform this action.", 403)
        # Legacy opaque user tokens must still sign in via /api/admin/login
        if user_session is not None and user_session.auth_scope != "admin":
            return json_error("Please sign in through the dedicated admin login portal.", 403)
        return fn(*args, **kwargs)

    return wrapper


def admin_permission_required(permission: str):
    """Require an authenticated admin session holding a specific permission (or 'all')."""
    def decorator(fn):
        @wraps(fn)
        @admin_required
        def wrapper(*args, **kwargs):
            user = get_current_user()
            if not user.admin_profile.has_permission(permission):
                return json_error(
                    f"Admin permission '{permission}' is required for this action.",
                    403,
                )
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def get_json_body() -> dict | None:
    """Safely parse a JSON object body without raising on malformed requests."""
    data = request.get_json(silent=True)
    if data is None or not isinstance(data, dict):
        return None
    return data
