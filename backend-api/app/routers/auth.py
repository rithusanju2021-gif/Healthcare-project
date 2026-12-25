"""Authentication, RBAC, alternate contacts, password recovery, sessions & preferences router."""

from __future__ import annotations

import json
import re
import secrets
from datetime import timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import (
    Appointment,
    Assessment,
    DoctorProfile,
    HealthReminder,
    HospitalProfile,
    MedicalReport,
    Notification,
    PasswordResetRecord,
    PatientProfile,
    SavedHospital,
    SymptomSession,
    User,
    UserContact,
    UserPreference,
    UserRole,
    UserSession,
    iso_utc,
    utcnow,
)
from app.security import (
    bearer_scheme,
    check_login_lockout,
    clear_session_cookie,
    client_ip,
    get_current_user,
    hash_password,
    hash_token,
    issue_access_token,
    log_auth_event,
    rate_limiter,
    record_audit,
    record_login_attempt,
    set_session_cookie,
    verify_password,
)
from app.services.i18n import LANGUAGE_CODES

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _normalize_phone(raw: str | None) -> str | None:
    if not raw:
        return None
    digits = re.sub(r"[^\d+]", "", raw.strip())
    if re.fullmatch(r"\d{10}", digits):
        return "+91" + digits
    if re.fullmatch(r"\+\d{10,15}", digits):
        return digits
    raise HTTPException(status_code=400, detail="Enter a valid 10-digit Indian mobile number or E.164 phone number (+91...).")


def _normalize_email(raw: str | None) -> str | None:
    if not raw:
        return None
    val = raw.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", val):
        raise HTTPException(status_code=400, detail="Enter a valid email address.")
    return val


def _provider_configured(contact_type: str) -> bool:
    settings = get_settings()
    if contact_type == "email":
        return bool(settings.smtp_host.strip() and settings.smtp_from_email.strip())
    return bool(settings.sms_provider.strip() and settings.sms_provider.strip().lower() != "none")


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=140)
    email: str | None = None
    phone_number: str | None = None
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(default="patient")  # patient | hospital | doctor (NEVER super_admin!)
    preferred_language: str = Field(default="en")
    consent_accepted: bool = Field(default=False)
    cookie_consent: bool = Field(default=True)
    health_storage_consent: bool = Field(default=True)


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)
    remember_me: bool = Field(default=False)


class GoogleAuthRequest(BaseModel):
    id_token: str = Field(min_length=20, max_length=4096)
    preferred_language: str = Field(default="en")
    consent_accepted: bool = Field(default=True)


class ForgotPasswordRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=255)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)


class OtpRequest(BaseModel):
    contact_type: str  # email | phone
    value: str = Field(min_length=3, max_length=255)


class AddContactRequest(BaseModel):
    contact_type: str  # email | phone
    value: str = Field(min_length=3, max_length=255)


class PreferencesUpdateRequest(BaseModel):
    preferred_language: str | None = None
    cookie_consent: bool | None = None
    health_storage_consent: bool | None = None
    notifications_enabled: bool | None = None


def _ensure_primary_contacts(user: User, db: Session) -> None:
    """Backfill user_contacts for legacy users created before migration 002."""
    existing = db.query(UserContact).filter_by(user_id=user.id).all()
    if existing:
        return
    if user.email:
        db.add(UserContact(user_id=user.id, contact_type="email", value=user.email, is_primary=True, is_verified=user.is_email_verified))
    if user.phone_number:
        db.add(UserContact(user_id=user.id, contact_type="phone", value=user.phone_number, is_primary=(not user.email), is_verified=user.is_phone_verified))
    db.commit()


def _find_user_by_identifier(ident: str, db: Session) -> tuple[User | None, str]:
    raw = ident.strip()
    if "@" in raw:
        norm = raw.lower()
        u = db.query(User).filter(User.email == norm, User.deleted_at.is_(None)).first()
        if not u:
            uc = db.query(UserContact).filter_by(contact_type="email", value=norm, is_verified=True).first()
            if uc:
                u = db.query(User).filter(User.id == uc.user_id, User.deleted_at.is_(None)).first()
        return u, norm
    norm_phone = _normalize_phone(raw)
    u = db.query(User).filter(User.phone_number == norm_phone, User.deleted_at.is_(None)).first()
    if not u and norm_phone:
        uc = db.query(UserContact).filter_by(contact_type="phone", value=norm_phone, is_verified=True).first()
        if uc:
            u = db.query(User).filter(User.id == uc.user_id, User.deleted_at.is_(None)).first()
    return u, norm_phone or raw


