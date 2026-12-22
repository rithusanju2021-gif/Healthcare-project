"""Authentication (independent Email & Phone OTP/Password, refresh, reset, profile, account mgmt)."""

from __future__ import annotations

import logging
import secrets
from datetime import timedelta, timezone

from flask import Blueprint, current_app, jsonify, request, session
from sqlalchemy.exc import IntegrityError

from app.auth_utils import (
    create_session_token,
    get_current_auth_provider,
    get_current_session,
    get_current_supabase_claims,
    get_current_user,
    get_json_body,
    hash_token,
    json_error,
    login_required,
    revoke_current_session,
    rotate_session_tokens,
    validate_email,
    validate_language,
    validate_name,
    validate_password,
    validate_phone_number,
)
from app.extensions import bcrypt, db, limiter
from app.models import (
    PasswordResetToken,
    User,
    UserSession,
    iso_utc,
    mask_email,
    mask_phone,
    utcnow,
)
from app.services.email_service import EmailUnavailableError, get_email_status, send_password_reset_email
from app.services.otp import OTPError, issue_and_send_otp, verify_otp_code
from app.services.supabase_auth import (
    _sync_postgres_profile,
    get_public_supabase_config,
    sync_supabase_user,
)

logger = logging.getLogger(__name__)
auth_bp = Blueprint("auth", __name__)


def _auth_limit() -> str:
    return current_app.config.get("RATELIMIT_AUTH", "15 per minute")


def _otp_send_limit() -> str:
    return current_app.config.get("RATELIMIT_OTP_SEND", "5 per minute")


def _default_cc() -> str:
    return current_app.config.get("DEFAULT_COUNTRY_CODE", "+91")


def _issue_user_login_response(user: User, message: str = "Login successful."):
    if user.role == "admin":
        return json_error(
            "Administrators must sign in through the dedicated admin login portal (/api/admin/login).",
            403,
        )
    raw_token, raw_refresh, user_session = create_session_token(user, auth_scope="user")
    session.clear()
    session.permanent = True
    session["session_token"] = raw_token

    return jsonify(
        {
            "success": True,
            "message": message,
            "token": raw_token,
            "refresh_token": raw_refresh,
            "expires_at": user_session.expires_at.isoformat(),
            "refresh_expires_at": user_session.refresh_expires_at.isoformat() if user_session.refresh_expires_at else None,
            "user": user.to_dict(),
        }
    )


def _resolve_channel_and_target(data: dict) -> tuple[str | None, str | None, str | None]:
    """Return (channel, normalized_target, error_message)."""
    explicit_channel = (data.get("channel") or "").strip().lower()
    raw_email = (data.get("email") or "").strip()
    raw_phone = (data.get("phone_number") or data.get("phone") or data.get("mobile") or "").strip()

    if explicit_channel == "email" or (not explicit_channel and raw_email and not raw_phone):
        ok, val = validate_email(raw_email)
        if not ok:
            return None, None, val
        return "email", val, None

    if explicit_channel in {"phone", "sms"} or (not explicit_channel and raw_phone):
        ok, val = validate_phone_number(raw_phone, _default_cc())
        if not ok:
            return None, None, val
        return "phone", val, None

    return None, None, "Provide a valid email address or mobile number."


# ---------- Public Frontend Configuration (Non-Secret) ----------
@auth_bp.get("/api/config/public")
def public_frontend_config():
    """Return non-secret Supabase Auth settings for the HTML/JS frontend."""
    return jsonify({"success": True, **get_public_supabase_config(current_app.config)})


# ---------- Verified Supabase Auth Profile Sync ----------
@auth_bp.post("/api/auth/supabase/sync")
@login_required
@limiter.limit(_auth_limit)
def supabase_sync_profile():
    """Sync permitted profile fields for a verified Supabase Auth Bearer token.

    Never accepts role, is_active, or user_id from the frontend body.
    """
    claims = get_current_supabase_claims()
    if claims is None:
        return json_error("A verified Supabase Auth access token is required.", 401)

    data = get_json_body() or {}
    full_name_override = None
    if "full_name" in data or "name" in data:
        raw_name = data.get("full_name") if "full_name" in data else data.get("name")
        if raw_name is not None and str(raw_name).strip():
            ok_name, name_or_err = validate_name(raw_name)
            if not ok_name:
                return json_error(name_or_err, 400)
            full_name_override = name_or_err

    language_override = None
    if "preferred_language" in data or "language" in data:
        raw_lang = data.get("preferred_language") if "preferred_language" in data else data.get("language")
        if raw_lang is not None and str(raw_lang).strip():
            ok_lang, lang_or_err = validate_language(raw_lang, default="en")
            if not ok_lang:
                return json_error(lang_or_err, 400)
            language_override = lang_or_err

    user = sync_supabase_user(
        claims,
        full_name_override=full_name_override,
        language_override=language_override,
    )
    if user is None:
        return json_error("Account is disabled or could not be synchronized.", 403)

    return jsonify(
        {
            "success": True,
            "message": "Profile synchronized.",
            "auth_provider": "supabase",
            "user": user.to_dict(include_stats=True),
        }
    )


