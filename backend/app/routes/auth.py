"""Authentication (phone+OTP, phone+password, and legacy email+password) and user profile routes."""

from __future__ import annotations

import logging
import secrets
import smtplib
from datetime import timedelta, timezone
from email.message import EmailMessage

from flask import Blueprint, current_app, jsonify, request, session
from sqlalchemy.exc import IntegrityError

from app.auth_utils import (
    create_session_token,
    get_current_user,
    get_json_body,
    hash_token,
    json_error,
    login_required,
    revoke_current_session,
    validate_email,
    validate_language,
    validate_name,
    validate_password,
    validate_phone_number,
)
from app.extensions import bcrypt, db, limiter
from app.models import PasswordResetToken, User, UserSession, mask_phone, utcnow
from app.services.otp import OTPError, issue_and_send_otp, verify_otp_code

logger = logging.getLogger(__name__)
auth_bp = Blueprint("auth", __name__)


def _auth_limit() -> str:
    return current_app.config.get("RATELIMIT_AUTH", "15 per minute")


def _otp_send_limit() -> str:
    return current_app.config.get("RATELIMIT_OTP_SEND", "5 per minute")


def _default_cc() -> str:
    return current_app.config.get("DEFAULT_COUNTRY_CODE", "+91")


def _send_reset_email(recipient: str, raw_token: str) -> bool:
    """Send password reset email only if SMTP is properly configured."""
    cfg = current_app.config
    host = cfg.get("SMTP_HOST", "")
    from_email = cfg.get("SMTP_FROM_EMAIL", "")
    if not host or not from_email:
        return False

    reset_url = f"{cfg.get('FRONTEND_RESET_URL', 'http://127.0.0.1:8000/login.html')}?reset_token={raw_token}"
    msg = EmailMessage()
    msg["Subject"] = "Arogya AI Password Reset"
    msg["From"] = from_email
    msg["To"] = recipient
    msg.set_content(
        "You requested a password reset for your Arogya AI account.\n\n"
        f"Reset token: {raw_token}\n"
        f"Link: {reset_url}\n\n"
        "This link expires in 30 minutes. If you did not request this, ignore this email."
    )
    try:
        with smtplib.SMTP(host, int(cfg.get("SMTP_PORT", 587)), timeout=15) as smtp:
            smtp.starttls()
            user = cfg.get("SMTP_USERNAME", "")
            pw = cfg.get("SMTP_PASSWORD", "")
            if user and pw:
                smtp.login(user, pw)
            smtp.send_message(msg)
        return True
    except Exception as exc:
        logger.warning("SMTP password reset delivery failed: %s", exc)
        return False


def _issue_user_login_response(user: User, message: str = "Login successful."):
    if user.role == "admin":
        return json_error(
            "Administrators must sign in through the dedicated admin login portal (/api/admin/login).",
            403,
        )
    raw_token, user_session = create_session_token(user, auth_scope="user")
    session.clear()
    session.permanent = True
    session["session_token"] = raw_token

    return jsonify(
        {
            "success": True,
            "message": message,
            "token": raw_token,
            "expires_at": user_session.expires_at.isoformat(),
            "user": user.to_dict(),
        }
    )


