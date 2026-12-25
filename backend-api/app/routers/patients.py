"""Patient portal APIs: profile, symptom history, assessments & health reminders."""

from __future__ import annotations

import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Assessment,
    HealthReminder,
    PatientProfile,
    SavedHospital,
    SymptomRecord,
    User,
    iso_utc,
)
from app.security import get_current_user, require_roles
from app.services.i18n import LANGUAGE_CODES

router = APIRouter(prefix="/api/patients", tags=["patients"])


class PatientProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=140)
    preferred_language: str | None = None
    age_group: str | None = None
    city: str | None = None
    pincode: str | None = None
    allergies: list[str] | None = None
    chronic_conditions: list[str] | None = None
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None


class ReminderCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    notes: str = Field(default="", max_length=500)
    scheduled_at: datetime
    recurrence: str = Field(default="once")


@router.get("/profile")
def get_profile(user: User = Depends(require_roles("patient", "super_admin")), db: Session = Depends(get_db)):
    prof = db.query(PatientProfile).filter_by(user_id=user.id).first()
    if not prof:
        prof = PatientProfile(user_id=user.id)
        db.add(prof)
        db.commit()
    return {
        "success": True,
        "user": user.to_public_dict(),
        "profile": {
            "age_group": prof.age_group,
            "city": prof.city,
            "pincode": prof.pincode,
            "allergies": json.loads(prof.allergies_json or "[]"),
            "chronic_conditions": json.loads(prof.chronic_conditions_json or "[]"),
            "emergency_contact_name": prof.emergency_contact_name,
            "emergency_contact_phone": prof.emergency_contact_phone,
        },
    }


@router.put("/profile")
def update_profile(
    payload: PatientProfileUpdate,
    user: User = Depends(require_roles("patient", "super_admin")),
    db: Session = Depends(get_db),
):
    prof = db.query(PatientProfile).filter_by(user_id=user.id).first()
    if not prof:
        prof = PatientProfile(user_id=user.id)
        db.add(prof)
    if payload.full_name:
        user.full_name = payload.full_name.strip()
    if payload.preferred_language:
        if payload.preferred_language not in LANGUAGE_CODES:
            raise HTTPException(status_code=400, detail="Unsupported language code.")
        user.preferred_language = payload.preferred_language
    if payload.age_group is not None:
        prof.age_group = payload.age_group
    if payload.city is not None:
        prof.city = payload.city.strip()
    if payload.pincode is not None:
        prof.pincode = payload.pincode.strip()
    if payload.allergies is not None:
        prof.allergies_json = json.dumps(payload.allergies, ensure_ascii=False)
    if payload.chronic_conditions is not None:
        prof.chronic_conditions_json = json.dumps(payload.chronic_conditions, ensure_ascii=False)
    if payload.emergency_contact_name is not None:
        prof.emergency_contact_name = payload.emergency_contact_name.strip()
    if payload.emergency_contact_phone is not None:
        prof.emergency_contact_phone = payload.emergency_contact_phone.strip()
    db.commit()
    return {"success": True, "user": user.to_public_dict()}


@router.get("/symptoms")
def list_symptom_history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(SymptomRecord).filter_by(user_id=user.id).order_by(SymptomRecord.created_at.desc()).limit(50).all()
    return {
        "success": True,
        "records": [
            {"id": r.id, "language": r.language, "extracted": json.loads(r.extracted_json or "{}"), "created_at": iso_utc(r.created_at)}
            for r in rows
        ],
    }


@router.get("/assessments")
def list_assessments(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Assessment).filter_by(user_id=user.id).order_by(Assessment.created_at.desc()).limit(50).all()
    return {
        "success": True,
        "assessments": [
            {
                "id": a.id,
                "urgency_level": a.urgency_level,
                "emergency": a.emergency,
                "is_diagnosis": False,
                "engine_used": a.engine_used,
                "result": json.loads(a.result_json or "{}"),
                "created_at": iso_utc(a.created_at),
            }
            for a in rows
        ],
    }


@router.get("/reminders")
def list_reminders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(HealthReminder).filter_by(user_id=user.id).order_by(HealthReminder.scheduled_at.asc()).all()
    return {
        "success": True,
        "reminders": [
            {"id": r.id, "title": r.title, "notes": r.notes, "scheduled_at": iso_utc(r.scheduled_at), "recurrence": r.recurrence, "completed": r.completed}
            for r in rows
        ],
    }


@router.post("/reminders", status_code=201)
def create_reminder(payload: ReminderCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if payload.recurrence not in {"once", "daily", "weekly"}:
        raise HTTPException(status_code=400, detail="Recurrence must be once, daily, or weekly.")
    rm = HealthReminder(
        user_id=user.id,
        title=payload.title.strip(),
        notes=payload.notes.strip(),
        scheduled_at=payload.scheduled_at,
        recurrence=payload.recurrence,
    )
    db.add(rm)
    db.commit()
    return {"success": True, "id": rm.id, "title": rm.title}


@router.patch("/reminders/{reminder_id}/complete")
def toggle_reminder(reminder_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rm = db.query(HealthReminder).filter_by(id=reminder_id, user_id=user.id).first()
    if not rm:
        raise HTTPException(status_code=404, detail="Reminder not found.")
    rm.completed = not rm.completed
    db.commit()
    return {"success": True, "id": rm.id, "completed": rm.completed}


class SaveHospitalRequest(BaseModel):
    hospital_name: str = Field(min_length=2, max_length=220)
    facility_type: str = Field(default="unknown", max_length=24)
    address: str = Field(default="", max_length=500)
    phone: str = Field(default="", max_length=64)
    directions_url: str = Field(default="", max_length=400)


@router.get("/saved-hospitals")
def list_saved_hospitals(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(SavedHospital).filter_by(user_id=user.id).order_by(SavedHospital.created_at.desc()).all()
    return {
        "success": True,
        "hospitals": [
            {
                "id": h.id,
                "hospital_name": h.hospital_name,
                "facility_type": h.facility_type,
                "address": h.address,
                "phone": h.phone,
                "directions_url": h.directions_url,
                "created_at": iso_utc(h.created_at),
            }
            for h in rows
        ],
    }


@router.post("/saved-hospitals", status_code=201)
def save_hospital(payload: SaveHospitalRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    exists = db.query(SavedHospital).filter_by(user_id=user.id, hospital_name=payload.hospital_name.strip()).first()
    if exists:
        return {"success": True, "id": exists.id, "hospital_name": exists.hospital_name, "already_saved": True}
    row = SavedHospital(
        user_id=user.id,
        hospital_name=payload.hospital_name.strip(),
        facility_type=(payload.facility_type or "unknown")[:24],
        address=payload.address.strip(),
        phone=payload.phone.strip(),
        directions_url=payload.directions_url.strip(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "id": row.id, "hospital_name": row.hospital_name}


@router.delete("/saved-hospitals/{hospital_id}")
def remove_saved_hospital(hospital_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.query(SavedHospital).filter_by(id=hospital_id, user_id=user.id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Saved hospital not found.")
    db.delete(row)
    db.commit()
    return {"success": True}