# ---------- Unified Registration (/api/auth/register) ----------
@auth_bp.post("/api/auth/register")
@limiter.limit(_auth_limit)
def auth_register():
    """Register a user with full name, phone number and/or email, and optional password.

    Attempts real OTP delivery via configured SMS / SMTP provider.
    Account remains inactive until at least one channel is verified via OTP.
    """
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)

    ok_name, name_or_err = validate_name(data.get("name") or data.get("full_name"))
    if not ok_name:
        return json_error(name_or_err, 400)

    raw_phone = data.get("phone_number") or data.get("phone") or data.get("mobile")
    raw_email = data.get("email")

    phone_val: str | None = None
    if raw_phone is not None and str(raw_phone).strip():
        ok_phone, phone_or_err = validate_phone_number(raw_phone, _default_cc())
        if not ok_phone:
            return json_error(phone_or_err, 400)
        phone_val = phone_or_err

    email_val: str | None = None
    if raw_email is not None and str(raw_email).strip():
        ok_email, email_or_err = validate_email(raw_email)
        if not ok_email:
            return json_error(email_or_err, 400)
        email_val = email_or_err

    if not phone_val and not email_val:
        return json_error("At least a mobile number or an email address is required.", 400)

    pw_hash: str | None = None
    raw_password = data.get("password")
    if raw_password is not None and str(raw_password) != "":
        ok_pw, pw_err = validate_password(raw_password)
        if not ok_pw:
            return json_error(pw_err, 400)
        pw_hash = bcrypt.generate_password_hash(raw_password).decode("utf-8")

    ok_lang, lang_or_err = validate_language(data.get("language") or data.get("preferred_language"), default="en")
    if not ok_lang:
        return json_error(lang_or_err, 400)

    # Check duplicates across verified accounts
    existing_phone = User.query.filter_by(phone_number=phone_val).first() if phone_val else None
    existing_email = User.query.filter_by(email=email_val).first() if email_val else None

    if existing_phone and (existing_phone.is_phone_verified or existing_phone.is_active):
        return json_error("An account with this mobile number already exists.", 409)
    if existing_email and (existing_email.is_email_verified or existing_email.is_active):
        return json_error("An account with this email address already exists.", 409)
    if existing_phone and existing_email and existing_phone.id != existing_email.id:
        return json_error("That email address is already linked to another pending registration.", 409)

    user = existing_phone or existing_email
    if user is not None:
        user.name = name_or_err
        user.preferred_language = lang_or_err
        if phone_val:
            user.phone_number = phone_val
        if email_val:
            user.email = email_val
        if pw_hash:
            user.password_hash = pw_hash
        db.session.commit()
    else:
        user = User(
            name=name_or_err,
            email=email_val,
            is_email_verified=False,
            phone_number=phone_val,
            is_phone_verified=False,
            password_hash=pw_hash,
            role="user",  # NEVER allow self-registration as admin
            preferred_language=lang_or_err,
            is_active=False,
        )
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return json_error("An account with this mobile number or email already exists.", 409)

    # Attempt real OTP delivery on the preferred channel (default: phone if present, else email)
    preferred_channel = (data.get("verify_channel") or "").strip().lower()
    channels_to_try: list[tuple[str, str]] = []
    if preferred_channel == "email" and email_val:
        channels_to_try.append(("email", email_val))
        if phone_val:
            channels_to_try.append(("phone", phone_val))
    else:
        if phone_val:
            channels_to_try.append(("phone", phone_val))
        if email_val:
            channels_to_try.append(("email", email_val))

    otp_sent = False
    sent_channel = None
    otp_meta = None
    last_error = None
    last_status = 503

    # Only require sending on the primary channel (don't spam both unless requested)
    primary_chan, primary_dest = channels_to_try[0]
    try:
        otp_meta = issue_and_send_otp(
            channel=primary_chan,
            destination=primary_dest,
            purpose="registration",
            user_id=user.id,
            ip_address=request.remote_addr or "",
        )
        otp_sent = True
        sent_channel = primary_chan
    except OTPError as exc:
        last_error = str(exc)
        last_status = exc.status
        # If primary failed with 503 (provider unconfigured) and secondary exists, try secondary
        if exc.status == 503 and len(channels_to_try) > 1:
            sec_chan, sec_dest = channels_to_try[1]
            try:
                otp_meta = issue_and_send_otp(
                    channel=sec_chan,
                    destination=sec_dest,
                    purpose="registration",
                    user_id=user.id,
                    ip_address=request.remote_addr or "",
                )
                otp_sent = True
                sent_channel = sec_chan
            except OTPError as exc2:
                last_error = str(exc2)
                last_status = exc2.status

    if not otp_sent:
        return json_error(
            last_error or "Verification OTP delivery is currently unavailable.",
            last_status,
            otp_sent=False,
            phone_masked=mask_phone(phone_val),
            email_masked=mask_email(email_val),
        )

    masked_dest = mask_email(email_val) if sent_channel == "email" else mask_phone(phone_val)
    return (
        jsonify(
            {
                "success": True,
                "message": f"Verification OTP sent to {masked_dest}. Verify to activate your account.",
                "requires_verification": True,
                "otp_sent": True,
                "verification_channel": sent_channel,
                "phone_number": phone_val,
                "phone_masked": mask_phone(phone_val),
                "email": email_val,
                "email_masked": mask_email(email_val),
                "expires_in_seconds": otp_meta["expires_in_seconds"],
                "resend_cooldown_seconds": otp_meta["resend_cooldown_seconds"],
                "user": user.to_dict(mask_contact=True),
            }
        ),
        201,
    )


