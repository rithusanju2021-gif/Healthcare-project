"""Cookie-based Guest Session management with server-side limits & consent-gated transfer.

- Stores ONLY an opaque random session token in an HttpOnly cookie (ZERO medical info in cookies).
- Limits (messages/session, sessions/day, TTL) are read live from admin_settings.
- Guest conversations survive page refreshes while the temporary session is valid.
- Transferring a guest conversation to a registered account ALWAYS requires explicit user consent.
"""

from __future__ import annotations

import json
import secrets
from datetime import timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Assessment,
    GuestSession,
    GuestUsage,
    SymptomRecord,
    SymptomSession,
    User,
    iso_utc,
    utcnow,
)
from app.security import (
    BROWSER_ID_COOKIE,
    clear_guest_cookie,
    get_active_guest_session,
    get_admin_setting_int,
    get_current_user,
    get_optional_user,
    hash_token,
    log_auth_event,
    set_browser_id_cookie,
    set_guest_cookie,
)

router = APIRouter(prefix="/api/guest", tags=["guest"])


class TransferRequest(BaseModel):
    consent_transfer: bool = False


def get_or_create_guest_session(
    request: Request,
    response: Response,
    db: Session,
    *,
    enforce_daily_cap: bool = True,
) -> tuple[GuestSession, bool]:
    """Return active GuestSession or create a new one, setting HttpOnly cookies cleanly."""
    existing = get_active_guest_session(request, db)
    if existing is not None:
        existing.last_seen_at = utcnow()
        db.commit()
        return existing, False

    max_sessions_day = get_admin_setting_int(db, "guest_max_sessions_per_day", 3)
    ttl_hours = get_admin_setting_int(db, "guest_session_ttl_hours", 24)

    raw_bid = (request.cookies.get(BROWSER_ID_COOKIE) or "").strip()
    if not raw_bid:
        raw_bid = secrets.token_urlsafe(24)
        set_browser_id_cookie(response, raw_bid)
    bid_hash = hash_token(raw_bid)

    if enforce_daily_cap:
        since = utcnow() - timedelta(hours=24)
        created_today = (
            db.query(GuestSession)
            .filter(GuestSession.browser_id_hash == bid_hash, GuestSession.created_at >= since)
            .count()
        )
        if created_today >= max_sessions_day:
            raise HTTPException(
                status_code=429,
                detail="Daily guest session limit reached. Create a free account to continue chatting anytime.",
            )

    raw_tok = secrets.token_urlsafe(32)
    gs = GuestSession(
        guest_token_hash=hash_token(raw_tok),
        browser_id_hash=bid_hash,
        messages_used=0,
        emergency_messages_used=0,
        expires_at=utcnow() + timedelta(hours=ttl_hours),
        last_seen_at=utcnow(),
    )
    db.add(gs)
    db.flush()
    db.add(GuestUsage(guest_session_id=gs.id, event_type="session_created", language="en"))
    db.commit()
    db.refresh(gs)
    set_guest_cookie(response, raw_tok, ttl_hours)
    return gs, True


def build_guest_status(gs: GuestSession | None, db: Session, is_registered: bool = False) -> dict:
    max_msgs = get_admin_setting_int(db, "guest_max_messages", 10)
    max_sessions_day = get_admin_setting_int(db, "guest_max_sessions_per_day", 3)
    ttl_hours = get_admin_setting_int(db, "guest_session_ttl_hours", 24)
    if gs is None:
        return {
            "is_guest": not is_registered,
            "active": False,
            "messages_used": 0,
            "emergency_messages_used": 0,
            "max_messages": max_msgs,
            "remaining_messages": max_msgs,
            "limit_reached": False,
            "has_conversation": False,
            "message_count": 0,
            "session_id": None,
            "expires_at": None,
            "guest_max_sessions_per_day": max_sessions_day,
            "guest_session_ttl_hours": ttl_hours,
        }

    msg_count = 0
    pub_sid = None
    if gs.session_pk:
        ss = db.get(SymptomSession, gs.session_pk)
        if ss and ss.deleted_at is None:
            msg_count = len(json.loads(ss.messages_json or "[]"))
            pub_sid = ss.session_id

    used = int(gs.messages_used or 0)
    rem = max(0, max_msgs - used)
    return {
        "is_guest": not is_registered,
        "active": True,
        "messages_used": used,
        "emergency_messages_used": int(gs.emergency_messages_used or 0),
        "max_messages": max_msgs,
        "remaining_messages": rem,
        "limit_reached": used >= max_msgs,
        "has_conversation": msg_count > 0,
        "message_count": msg_count,
        "session_id": pub_sid,
        "expires_at": iso_utc(gs.expires_at),
        "converted": gs.converted_user_id is not None,
        "guest_max_sessions_per_day": max_sessions_day,
        "guest_session_ttl_hours": ttl_hours,
    }


