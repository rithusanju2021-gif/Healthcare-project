"""Secure OTP generation, HMAC hashing, cooldown, expiry, and attempt-limited verification."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from flask import current_app

from app.extensions import db
from app.models import OTPVerification, utcnow
from app.services.sms import SMSUnavailableError, send_otp_sms


class OTPError(RuntimeError):
    """Structured OTP error with HTTP status and optional retry_after."""

    def __init__(self, message: str, status: int = 400, retry_after: int | None = None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


def _otp_key() -> bytes:
    pepper = (current_app.config.get("OTP_PEPPER") or current_app.config.get("SECRET_KEY") or "").encode("utf-8")
    return pepper


def hash_otp(phone_number: str, purpose: str, otp_code: str) -> str:
    """Compute HMAC-SHA256 hash of OTP bound to phone number and purpose."""
    payload = f"{phone_number}:{purpose}:{otp_code}".encode("utf-8")
    return hmac.new(_otp_key(), payload, hashlib.sha256).hexdigest()


def generate_otp_code(digits: int = 6) -> str:
    """Generate a cryptographically secure numeric OTP string."""
    upper = 10**digits
    return f"{secrets.randbelow(upper):0{digits}d}"


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def issue_and_send_otp(
    phone_number: str,
    purpose: str,
    user_id: int | None = None,
    ip_address: str = "",
) -> dict:
    """Enforce cooldown & hourly cap, store hashed OTP, and send via configured SMS provider.

    Never returns or logs the plaintext OTP.
    """
    if purpose not in {"registration", "login"}:
        raise OTPError("Invalid OTP purpose.", 400)

    cfg = current_app.config
    cooldown = int(cfg.get("OTP_RESEND_COOLDOWN_SECONDS", 60))
    hourly_cap = int(cfg.get("OTP_MAX_SENDS_PER_HOUR", 5))
    expiry_sec = int(cfg.get("OTP_EXPIRY_SECONDS", 300))
    max_attempts = int(cfg.get("OTP_MAX_ATTEMPTS", 5))
    now = utcnow()

    # Check resend cooldown against latest OTP for this phone number + purpose
    latest = (
        OTPVerification.query.filter_by(phone_number=phone_number, purpose=purpose)
        .order_by(OTPVerification.created_at.desc(), OTPVerification.id.desc())
        .first()
    )
    if latest is not None:
        elapsed = (now - _as_utc(latest.created_at)).total_seconds()
        if elapsed < cooldown:
            wait = max(1, int(cooldown - elapsed))
            raise OTPError(
                f"Please wait {wait} seconds before requesting another OTP.",
                status=429,
                retry_after=wait,
            )

    # Check hourly send cap per phone number
    one_hour_ago = now - timedelta(hours=1)
    recent_count = OTPVerification.query.filter(
        OTPVerification.phone_number == phone_number,
        OTPVerification.created_at >= one_hour_ago,
    ).count()
    if recent_count >= hourly_cap:
        raise OTPError(
            "Maximum OTP requests reached for this mobile number. Please try again later.",
            status=429,
            retry_after=3600,
        )

    # Generate OTP and deliver via SMS provider BEFORE storing active record
    otp_code = generate_otp_code(6)
    try:
        provider = send_otp_sms(phone_number, otp_code, purpose, cfg)
    except SMSUnavailableError as exc:
        raise OTPError(str(exc), status=503)

    # Invalidate any previously unconsumed OTPs for the same phone & purpose
    OTPVerification.query.filter_by(phone_number=phone_number, purpose=purpose, consumed=False).update(
        {"consumed": True}
    )

    record = OTPVerification(
        user_id=user_id,
        phone_number=phone_number,
        purpose=purpose,
        otp_hash=hash_otp(phone_number, purpose, otp_code),
        attempts=0,
        max_attempts=max_attempts,
        consumed=False,
        sms_provider=provider,
        ip_address=(ip_address or "")[:64],
        expires_at=now + timedelta(seconds=expiry_sec),
    )
    db.session.add(record)
    db.session.commit()

    return {
        "expires_in_seconds": expiry_sec,
        "resend_cooldown_seconds": cooldown,
        "provider": provider,
    }


def verify_otp_code(phone_number: str, purpose: str, otp_code: str) -> OTPVerification:
    """Verify submitted OTP with constant-time comparison, expiry, and attempt limits."""
    cleaned_code = (otp_code or "").strip()
    if not cleaned_code.isdigit() or len(cleaned_code) != 6:
        raise OTPError("Please enter a valid 6-digit OTP.", 400)

    record = (
        OTPVerification.query.filter_by(phone_number=phone_number, purpose=purpose, consumed=False)
        .order_by(OTPVerification.created_at.desc(), OTPVerification.id.desc())
        .first()
    )
    if record is None:
        raise OTPError("No active OTP found. Please request a new OTP.", 400)

    now = utcnow()
    if _as_utc(record.expires_at) <= now:
        record.consumed = True
        db.session.commit()
        raise OTPError("OTP has expired. Please request a new OTP.", 400)

    if record.attempts >= record.max_attempts:
        record.consumed = True
        db.session.commit()
        raise OTPError("Too many invalid OTP attempts. Please request a new OTP.", 429)

    expected_hash = hash_otp(phone_number, purpose, cleaned_code)
    if not hmac.compare_digest(record.otp_hash, expected_hash):
        record.attempts += 1
        remaining = max(0, record.max_attempts - record.attempts)
        if remaining == 0:
            record.consumed = True
        db.session.commit()
        if remaining == 0:
            raise OTPError("Too many invalid OTP attempts. OTP has been invalidated.", 429)
        raise OTPError(f"Invalid OTP. {remaining} attempt(s) remaining.", 400)

    record.consumed = True
    record.verified_at = now
    db.session.commit()
    return record
