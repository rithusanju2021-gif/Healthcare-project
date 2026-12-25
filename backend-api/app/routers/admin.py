"""Super Admin portal APIs: separate login, users, guests, settings, monitoring, KB, languages & logs.

STRICT PRIVACY:
- Never exposes passwords, OTP codes, session tokens, or private conversation text in general monitoring.
- Separate /api/admin/login strictly rejects non-super_admin accounts (403).
"""

from __future__ import annotations

import json
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import (
    AdminSetting,
    Appointment,
    Assessment,
    AuditLog,
    AuthenticationAuditLog,
    Disease,
    DoctorProfile,
    GuestSession,
    GuestUsage,
    HospitalProfile,
    Language,
    MedicalReference,
    Notification,
    Specialty,
    Symptom,
    SymptomSession,
    User,
    UserFeedback,
    UserRole,
    VerificationRequest,
    iso_utc,
    mask_email,
    mask_phone,
    utcnow,
)
from app.security import (
    check_login_lockout,
    client_ip,
    hash_token,
    issue_access_token,
    log_auth_event,
    rate_limiter,
    record_audit,
    record_login_attempt,
    require_roles,
    set_session_cookie,
    verify_password,
)
from app.services.i18n import LANGUAGES

router = APIRouter(prefix="/api/admin", tags=["admin"])

SETTING_BOUNDS: dict[str, tuple[int, int]] = {
    "guest_max_messages": (1, 200),
    "guest_max_sessions_per_day": (1, 50),
    "guest_session_ttl_hours": (1, 168),
    "registered_daily_chat_limit": (10, 5000),
}


class AdminLoginRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class ReviewRequest(BaseModel):
    decision: str
    review_note: str = Field(default="", max_length=500)


class UserStatusRequest(BaseModel):
    is_active: bool


class UserRoleRequest(BaseModel):
    role: str


class SettingUpdateRequest(BaseModel):
    value: int


class LanguageToggleRequest(BaseModel):
    enabled: bool