@router.post("/session")
def init_guest_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    gs, created = get_or_create_guest_session(request, response, db, enforce_daily_cap=True)
    return {
        "success": True,
        "created": created,
        "guest": build_guest_status(gs, db, is_registered=False),
    }


@router.get("/status")
def guest_status(
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    gs = get_active_guest_session(request, db)
    # Note: Even when a registered user JUST logged in, show whether a transferable guest conversation exists!
    transferable = False
    if gs and gs.converted_user_id is None and gs.session_pk:
        ss = db.get(SymptomSession, gs.session_pk)
        if ss and ss.deleted_at is None and ss.user_id is None and len(json.loads(ss.messages_json or "[]")) > 0:
            transferable = True
    payload = build_guest_status(gs, db, is_registered=user is not None)
    payload["transferable_after_login"] = transferable
    return {"success": True, "guest": payload}


@router.get("/conversation")
def guest_conversation(request: Request, db: Session = Depends(get_db)):
    gs = get_active_guest_session(request, db)
    if not gs or not gs.session_pk:
        return {"success": True, "session_id": None, "messages": [], "guest": build_guest_status(gs, db)}
    ss = db.get(SymptomSession, gs.session_pk)
    if not ss or ss.deleted_at is not None or ss.user_id is not None:
        return {"success": True, "session_id": None, "messages": [], "guest": build_guest_status(gs, db)}
    return {
        "success": True,
        "session_id": ss.session_id,
        "title": ss.title,
        "language": ss.language,
        "messages": json.loads(ss.messages_json or "[]"),
        "guest": build_guest_status(gs, db),
    }


@router.post("/transfer")
def transfer_guest_conversation(
    payload: TransferRequest,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Explicitly consent-gated transfer of temporary guest chat into authenticated user account."""
    if not payload.consent_transfer:
        raise HTTPException(
            status_code=400,
            detail="Explicit permission is required before transferring a guest conversation to your account.",
        )
    gs = get_active_guest_session(request, db)
    if not gs or not gs.session_pk:
        raise HTTPException(status_code=404, detail="No active guest conversation found to transfer.")
    if gs.converted_user_id is not None and gs.converted_user_id != user.id:
        raise HTTPException(status_code=403, detail="This guest conversation is no longer transferable.")

    ss = db.get(SymptomSession, gs.session_pk)
    if not ss or ss.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Temporary guest conversation has expired or was deleted.")
    if ss.user_id is not None and ss.user_id != user.id:
        raise HTTPException(status_code=403, detail="Conversation already belongs to another user.")

    ss.user_id = user.id
    db.query(SymptomRecord).filter_by(session_pk=ss.id, user_id=None).update({"user_id": user.id})
    db.query(Assessment).filter_by(session_pk=ss.id, user_id=None).update({"user_id": user.id})
    gs.converted_user_id = user.id
    gs.expires_at = utcnow()
    db.add(GuestUsage(guest_session_id=gs.id, event_type="converted", language=ss.language))
    db.commit()
    clear_guest_cookie(response)
    log_auth_event(
        db,
        event_type="guest.conversation_transferred",
        identifier=user.email or user.phone_number or "",
        success=True,
        reason="user_consented",
        user_id=user.id,
    )
    return {
        "success": True,
        "session_id": ss.session_id,
        "title": ss.title,
        "message": "Your guest conversation has been saved to your account.",
    }


@router.delete("/session")
def end_guest_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    gs = get_active_guest_session(request, db)
    if gs:
        gs.expires_at = utcnow()
        db.commit()
    clear_guest_cookie(response)
    return {"success": True, "message": "Temporary guest session cleared."}
