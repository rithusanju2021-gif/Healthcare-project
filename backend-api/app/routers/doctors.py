"""Verified doctor directory & Doctor Portal management router."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Appointment,
    DoctorProfile,
    HospitalDoctor,
    HospitalProfile,
    Specialty,
    User,
    VerificationRequest,
    iso_utc,
)
from app.security import record_audit, require_roles

router = APIRouter(prefix="/api/doctors", tags=["doctors"])


def _serialize_doc(doc: DoctorProfile, db: Session) -> dict:
    sp = db.get(Specialty, doc.specialty_id) if doc.specialty_id else None
    affs = db.query(HospitalDoctor).filter_by(doctor_id=doc.id, active=True).all()
    hosp_names = []
    for a in affs:
        h = db.get(HospitalProfile, a.hospital_id)
        if h and h.verification_status == "verified":
            hosp_names.append({"id": h.id, "name": h.name, "city": h.city, "facility_type": h.facility_type})
    return {
        "id": doc.id,
        "full_name": doc.full_name,
        "photo_url": doc.photo_url,
        "qualifications": doc.qualifications,
        "license_number": doc.license_number,
        "specialty_id": doc.specialty_id,
        "specialty": sp.name if sp else "",
        "specialty_slug": sp.slug if sp else "",
        "experience_years": doc.experience_years,
        "consultation_fee": doc.consultation_fee,
        "consultation_mode": doc.consultation_mode,
        "bio": doc.bio,
        "verification_status": doc.verification_status,
        "verified_at": iso_utc(doc.verified_at),
        "hospitals": hosp_names,
    }


@router.get("")
def list_verified_doctors(specialty: str = Query(default=""), q: str = Query(default=""), db: Session = Depends(get_db)):
    """Return ONLY super-admin verified doctor profiles (zero fabricated doctors)."""
    rows = (
        db.query(DoctorProfile)
        .filter(DoctorProfile.verification_status == "verified", DoctorProfile.deleted_at.is_(None))
        .all()
    )
    out = []
    for doc in rows:
        item = _serialize_doc(doc, db)
        if specialty and specialty.lower() not in f"{item['specialty']} {item['specialty_slug']}".lower():
            continue
        if q and q.lower() not in f"{item['full_name']} {item['qualifications']} {item['specialty']}".lower():
            continue
        out.append(item)
    return {"success": True, "count": len(out), "doctors": out}


class DoctorProfileUpdate(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    qualifications: str = ""
    license_number: str = ""
    specialty_id: int | None = None
    experience_years: int = Field(default=0, ge=0, le=70)
    consultation_fee: float | None = Field(default=None, ge=0)
    consultation_mode: str = "in_person"
    bio: str = ""


@router.get("/portal/me")
def my_doctor_profile(user: User = Depends(require_roles("doctor")), db: Session = Depends(get_db)):
    doc = db.query(DoctorProfile).filter_by(user_id=user.id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Doctor profile not found.")
    return {"success": True, "doctor": _serialize_doc(doc, db)}


@router.put("/portal/me")
def update_my_doctor(payload: DoctorProfileUpdate, user: User = Depends(require_roles("doctor")), db: Session = Depends(get_db)):
    if payload.consultation_mode not in {"in_person", "video", "both"}:
        raise HTTPException(status_code=400, detail="consultation_mode must be in_person, video, or both.")
    doc = db.query(DoctorProfile).filter_by(user_id=user.id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Doctor profile not found.")
    doc.full_name = payload.full_name.strip()
    doc.qualifications = payload.qualifications.strip()
    doc.license_number = payload.license_number.strip()
    doc.specialty_id = payload.specialty_id
    doc.experience_years = payload.experience_years
    doc.consultation_fee = payload.consultation_fee
    doc.consultation_mode = payload.consultation_mode
    doc.bio = payload.bio.strip()
    db.commit()
    record_audit(db, action="doctor.profile_updated", actor=user, entity_type="doctor", entity_id=doc.id)
    return {"success": True, "doctor": _serialize_doc(doc, db)}


@router.post("/portal/verification-request", status_code=201)
def request_doctor_verification(user: User = Depends(require_roles("doctor")), db: Session = Depends(get_db)):
    doc = db.query(DoctorProfile).filter_by(user_id=user.id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Doctor profile not found.")
    vr = VerificationRequest(entity_type="doctor", entity_id=doc.id, submitted_by_user_id=user.id, status="pending")
    db.add(vr)
    db.commit()
    return {"success": True, "verification_request_id": vr.id, "status": "pending"}


@router.get("/portal/appointments")
def doctor_appointments(user: User = Depends(require_roles("doctor")), db: Session = Depends(get_db)):
    doc = db.query(DoctorProfile).filter_by(user_id=user.id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Doctor profile not found.")
    rows = db.query(Appointment).filter_by(doctor_id=doc.id).order_by(Appointment.created_at.desc()).all()
    return {
        "success": True,
        "appointments": [
            {
                "id": a.id,
                "booking_ref": a.booking_ref,
                "slot_id": a.slot_id,
                "status": a.status,
                "reason_for_visit": a.reason_for_visit,
                "symptom_summary": json.loads(a.symptom_summary_json or "{}"),
                "consultation_notes": a.consultation_notes,
                "created_at": iso_utc(a.created_at),
            }
            for a in rows
        ],
    }
