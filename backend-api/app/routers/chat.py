"""Hybrid chatbot router (JSON + SSE streaming + guest cookie limits + emergency bypass + history search)."""

from __future__ import annotations

import json
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import (
    Assessment,
    GuestSession,
    GuestUsage,
    SymptomRecord,
    SymptomSession,
    User,
    UserFeedback,
    UserPreference,
    iso_utc,
    utcnow,
)
from app.modules.safety_disclaimer import safety_module
from app.routers.guest import build_guest_status, get_or_create_guest_session
from app.security import (
    client_ip,
    get_admin_setting_int,
    get_current_user,
    get_optional_user,
    rate_limiter,
)
from app.services.hybrid_engine import generate_chat_response
from app.services.i18n import LANGUAGE_CODES

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    language: str = Field(default="auto")
    session_id: str | None = Field(default=None, max_length=80)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)


def _check_registered_daily_limit(user: User, db: Session, is_emergency: bool) -> None:
    if is_emergency or user.role == "super_admin":
        return
    daily_cap = get_admin_setting_int(db, "registered_daily_chat_limit", 200)
    since = utcnow() - timedelta(hours=24)
    count = (
        db.query(SymptomRecord)
        .filter(SymptomRecord.user_id == user.id, SymptomRecord.created_at >= since)
        .count()
    )
    if count >= daily_cap:
        raise HTTPException(
            status_code=429,
            detail="You have reached the daily fair-use chat limit. Please try again tomorrow.",
        )


def _run_and_persist(
    payload: ChatRequest,
    request: Request,
    response: Response,
    user: User | None,
    db: Session,
) -> tuple[dict, int]:
    if payload.language != "auto" and payload.language not in LANGUAGE_CODES:
        raise HTTPException(status_code=400, detail="Unsupported language code.")

    # Pre-check safety BEFORE enforcing any usage limit — emergencies NEVER blocked!
    pre_safety = safety_module.check_input(payload.message)
    is_emergency = bool(pre_safety.get("emergency") or pre_safety.get("self_harm"))

    gs: GuestSession | None = None
    if user is None:
        gs, _created = get_or_create_guest_session(
            request,
            response,
            db,
            enforce_daily_cap=not is_emergency,
        )
        max_msgs = get_admin_setting_int(db, "guest_max_messages", 10)
        if not is_emergency and gs.messages_used >= max_msgs:
            db.add(GuestUsage(guest_session_id=gs.id, event_type="limit_hit", language=payload.language if payload.language != "auto" else "en"))
            db.commit()
            return (
                {
                    "success": False,
                    "limit_reached": True,
                    "detail": (
                        "You've reached the free guest chat limit. "
                        "Create a free account to continue your healthcare conversations and save your history."
                    ),
                    "guest": build_guest_status(gs, db, is_registered=False),
                },
                429,
            )
    else:
        _check_registered_daily_limit(user, db, is_emergency)
        user.last_active_at = utcnow()

    # Determine session
    if user is None and gs is not None and gs.session_pk:
        existing_guest_ss = db.get(SymptomSession, gs.session_pk)
        if existing_guest_ss and existing_guest_ss.deleted_at is None and existing_guest_ss.user_id is None:
            sid = existing_guest_ss.session_id
        else:
            sid = (payload.session_id or f"guest_{uuid.uuid4().hex[:12]}").strip()
    else:
        sid = (payload.session_id or f"session_{uuid.uuid4().hex[:12]}").strip()

    sess = db.query(SymptomSession).filter_by(session_id=sid).first()
    if sess is not None:
        if sess.deleted_at is not None:
            raise HTTPException(status_code=404, detail="Session was deleted.")
        if sess.user_id is not None and (user is None or sess.user_id != user.id):
            raise HTTPException(status_code=403, detail="You cannot access another user's conversation.")
        if sess.user_id is None and user is None and gs is not None and gs.session_pk and sess.id != gs.session_pk:
            raise HTTPException(status_code=403, detail="You cannot access another guest's conversation.")
    else:
        sess = SymptomSession(
            session_id=sid,
            user_id=user.id if user else None,
            title=payload.message.strip()[:48],
            language=payload.language if payload.language != "auto" else "en",
        )
        db.add(sess)
        db.flush()

    prev_state = json.loads(sess.state_json or "{}") if sess.state_json else None
    result = generate_chat_response(
        message=payload.message,
        requested_language=payload.language,
        previous_state=prev_state,
        lat=payload.lat,
        lon=payload.lon,
    )

    # Check if user opted out of permanent health storage (always still deliver reply & safety!)
    save_history = True
    if user is not None:
        pref = db.query(UserPreference).filter_by(user_id=user.id).first()
        if pref and not pref.health_storage_consent:
            save_history = False

    now_iso = iso_utc(utcnow())
    if save_history:
        msgs = json.loads(sess.messages_json or "[]")
        msgs.append({"role": "user", "content": payload.message.strip(), "language": result["language"], "time": now_iso})
        msgs.append({
            "role": "assistant",
            "content": result["reply"],
            "language": result["language"],
            "engine": result["engine"],
            "emergency": result["emergency"],
            "time": now_iso,
        })
        sess.messages_json = json.dumps(msgs, ensure_ascii=False)
        sess.language = result["language"]
        sess.emergency_triggered = bool(sess.emergency_triggered or result["emergency"])
        if result.get("assessment") and result["assessment"].get("state"):
            sess.state_json = json.dumps(result["assessment"]["state"], ensure_ascii=False)
        sess.updated_at = utcnow()

        db.add(SymptomRecord(
            session_pk=sess.id,
            user_id=user.id if user else None,
            extracted_json=json.dumps(result["structured"], ensure_ascii=False),
            language=result["language"],
        ))
        if result.get("assessment"):
            db.add(Assessment(
                session_pk=sess.id,
                user_id=user.id if user else None,
                urgency_level=result["assessment"].get("urgency_level", "routine"),
                emergency=bool(result["emergency"]),
                is_diagnosis=False,
                result_json=json.dumps(result["assessment"], ensure_ascii=False),
                engine_used=result["engine"],
            ))

    guest_payload = None
    if gs is not None:
        gs.session_pk = sess.id
        gs.last_seen_at = utcnow()
        if result["emergency"] or is_emergency:
            gs.emergency_messages_used = int(gs.emergency_messages_used or 0) + 1
            db.add(GuestUsage(guest_session_id=gs.id, event_type="emergency_bypass", language=result["language"]))
        else:
            gs.messages_used = int(gs.messages_used or 0) + 1
            db.add(GuestUsage(guest_session_id=gs.id, event_type="chat", language=result["language"]))
        db.commit()
        db.refresh(gs)
        guest_payload = build_guest_status(gs, db, is_registered=False)
    else:
        db.commit()

    out = {"success": True, "session_id": sid, "history_saved": save_history, **result}
    if guest_payload is not None:
        out["guest"] = guest_payload
    return out, 200


