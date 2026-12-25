"""Anonymized Super Admin Analytics API (zero PHI / private conversation leaks)."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Appointment,
    Assessment,
    DoctorProfile,
    GuestSession,
    HospitalProfile,
    Specialty,
    SymptomSession,
    User,
    utcnow,
)
from app.security import require_roles
from app.services.i18n import LANGUAGES

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/overview")
def overview(admin: User = Depends(require_roles("super_admin")), db: Session = Depends(get_db)):
    now = utcnow()
    active_cutoff = now - timedelta(days=7)
    total_patients = db.query(User).filter(User.role == "patient", User.deleted_at.is_(None)).count()
    active_users = db.query(User).filter(User.deleted_at.is_(None), User.last_active_at >= active_cutoff).count()
    total_hospitals = db.query(HospitalProfile).filter(HospitalProfile.deleted_at.is_(None)).count()
    verified_hospitals = db.query(HospitalProfile).filter(HospitalProfile.verification_status == "verified", HospitalProfile.deleted_at.is_(None)).count()
    verified_doctors = db.query(DoctorProfile).filter(DoctorProfile.verification_status == "verified", DoctorProfile.deleted_at.is_(None)).count()
    total_appointments = db.query(Appointment).count()
    pending_appointments = db.query(Appointment).filter(Appointment.status == "pending").count()
    total_sessions = db.query(SymptomSession).filter(SymptomSession.deleted_at.is_(None)).count()
    guest_sessions_total = db.query(GuestSession).count()
    guest_sessions_active = db.query(GuestSession).filter(GuestSession.expires_at >= now, GuestSession.converted_user_id.is_(None)).count()
    emergency_assessments = db.query(Assessment).filter(Assessment.emergency.is_(True)).count()

    appt_dist_rows = db.query(Appointment.status, func.count(Appointment.id)).group_by(Appointment.status).all()
    appt_distribution = {status: count for status, count in appt_dist_rows}

    lang_rows = db.query(SymptomSession.language, func.count(SymptomSession.id)).group_by(SymptomSession.language).all()
    lang_map = {code: cnt for code, cnt in lang_rows}
    language_usage = [{"code": l["code"], "name": l["name"], "count": lang_map.get(l["code"], 0)} for l in LANGUAGES]

    engine_rows = db.query(Assessment.engine_used, func.count(Assessment.id)).group_by(Assessment.engine_used).all()
    engine_usage = {eng: cnt for eng, cnt in engine_rows}

    spec_rows = (
        db.query(Specialty.name, func.count(DoctorProfile.id))
        .join(DoctorProfile, DoctorProfile.specialty_id == Specialty.id)
        .filter(DoctorProfile.verification_status == "verified")
        .group_by(Specialty.name)
        .all()
    )
    popular_specialties = [{"specialty": name, "verified_doctors": cnt} for name, cnt in spec_rows]

    return {
        "success": True,
        "kpis": {
            "total_patients": total_patients,
            "active_users": active_users,
            "registered_hospitals": total_hospitals,
            "verified_hospitals": verified_hospitals,
            "verified_doctors": verified_doctors,
            "total_appointments": total_appointments,
            "pending_appointments": pending_appointments,
            "total_chat_sessions": total_sessions,
            "guest_sessions_total": guest_sessions_total,
            "guest_sessions_active": guest_sessions_active,
            "emergency_assessments": emergency_assessments,
            "backend_status": "online",
        },
        "appointment_status_distribution": appt_distribution,
        "language_usage": language_usage,
        "engine_usage": engine_usage,
        "popular_specialties": popular_specialties,
    }
