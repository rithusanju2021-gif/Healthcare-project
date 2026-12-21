"""Configurable SMS delivery service for OTP verification.

Supported providers (set via SMS_PROVIDER in .env):
- twilio   : Twilio Programmable SMS REST API
- fast2sms : Fast2SMS (India)
- msg91    : MSG91 OTP/Flow API (India)
- webhook  : Generic HTTPS SMS gateway webhook
- none     : Disabled (returns SMSUnavailableError; OTPs are never logged or leaked)
"""

from __future__ import annotations

import logging
from typing import Any

import requests

logger = logging.getLogger(__name__)


class SMSUnavailableError(RuntimeError):
    """Raised when SMS delivery is not configured or fails."""


def get_sms_status(config: dict[str, Any]) -> dict[str, Any]:
    provider = (config.get("SMS_PROVIDER") or "none").strip().lower()
    configured = False
    if provider == "twilio":
        configured = bool(
            config.get("TWILIO_ACCOUNT_SID")
            and config.get("TWILIO_AUTH_TOKEN")
            and config.get("TWILIO_FROM_NUMBER")
        )
    elif provider == "fast2sms":
        configured = bool(config.get("FAST2SMS_API_KEY"))
    elif provider == "msg91":
        configured = bool(config.get("MSG91_AUTH_KEY") and config.get("MSG91_TEMPLATE_ID"))
    elif provider == "webhook":
        configured = bool(config.get("SMS_WEBHOOK_URL"))
    return {"provider": provider, "configured": configured}


def _send_via_twilio(phone_number: str, message: str, config: dict[str, Any]) -> None:
    sid = (config.get("TWILIO_ACCOUNT_SID") or "").strip()
    token = (config.get("TWILIO_AUTH_TOKEN") or "").strip()
    from_num = (config.get("TWILIO_FROM_NUMBER") or "").strip()
    if not (sid and token and from_num):
        raise SMSUnavailableError("Twilio SMS provider is selected but credentials are incomplete.")
    timeout = float(config.get("SMS_TIMEOUT_SECONDS", 15))
    resp = requests.post(
        f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
        auth=(sid, token),
        data={"To": phone_number, "From": from_num, "Body": message},
        timeout=timeout,
    )
    if resp.status_code >= 400:
        logger.warning("Twilio SMS delivery failed with HTTP %s", resp.status_code)
        raise SMSUnavailableError("Failed to deliver OTP SMS via Twilio.")


def _send_via_fast2sms(phone_number: str, otp_code: str, message: str, config: dict[str, Any]) -> None:
    api_key = (config.get("FAST2SMS_API_KEY") or "").strip()
    if not api_key:
        raise SMSUnavailableError("Fast2SMS provider is selected but FAST2SMS_API_KEY is missing.")
    # Fast2SMS expects 10-digit Indian mobile numbers without +91
    local_number = phone_number[-10:]
    timeout = float(config.get("SMS_TIMEOUT_SECONDS", 15))
    resp = requests.post(
        "https://www.fast2sms.com/dev/bulkV2",
        headers={"authorization": api_key, "Content-Type": "application/json"},
        json={
            "route": "otp",
            "variables_values": otp_code,
            "numbers": local_number,
        },
        timeout=timeout,
    )
    if resp.status_code >= 400:
        logger.warning("Fast2SMS delivery failed with HTTP %s", resp.status_code)
        raise SMSUnavailableError("Failed to deliver OTP SMS via Fast2SMS.")


def _send_via_msg91(phone_number: str, otp_code: str, config: dict[str, Any]) -> None:
    auth_key = (config.get("MSG91_AUTH_KEY") or "").strip()
    template_id = (config.get("MSG91_TEMPLATE_ID") or "").strip()
    if not (auth_key and template_id):
        raise SMSUnavailableError("MSG91 provider is selected but MSG91_AUTH_KEY or MSG91_TEMPLATE_ID is missing.")
    mobile = phone_number.lstrip("+")
    timeout = float(config.get("SMS_TIMEOUT_SECONDS", 15))
    resp = requests.post(
        "https://control.msg91.com/api/v5/otp",
        headers={"authkey": auth_key, "Content-Type": "application/json"},
        json={
            "template_id": template_id,
            "mobile": mobile,
            "otp": otp_code,
        },
        timeout=timeout,
    )
    if resp.status_code >= 400:
        logger.warning("MSG91 delivery failed with HTTP %s", resp.status_code)
        raise SMSUnavailableError("Failed to deliver OTP SMS via MSG91.")


def _send_via_webhook(phone_number: str, otp_code: str, message: str, config: dict[str, Any]) -> None:
    url = (config.get("SMS_WEBHOOK_URL") or "").strip()
    if not url or not url.startswith(("https://", "http://")):
        raise SMSUnavailableError("SMS_WEBHOOK_URL must be configured as an http(s) URL.")
    headers = {"Content-Type": "application/json"}
    token = (config.get("SMS_WEBHOOK_TOKEN") or "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    timeout = float(config.get("SMS_TIMEOUT_SECONDS", 15))
    resp = requests.post(
        url,
        headers=headers,
        json={"to": phone_number, "otp": otp_code, "message": message},
        timeout=timeout,
    )
    if resp.status_code >= 400:
        logger.warning("SMS webhook delivery failed with HTTP %s", resp.status_code)
        raise SMSUnavailableError("Failed to deliver OTP SMS via webhook.")


def send_otp_sms(phone_number: str, otp_code: str, purpose: str, config: dict[str, Any]) -> str:
    """Deliver an OTP via the configured SMS provider.

    IMPORTANT: Never logs or returns `otp_code`. Returns provider name on success.
    """
    provider = (config.get("SMS_PROVIDER") or "none").strip().lower()
    expiry_min = max(1, int(config.get("OTP_EXPIRY_SECONDS", 300)) // 60)
    action_label = "verify your account" if purpose == "registration" else "sign in"
    message = (
        f"Your Arogya AI verification code to {action_label} is {otp_code}. "
        f"It expires in {expiry_min} minutes. Do not share this code with anyone."
    )

    try:
        if provider == "twilio":
            _send_via_twilio(phone_number, message, config)
            return "twilio"
        if provider == "fast2sms":
            _send_via_fast2sms(phone_number, otp_code, message, config)
            return "fast2sms"
        if provider == "msg91":
            _send_via_msg91(phone_number, otp_code, config)
            return "msg91"
        if provider == "webhook":
            _send_via_webhook(phone_number, otp_code, message, config)
            return "webhook"
    except SMSUnavailableError:
        raise
    except Exception:
        logger.warning("SMS delivery error occurred for provider '%s'", provider)
        raise SMSUnavailableError("SMS delivery service is temporarily unavailable.")

    raise SMSUnavailableError(
        "SMS provider is not configured. Set SMS_PROVIDER and provider credentials in backend/.env."
    )