@router.post("/register", status_code=201)
def register(payload: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    rate_limiter.check(f"auth:{ip}", get_settings().rate_limit_auth_per_min)
    # Public registration can NEVER create super_admin accounts!
    if payload.role not in {"patient", "hospital", "doctor"}:
        raise HTTPException(status_code=400, detail="Invalid account role. Choose patient, hospital, or doctor.")
    if payload.preferred_language not in LANGUAGE_CODES:
        raise HTTPException(status_code=400, detail="Unsupported language code.")
    if not payload.consent_accepted:
        raise HTTPException(status_code=400, detail="Explicit privacy & non-diagnostic consent is required.")

    email = _normalize_email(payload.email)
    phone = _normalize_phone(payload.phone_number)
    if not email and not phone:
        raise HTTPException(status_code=400, detail="Provide either an email address or a mobile number.")
    if email and db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    if phone and db.query(User).filter(User.phone_number == phone).first():
        raise HTTPException(status_code=409, detail="An account with this mobile number already exists.")

    user = User(
        full_name=payload.full_name.strip(),
        email=email,
        phone_number=phone,
        password_hash=hash_password(payload.password),
        role=payload.role,
        preferred_language=payload.preferred_language,
        consent_accepted_at=utcnow(),
    )
    db.add(user)
    db.flush()

    db.add(UserRole(user_id=user.id, role=user.role))
    db.add(
        UserPreference(
            user_id=user.id,
            preferred_language=user.preferred_language,
            cookie_consent=bool(payload.cookie_consent),
            health_storage_consent=bool(payload.health_storage_consent),
        )
    )
    if email:
        db.add(UserContact(user_id=user.id, contact_type="email", value=email, is_primary=True, is_verified=False))
    if phone:
        db.add(UserContact(user_id=user.id, contact_type="phone", value=phone, is_primary=(not email), is_verified=False))

    if user.role == "patient":
        db.add(PatientProfile(user_id=user.id))
    elif user.role == "hospital":
        db.add(HospitalProfile(owner_user_id=user.id, name=f"{user.full_name} (Pending Verification)", verification_status="pending"))
    elif user.role == "doctor":
        db.add(DoctorProfile(user_id=user.id, full_name=user.full_name, verification_status="pending"))

    db.add(Notification(user_id=user.id, kind="welcome", title="Welcome to Arogya AI", body="Your account has been created securely."))
    db.commit()
    token = issue_access_token(db, user, ip)
    set_session_cookie(response, token)
    log_auth_event(db, event_type="register", identifier=email or phone or "", success=True, ip_address=ip, user_id=user.id)
    record_audit(db, action="auth.register", actor=user, entity_type="user", entity_id=user.id, ip_address=ip)
    return {"success": True, "access_token": token, "token_type": "bearer", "user": user.to_public_dict()}


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    rate_limiter.check(f"auth:{ip}", get_settings().rate_limit_auth_per_min)
    user, norm = _find_user_by_identifier(payload.identifier, db)
    ident_hash = hash_token(norm.lower())
    check_login_lockout(db, ident_hash)

    if not user or not verify_password(payload.password, user.password_hash):
        record_login_attempt(db, ident_hash, ip, False)
        log_auth_event(db, event_type="login_failed", identifier=norm, success=False, reason="invalid_credentials", ip_address=ip)
        raise HTTPException(status_code=401, detail="Invalid email/mobile number or password.")
    if not user.is_active:
        log_auth_event(db, event_type="login_blocked", identifier=norm, success=False, reason="account_disabled", ip_address=ip, user_id=user.id)
        raise HTTPException(status_code=403, detail="Account is disabled. Contact support.")

    record_login_attempt(db, ident_hash, ip, True)
    user.last_active_at = utcnow()
    db.commit()
    token = issue_access_token(db, user, ip, remember_me=bool(payload.remember_me))
    set_session_cookie(response, token, remember_me=bool(payload.remember_me))
    log_auth_event(db, event_type="login", identifier=norm, success=True, ip_address=ip, user_id=user.id)
    record_audit(db, action="auth.login", actor=user, entity_type="user", entity_id=user.id, ip_address=ip)
    return {"success": True, "access_token": token, "token_type": "bearer", "user": user.to_public_dict()}


@router.get("/oauth/google/status")
def google_oauth_status():
    settings = get_settings()
    configured = bool(settings.google_client_id.strip())
    return {
        "success": True,
        "configured": configured,
        "client_id": settings.google_client_id.strip() if configured else None,
        "message": (
            "Google Sign-In is ready."
            if configured
            else "Google OAuth is not configured on this server yet. Set GOOGLE_CLIENT_ID on the backend (and VITE_GOOGLE_CLIENT_ID on frontend) to enable live Google Sign-In."
        ),
    }


@router.post("/oauth/google")
def google_oauth_login(payload: GoogleAuthRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    """Verify real Google ID token server-side; never fakes Google accounts."""
    import requests as _requests

    ip = client_ip(request)
    rate_limiter.check(f"auth:{ip}", get_settings().rate_limit_auth_per_min)
    settings = get_settings()
    if not settings.google_client_id.strip():
        raise HTTPException(
            status_code=503,
            detail="Google Sign-In is not configured on this server yet. Use Email or Mobile registration/login, or configure GOOGLE_CLIENT_ID.",
        )
    try:
        resp = _requests.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"id_token": payload.id_token},
            timeout=10,
        )
        if resp.status_code != 200:
            raise HTTPException(status_code=401, detail="Invalid Google authentication token.")
        info = resp.json()
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=503, detail="Unable to verify Google token right now.")

    if info.get("aud") != settings.google_client_id.strip():
        raise HTTPException(status_code=401, detail="Google token audience mismatch.")
    if str(info.get("email_verified")).lower() != "true":
        raise HTTPException(status_code=401, detail="Google account email is not verified.")

    email = (info.get("email") or "").strip().lower()
    full_name = (info.get("name") or email.split("@")[0]).strip()[:140]
    if not email:
        raise HTTPException(status_code=400, detail="Google account did not return an email address.")

    user = db.query(User).filter(User.email == email, User.deleted_at.is_(None)).first()
    created = False
    if not user:
        lang = payload.preferred_language if payload.preferred_language in LANGUAGE_CODES else "en"
        user = User(
            full_name=full_name,
            email=email,
            password_hash=None,
            role="patient",
            preferred_language=lang,
            is_email_verified=True,
            consent_accepted_at=utcnow(),
        )
        db.add(user)
        db.flush()
        db.add(UserRole(user_id=user.id, role="patient"))
        db.add(UserPreference(user_id=user.id, preferred_language=lang, cookie_consent=True, health_storage_consent=True))
        db.add(UserContact(user_id=user.id, contact_type="email", value=email, is_primary=True, is_verified=True, verified_at=utcnow()))
        db.add(PatientProfile(user_id=user.id))
        db.add(Notification(user_id=user.id, kind="welcome", title="Welcome to Arogya AI", body="Signed in with Google."))
        created = True
    elif not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled. Contact support.")
    else:
        user.is_email_verified = True
        user.last_active_at = utcnow()

    db.commit()
    token = issue_access_token(db, user, ip, remember_me=True)
    set_session_cookie(response, token, remember_me=True)
    log_auth_event(db, event_type="google_register" if created else "google_login", identifier=email, success=True, ip_address=ip, user_id=user.id)
    return {"success": True, "created": created, "access_token": token, "token_type": "bearer", "user": user.to_public_dict()}


