"""Configurable SMTP email delivery service for OTP verification and password resets.

Never logs or returns plaintext OTP codes or reset tokens.
"""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage
from typing import Any

logger = logging.getLogger(__name__)


class EmailUnavailableError(RuntimeError):
    """Raised when SMTP is not configured or delivery fails."""


def get_email_status(config: dict[str, Any]) -> dict[str, Any]:
    host = (config.get("SMTP_HOST") or "").strip()
    from_email = (config.get("SMTP_FROM_EMAIL") or "").strip()
    configured = bool(host and from_email)
    return {"provider": "smtp" if configured else "none", "configured": configured}


def send_email_message(recipient: str, subject: str, body_text: str, config: dict[str, Any]) -> str:
    """Send an email via SMTP configured in .env. Returns 'smtp' on success."""
    host = (config.get("SMTP_HOST") or "").strip()
    from_email = (config.get("SMTP_FROM_EMAIL") or "").strip()
    if not host or not from_email:
        raise EmailUnavailableError(
            "Email service (SMTP) is not configured. Set SMTP_HOST and SMTP_FROM_EMAIL in backend/.env."
        )

    port = int(config.get("SMTP_PORT", 587))
    use_ssl = bool(config.get("SMTP_USE_SSL", False))
    use_tls = bool(config.get("SMTP_USE_TLS", True))
    username = (config.get("SMTP_USERNAME") or "").strip()
    password = (config.get("SMTP_PASSWORD") or "").strip()

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_email
    msg["To"] = recipient
    msg.set_content(body_text)

    try:
        if use_ssl:
            with smtplib.SMTP_SSL(host, port, timeout=15) as smtp:
                if username and password:
                    smtp.login(username, password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=15) as smtp:
                if use_tls:
                    smtp.starttls()
                if username and password:
                    smtp.login(username, password)
                smtp.send_message(msg)
        return "smtp"
    except Exception as exc:
        logger.warning("SMTP email delivery failed (%s)", type(exc).__name__)
        raise EmailUnavailableError("Failed to deliver email via SMTP. Please try again later.")


def send_otp_email(email_address: str, otp_code: str, purpose: str, config: dict[str, Any]) -> str:
    """Deliver a 6-digit verification OTP to an email address via SMTP."""
    expiry_min = max(1, int(config.get("OTP_EXPIRY_SECONDS", 300)) // 60)
    action_map = {
        "registration": "verify your Arogya AI email address",
        "verify_email": "verify your Arogya AI email address",
        "login": "sign in to Arogya AI",
    }
    action_label = action_map.get(purpose, "verify your account")
    subject = "Your Arogya AI Verification Code"
    body = (
        f"Hello,\n\n"
        f"Your one-time verification code to {action_label} is: {otp_code}\n\n"
        f"This code expires in {expiry_min} minutes. If you did not request this code, "
        f"you can safely ignore this email.\n\n"
        f"— Arogya AI Public Health Awareness Platform"
    )
    return send_email_message(email_address, subject, body, config)


def send_password_reset_email(recipient: str, raw_token: str, config: dict[str, Any]) -> str:
    """Deliver a one-time password reset link/token via SMTP."""
    reset_base = (config.get("FRONTEND_RESET_URL") or "http://127.0.0.1:8000/forgot-password.html").strip()
    sep = "&" if "?" in reset_base else "?"
    reset_url = f"{reset_base}{sep}reset_token={raw_token}"
    subject = "Arogya AI — Password Reset Request"
    body = (
        "Hello,\n\n"
        "You requested a password reset for your Arogya AI account.\n\n"
        f"Reset link: {reset_url}\n"
        f"One-time reset token: {raw_token}\n\n"
        "This link expires in 30 minutes. If you did not request this reset, please ignore this email.\n\n"
        "— Arogya AI Public Health Awareness Platform"
    )
    return send_email_message(recipient, subject, body, config)