@router.post("")
def chat(
    payload: ChatRequest,
    request: Request,
    response: Response,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"chat:{client_ip(request)}", get_settings().rate_limit_chat_per_min)
    body, code = _run_and_persist(payload, request, response, user, db)
    if code != 200:
        return JSONResponse(status_code=code, content=body)
    return body


@router.post("/stream")
def chat_stream(
    payload: ChatRequest,
    request: Request,
    response: Response,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"chat:{client_ip(request)}", get_settings().rate_limit_chat_per_min)
    body, code = _run_and_persist(payload, request, response, user, db)
    if code != 200:
        return JSONResponse(status_code=code, content=body)

    def _gen():
        yield f"event: meta\ndata: {json.dumps({'session_id': body['session_id'], 'language': body['language'], 'emergency': body['emergency']})}\n\n"
        yield f"event: done\ndata: {json.dumps(body, ensure_ascii=False)}\n\n"

    return StreamingResponse(_gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/sessions")
def list_sessions(
    q: str = Query(default="", max_length=120),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(SymptomSession)
        .filter(SymptomSession.user_id == user.id, SymptomSession.deleted_at.is_(None))
        .order_by(SymptomSession.updated_at.desc())
        .limit(100)
        .all()
    )
    needle = q.strip().lower()
    sessions = []
    for s in rows:
        msgs = json.loads(s.messages_json or "[]")
        if needle:
            hay = f"{s.title} " + " ".join(m.get("content", "") for m in msgs)
            if needle not in hay.lower():
                continue
        sessions.append({
            "session_id": s.session_id,
            "title": s.title,
            "language": s.language,
            "emergency_triggered": s.emergency_triggered,
            "message_count": len(msgs),
            "preview": (msgs[-1].get("content", "")[:120] if msgs else ""),
            "updated_at": iso_utc(s.updated_at),
        })
    return {"success": True, "query": q.strip(), "sessions": sessions}


@router.get("/sessions/{session_id}")
def get_session(session_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.query(SymptomSession).filter(SymptomSession.session_id == session_id, SymptomSession.deleted_at.is_(None)).first()
    if not s:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if s.user_id != user.id:
        raise HTTPException(status_code=403, detail="Access denied.")
    return {
        "success": True,
        "session_id": s.session_id,
        "title": s.title,
        "language": s.language,
        "messages": json.loads(s.messages_json or "[]"),
    }


@router.delete("/sessions/{session_id}")
def delete_session(session_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.query(SymptomSession).filter(SymptomSession.session_id == session_id, SymptomSession.deleted_at.is_(None)).first()
    if not s:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if s.user_id != user.id:
        raise HTTPException(status_code=403, detail="Access denied.")
    s.deleted_at = utcnow()
    db.commit()
    return {"success": True}


class FeedbackRequest(BaseModel):
    session_id: str = Field(default="", max_length=80)
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=500)
    language: str = Field(default="en", max_length=10)


@router.post("/feedback", status_code=201)
def submit_feedback(
    payload: FeedbackRequest,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    lang = payload.language if payload.language in LANGUAGE_CODES else "en"
    fb = UserFeedback(
        user_id=user.id if user else None,
        session_id=payload.session_id.strip(),
        rating=payload.rating,
        comment=payload.comment.strip(),
        language=lang,
    )
    db.add(fb)
    db.commit()
    return {"success": True, "id": fb.id, "rating": fb.rating}