# ---------- Send / Verify OTP (Phone SMS & Email SMTP) ----------
@auth_bp.post("/api/auth/send-otp")
@limiter.limit(_otp_send_limit)
def auth_send_otp():
    """Send or resend a 6-digit OTP via SMS (phone) or SMTP (email)."""
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)

    channel, target, err = _resolve_channel_and_target(data)
    if err or not channel or not target:
        return json_error(err or "Valid email or mobile number is required.", 400)

    purpose = (data.get("purpose") or "login").strip().lower()
    if purpose not in {"registration", "login", "verify_email", "verify_phone"}:
        return json_error("Invalid OTP purpose.", 400)

    user = (
        User.query.filter_by(phone_number=target).first()
        if channel == "phone"
        else User.query.filter_by(email=target).first()
    )
    masked = mask_phone(target) if channel == "phone" else mask_email(target)

    if purpose in {"registration", "verify_email", "verify_phone"}:
        if user is None:
            return json_error(f"No account found for this {'mobile number' if channel == 'phone' else 'email address'}.", 404)
        if channel == "phone" and user.is_phone_verified and purpose in {"registration", "verify_phone"}:
            return json_error("This mobile number is already verified.", 409)
        if channel == "email" and user.is_email_verified and purpose in {"registration", "verify_email"}:
            return json_error("This email address is already verified.", 409)
    else:
        if user is not None and user.role == "admin":
            return json_error("Administrators must sign in through the dedicated admin login portal.", 403)
        verified_ok = bool(user and user.is_active and (user.is_phone_verified if channel == "phone" else user.is_email_verified))
        if not verified_ok:
            # Non-enumerating response
            return jsonify(
                {
                    "success": True,
                    "message": "If this account is registered and verified, a login OTP has been sent.",
                    "channel": channel,
                    "destination_masked": masked,
                    "phone_masked": mask_phone(target) if channel == "phone" else None,
                    "email_masked": mask_email(target) if channel == "email" else None,
                }
            )

    try:
        otp_meta = issue_and_send_otp(
            channel=channel,
            destination=target,
            purpose=purpose,
            user_id=user.id if user else None,
            ip_address=request.remote_addr or "",
        )
    except OTPError as exc:
        extra = {"retry_after_seconds": exc.retry_after} if exc.retry_after else {}
        return json_error(str(exc), exc.status, **extra)

    return jsonify(
        {
            "success": True,
            "message": f"A verification code has been sent to {masked}.",
            "channel": channel,
            "destination_masked": masked,
            "phone_masked": mask_phone(target) if channel == "phone" else None,
            "email_masked": mask_email(target) if channel == "email" else None,
            "purpose": purpose,
            "expires_in_seconds": otp_meta["expires_in_seconds"],
            "resend_cooldown_seconds": otp_meta["resend_cooldown_seconds"],
        }
    )