@router.post("/login")
def admin_login(payload: AdminLoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    """Dedicated Super Admin login — strictly rejects non-admin accounts."""
    ip = client_ip(request)
    rate_limiter.check(f"admin_auth:{ip}", get_settings().rate_limit_auth_per_min)
    ident = payload.identifier.strip()
    norm = ident.lower() if "@" in ident else ident
    ident_hash = hash_token(f"admin:{norm}")
    check_login_lockout(db, ident_hash)

    user = (
        db.query(User).filter(User.email == norm, User.deleted_at.is_(None)).first()
        if "@" in ident
        else db.query(User).filter(User.phone_number == ident, User.deleted_at.is_(None)).first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        record_login_attempt(db, ident_hash, ip, False)
        log_auth_event(db, event_type="admin_login_failed", identifier=norm, success=False, reason="invalid_credentials", ip_address=ip)
        raise HTTPException(status_code=401, detail="Invalid administrator credentials.")
    if user.role != "super_admin":
        log_auth_event(db, event_type="admin_login_denied", identifier=norm, success=False, reason="insufficient_role", ip_address=ip, user_id=user.id)
        raise HTTPException(status_code=403, detail="Administrator privileges required.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Administrator account is disabled.")

    record_login_attempt(db, ident_hash, ip, True)
    user.last_active_at = utcnow()
    db.commit()
    token = issue_access_token(db, user, ip)
    set_session_cookie(response, token)
    log_auth_event(db, event_type="admin_login", identifier=norm, success=True, ip_address=ip, user_id=user.id)
    record_audit(db, action="admin.login", actor=user, entity_type="user", entity_id=user.id, ip_address=ip)
    return {"success": True, "access_token": token, "token_type": "bearer", "user": user.to_public_dict()}


@router.get("/users")
def list_users(
    q: str = Query(default="", max_length=120),
    role: str = Query(default="", max_length=24),
    admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    query = db.query(User).filter(User.deleted_at.is_(None))
    if role.strip() in {"patient", "hospital", "doctor", "super_admin"}:
        query = query.filter(User.role == role.strip())
    rows = query.order_by(User.created_at.desc()).limit(250).all()
    needle = q.strip().lower()
    out = []
    for u in rows:
        if needle:
            hay = f"{u.full_name} {u.email or ''} {u.phone_number or ''} {u.role}".lower()
            if needle not in hay:
                continue
        d = u.to_public_dict(mask=True)
        d["last_active_at"] = iso_utc(u.last_active_at)
        out.append(d)
    record_audit(db, action="admin.viewed_users", actor=admin, entity_type="users")
    return {"success": True, "count": len(out), "users": out}


@router.put("/users/{user_id}/status")
def set_user_status(
    user_id: int,
    payload: UserStatusRequest,
    admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    if user_id == admin.id and not payload.is_active:
        raise HTTPException(status_code=400, detail="Super admins cannot disable their own account.")
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=404, detail="User not found.")
    u.is_active = payload.is_active
    db.commit()
    record_audit(db, action="admin.user_status_updated", actor=admin, entity_type="user", entity_id=u.id, details={"is_active": payload.is_active})
    return {"success": True, "user": u.to_public_dict(mask=True)}


@router.put("/users/{user_id}/role")
def set_user_role(
    user_id: int,
    payload: UserRoleRequest,
    admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    if payload.role not in {"patient", "hospital", "doctor", "super_admin"}:
        raise HTTPException(status_code=400, detail="Invalid role.")
    if user_id == admin.id and payload.role != "super_admin":
        raise HTTPException(status_code=400, detail="Super admins cannot demote their own account.")
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=404, detail="User not found.")
    old = u.role
    u.role = payload.role
    if not db.query(UserRole).filter_by(user_id=u.id, role=payload.role).first():
        db.add(UserRole(user_id=u.id, role=payload.role))
    db.commit()
    record_audit(db, action="admin.user_role_updated", actor=admin, entity_type="user", entity_id=u.id, details={"from": old, "to": payload.role})
    return {"success": True, "user": u.to_public_dict(mask=True)}


@router.get("/settings")
def list_settings(admin: User = Depends(require_roles("super_admin")), db: Session = Depends(get_db)):
    rows = db.query(AdminSetting).order_by(AdminSetting.key.asc()).all()
    out = []
    for r in rows:
        lo, hi = SETTING_BOUNDS.get(r.key, (0, 100000))
        out.append({
            "key": r.key,
            "value": json.loads(r.value_json),
            "description": r.description,
            "min": lo,
            "max": hi,
            "updated_at": iso_utc(r.updated_at),
        })
    return {"success": True, "settings": out}


@router.put("/settings/{key}")
def update_setting(
    key: str,
    payload: SettingUpdateRequest,
    admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    if key not in SETTING_BOUNDS:
        raise HTTPException(status_code=404, detail="Unknown configurable setting key.")
    lo, hi = SETTING_BOUNDS[key]
    if not (lo <= payload.value <= hi):
        raise HTTPException(status_code=400, detail=f"{key} must be between {lo} and {hi}.")
    row = db.query(AdminSetting).filter_by(key=key).first()
    if not row:
        row = AdminSetting(key=key, value_json=json.dumps(payload.value), description=key, updated_by=admin.id)
        db.add(row)
    else:
        row.value_json = json.dumps(payload.value)
        row.updated_by = admin.id
    db.commit()
    record_audit(db, action="admin.setting_updated", actor=admin, entity_type="admin_setting", entity_id=key, details={"value": payload.value})
    return {"success": True, "key": key, "value": payload.value}


@router.get("/guests")
def guest_monitoring(admin: User = Depends(require_roles("super_admin")), db: Session = Depends(get_db)):
    """Anonymized guest usage monitoring — ZERO private conversation text."""
    now = utcnow()
    since_24h = now - timedelta(hours=24)
    total_sessions = db.query(GuestSession).count()
    active_sessions = db.query(GuestSession).filter(GuestSession.expires_at >= now, GuestSession.converted_user_id.is_(None)).count()
    expired_sessions = db.query(GuestSession).filter(GuestSession.expires_at < now).count()
    converted_sessions = db.query(GuestSession).filter(GuestSession.converted_user_id.is_not(None)).count()
    daily_sessions = db.query(GuestSession).filter(GuestSession.created_at >= since_24h).count()

    ev_rows = db.query(GuestUsage.event_type, func.count(GuestUsage.id)).group_by(GuestUsage.event_type).all()
    events = {e: c for e, c in ev_rows}

    total_guest_chats = db.query(func.coalesce(func.sum(GuestSession.messages_used), 0)).scalar() or 0
    total_emergency_bypasses = db.query(func.coalesce(func.sum(GuestSession.emergency_messages_used), 0)).scalar() or 0

    # Abuse alerts: browser hashes that created >= 3 sessions in last 24h (masked prefix only!)
    abuse_rows = (
        db.query(GuestSession.browser_id_hash, func.count(GuestSession.id).label("cnt"))
        .filter(GuestSession.created_at >= since_24h)
        .group_by(GuestSession.browser_id_hash)
        .having(func.count(GuestSession.id) >= 3)
        .limit(20)
        .all()
    )
    abuse_alerts = [{"browser_ref": f"bid_{h[:8]}", "sessions_last_24h": cnt} for h, cnt in abuse_rows]

    recent = db.query(GuestSession).order_by(GuestSession.last_seen_at.desc()).limit(30).all()
    return {
        "success": True,
        "summary": {
            "total_sessions": total_sessions,
            "active_sessions": active_sessions,
            "expired_sessions": expired_sessions,
            "converted_sessions": converted_sessions,
            "sessions_last_24h": daily_sessions,
            "total_guest_messages": int(total_guest_chats),
            "emergency_bypasses": int(total_emergency_bypasses),
            "limit_hits": int(events.get("limit_hit", 0)),
        },
        "events": events,
        "abuse_alerts": abuse_alerts,
        "recent_sessions": [
            {
                "id": g.id,
                "browser_ref": f"bid_{g.browser_id_hash[:8]}",
                "messages_used": g.messages_used,
                "emergency_messages_used": g.emergency_messages_used,
                "converted": g.converted_user_id is not None,
                "last_seen_at": iso_utc(g.last_seen_at),
                "expires_at": iso_utc(g.expires_at),
            }
            for g in recent
        ],
    }


@router.get("/auth-logs")
def auth_logs(admin: User = Depends(require_roles("super_admin")), db: Session = Depends(get_db)):
    rows = db.query(AuthenticationAuditLog).order_by(AuthenticationAuditLog.created_at.desc()).limit(200).all()
    return {
        "success": True,
        "logs": [
            {
                "id": r.id,
                "event_type": r.event_type,
                "identifier_masked": r.identifier_masked,
                "success": r.success,
                "reason": r.reason,
                "ip_address": r.ip_address,
                "created_at": iso_utc(r.created_at),
            }
            for r in rows
        ],
    }


@router.get("/chatbot-monitoring")
def chatbot_monitoring(admin: User = Depends(require_roles("super_admin")), db: Session = Depends(get_db)):
    """Anonymized chatbot quality & safety metrics — ZERO private message content."""
    total_sessions = db.query(SymptomSession).filter(SymptomSession.deleted_at.is_(None)).count()
    guest_sessions = db.query(SymptomSession).filter(SymptomSession.user_id.is_(None), SymptomSession.deleted_at.is_(None)).count()
    emergency_sessions = db.query(SymptomSession).filter(SymptomSession.emergency_triggered.is_(True), SymptomSession.deleted_at.is_(None)).count()

    lang_rows = db.query(SymptomSession.language, func.count(SymptomSession.id)).filter(SymptomSession.deleted_at.is_(None)).group_by(SymptomSession.language).all()
    lang_map = {code: cnt for code, cnt in lang_rows}
    languages_dist = [{"code": l["code"], "name": l["name"], "count": lang_map.get(l["code"], 0)} for l in LANGUAGES]

    eng_rows = db.query(Assessment.engine_used, func.count(Assessment.id)).group_by(Assessment.engine_used).all()
    engines = {e: c for e, c in eng_rows}

    urg_rows = db.query(Assessment.urgency_level, func.count(Assessment.id)).group_by(Assessment.urgency_level).all()
    urgencies = {u: c for u, c in urg_rows}

    avg_rating = db.query(func.avg(UserFeedback.rating)).scalar()
    fb_count = db.query(UserFeedback).count()

    return {
        "success": True,
        "summary": {
            "total_sessions": total_sessions,
            "registered_sessions": max(0, total_sessions - guest_sessions),
            "guest_sessions": guest_sessions,
            "emergency_sessions": emergency_sessions,
            "feedback_count": fb_count,
            "average_rating": round(float(avg_rating), 2) if avg_rating is not None else None,
        },
        "language_distribution": languages_dist,
        "engine_usage": engines,
        "urgency_distribution": urgencies,
    }


@router.get("/hospitals")
def admin_hospitals(admin: User = Depends(require_roles("super_admin")), db: Session = Depends(get_db)):
    rows = db.query(HospitalProfile).filter(HospitalProfile.deleted_at.is_(None)).order_by(HospitalProfile.created_at.desc()).all()
    return {
        "success": True,
        "hospitals": [
            {
                "id": h.id,
                "name": h.name,
                "facility_type": h.facility_type,
                "city": h.city,
                "phone": h.phone,
                "verification_status": h.verification_status,
                "verified_at": iso_utc(h.verified_at),
            }
            for h in rows
        ],
    }


@router.get("/doctors")
def admin_doctors(admin: User = Depends(require_roles("super_admin")), db: Session = Depends(get_db)):
    specs = {s.id: s.name for s in db.query(Specialty).all()}
    rows = db.query(DoctorProfile).filter(DoctorProfile.deleted_at.is_(None)).order_by(DoctorProfile.created_at.desc()).all()
    return {
        "success": True,
        "doctors": [
            {
                "id": d.id,
                "full_name": d.full_name,
                "specialty": specs.get(d.specialty_id, "General"),
                "qualifications": d.qualifications,
                "registration_number": d.registration_number,
                "verification_status": d.verification_status,
                "consultation_fee": d.consultation_fee,
            }
            for d in rows
        ],
    }


@router.get("/appointments")
def admin_appointments(admin: User = Depends(require_roles("super_admin")), db: Session = Depends(get_db)):
    rows = db.query(Appointment).order_by(Appointment.created_at.desc()).limit(100).all()
    out = []
    for a in rows:
        p = db.get(User, a.patient_user_id)
        h = db.get(HospitalProfile, a.hospital_id)
        d = db.get(DoctorProfile, a.doctor_id)
        out.append({
            "id": a.id,
            "booking_ref": a.booking_ref,
            "patient_contact": mask_email(p.email) or mask_phone(p.phone_number) if p else "masked",
            "hospital": h.name if h else "—",
            "doctor": d.full_name if d else "—",
            "status": a.status,
            "created_at": iso_utc(a.created_at),
        })
    return {"success": True, "appointments": out}


@router.get("/knowledge-base")
def admin_knowledge_base(admin: User = Depends(require_roles("super_admin")), db: Session = Depends(get_db)):
    diseases = db.query(Disease).order_by(Disease.name.asc()).all()
    refs = db.query(MedicalReference).order_by(MedicalReference.name.asc()).all()
    symptoms_cnt = db.query(Symptom).count()
    specialties_cnt = db.query(Specialty).count()
    return {
        "success": True,
        "counts": {
            "diseases": len(diseases),
            "symptoms": symptoms_cnt,
            "specialties": specialties_cnt,
            "references": len(refs),
        },
        "diseases": [{"id": d.id, "slug": d.slug, "name": d.name, "category": d.category, "reviewed_date": d.reviewed_date} for d in diseases],
        "references": [{"id": r.id, "name": r.name, "url": r.url, "reviewed_date": r.reviewed_date} for r in refs],
    }


@router.get("/languages")
def admin_languages(admin: User = Depends(require_roles("super_admin")), db: Session = Depends(get_db)):
    rows = db.query(Language).order_by(Language.id.asc()).all()
    return {
        "success": True,
        "languages": [
            {"code": l.code, "name": l.name, "native_name": l.native_name, "speech_code": l.speech_code, "enabled": l.enabled}
            for l in rows
        ],
    }


@router.put("/languages/{code}")
def toggle_language(
    code: str,
    payload: LanguageToggleRequest,
    admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    lrow = db.query(Language).filter_by(code=code.strip().lower()).first()
    if not lrow:
        raise HTTPException(status_code=404, detail="Language not found.")
    if lrow.code == "en" and not payload.enabled:
        raise HTTPException(status_code=400, detail="English fallback language cannot be disabled.")
    lrow.enabled = bool(payload.enabled)
    db.commit()
    record_audit(db, action="admin.language_toggled", actor=admin, entity_type="language", entity_id=lrow.code, details={"enabled": lrow.enabled})
    return {"success": True, "code": lrow.code, "enabled": lrow.enabled}


@router.get("/verifications")
def list_verifications(admin: User = Depends(require_roles("super_admin")), db: Session = Depends(get_db)):
    rows = db.query(VerificationRequest).order_by(VerificationRequest.created_at.desc()).all()
    return {
        "success": True,
        "requests": [
            {
                "id": r.id,
                "entity_type": r.entity_type,
                "entity_id": r.entity_id,
                "status": r.status,
                "review_note": r.review_note,
                "created_at": iso_utc(r.created_at),
                "reviewed_at": iso_utc(r.reviewed_at),
            }
            for r in rows
        ],
    }


@router.post("/verifications/{req_id}/review")
def review_verification(
    req_id: int,
    payload: ReviewRequest,
    admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    if payload.decision not in {"approved", "rejected"}:
        raise HTTPException(status_code=400, detail="decision must be approved or rejected.")
    vr = db.get(VerificationRequest, req_id)
    if not vr:
        raise HTTPException(status_code=404, detail="Verification request not found.")
    vr.status = payload.decision
    vr.review_note = payload.review_note.strip()
    vr.reviewer_user_id = admin.id
    vr.reviewed_at = utcnow()
    new_state = "verified" if payload.decision == "approved" else "rejected"
    if vr.entity_type == "hospital":
        h = db.get(HospitalProfile, vr.entity_id)
        if h:
            h.verification_status = new_state
            h.verified_at = utcnow() if new_state == "verified" else None
            db.add(Notification(user_id=h.owner_user_id, kind="verification", title=f"Hospital {new_state.title()}", body=payload.review_note or f"Status updated to {new_state}."))
    elif vr.entity_type == "doctor":
        d = db.get(DoctorProfile, vr.entity_id)
        if d:
            d.verification_status = new_state
            d.verified_at = utcnow() if new_state == "verified" else None
            db.add(Notification(user_id=d.user_id, kind="verification", title=f"Doctor Profile {new_state.title()}", body=payload.review_note or f"Status updated to {new_state}."))
    db.commit()
    record_audit(db, action=f"admin.verification_{payload.decision}", actor=admin, entity_type=vr.entity_type, entity_id=vr.entity_id)
    return {"success": True, "verification_status": new_state}


@router.get("/audit-logs")
def audit_logs(admin: User = Depends(require_roles("super_admin")), db: Session = Depends(get_db)):
    rows = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(200).all()
    return {
        "success": True,
        "logs": [
            {
                "id": l.id,
                "actor_role": l.actor_role,
                "action": l.action,
                "entity_type": l.entity_type,
                "entity_id": l.entity_id,
                "details": json.loads(l.details_json or "{}"),
                "created_at": iso_utc(l.created_at),
            }
            for l in rows
        ],
    }


@router.get("/feedback")
def list_feedback(admin: User = Depends(require_roles("super_admin")), db: Session = Depends(get_db)):
    rows = db.query(UserFeedback).order_by(UserFeedback.created_at.desc()).limit(100).all()
    return {
        "success": True,
        "feedback": [
            {"id": f.id, "rating": f.rating, "comment": f.comment, "language": f.language, "created_at": iso_utc(f.created_at)}
            for f in rows
        ],
    }
