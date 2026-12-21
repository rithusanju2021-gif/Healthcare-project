"""Private user chat history API routes."""

from __future__ import annotations

import secrets

from flask import Blueprint, jsonify

from app.auth_utils import (
    get_current_user,
    get_json_body,
    json_error,
    login_required,
    validate_language,
    validate_session_id,
)
from app.extensions import db
from app.models import ChatSession

history_bp = Blueprint("history", __name__)


def _find_session(identifier: str) -> ChatSession | None:
    raw = str(identifier).strip()
    found = ChatSession.query.filter_by(session_id=raw).first()
    if found is not None:
        return found
    if raw.isdigit():
        return db.session.get(ChatSession, int(raw))
    return None


@history_bp.get("/api/history")
@login_required
def list_history():
    """Return only the authenticated user's conversation history."""
    user = get_current_user()
    sessions = (
        ChatSession.query.filter_by(user_id=user.id)
        .order_by(ChatSession.updated_at.desc(), ChatSession.id.desc())
        .all()
    )
    serialized = [s.to_dict(include_messages=True) for s in sessions]
    return jsonify(
        {
            "success": True,
            "count": len(serialized),
            "history": serialized,
            "sessions": serialized,
        }
    )


@history_bp.post("/api/history/new")
@login_required
def create_history_session():
    """Create a new private chat session owned by the authenticated user."""
    user = get_current_user()
    data = get_json_body() or {}

    raw_sid = data.get("session_id") or f"session_{secrets.token_hex(8)}"
    ok_sid, sid_or_err = validate_session_id(raw_sid)
    if not ok_sid:
        return json_error(sid_or_err, 400)

    if ChatSession.query.filter_by(session_id=sid_or_err).first() is not None:
        return json_error("A session with that session_id already exists.", 409)

    ok_lang, lang_or_err = validate_language(data.get("language"), default=user.preferred_language)
    if not ok_lang:
        return json_error(lang_or_err, 400)

    title = (data.get("title") or "New chat").strip()[:160] or "New chat"
    chat_session = ChatSession(
        session_id=sid_or_err,
        user_id=user.id,
        title=title,
        language=lang_or_err,
    )
    db.session.add(chat_session)
    db.session.commit()

    payload = chat_session.to_dict(include_messages=True)
    return (
        jsonify(
            {
                "success": True,
                "session_id": chat_session.session_id,
                "session": payload,
            }
        ),
        201,
    )


@history_bp.get("/api/history/<session_identifier>")
@login_required
def get_history_session(session_identifier: str):
    """Retrieve a single private conversation belonging to the authenticated user."""
    user = get_current_user()
    chat_session = _find_session(session_identifier)
    if chat_session is None:
        return json_error("Conversation not found.", 404)
    if chat_session.user_id != user.id:
        return json_error("You do not have permission to view this conversation.", 403)

    payload = chat_session.to_dict(include_messages=True)
    return jsonify(
        {
            "success": True,
            "session_id": chat_session.session_id,
            "session": payload,
            "messages": payload["messages"],
        }
    )


@history_bp.delete("/api/history/<session_identifier>")
@login_required
def delete_history_session(session_identifier: str):
    """Delete a private conversation belonging to the authenticated user."""
    user = get_current_user()
    chat_session = _find_session(session_identifier)
    if chat_session is None:
        return json_error("Conversation not found.", 404)
    if chat_session.user_id != user.id:
        return json_error("You do not have permission to delete this conversation.", 403)

    db.session.delete(chat_session)
    db.session.commit()
    return jsonify({"success": True, "message": "Conversation deleted."})