@auth_bp.post("/api/auth/verify-otp")
@limiter.limit(_auth_limit)
def auth_verify_otp():
    """Verify a phone or email OTP to activate an account, confirm contact, or log in."""
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)

    channel, target, err = _resolve_channel_and_target(data)
    if err or not channel or not target:
        return json_error(err or "Valid email or mobile number is required.", 400)

    purpose = (data.get("purpose") or "registration").strip().lower()
    if purpose not in {"registration", "login", "verify_email", "verify_phone"}:
        return json_error("Invalid OTP purpose.", 400)

    otp_code = str(data.get("otp") or data.get("code") or "").strip()

    try:
        verify_otp_code(channel=channel, destination=target, purpose=purpose, otp_code=otp_code)
    except OTPError as exc:
        return json_error(str(exc), exc.status)

    user = (
        User.query.filter_by(phone_number=target).first()
        if channel == "phone"
        else User.query.filter_by(email=target).first()
    )
    if user is None:
        return json_error("Account not found.", 404)

    if user.role == "admin":
        return json_error("Administrators must sign in through the dedicated admin login portal.", 403)

    if channel == "phone":
        user.is_phone_verified = True
    else:
        user.is_email_verified = True

    if purpose in {"registration", "verify_email", "verify_phone"}:
        user.is_active = True
    db.session.commit()

    if not user.is_active:
        return json_error("This account is disabled. Please contact an administrator.", 403)

    label = "Mobile number" if channel == "phone" else "Email address"
    msg = f"{label} verified successfully." if purpose != "login" else "Login successful."
    return _issue_user_login_response(user, message=msg)


# ---------- Independent Login (Email OR Phone, Password OR OTP) ----------
@auth_bp.post("/api/auth/login")
@limiter.limit(_auth_limit)
def auth_login():
    """Unified user login supporting Phone+OTP, Phone+Password, Email+OTP, or Email+Password."""
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)

    raw_phone = data.get("phone_number") or data.get("phone") or data.get("mobile")
    raw_email = data.get("email")
    otp_code = data.get("otp") or data.get("code")
    password = data.get("password")

    # Mode 1 & 2: Phone number login
    if raw_phone:
        ok_phone, phone_or_err = validate_phone_number(raw_phone, _default_cc())
        if not ok_phone:
            return json_error(phone_or_err, 400)

        user = User.query.filter_by(phone_number=phone_or_err).first()
        if user is not None and user.role == "admin":
            return json_error(
                "Administrators must sign in through the dedicated admin login portal (/api/admin/login).",
                403,
            )

        if otp_code is not None and str(otp_code).strip():
            try:
                verify_otp_code(channel="phone", destination=phone_or_err, purpose="login", otp_code=str(otp_code))
            except OTPError as exc:
                return json_error(str(exc), exc.status)
            if user is None or not user.is_active or not user.is_phone_verified:
                return json_error("Account is not verified or active.", 403)
            return _issue_user_login_response(user)

        if isinstance(password, str) and password:
            if user is None or not user.password_hash:
                return json_error("Invalid mobile number or password.", 401)
            if not user.is_phone_verified:
                return json_error(
                    "Please verify your mobile number via OTP before logging in.",
                    403,
                    requires_verification=True,
                )
            if not user.is_active:
                return json_error("Account is inactive. Please contact support.", 403)
            if not bcrypt.check_password_hash(user.password_hash, password):
                return json_error("Invalid mobile number or password.", 401)
            return _issue_user_login_response(user)

        return json_error("Provide either an OTP or a password with your mobile number.", 400)

    # Mode 3 & 4: Email login (OTP or Password)
    if raw_email:
        ok_email, email_or_err = validate_email(raw_email)
        if not ok_email:
            return json_error(email_or_err, 400)

        user = User.query.filter_by(email=email_or_err).first()
        if user is not None and user.role == "admin":
            return json_error(
                "Administrators must sign in through the dedicated admin login portal (/api/admin/login).",
                403,
            )

        if otp_code is not None and str(otp_code).strip():
            try:
                verify_otp_code(channel="email", destination=email_or_err, purpose="login", otp_code=str(otp_code))
            except OTPError as exc:
                return json_error(str(exc), exc.status)
            if user is None or not user.is_active or not user.is_email_verified:
                return json_error("Account email is not verified or active.", 403)
            return _issue_user_login_response(user)

        if isinstance(password, str) and password:
            if user is None or not user.password_hash or not user.is_active:
                return json_error("Incorrect email or password.", 401)
            if not bcrypt.check_password_hash(user.password_hash, password):
                return json_error("Incorrect email or password.", 401)
            return _issue_user_login_response(user)

        return json_error("Provide either an OTP or a password with your email address.", 400)

    return json_error("Provide a mobile number or email address with a password or OTP.", 400)