@router.post("/supabase/sync")
def sync_supabase_session(request: Request, response: Response, db: Session = Depends(get_db)):
    """Exchange a verified Supabase Auth JWT (e.g., from Phone OTP or Test OTP) for an HttpOnly session cookie.

    NEVER trusts frontend-supplied user IDs or roles; validates JWT signature & claims server-side.
    """
    from app.security import _verify_supabase_jwt

    auth_hdr = request.headers.get("Authorization", "")
    raw_jwt = auth_hdr.replace("Bearer ", "").strip() if auth_hdr.startswith("Bearer ") else ""
    if not raw_jwt:
        raise HTTPException(status_code=401, detail="Supabase access token required.")
    claims = _verify_supabase_jwt(raw_jwt)
    if not claims or not claims.get("sub"):
        raise HTTPException(status_code=401, detail="Invalid or expired Supabase token.")

    sub = str(claims["sub"])
    phone = str(claims.get("phone") or "").strip() or None
    if phone and not phone.startswith("+"):
        phone = f"+{phone}"
    email = (str(claims.get("email") or "").strip().lower()) or None

    user = db.query(User).filter(User.supabase_uid == sub, User.deleted_at.is_(None)).first()
    if not user and phone:
        user = db.query(User).filter(User.phone_number == phone, User.deleted_at.is_(None)).first()
    if not user and email:
        user = db.query(User).filter(User.email == email, User.deleted_at.is_(None)).first()

    if not user:
        display = (claims.get("user_metadata") or {}).get("full_name") or (phone or email or "Arogya User")
        user = User(
            supabase_uid=sub,
            full_name=str(display)[:140],
            email=email,
            phone_number=phone,
            password_hash=None,
            role="patient",
            is_phone_verified=bool(phone),
            is_email_verified=bool(email and claims.get("email_confirmed_at")),
            consent_accepted_at=utcnow(),
        )
        db.add(user)
        db.flush()
        db.add(UserRole(user_id=user.id, role="patient"))
        db.add(UserPreference(user_id=user.id, preferred_language="en", cookie_consent=True, health_storage_consent=True))
        if phone:
            db.add(UserContact(user_id=user.id, contact_type="phone", value=phone, is_primary=True, is_verified=True, verified_at=utcnow()))
        if email:
            db.add(UserContact(user_id=user.id, contact_type="email", value=email, is_primary=(not phone), is_verified=bool(claims.get("email_confirmed_at"))))
        db.add(PatientProfile(user_id=user.id))
    else:
        user.supabase_uid = sub
        if phone:
            user.is_phone_verified = True
        user.last_active_at = utcnow()
    db.commit()

    token = issue_access_token(db, user, client_ip(request), remember_me=True)
    set_session_cookie(response, token, remember_me=True)
    log_auth_event(db, event_type="supabase_phone_sync", identifier=phone or email or sub, success=True, user_id=user.id)
    return {"success": True, "user": user.to_public_dict()}


