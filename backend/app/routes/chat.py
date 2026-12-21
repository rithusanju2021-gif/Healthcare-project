"""AI public health chatbot endpoint."""

from __future__ import annotations

import logging

from flask import Blueprint, current_app, jsonify

from app.auth_utils import (
    get_current_user,
    get_json_body,
    json_error,
    validate_language,
    validate_session_id,
)
from app.extensions import limiter
from app.services.chatbot import SessionAccessError, process_chat_message

logger = logging.getLogger(__name__)
chat_bp = Blueprint("chat", __name__)

MAX_MESSAGE_LENGTH = 2000


def _chat_limit() -> str:
    return current_app.config.get("RATELIMIT_CHAT", "30 per minute")


@chat_bp.post("/api/chat")
@limiter.limit(_chat_limit)
def chat():
    """Accept a natural-language health question and return a grounded, safe reply."""
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)

    raw_message = data.get("message")
    if not isinstance(raw_message, str) or not raw_message.strip():
        return json_error("Message is required and must be a non-empty string.", 400)

    message = raw_message.strip()
    if len(message) > MAX_MESSAGE_LENGTH:
        return json_error(f"Message must be {MAX_MESSAGE_LENGTH} characters or fewer.", 400)

    ok_lang, lang_or_err = validate_language(data.get("language"), default="auto", allow_auto=True)
    if not ok_lang:
        return json_error(lang_or_err, 400)

    ok_sid, sid_or_err = validate_session_id(data.get("session_id"))
    if not ok_sid:
        return json_error(sid_or_err, 400)

    user = get_current_user()

    try:
        result = process_chat_message(
            message=message,
            requested_language=lang_or_err,
            session_id=sid_or_err,
            user=user,
        )
        return jsonify(result)
    except SessionAccessError as exc:
        return json_error(str(exc), 403)
    except ValueError as exc:
        return json_error(str(exc), 400)
    except Exception:
        logger.exception("Unexpected error in /api/chat")
        return json_error("An internal error occurred while generating a response.", 500)