# ---------- Session Refresh, Info & Logout All ----------
@auth_bp.post("/api/auth/refresh")
@limiter.limit(_auth_limit)
def auth_refresh():
    """Rotate access & refresh tokens without requiring the user to re-enter credentials."""
    data = get_json_body() or {}
    raw_refresh = (data.get("refresh_token") or "").strip()
    if not raw_refresh:
        return json_error("Field 'refresh_token' is required.", 400)

    rotated = rotate_session_tokens(raw_refresh, required_scope="user")
    if rotated is None:
        return json_error("Invalid or expired refresh token. Please log in again.", 401)

    new_access, new_refresh, user_session, user = rotated
    session.clear()
    session.permanent = True
    session["session_token"] = new_access

    return jsonify(
        {
            "success": True,
            "token": new_access,
            "refresh_token": new_refresh,
            "expires_at": user_session.expires_at.isoformat(),
            "refresh_expires_at": user_session.refresh_expires_at.isoformat() if user_session.refresh_expires_at else None,
            "user": user.to_dict(),
        }
    )


@auth_bp.get("/api/auth/session")
@login_required
def auth_session_info():
    user = get_current_user()
    sess = get_current_session()
    provider = get_current_auth_provider() or "local"
    claims = get_current_supabase_claims()
    active_count = UserSession.query.filter_by(user_id=user.id, revoked=False).count()
    return jsonify(
        {
            "success": True,
            "auth_provider": provider,
            "user": user.to_dict(include_stats=True),
            "session": {
                "provider": provider,
                "scope": sess.auth_scope if sess else ("admin" if user.role == "admin" else "user"),
                "created_at": iso_utc(sess.created_at) if sess else None,
                "expires_at": iso_utc(sess.expires_at) if sess else (claims or {}).get("expires_at"),
                "active_sessions_count": active_count if sess else 1,
            },
        }
    )


@auth_bp.post("/api/auth/logout-all")
@login_required
def auth_logout_all():
    user = get_current_user()
    revoked = UserSession.query.filter_by(user_id=user.id, revoked=False).update({"revoked": True})
    db.session.commit()
    session.clear()
    return jsonify({"success": True, "message": "Signed out from all devices.", "revoked_sessions": revoked})


@auth_bp.post("/api/auth/change-password")
@login_required
@limiter.limit(_auth_limit)
def auth_change_password():
    user = get_current_user()
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)

    new_pw = data.get("new_password") or data.get("password")
    ok_pw, pw_err = validate_password(new_pw)
    if not ok_pw:
        return json_error(pw_err, 400)

    if user.password_hash:
        current_pw = data.get("current_password")
        if not isinstance(current_pw, str) or not current_pw:
            return json_error("Current password is required.", 400)
        if not bcrypt.check_password_hash(user.password_hash, current_pw):
            return json_error("Current password is incorrect.", 401)

    user.password_hash = bcrypt.generate_password_hash(new_pw).decode("utf-8")
    current_sess = get_current_session()
    q = UserSession.query.filter(UserSession.user_id == user.id, UserSession.revoked.is_(False))
    if current_sess is not None:
        q = q.filter(UserSession.id != current_sess.id)
    q.update({"revoked": True}, synchronize_session=False)
    db.session.commit()
    return jsonify({"success": True, "message": "Password updated successfully. Other devices were signed out."})