@router.post("/otp/request")
def request_otp(payload: OtpRequest, request: Request, db: Session = Depends(get_db)):
    ip = client_ip(request)
    rate_limiter.check(f"auth:{ip}", get_settings().rate_limit_auth_per_min)
    ctype = payload.contact_type.strip().lower()
    if ctype not in {"email", "phone"}:
        raise HTTPException(status_code=400, detail="contact_type must be email or phone.")
    _ = _normalize_email(payload.value) if ctype == "email" else _normalize_phone(payload.value)
    if not _provider_configured(ctype):
        log_auth_event(db, event_type=f"otp_request_{ctype}_unconfigured", identifier=payload.value, success=False, reason="provider_not_configured", ip_address=ip)
        raise HTTPException(
            status_code=503,
            detail=(
                f"{'Email SMTP' if ctype == 'email' else 'SMS OTP'} delivery is not configured on this server yet. "
                "Please sign in using your password, or ask the administrator to configure the provider in environment settings."
            ),
        )
    raise HTTPException(status_code=503, detail="Use Supabase Auth OTP flow when external provider keys are active.")


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)):
    """Non-enumerating password reset request. NEVER leaks tokens/OTPs in responses or logs."""
    ip = client_ip(request)
    rate_limiter.check(f"auth:{ip}", get_settings().rate_limit_auth_per_min)
    user, norm = _find_user_by_identifier(payload.identifier, db)
    ctype = "email" if "@" in norm else "phone"
    delivery_ready = _provider_configured(ctype)

    if user and user.is_active:
        raw_reset = secrets.token_urlsafe(32)
        db.add(
            PasswordResetRecord(
                user_id=user.id,
                token_hash=hash_token(raw_reset),
                used=False,
                expires_at=utcnow() + timedelta(minutes=30),
            )
        )
        db.commit()
        log_auth_event(db, event_type="password_reset_requested", identifier=norm, success=True, reason="delivery_ready" if delivery_ready else "awaiting_provider", ip_address=ip, user_id=user.id)
    else:
        log_auth_event(db, event_type="password_reset_requested", identifier=norm, success=True, reason="non_enumerated", ip_address=ip)

    return {
        "success": True,
        "provider_configured": delivery_ready,
        "message": (
            "If an account matches that email or mobile number, password reset instructions have been queued."
            if delivery_ready
            else "If an account matches, a reset request was recorded securely. Note: live email/SMS delivery requires configuring SMTP_HOST or SMS_PROVIDER on the backend."
        ),
    }


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    rate_limiter.check(f"auth:{ip}", get_settings().rate_limit_auth_per_min)
    rec = db.query(PasswordResetRecord).filter_by(token_hash=hash_token(payload.token.strip()), used=False).first()
    if not rec:
        raise HTTPException(status_code=400, detail="Invalid or expired password reset token.")
    exp = rec.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < utcnow():
        raise HTTPException(status_code=400, detail="Password reset token has expired. Request a new one.")

    user = db.get(User, rec.user_id)
    if not user or user.deleted_at is not None:
        raise HTTPException(status_code=400, detail="Account unavailable.")

    user.password_hash = hash_password(payload.new_password)
    rec.used = True
    # Revoke ALL active sessions upon password reset!
    db.query(UserSession).filter(UserSession.user_id == user.id).update({"revoked": True})
    db.commit()
    clear_session_cookie(response)
    log_auth_event(db, event_type="password_reset_completed", identifier=user.email or user.phone_number or "", success=True, ip_address=ip, user_id=user.id)
    return {"success": True, "message": "Password updated and all previous sessions signed out. Please log in again."}


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    credentials=Depends(bearer_scheme),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw_tok = (credentials.credentials if credentials and credentials.credentials else "") or request.cookies.get("arogya_session", "")
    if raw_tok:
        sess = db.query(UserSession).filter_by(token_hash=hash_token(raw_tok)).first()
        if sess:
            sess.revoked = True
            db.commit()
    clear_session_cookie(response)
    log_auth_event(db, event_type="logout", identifier=user.email or user.phone_number or "", success=True, ip_address=client_ip(request), user_id=user.id)
    record_audit(db, action="auth.logout", actor=user, entity_type="user", entity_id=user.id)
    return {"success": True, "message": "Signed out."}


