"""Security helpers: bcrypt hashing, JWT auth, Supabase JWKS check, RBAC, rate limiting & auditing."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import (
    AdminSetting,
    AuditLog,
    AuthenticationAuditLog,
    GuestSession,
    LoginAttempt,
    User,
    UserSession,
    mask_email,
    mask_phone,
    utcnow,
)

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str | None) -> bool:
    if not plain or not hashed:
        return False
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def hash_otp(destination: str, purpose: str, otp: str) -> str:
    key = get_settings().effective_secret_key.encode("utf-8")
    msg = f"{destination.strip().lower()}:{purpose}:{otp}".encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def issue_access_token(db: Session, user: User, ip_address: str = "", *, remember_me: bool = False) -> str:
    settings = get_settings()
    raw = secrets.token_urlsafe(32)
    hours = (24 * 30) if remember_me else settings.token_expiry_hours
    exp = utcnow() + timedelta(hours=hours)
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(raw),
            ip_address=ip_address[:64],
            expires_at=exp,
        )
    )
    db.commit()
    return raw


def _verify_supabase_jwt(token: str) -> dict | None:
    """Validate Supabase Auth JWT (RS256/ES256 JWKS or HS256 fallback); never trust user_metadata roles."""
    settings = get_settings()
    if not settings.supabase_url or token.count(".") != 2:
        return None
    base = settings.supabase_url.rstrip("/")
    issuer = f"{base}/auth/v1"
    try:
        header = jwt.get_unverified_header(token)
        alg = header.get("alg", "")
        if alg == "none":
            return None
        if alg in {"RS256", "ES256"}:
            jwks = jwt.PyJWKClient(f"{issuer}/.well-known/jwks.json", cache_keys=True)
            signing_key = jwks.get_signing_key_from_jwt(token).key
            return jwt.decode(
                token,
                signing_key,
                algorithms=[alg],
                issuer=issuer,
                options={"verify_aud": False},
            )
        if alg == "HS256" and settings.supabase_jwt_secret:
            return jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256"],
                issuer=issuer,
                options={"verify_aud": False},
            )
    except Exception:
        return None
    return None


def get_optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    # Support Authorization: Bearer first (existing API clients/tests), then HttpOnly cookie (React SPA)
    raw = ""
    if credentials and credentials.credentials:
        raw = credentials.credentials.strip()
    elif request.cookies.get("arogya_session"):
        raw = request.cookies.get("arogya_session", "").strip()
    if not raw:
        return None
    now = utcnow()

    sess = (
        db.query(UserSession)
        .filter(UserSession.token_hash == hash_token(raw), UserSession.revoked.is_(False))
        .first()
    )
    if sess is not None:
        exp = sess.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp < now:
            return None
        user = db.get(User, sess.user_id)
        if not user or not user.is_active or user.deleted_at is not None:
            return None
        return user

    claims = _verify_supabase_jwt(raw)
    if claims and claims.get("sub"):
        user = db.query(User).filter(User.supabase_uid == claims["sub"], User.deleted_at.is_(None)).first()
        if user and user.is_active:
            return user
    return None


def get_current_user(user: User | None = Depends(get_optional_user)) -> User:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
        )
    return user


def require_roles(*roles: str):
    allowed = set(roles)

    def _checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource.",
            )
        return user

    return _checker


def record_audit(
    db: Session,
    *,
    action: str,
    actor: User | None = None,
    entity_type: str = "",
    entity_id: str | int = "",
    details: dict | None = None,
    ip_address: str = "",
) -> None:
    db.add(
        AuditLog(
            actor_user_id=actor.id if actor else None,
            actor_role=actor.role if actor else "system",
            action=action[:80],
            entity_type=entity_type[:40],
            entity_id=str(entity_id)[:64],
            details_json=json.dumps(details or {}, ensure_ascii=False),
            ip_address=(ip_address or "")[:64],
        )
    )
    db.commit()


# Simple thread-safe sliding-window in-memory rate limiter (Redis recommended in multi-worker prod)
class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit_per_minute: int) -> None:
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            q = self._hits[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= limit_per_minute:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please slow down and try again shortly.",
                )
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowLimiter()


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


# ---------------------------------------------------------------------------
# Cookie helpers (HttpOnly, SameSite, Secure in production — ZERO medical data)
# ---------------------------------------------------------------------------
GUEST_COOKIE = "arogya_guest"
BROWSER_ID_COOKIE = "arogya_bid"
SESSION_COOKIE = "arogya_session"


def _cookie_flags() -> dict:
    is_prod = get_settings().environment.lower() == "production"
    return {
        "httponly": True,
        "secure": is_prod,
        "samesite": "none" if is_prod else "lax",
        "path": "/",
    }


def set_session_cookie(response: Response, token: str, *, remember_me: bool = False) -> None:
    settings = get_settings()
    max_age = (30 * 24 * 3600) if remember_me else (settings.token_expiry_hours * 3600)
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=max_age,
        **_cookie_flags(),
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=SESSION_COOKIE, **_cookie_flags())


def set_guest_cookie(response: Response, raw_token: str, ttl_hours: int) -> None:
    response.set_cookie(
        key=GUEST_COOKIE,
        value=raw_token,
        max_age=max(3600, int(ttl_hours) * 3600),
        **_cookie_flags(),
    )


def clear_guest_cookie(response: Response) -> None:
    response.delete_cookie(key=GUEST_COOKIE, **_cookie_flags())


def set_browser_id_cookie(response: Response, raw_bid: str) -> None:
    # Essential anti-abuse cookie (30 days) — no invasive fingerprinting
    response.set_cookie(
        key=BROWSER_ID_COOKIE,
        value=raw_bid,
        max_age=30 * 24 * 3600,
        **_cookie_flags(),
    )


# ---------------------------------------------------------------------------
# Configurable Admin Settings helpers
# ---------------------------------------------------------------------------
def get_admin_setting_int(db: Session, key: str, default: int) -> int:
    row = db.query(AdminSetting).filter_by(key=key).first()
    if not row:
        return default
    try:
        val = json.loads(row.value_json)
        return int(val)
    except Exception:
        return default


def get_active_guest_session(request: Request, db: Session) -> GuestSession | None:
    raw = (request.cookies.get(GUEST_COOKIE) or "").strip()
    if not raw:
        return None
    gs = db.query(GuestSession).filter_by(guest_token_hash=hash_token(raw)).first()
    if not gs:
        return None
    exp = gs.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < utcnow():
        return None
    return gs


# ---------------------------------------------------------------------------
# Auth Audit Logging & Brute-Force Lockout helpers
# ---------------------------------------------------------------------------
def mask_identifier(ident: str | None) -> str:
    val = (ident or "").strip()
    if not val:
        return ""
    if "@" in val:
        return mask_email(val.lower()) or "***"
    return mask_phone(val) or "***"


def log_auth_event(
    db: Session,
    *,
    event_type: str,
    identifier: str = "",
    success: bool = True,
    reason: str = "",
    ip_address: str = "",
    user_id: int | None = None,
) -> None:
    db.add(
        AuthenticationAuditLog(
            user_id=user_id,
            event_type=event_type[:48],
            identifier_masked=mask_identifier(identifier)[:120],
            success=bool(success),
            reason=(reason or "")[:200],
            ip_address=(ip_address or "")[:64],
        )
    )
    db.commit()


def check_login_lockout(db: Session, identifier_hash: str, max_failures: int = 5, window_minutes: int = 15) -> None:
    cutoff = utcnow() - timedelta(minutes=window_minutes)
    # Count failed attempts since the most recent successful login (within window)
    rows = (
        db.query(LoginAttempt)
        .filter(LoginAttempt.identifier_hash == identifier_hash, LoginAttempt.created_at >= cutoff)
        .order_by(LoginAttempt.created_at.desc())
        .limit(max_failures + 5)
        .all()
    )
    failures = 0
    for r in rows:
        if r.succeeded:
            break
        failures += 1
    if failures >= max_failures:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed login attempts. Please wait {window_minutes} minutes or reset your password.",
        )


def record_login_attempt(db: Session, identifier_hash: str, ip_address: str, succeeded: bool) -> None:
    db.add(
        LoginAttempt(
            identifier_hash=identifier_hash,
            ip_address=(ip_address or "")[:64],
            succeeded=bool(succeeded),
        )
    )
    db.commit()
