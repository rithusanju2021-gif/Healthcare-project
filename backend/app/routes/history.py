"""Private user chat history API routes with pagination and search."""

from __future__ import annotations

import math
import secrets

from flask import Blueprint, jsonify, request
from sqlalchemy import or_, select

from app.auth_utils import (
    get_current_user,
    get_json_body,
    json_error,
    login_required,
    validate_language,
    validate_session_id,
)
from app.extensions import db
from app.models import ChatMessage, ChatSession

history_bp = Blueprint("history", __name__)


def _find_session(identifier: str) -> ChatSession | None:
    raw = str(identifier).strip()
    found = ChatSession.query.filter_by(session_id=raw).first()
    if found is not None:
        return found
    if raw.isdigit():
        return db.session.get(ChatSession, int(raw))
    return None


def _parse_int(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = request.args.get(name)
    try:
        val = int(raw) if raw is not None else default
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, val))


@history_bp.get("/api/history")
@login_required
def list_history():
    """Return paginated conversation history owned exclusively by the authenticated user."""
    user = get_current_user()
    page = _parse_int("page", 1, 1, 10000)
    per_page = _parse_int("per_page", 20, 1, 100)
    q_text = (request.args.get("q") or "").strip()

    query = ChatSession.query.filter_by(user_id=user.id)
    if q_text:
        like_pat = f"%{q_text}%"
        matching_pks = (
            select(ChatMessage.session_pk)
            .where(ChatMessage.content.ilike(like_pat))
            .distinct()
        )
        query = query.filter(
            or_(ChatSession.title.ilike(like_pat), ChatSession.id.in_(matching_pks))
        )

    total = query.count()
    total_pages = max(1, math.ceil(total / per_page)) if total else 1
    offset = (page - 1) * per_page

    sessions = (
        query.order_by(ChatSession.updated_at.desc(), ChatSession.id.desc())
        .offset(offset)
        .limit(per_page)
        .all()
    )
    serialized = [s.to_dict(include_messages=True) for s in sessions]
    return jsonify(
        {
            "success": True,
            "count": len(serialized),
            "total": total,
            "history": serialized,
            "sessions": serialized,
            "pagination": {
                "page": page,
                "per_page": per_page,
                "total": total,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_prev": page > 1,
            },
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

    page = _parse_int("page", 1, 1, 10000)
    per_page_raw = request.args.get("per_page")
    payload = chat_session.to_dict(include_messages=False)

    msg_query = ChatMessage.query.filter_by(session_pk=chat_session.id).order_by(
        ChatMessage.created_at.asc(), ChatMessage.id.asc()
    )
    total_msgs = msg_query.count()
    if per_page_raw:
        per_page = _parse_int("per_page", 50, 1, 200)
        total_pages = max(1, math.ceil(total_msgs / per_page)) if total_msgs else 1
        msgs = msg_query.offset((page - 1) * per_page).limit(per_page).all()
        pagination = {
            "page": page,
            "per_page": per_page,
            "total": total_msgs,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_prev": page > 1,
        }
    else:
        msgs = msg_query.all()
        pagination = {
            "page": 1,
            "per_page": total_msgs or 1,
            "total": total_msgs,
            "total_pages": 1,
            "has_next": False,
            "has_prev": False,
        }

    serialized_msgs = [m.to_dict() for m in msgs]
    payload["messages"] = serialized_msgs
    return jsonify(
        {
            "success": True,
            "session_id": chat_session.session_id,
            "session": payload,
            "messages": serialized_msgs,
            "pagination": pagination,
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