# ---------- Phone-number & OTP Authentication (/api/auth/*) ----------
@auth_bp.post("/api/auth/register")
@limiter.limit(_auth_limit)
def auth_register_phone():
    """Register a user with mobile number (+ optional email and optional password) and send verification OTP."""
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)

    ok_name, name_or_err = validate_name(data.get("name") or data.get("full_name"))
    if not ok_name:
        return json_error(name_or_err, 400)

    raw_phone = data.get("phone_number") or data.get("phone") or data.get("mobile")
    ok_phone, phone_or_err = validate_phone_number(raw_phone, _default_cc())
    if not ok_phone:
        return json_error(phone_or_err, 400)

    email_val: str | None = None
    raw_email = data.get("email")
    if raw_email is not None and str(raw_email).strip():
        ok_email, email_or_err = validate_email(raw_email)
        if not ok_email:
            return json_error(email_or_err, 400)
        email_val = email_or_err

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

    existing_phone = User.query.filter_by(phone_number=phone_or_err).first()
    if existing_phone is not None:
        if existing_phone.is_phone_verified:
            return json_error("An account with this mobile number already exists.", 409)
        # Allow re-triggering OTP for an unverified registration without duplicating the row
        user = existing_phone
        user.name = name_or_err
        user.preferred_language = lang_or_err
        if email_val and not User.query.filter(User.email == email_val, User.id != user.id).first():
            user.email = email_val
        if pw_hash:
            user.password_hash = pw_hash
        db.session.commit()
    else:
        if email_val and User.query.filter_by(email=email_val).first() is not None:
            return json_error("An account with this email address already exists.", 409)
        # Account remains inactive until phone OTP is verified; NEVER allow role="admin" here
        user = User(
            name=name_or_err,
            email=email_val,
            phone_number=phone_or_err,
            is_phone_verified=False,
            password_hash=pw_hash,
            role="user",
            preferred_language=lang_or_err,
            is_active=False,
        )
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return json_error("An account with this mobile number or email already exists.", 409)

    try:
        otp_meta = issue_and_send_otp(
            phone_number=phone_or_err,
            purpose="registration",
            user_id=user.id,
            ip_address=request.remote_addr or "",
        )
    except OTPError as exc:
        extra = {"retry_after_seconds": exc.retry_after} if exc.retry_after else {}
        return json_error(str(exc), exc.status, otp_sent=False, phone_masked=mask_phone(phone_or_err), **extra)

    return (
        jsonify(
            {
                "success": True,
                "message": f"Verification OTP sent to {mask_phone(phone_or_err)}. Verify to activate your account.",
                "requires_verification": True,
                "otp_sent": True,
                "phone_number": phone_or_err,
                "phone_masked": mask_phone(phone_or_err),
                "expires_in_seconds": otp_meta["expires_in_seconds"],
                "resend_cooldown_seconds": otp_meta["resend_cooldown_seconds"],
                "user": user.to_dict(mask_contact=True),
            }
        ),
        201,
    )


@auth_bp.post("/api/auth/send-otp")
@limiter.limit(_otp_send_limit)
def auth_send_otp():
    """Send or resend an OTP for registration verification or login."""
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)

    raw_phone = data.get("phone_number") or data.get("phone") or data.get("mobile")
    ok_phone, phone_or_err = validate_phone_number(raw_phone, _default_cc())
    if not ok_phone:
        return json_error(phone_or_err, 400)

    purpose = (data.get("purpose") or "login").strip().lower()
    if purpose not in {"registration", "login"}:
        return json_error("Field 'purpose' must be either 'registration' or 'login'.", 400)

    user = User.query.filter_by(phone_number=phone_or_err).first()
    if purpose == "registration":
        if user is None:
            return json_error("No pending registration found for this mobile number.", 404)
        if user.is_phone_verified:
            return json_error("This mobile number is already verified. Please log in.", 409)
    else:
        # Block admins from OTP user-login path; avoid leaking account existence for non-admin numbers
        if user is not None and user.role == "admin":
            return json_error("Administrators must sign in through the dedicated admin login portal.", 403)
        if user is None or not user.is_active or not user.is_phone_verified:
            return (
                jsonify(
                    {
                        "success": True,
                        "message": "If this mobile number is registered and verified, a login OTP has been sent.",
                        "phone_masked": mask_phone(phone_or_err),
                    }
                ),
                200,
            )

    try:
        otp_meta = issue_and_send_otp(
            phone_number=phone_or_err,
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
            "message": f"A verification code has been sent to {mask_phone(phone_or_err)}.",
            "phone_masked": mask_phone(phone_or_err),
            "purpose": purpose,
            "expires_in_seconds": otp_meta["expires_in_seconds"],
            "resend_cooldown_seconds": otp_meta["resend_cooldown_seconds"],
        }
    )


