"""User feedback and chatbot rating API endpoint."""

from __future__ import annotations

from flask import Blueprint, jsonify

from app.auth_utils import get_current_user, get_json_body, json_error, validate_language
from app.extensions import db, limiter
from app.models import ChatMessage, UserFeedback

feedback_bp = Blueprint("feedback", __name__)


@feedback_bp.post("/api/feedback")
@limiter.limit("30 per minute")
def submit_feedback():
    """Submit a 1-5 rating and optional comment about a chatbot answer."""
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)

    raw_rating = data.get("rating")
    try:
        rating = int(raw_rating)
    except (TypeError, ValueError):
        return json_error("Rating must be an integer between 1 and 5.", 400)
    if rating < 1 or rating > 5:
        return json_error("Rating must be between 1 and 5.", 400)

    comment = (data.get("comment") or "").strip()
    if len(comment) > 1000:
        return json_error("Feedback comment must be 1000 characters or fewer.", 400)

    ok_lang, lang_or_err = validate_language(data.get("language"), default="en")
    if not ok_lang:
        return json_error(lang_or_err, 400)

    session_id = (data.get("session_id") or "").strip()[:100] or None
    message_id = None
    if data.get("message_id") not in (None, ""):
        if str(data["message_id"]).isdigit():
            msg = db.session.get(ChatMessage, int(data["message_id"]))
            if msg is not None:
                message_id = msg.id

    user = get_current_user()
    entry = UserFeedback(
        user_id=user.id if user else None,
        session_id=session_id,
        message_id=message_id,
        rating=rating,
        comment=comment,
        language=lang_or_err,
    )
    db.session.add(entry)
    db.session.commit()

    return (
        jsonify(
            {
                "success": True,
                "message": "Thank you for your feedback!",
                "feedback": entry.to_dict(),
            }
        ),
        201,
    )
