"""Server-side Supabase Auth JWT verification and safe profile synchronization.

Strictly validates JWT signatures, issuer, audience, and expiration using PyJWT
(ES256/RS256 via Supabase JWKS, or HS256 when SUPABASE_JWT_SECRET is configured).
Never trusts role or user_id supplied by client request bodies or metadata.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any

import jwt
from jwt import PyJWKClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import User, utcnow

logger = logging.getLogger(__name__)

SUPPORTED_LANGS = ("en", "ta", "hi", "te", "ml", "kn", "bn", "mr")
_ALLOWED_ASYMMETRIC_ALGS = frozenset({"ES256", "RS256"})
_jwks_clients: dict[str, tuple[PyJWKClient, float]] = {}


class SupabaseAuthError(Exception):
    """Raised when a Supabase JWT cannot be verified."""


def is_jwt_format(raw_token: str | None) -> bool:
    """Quick structural check (3 base64url segments separated by dots)."""
    if not raw_token or not isinstance(raw_token, str):
        return False
    parts = raw_token.split(".")
    return len(parts) == 3 and all(bool(p) for p in parts)


def is_supabase_auth_configured(config: dict | Any) -> bool:
    """Return True when Supabase Auth verification parameters are configured."""
    url = (config.get("SUPABASE_URL") or "").strip()
    if not url:
        return False
    pub_key = (config.get("SUPABASE_PUBLISHABLE_KEY") or "").strip()
    jwt_secret = (config.get("SUPABASE_JWT_SECRET") or "").strip()
    return bool(pub_key or jwt_secret)


def get_public_supabase_config(config: dict | Any) -> dict:
    """Return ONLY safe, public frontend configuration (never secret/service-role keys)."""
    url = (config.get("SUPABASE_URL") or "").strip().rstrip("/")
    pub_key = (config.get("SUPABASE_PUBLISHABLE_KEY") or "").strip()
    enabled = bool(url and pub_key)
    return {
        "supabase_auth_enabled": enabled,
        "supabase_url": url if enabled else "",
        "supabase_publishable_key": pub_key if enabled else "",
        "default_country_code": config.get("DEFAULT_COUNTRY_CODE", "+91"),
        "otp_resend_cooldown_seconds": int(config.get("OTP_RESEND_COOLDOWN_SECONDS", 60)),
        "otp_expiry_seconds": int(config.get("OTP_EXPIRY_SECONDS", 300)),
    }


def _get_jwks_client(supabase_url: str, cache_seconds: int) -> PyJWKClient:
    jwks_url = f"{supabase_url}/auth/v1/.well-known/jwks.json"
    now = time.monotonic()
    cached = _jwks_clients.get(jwks_url)
    if cached and (now - cached[1]) < max(30, cache_seconds):
        return cached[0]
    client = PyJWKClient(jwks_url, cache_keys=True, lifespan=max(30, cache_seconds), timeout=8)
    _jwks_clients[jwks_url] = (client, now)
    return client


def clear_jwks_cache() -> None:
    """Clear cached JWKS clients (useful in tests or key rotation)."""
    _jwks_clients.clear()


def verify_supabase_jwt(token: str, config: dict | Any) -> dict:
    """Verify a Supabase Auth access token and return normalized claims."""
    if not is_jwt_format(token):
        raise SupabaseAuthError("Malformed JWT token.")

    supabase_url = (config.get("SUPABASE_URL") or "").strip().rstrip("/")
    if not supabase_url:
        raise SupabaseAuthError("Supabase Auth URL is not configured.")

    expected_issuer = f"{supabase_url}/auth/v1"
    expected_audience = (config.get("SUPABASE_JWT_AUDIENCE") or "authenticated").strip()
    jwt_secret = (config.get("SUPABASE_JWT_SECRET") or "").strip()
    cache_seconds = int(config.get("SUPABASE_JWKS_CACHE_SECONDS", 300))

    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise SupabaseAuthError("Invalid JWT header.") from exc

    alg = str(header.get("alg") or "").strip().upper()
    if alg in _ALLOWED_ASYMMETRIC_ALGS:
        try:
            jwks_client = _get_jwks_client(supabase_url, cache_seconds)
            signing_key = jwks_client.get_signing_key_from_jwt(token)
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=[alg],
                audience=expected_audience,
                issuer=expected_issuer,
                options={"require": ["exp", "sub", "iss"]},
            )
        except jwt.ExpiredSignatureError as exc:
            raise SupabaseAuthError("Session token has expired. Please sign in again.") from exc
        except jwt.PyJWTError as exc:
            raise SupabaseAuthError("Invalid Supabase access token signature or claims.") from exc
        except Exception as exc:
            logger.warning("Supabase JWKS verification failed (%s)", type(exc).__name__)
            raise SupabaseAuthError("Could not verify Supabase access token.") from exc
    elif alg == "HS256":
        if not jwt_secret:
            raise SupabaseAuthError("HS256 Supabase JWT secret is not configured.")
        try:
            payload = jwt.decode(
                token,
                jwt_secret,
                algorithms=["HS256"],
                audience=expected_audience,
                issuer=expected_issuer,
                options={"require": ["exp", "sub", "iss"]},
            )
        except jwt.ExpiredSignatureError as exc:
            raise SupabaseAuthError("Session token has expired. Please sign in again.") from exc
        except jwt.PyJWTError as exc:
            raise SupabaseAuthError("Invalid Supabase access token.") from exc
    else:
        raise SupabaseAuthError("Unsupported JWT signing algorithm.")

    sub = str(payload.get("sub") or "").strip()
    if not sub or len(sub) > 64:
        raise SupabaseAuthError("Token subject (sub) is missing or invalid.")

    user_meta = payload.get("user_metadata") if isinstance(payload.get("user_metadata"), dict) else {}
    app_meta = payload.get("app_metadata") if isinstance(payload.get("app_metadata"), dict) else {}

    raw_email = (payload.get("email") or "").strip().lower() or None
    raw_phone = (payload.get("phone") or "").strip() or None
    if raw_phone and not raw_phone.startswith("+") and raw_phone.isdigit():
        raw_phone = f"+{raw_phone}"

    # Determine verification status strictly from server-controlled JWT claims
    # (NEVER trust client-writable user_metadata for account linking!)
    amr_methods = {
        str(item.get("method") or "").lower()
        for item in (payload.get("amr") or [])
        if isinstance(item, dict)
    }
    email_verified = bool(
        raw_email
        and (
            payload.get("email_confirmed_at")
            or payload.get("email_verified") is True
            or app_meta.get("email_verified") is True
            or ("otp" in amr_methods and app_meta.get("provider") == "email")
            or (
                app_meta.get("provider") == "email"
                and "email" in (app_meta.get("providers") or [])
                and not payload.get("is_anonymous")
            )
        )
    )
    phone_verified = bool(
        raw_phone
        and (
            payload.get("phone_confirmed_at")
            or payload.get("phone_verified") is True
            or app_meta.get("phone_verified") is True
            or ("otp" in amr_methods and app_meta.get("provider") == "phone")
            or (
                app_meta.get("provider") == "phone"
                and "phone" in (app_meta.get("providers") or [])
                and not payload.get("is_anonymous")
            )
        )
    )

    exp_raw = payload.get("exp")
    exp_iso = (
        datetime.fromtimestamp(int(exp_raw), tz=timezone.utc).isoformat()
        if isinstance(exp_raw, (int, float))
        else None
    )

    return {
        "sub": sub,
        "email": raw_email,
        "email_verified": email_verified,
        "phone": raw_phone,
        "phone_verified": phone_verified,
        "user_metadata": user_meta,
        "expires_at": exp_iso,
    }


def _clean_language(raw: str | None, fallback: str = "en") -> str:
    code = (raw or "").strip().lower()
    return code if code in SUPPORTED_LANGS else fallback


def _sync_postgres_profile(user: User, supabase_uid: str) -> None:
    """Best-effort sync of non-privileged fields to public.profiles on PostgreSQL."""
    if db.engine.dialect.name != "postgresql" or not supabase_uid:
        return
    try:
        db.session.execute(
            text(
                """
                UPDATE public.profiles
                SET legacy_user_id = COALESCE(legacy_user_id, :legacy_id),
                    full_name = CASE WHEN :full_name <> '' THEN :full_name ELSE full_name END,
                    email = COALESCE(:email, email),
                    phone = COALESCE(:phone, phone),
                    preferred_language = :lang,
                    updated_at = now()
                WHERE id = CAST(:uid AS uuid)
                """
            ),
            {
                "legacy_id": user.id,
                "full_name": (user.name or "").strip(),
                "email": user.email,
                "phone": user.phone_number,
                "lang": _clean_language(user.preferred_language, "en"),
                "uid": supabase_uid,
            },
        )
        db.session.commit()
    except Exception:
        db.session.rollback()


def sync_supabase_user(
    claims: dict,
    *,
    full_name_override: str | None = None,
    language_override: str | None = None,
) -> User | None:
    """Find, link, or create the local User row matching a verified Supabase Auth identity.

    Preserves existing integer IDs, chat history, and existing user/admin roles.
    Never elevates a user to 'admin'. Returns None if account is disabled.
    """
    sub = claims["sub"]
    email = claims.get("email")
    email_verified = bool(claims.get("email_verified"))
    phone = claims.get("phone")
    phone_verified = bool(claims.get("phone_verified"))
    meta = claims.get("user_metadata") or {}

    user = User.query.filter_by(supabase_uid=sub).first()

    # Link pre-existing user/admin ONLY when email or phone is verified by Supabase Auth
    if user is None and email and email_verified:
        candidate = User.query.filter_by(email=email).first()
        if candidate is not None and (candidate.supabase_uid is None or candidate.supabase_uid == sub):
            user = candidate
            user.supabase_uid = sub

    if user is None and phone and phone_verified:
        candidate = User.query.filter_by(phone_number=phone).first()
        if candidate is not None and (candidate.supabase_uid is None or candidate.supabase_uid == sub):
            user = candidate
            user.supabase_uid = sub

    meta_name = (meta.get("full_name") or meta.get("name") or "").strip()
    meta_lang = _clean_language(meta.get("preferred_language") or meta.get("language"), "en")

    created = False
    if user is None:
        fallback_name = (
            (full_name_override or "").strip()
            or meta_name
            or (email.split("@")[0] if email else "")
            or (f"Member {phone[-4:]}" if phone else "Arogya Member")
        )[:120]
        user = User(
            supabase_uid=sub,
            name=fallback_name if len(fallback_name) >= 2 else "Arogya Member",
            email=email if (email and not User.query.filter_by(email=email).first()) else None,
            is_email_verified=bool(email and email_verified),
            phone_number=phone if (phone and not User.query.filter_by(phone_number=phone).first()) else None,
            is_phone_verified=bool(phone and phone_verified),
            password_hash=None,
            role="user",  # NEVER allow self-assignment of admin role
            preferred_language=_clean_language(language_override, meta_lang),
            is_active=True,
            last_active_at=utcnow(),
        )
        db.session.add(user)
        try:
            db.session.commit()
            created = True
        except IntegrityError:
            db.session.rollback()
            user = User.query.filter_by(supabase_uid=sub).first()
            if user is None:
                return None

    if not user.is_active:
        return None

    changed = False
    if not created:
        if user.supabase_uid != sub and user.supabase_uid is None:
            user.supabase_uid = sub
            changed = True
        if email and email_verified and not user.is_email_verified and (not user.email or user.email == email):
            user.email = email
            user.is_email_verified = True
            changed = True
        if phone and phone_verified and not user.is_phone_verified and (not user.phone_number or user.phone_number == phone):
            user.phone_number = phone
            user.is_phone_verified = True
            changed = True

    if full_name_override and len(full_name_override.strip()) >= 2:
        cleaned_name = full_name_override.strip()[:120]
        if user.name != cleaned_name:
            user.name = cleaned_name
            changed = True
    if language_override and language_override.strip().lower() in SUPPORTED_LANGS:
        cleaned_lang = language_override.strip().lower()
        if user.preferred_language != cleaned_lang:
            user.preferred_language = cleaned_lang
            changed = True

    now = utcnow()
    last = user.last_active_at
    if last is None or (now - (last.replace(tzinfo=timezone.utc) if last.tzinfo is None else last)).total_seconds() > 60:
        user.last_active_at = now
        changed = True

    if changed:
        db.session.commit()

    if created or full_name_override or language_override:
        _sync_postgres_profile(user, sub)

    return user