@router.post("/logout-all")
def logout_all_sessions(
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    updated = db.query(UserSession).filter(UserSession.user_id == user.id, UserSession.revoked.is_(False)).update({"revoked": True})
    db.commit()
    clear_session_cookie(response)
    log_auth_event(db, event_type="logout_all", identifier=user.email or user.phone_number or "", success=True, reason=f"revoked={updated}", ip_address=client_ip(request), user_id=user.id)
    return {"success": True, "revoked_sessions": updated, "message": "Signed out from all active sessions."}


@router.get("/sessions")
def list_active_sessions(
    request: Request,
    credentials=Depends(bearer_scheme),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw_tok = (credentials.credentials if credentials and credentials.credentials else "") or request.cookies.get("arogya_session", "")
    cur_hash = hash_token(raw_tok) if raw_tok else ""
    rows = (
        db.query(UserSession)
        .filter(UserSession.user_id == user.id, UserSession.revoked.is_(False))
        .order_by(UserSession.created_at.desc())
        .limit(20)
        .all()
    )
    return {
        "success": True,
        "sessions": [
            {
                "id": s.id,
                "ip_address": s.ip_address or "hidden",
                "is_current": bool(cur_hash and s.token_hash == cur_hash),
                "created_at": iso_utc(s.created_at),
                "expires_at": iso_utc(s.expires_at),
            }
            for s in rows
        ],
    }


@router.delete("/sessions/{session_id}")
def revoke_session(session_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.query(UserSession).filter_by(id=session_id, user_id=user.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found.")
    s.revoked = True
    db.commit()
    return {"success": True, "message": "Session revoked."}


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _ensure_primary_contacts(user, db)
    pref = db.query(UserPreference).filter_by(user_id=user.id).first()
    return {
        "success": True,
        "user": user.to_public_dict(),
        "preferences": {
            "preferred_language": pref.preferred_language if pref else user.preferred_language,
            "cookie_consent": pref.cookie_consent if pref else True,
            "health_storage_consent": pref.health_storage_consent if pref else True,
            "notifications_enabled": pref.notifications_enabled if pref else True,
        },
    }


# ---------------------------------------------------------------------------
# Alternate Email & Phone Contact Management
# ---------------------------------------------------------------------------
@router.get("/contacts")
def list_contacts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _ensure_primary_contacts(user, db)
    rows = db.query(UserContact).filter_by(user_id=user.id).order_by(UserContact.is_primary.desc(), UserContact.created_at.asc()).all()
    return {
        "success": True,
        "contacts": [
            {
                "id": c.id,
                "contact_type": c.contact_type,
                "value": c.value,
                "is_primary": c.is_primary,
                "is_verified": c.is_verified,
                "verified_at": iso_utc(c.verified_at),
                "provider_ready": _provider_configured(c.contact_type),
            }
            for c in rows
        ],
    }


@router.post("/contacts", status_code=201)
def add_contact(payload: AddContactRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _ensure_primary_contacts(user, db)
    ctype = payload.contact_type.strip().lower()
    if ctype not in {"email", "phone"}:
        raise HTTPException(status_code=400, detail="contact_type must be email or phone.")
    val = _normalize_email(payload.value) if ctype == "email" else _normalize_phone(payload.value)
    if not val:
        raise HTTPException(status_code=400, detail="Valid contact value required.")

    # Duplicate check for current user
    if db.query(UserContact).filter_by(user_id=user.id, contact_type=ctype, value=val).first():
        raise HTTPException(status_code=409, detail="This contact is already added to your account.")
    # Prevent duplicate verified contact across other users (mirrors PG partial unique index on SQLite too!)
    if db.query(UserContact).filter(UserContact.contact_type == ctype, UserContact.value == val, UserContact.is_verified.is_(True), UserContact.user_id != user.id).first():
        raise HTTPException(status_code=409, detail="This contact is already verified on another account.")

    c = UserContact(user_id=user.id, contact_type=ctype, value=val, is_primary=False, is_verified=False)
    db.add(c)
    db.commit()
    db.refresh(c)
    log_auth_event(db, event_type="contact_added", identifier=val, success=True, reason=ctype, user_id=user.id)
    return {
        "success": True,
        "contact": {
            "id": c.id,
            "contact_type": c.contact_type,
            "value": c.value,
            "is_primary": c.is_primary,
            "is_verified": c.is_verified,
            "provider_ready": _provider_configured(ctype),
        },
        "message": "Added as unverified alternate contact. Verification requires an active email/SMS provider.",
    }


@router.post("/contacts/{contact_id}/verify-request")
def request_contact_verification(contact_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = db.query(UserContact).filter_by(id=contact_id, user_id=user.id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Contact not found.")
    if c.is_verified:
        return {"success": True, "already_verified": True, "message": "This contact is already verified."}
    if not _provider_configured(c.contact_type):
        raise HTTPException(
            status_code=503,
            detail=(
                f"{'SMTP email' if c.contact_type == 'email' else 'SMS OTP'} verification is not configured on this server yet. "
                "No fake OTP codes are generated — ask the administrator to enable the provider."
            ),
        )
    raise HTTPException(status_code=503, detail="Trigger verification via Supabase Auth when external delivery is enabled.")


@router.post("/contacts/{contact_id}/set-primary")
def set_primary_contact(contact_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = db.query(UserContact).filter_by(id=contact_id, user_id=user.id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Contact not found.")
    if not c.is_verified:
        raise HTTPException(status_code=400, detail="Only a verified contact can become your primary login method.")
    conflict = db.query(UserContact).filter(
        UserContact.contact_type == c.contact_type,
        UserContact.value == c.value,
        UserContact.is_verified.is_(True),
        UserContact.user_id != user.id,
    ).first()
    if conflict:
        raise HTTPException(status_code=409, detail="This contact is already verified on another account.")

    db.query(UserContact).filter_by(user_id=user.id).update({"is_primary": False})
    c.is_primary = True
    if c.contact_type == "email":
        user.email = c.value
        user.is_email_verified = True
    else:
        user.phone_number = c.value
        user.is_phone_verified = True
    db.commit()
    log_auth_event(db, event_type="contact_set_primary", identifier=c.value, success=True, reason=c.contact_type, user_id=user.id)
    return {"success": True, "message": f"Primary {c.contact_type} updated."}


@router.delete("/contacts/{contact_id}")
def delete_contact(contact_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = db.query(UserContact).filter_by(id=contact_id, user_id=user.id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Contact not found.")
    total = db.query(UserContact).filter_by(user_id=user.id).count()
    if c.is_primary and total <= 1:
        raise HTTPException(status_code=400, detail="You cannot remove your only login contact.")
    if c.is_primary:
        raise HTTPException(status_code=400, detail="Switch your primary login contact before removing this one.")
    db.delete(c)
    db.commit()
    return {"success": True, "message": "Alternate contact removed."}


# ---------------------------------------------------------------------------
# Privacy & Account Preferences
# ---------------------------------------------------------------------------
@router.get("/preferences")
def get_preferences(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pref = db.query(UserPreference).filter_by(user_id=user.id).first()
    if not pref:
        pref = UserPreference(user_id=user.id, preferred_language=user.preferred_language)
        db.add(pref)
        db.commit()
    return {
        "success": True,
        "preferences": {
            "preferred_language": pref.preferred_language,
            "cookie_consent": pref.cookie_consent,
            "health_storage_consent": pref.health_storage_consent,
            "notifications_enabled": pref.notifications_enabled,
        },
    }


@router.put("/preferences")
def update_preferences(payload: PreferencesUpdateRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pref = db.query(UserPreference).filter_by(user_id=user.id).first()
    if not pref:
        pref = UserPreference(user_id=user.id, preferred_language=user.preferred_language)
        db.add(pref)
    if payload.preferred_language is not None:
        if payload.preferred_language not in LANGUAGE_CODES:
            raise HTTPException(status_code=400, detail="Unsupported language code.")
        pref.preferred_language = payload.preferred_language
        user.preferred_language = payload.preferred_language
    if payload.cookie_consent is not None:
        pref.cookie_consent = bool(payload.cookie_consent)
    if payload.health_storage_consent is not None:
        pref.health_storage_consent = bool(payload.health_storage_consent)
    if payload.notifications_enabled is not None:
        pref.notifications_enabled = bool(payload.notifications_enabled)
    db.commit()
    return {
        "success": True,
        "preferences": {
            "preferred_language": pref.preferred_language,
            "cookie_consent": pref.cookie_consent,
            "health_storage_consent": pref.health_storage_consent,
            "notifications_enabled": pref.notifications_enabled,
        },
    }


@router.get("/export")
def export_my_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sessions = db.query(SymptomSession).filter(SymptomSession.user_id == user.id, SymptomSession.deleted_at.is_(None)).all()
    appts = db.query(Appointment).filter(Appointment.patient_user_id == user.id).all()
    reports = db.query(MedicalReport).filter(MedicalReport.patient_user_id == user.id, MedicalReport.deleted_at.is_(None)).all()
    reminders = db.query(HealthReminder).filter(HealthReminder.user_id == user.id).all()
    saved = db.query(SavedHospital).filter(SavedHospital.user_id == user.id).all()
    return {
        "success": True,
        "user": user.to_public_dict(),
        "consultations": [{"session_id": s.session_id, "title": s.title, "language": s.language, "messages": json.loads(s.messages_json or "[]")} for s in sessions],
        "appointments": [{"booking_ref": a.booking_ref, "status": a.status, "reason_for_visit": a.reason_for_visit} for a in appts],
        "reports": [{"id": r.id, "filename": r.original_filename, "report_date": r.report_date} for r in reports],
        "reminders": [{"id": rm.id, "title": rm.title, "completed": rm.completed} for rm in reminders],
        "saved_hospitals": [{"id": h.id, "hospital_name": h.hospital_name, "facility_type": h.facility_type, "address": h.address} for h in saved],
    }


@router.delete("/account")
def delete_my_account(response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.is_active = False
    user.deleted_at = utcnow()
    db.query(UserSession).filter(UserSession.user_id == user.id).update({"revoked": True})
    db.query(Assessment).filter(Assessment.user_id == user.id).delete()
    db.commit()
    clear_session_cookie(response)
    log_auth_event(db, event_type="account_soft_deleted", identifier=user.email or user.phone_number or "", success=True, user_id=user.id)
    record_audit(db, action="auth.account_soft_deleted", actor=user, entity_type="user", entity_id=user.id)
    return {"success": True, "message": "Account deactivated and sessions revoked."}