@auth_bp.post("/api/auth/verify-otp")
@limiter.limit(_auth_limit)
def auth_verify_otp():
    """Verify OTP to activate a registered phone account or complete OTP login."""
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)

    raw_phone = data.get("phone_number") or data.get("phone") or data.get("mobile")
    ok_phone, phone_or_err = validate_phone_number(raw_phone, _default_cc())
    if not ok_phone:
        return json_error(phone_or_err, 400)

    purpose = (data.get("purpose") or "registration").strip().lower()
    if purpose not in {"registration", "login"}:
        return json_error("Field 'purpose' must be either 'registration' or 'login'.", 400)

    otp_code = str(data.get("otp") or data.get("code") or "").strip()

    try:
        verify_otp_code(phone_or_err, purpose, otp_code)
    except OTPError as exc:
        return json_error(str(exc), exc.status)

    user = User.query.filter_by(phone_number=phone_or_err).first()
    if user is None:
        return json_error("Account not found for this mobile number.", 404)

    if user.role == "admin":
        return json_error("Administrators must sign in through the dedicated admin login portal.", 403)

    if purpose == "registration" or not user.is_phone_verified:
        user.is_phone_verified = True
        user.is_active = True
        db.session.commit()

    if not user.is_active:
        return json_error("This account is disabled. Please contact an administrator.", 403)

    msg = "Mobile number verified and account activated." if purpose == "registration" else "Login successful."
    return _issue_user_login_response(user, message=msg)


@auth_bp.post("/api/auth/login")
@limiter.limit(_auth_limit)
def auth_login():
    """Unified user login supporting Phone+OTP, Phone+Password, or Email+Password."""
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)

    raw_phone = data.get("phone_number") or data.get("phone") or data.get("mobile")
    raw_email = data.get("email")
    otp_code = data.get("otp") or data.get("code")
    password = data.get("password")

    # Mode 1 & 2: Phone number login (OTP or password)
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
                verify_otp_code(phone_or_err, "login", str(otp_code))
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

    # Mode 3: Email + Password login (preserves compatibility with existing frontend)
    if raw_email:
        ok_email, email_or_err = validate_email(raw_email)
        if not ok_email or not isinstance(password, str) or not password:
            return json_error("Valid email and password are required.", 400)

        user = User.query.filter_by(email=email_or_err).first()
        if user is None or not user.password_hash or not user.is_active:
            return json_error("Incorrect email or password.", 401)
        if not bcrypt.check_password_hash(user.password_hash, password):
            return json_error("Incorrect email or password.", 401)
        return _issue_user_login_response(user)

    return json_error("Provide a mobile number (with OTP or password) or an email and password.", 400)


# ---------- Legacy / Existing Frontend Compatible Routes (/api/*) ----------
@auth_bp.post("/api/register")
@limiter.limit(_auth_limit)
def register():
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)

    # Delegate transparently if a phone number without email is sent to /api/register
    if (data.get("phone_number") or data.get("phone") or data.get("mobile")) and not data.get("email"):
        return auth_register_phone()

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

    # Never allow self-registration to choose an admin role
    user = User(
        name=name_or_err,
        email=email_or_err,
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

    db.session.commit()
    return jsonify({"success": True, "message": "Profile updated.", "user": user.to_dict()})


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

    smtp_configured = bool(current_app.config.get("SMTP_HOST") and current_app.config.get("SMTP_FROM_EMAIL"))
    user = User.query.filter_by(email=email_or_err, is_active=True).first()
    if user is not None and smtp_configured:
        raw_token = secrets.token_urlsafe(32)
        reset_entry = PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=utcnow() + timedelta(minutes=30),
        )
        db.session.add(reset_entry)
        db.session.commit()
        _send_reset_email(user.email, raw_token)

    if smtp_configured:
        message = "If this email is registered, password reset instructions have been sent."
    else:
        message = (
            "If this email is registered, password reset requires email (SMTP) configuration on the server. "
            "Please contact your administrator for account recovery."
        )
    return jsonify({"success": True, "message": message})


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