@auth_bp.delete("/api/auth/account")
@login_required
@limiter.limit(_auth_limit)
def auth_delete_account():
    user = get_current_user()
    if user.role == "admin":
        return json_error("Administrator accounts cannot be self-deleted here.", 403)
    data = get_json_body() or {}
    if not data.get("confirm"):
        return json_error("Please confirm account deletion ('confirm': true).", 400)
    if user.password_hash:
        pw = data.get("password")
        if not isinstance(pw, str) or not bcrypt.check_password_hash(user.password_hash, pw):
            return json_error("Incorrect password confirmation.", 401)
    db.session.delete(user)
    db.session.commit()
    session.clear()
    return jsonify({"success": True, "message": "Your account and associated chat history have been permanently deleted."})


# ---------- Legacy / Existing Frontend Compatible Routes (/api/*) ----------
@auth_bp.post("/api/register")
@limiter.limit(_auth_limit)
def register():
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)

    if (data.get("phone_number") or data.get("phone") or data.get("mobile")) and not data.get("email"):
        return auth_register()

    ok_name, name_or_err = validate_name(data.get("name"))
    if not ok_name:
        return json_error(name_or_err, 400)

    ok_email, email_or_err = validate_email(data.get("email"))
    if not ok_email:
        return json_error(email_or_err, 400)

    ok_pw, pw_err = validate_password(data.get("password"))
    if not ok_pw:
        return json_error(pw_err, 400)

    ok_lang, lang_or_err = validate_language(data.get("language") or data.get("preferred_language"), default="en")
    if not ok_lang:
        return json_error(lang_or_err, 400)

    if User.query.filter_by(email=email_or_err).first() is not None:
        return json_error("An account with this email address already exists.", 409)

    pw_hash = bcrypt.generate_password_hash(data["password"]).decode("utf-8")
    user = User(
        name=name_or_err,
        email=email_or_err,
        is_email_verified=False,
        password_hash=pw_hash,
        role="user",
        preferred_language=lang_or_err,
        is_active=True,
    )
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return json_error("An account with this email address already exists.", 409)

    return (
        jsonify(
            {
                "success": True,
                "message": "Account created successfully. Please log in.",
                "user": user.to_dict(),
            }
        ),
        201,
    )


@auth_bp.post("/api/login")
@limiter.limit(_auth_limit)
def login():
    return auth_login()


@auth_bp.post("/api/logout")
@auth_bp.post("/api/auth/logout")
def logout():
    revoke_current_session()
    return jsonify({"success": True, "message": "Logged out successfully."})


@auth_bp.get("/api/profile")
@auth_bp.get("/api/auth/profile")
@login_required
def get_profile():
    user = get_current_user()
    return jsonify({"success": True, "user": user.to_dict(include_stats=True)})


@auth_bp.put("/api/profile")
@auth_bp.put("/api/auth/profile")
@login_required
def update_profile():
    user = get_current_user()
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)

    if "name" in data:
        ok_name, name_or_err = validate_name(data.get("name"))
        if not ok_name:
            return json_error(name_or_err, 400)
        user.name = name_or_err

    if "language" in data or "preferred_language" in data:
        raw_lang = data.get("language") if "language" in data else data.get("preferred_language")
        ok_lang, lang_or_err = validate_language(raw_lang, default=user.preferred_language)
        if not ok_lang:
            return json_error(lang_or_err, 400)
        user.preferred_language = lang_or_err

    if "email" in data:
        raw_em = (data.get("email") or "").strip()
        if raw_em and raw_em.lower() != (user.email or ""):
            ok_em, em_or_err = validate_email(raw_em)
            if not ok_em:
                return json_error(em_or_err, 400)
            if User.query.filter(User.email == em_or_err, User.id != user.id).first():
                return json_error("Email address is already in use.", 409)
            user.email = em_or_err
            user.is_email_verified = False

    if "phone_number" in data:
        raw_ph = (data.get("phone_number") or "").strip()
        if raw_ph:
            ok_ph, ph_or_err = validate_phone_number(raw_ph, _default_cc())
            if not ok_ph:
                return json_error(ph_or_err, 400)
            if ph_or_err != (user.phone_number or ""):
                if User.query.filter(User.phone_number == ph_or_err, User.id != user.id).first():
                    return json_error("Mobile number is already in use.", 409)
                user.phone_number = ph_or_err
                user.is_phone_verified = False

    db.session.commit()
    if user.supabase_uid:
        _sync_postgres_profile(user, user.supabase_uid)
    return jsonify({"success": True, "message": "Profile updated.", "user": user.to_dict(include_stats=True)})


