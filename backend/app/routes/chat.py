"""AI public health chatbot endpoints (standard JSON + SSE real-time streaming)."""

from __future__ import annotations

import json
import logging

from flask import Blueprint, Response, current_app, jsonify, stream_with_context

from app.auth_utils import (
    get_current_user,
    get_json_body,
    json_error,
    validate_language,
    validate_session_id,
)
from app.extensions import limiter
from app.services.chatbot import (
    SessionAccessError,
    process_chat_message,
    stream_chat_message,
)

logger = logging.getLogger(__name__)
chat_bp = Blueprint("chat", __name__)

MAX_MESSAGE_LENGTH = 2000


def _chat_limit() -> str:
    return current_app.config.get("RATELIMIT_CHAT", "30 per minute")


def _validate_chat_input():
    data = get_json_body()
    if data is None:
        return None, json_error("Invalid JSON request body.", 400)

    raw_message = data.get("message")
    if not isinstance(raw_message, str) or not raw_message.strip():
        return None, json_error("Message is required and must be a non-empty string.", 400)

    message = raw_message.strip()
    if len(message) > MAX_MESSAGE_LENGTH:
        return None, json_error(f"Message must be {MAX_MESSAGE_LENGTH} characters or fewer.", 400)

    ok_lang, lang_or_err = validate_language(data.get("language"), default="auto", allow_auto=True)
    if not ok_lang:
        return None, json_error(lang_or_err, 400)

    ok_sid, sid_or_err = validate_session_id(data.get("session_id"))
    if not ok_sid:
        return None, json_error(sid_or_err, 400)

    lat, lon = None, None
    if data.get("lat") is not None and data.get("lon") is not None:
        try:
            lat = float(data["lat"])
            lon = float(data["lon"])
        except (TypeError, ValueError):
            return None, json_error("Latitude and longitude must be valid numbers.", 400)
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return None, json_error("Latitude or longitude is out of valid range.", 400)

    return (message, lang_or_err, sid_or_err, lat, lon), None


@chat_bp.post("/api/chat")
@limiter.limit(_chat_limit)
def chat():
    """Accept a natural-language health question and return a grounded, safe JSON reply."""
    parsed, err = _validate_chat_input()
    if err is not None:
        return err
    message, lang_code, session_id, lat, lon = parsed
    user = get_current_user()

    try:
        result = process_chat_message(
            message=message,
            requested_language=lang_code,
            session_id=session_id,
            user=user,
            lat=lat,
            lon=lon,
        )
        return jsonify(result)
    except SessionAccessError as exc:
        return json_error(str(exc), 403)
    except ValueError as exc:
        return json_error(str(exc), 400)
    except Exception:
        logger.exception("Unexpected error in /api/chat")
        return json_error("An internal error occurred while generating a response.", 500)


@chat_bp.post("/api/chat/stream")
@limiter.limit(_chat_limit)
def chat_stream():
    """Stream AI public health responses in real time using Server-Sent Events (SSE)."""
    parsed, err = _validate_chat_input()
    if err is not None:
        return err
    message, lang_code, session_id, lat, lon = parsed
    user = get_current_user()

    def generate():
        try:
            for item in stream_chat_message(
                message=message,
                requested_language=lang_code,
                session_id=session_id,
                user=user,
                lat=lat,
                lon=lon,
            ):
                ev = item["event"]
                payload = json.dumps(item["data"], ensure_ascii=False)
                yield f"event: {ev}\ndata: {payload}\n\n"
        except SessionAccessError as exc:
            yield f"event: error\ndata: {json.dumps({'message': str(exc), 'status': 403})}\n\n"
        except ValueError as exc:
            yield f"event: error\ndata: {json.dumps({'message': str(exc), 'status': 400})}\n\n"
        except Exception:
            logger.exception("Unexpected error in /api/chat/stream")
            yield f"event: error\ndata: {json.dumps({'message': 'An internal error occurred while streaming the response.', 'status': 500})}\n\n"

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@chat_bp.get("/api/consultations/<session_id>")
def get_consultation_summary(session_id: str):
    """Return structured clinical consultation summary (owner-only when authenticated)."""
    from app.models import (
        ChatSession,
        DoctorRecommendation,
        PossibleCondition,
        RecommendedTest,
        SymptomRecord,
    )

    chat_session = ChatSession.query.filter_by(session_id=session_id).first()
    if chat_session is None:
        return json_error("Consultation not found.", 404)
    user = get_current_user()
    if chat_session.user_id is not None and (user is None or chat_session.user_id != user.id):
        return json_error("You do not have permission to view this consultation.", 403)

    sym = SymptomRecord.query.filter_by(session_pk=chat_session.id).first()
    conds = PossibleCondition.query.filter_by(session_pk=chat_session.id).order_by(PossibleCondition.score.desc()).all()
    docs = DoctorRecommendation.query.filter_by(session_pk=chat_session.id).all()
    tests = RecommendedTest.query.filter_by(session_pk=chat_session.id).all()
    return jsonify(
        {
            "success": True,
            "session_id": chat_session.session_id,
            "symptom_analysis": sym.to_dict() if sym else None,
            "possible_conditions": [c.to_dict() for c in conds],
            "doctor_recommendations": [d.to_dict() for d in docs],
            "recommended_tests": [t.to_dict() for t in tests],
        }
    )
