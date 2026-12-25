"""In-app notifications router (owner-isolated)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Notification, User, iso_utc
from app.security import get_current_user

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("")
def list_notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Notification).filter_by(user_id=user.id).order_by(Notification.created_at.desc()).limit(50).all()
    return {
        "success": True,
        "unread_count": sum(1 for r in rows if not r.is_read),
        "notifications": [
            {"id": r.id, "kind": r.kind, "title": r.title, "body": r.body, "is_read": r.is_read, "created_at": iso_utc(r.created_at)}
            for r in rows
        ],
    }


@router.patch("/{notif_id}/read")
def mark_read(notif_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.query(Notification).filter_by(id=notif_id, user_id=user.id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    db.commit()
    return {"success": True}