@auth_bp.get("/api/user/dashboard")
@login_required
def user_dashboard():
    """Real, database-backed dashboard summary for authenticated users."""
    from app.models import ChatMessage, ChatSession, Disease, HealthInfo
    from sqlalchemy import func

    user = get_current_user()
    sessions = (
        ChatSession.query.filter_by(user_id=user.id)
        .order_by(ChatSession.updated_at.desc(), ChatSession.id.desc())
        .limit(5)
        .all()
    )
    total_conversations = ChatSession.query.filter_by(user_id=user.id).count()
    total_questions = (
        db.session.query(func.count(ChatMessage.id))
        .join(ChatSession, ChatMessage.session_pk == ChatSession.id)
        .filter(ChatSession.user_id == user.id, ChatMessage.role == "user")
        .scalar()
        or 0
    )

    disease_cats = (
        db.session.query(Disease.category, func.count(Disease.id))
        .group_by(Disease.category)
        .order_by(Disease.category.asc())
        .all()
    )
    articles = [
        a.to_dict()
        for a in HealthInfo.query.order_by(HealthInfo.id.desc()).limit(6).all()
    ]

    return jsonify(
        {
            "success": True,
            "user": user.to_dict(include_stats=True),
            "stats": {
                "total_conversations": total_conversations,
                "total_questions": int(total_questions),
                "total_diseases_available": Disease.query.count(),
                "total_articles_available": HealthInfo.query.count(),
            },
            "recent_conversations": [s.to_dict(include_messages=False) for s in sessions],
            "categories": [{"name": c, "count": int(cnt)} for c, cnt in disease_cats],
            "articles": articles,
            "verification": {
                "email_verified": bool(user.is_email_verified),
                "phone_verified": bool(user.is_phone_verified),
                "email_provider_configured": get_email_status(current_app.config)["configured"],
            },
        }
    )


@auth_bp.post("/api/forgot-password")
@limiter.limit(_auth_limit)
def forgot_password():
    """Initiate a password reset without revealing whether an email is registered."""
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)

    ok_email, email_or_err = validate_email(data.get("email"))
    if not ok_email:
        return json_error(email_or_err, 400)

    email_status = get_email_status(current_app.config)
    user = User.query.filter_by(email=email_or_err, is_active=True).first()
    if user is not None and email_status["configured"]:
        raw_token = secrets.token_urlsafe(32)
        reset_entry = PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=utcnow() + timedelta(minutes=30),
        )
        db.session.add(reset_entry)
        db.session.commit()
        try:
            send_password_reset_email(user.email, raw_token, current_app.config)
        except EmailUnavailableError:
            logger.warning("Password reset email delivery failed.")

    if email_status["configured"]:
        message = "If this email is registered, password reset instructions have been sent."
    else:
        message = (
            "If this email is registered, password reset requires email (SMTP) configuration on the server. "
            "Please contact your administrator for account recovery."
        )
    return jsonify({"success": True, "message": message, "smtp_configured": email_status["configured"]})


@auth_bp.post("/api/reset-password")
@limiter.limit(_auth_limit)
def reset_password():
    """Complete password reset using a valid one-time token."""
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)

    raw_token = (data.get("token") or "").strip()
    if not raw_token:
        return json_error("Reset token is required.", 400)

    ok_pw, pw_err = validate_password(data.get("password"))
    if not ok_pw:
        return json_error(pw_err, 400)

    entry = PasswordResetToken.query.filter_by(token_hash=hash_token(raw_token), used=False).first()
    if entry is None:
        return json_error("Invalid or expired reset token.", 400)

    exp = entry.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp <= utcnow():
        return json_error("Invalid or expired reset token.", 400)

    user = db.session.get(User, entry.user_id)
    if user is None or not user.is_active:
        return json_error("Invalid or expired reset token.", 400)

    user.password_hash = bcrypt.generate_password_hash(data["password"]).decode("utf-8")
    entry.used = True
    UserSession.query.filter_by(user_id=user.id, revoked=False).update({"revoked": True})
    db.session.commit()

    return jsonify({"success": True, "message": "Password has been reset. Please log in."})
