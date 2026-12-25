"""Transactional Online Appointment Booking router (anti-double-booking!).

Booking statuses: pending -> confirmed | rejected | cancelled | completed.
NEVER displays a booking as confirmed until hospital/authorized system confirms it.
"""

from __future__ import annotations

import json
import secrets

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Appointment,
    AppointmentSlot,
    DoctorProfile,
    HospitalProfile,
    Notification,
    User,
    iso_utc,
)
from app.security import get_current_user, record_audit, require_roles

router = APIRouter(prefix="/api/appointments", tags=["appointments"])


class BookAppointmentRequest(BaseModel):
    slot_id: int
    reason_for_visit: str = Field(default="", max_length=600)
    symptom_summary: dict = Field(default_factory=dict)


class StatusUpdateRequest(BaseModel):
    status: str  # confirmed | rejected | completed
    status_reason: str = Field(default="", max_length=300)


class RescheduleRequest(BaseModel):
    new_slot_id: int


class NotesRequest(BaseModel):
    consultation_notes: str = Field(max_length=2000)


def _serialize_appt(a: Appointment, db: Session) -> dict:
    slot = db.get(AppointmentSlot, a.slot_id)
    h = db.get(HospitalProfile, a.hospital_id)
    d = db.get(DoctorProfile, a.doctor_id)
    return {
        "id": a.id,
        "booking_ref": a.booking_ref,
        "slot_id": a.slot_id,
        "starts_at": iso_utc(slot.starts_at) if slot else None,
        "ends_at": iso_utc(slot.ends_at) if slot else None,
        "hospital": {"id": h.id, "name": h.name, "city": h.city} if h else None,
        "doctor": {"id": d.id, "full_name": d.full_name} if d else None,
        "status": a.status,
        "reason_for_visit": a.reason_for_visit,
        "status_reason": a.status_reason,
        "consultation_notes": a.consultation_notes,
        "created_at": iso_utc(a.created_at),
    }


def _reserve_slot_atomically(db: Session, slot_id: int) -> AppointmentSlot:
    """Atomically claim an available slot (prevents race-condition double bookings on PG & SQLite)."""
    slot = db.get(AppointmentSlot, slot_id)
    if not slot:
        raise HTTPException(status_code=404, detail="Appointment slot not found.")
    res = db.execute(
        update(AppointmentSlot)
        .where(AppointmentSlot.id == slot_id, AppointmentSlot.status == "available")
        .values(status="reserved")
    )
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="This appointment slot is no longer available.")
    db.refresh(slot)
    return slot


@router.post("", status_code=201)
def book_appointment(
    payload: BookAppointmentRequest,
    user: User = Depends(require_roles("patient", "super_admin")),
    db: Session = Depends(get_db),
):
    slot = _reserve_slot_atomically(db, payload.slot_id)
    # Require verified hospital & verified doctor before accepting bookings!
    h = db.get(HospitalProfile, slot.hospital_id)
    d = db.get(DoctorProfile, slot.doctor_id)
    if not h or h.verification_status != "verified" or not d or d.verification_status != "verified":
        db.rollback()
        raise HTTPException(status_code=400, detail="Bookings are only permitted for verified hospitals and doctors.")

    booking_ref = f"ARG-{secrets.token_hex(4).upper()}"
    appt = Appointment(
        booking_ref=booking_ref,
        slot_id=slot.id,
        patient_user_id=user.id,
        hospital_id=slot.hospital_id,
        doctor_id=slot.doctor_id,
        status="pending",  # NEVER auto-confirmed!
        reason_for_visit=payload.reason_for_visit.strip(),
        symptom_summary_json=json.dumps(payload.symptom_summary or {}, ensure_ascii=False),
    )
    db.add(appt)
    db.add(Notification(user_id=user.id, kind="appointment", title="Appointment Request Submitted", body=f"Reference {booking_ref} is pending hospital confirmation."))
    db.commit()
    record_audit(db, action="appointment.requested", actor=user, entity_type="appointment", entity_id=appt.id, details={"booking_ref": booking_ref})
    return {"success": True, "appointment": _serialize_appt(appt, db)}


@router.get("/mine")
def my_appointments(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "hospital":
        h = db.query(HospitalProfile).filter_by(owner_user_id=user.id).first()
        rows = db.query(Appointment).filter_by(hospital_id=h.id).order_by(Appointment.created_at.desc()).all() if h else []
    elif user.role == "doctor":
        d = db.query(DoctorProfile).filter_by(user_id=user.id).first()
        rows = db.query(Appointment).filter_by(doctor_id=d.id).order_by(Appointment.created_at.desc()).all() if d else []
    else:
        rows = db.query(Appointment).filter_by(patient_user_id=user.id).order_by(Appointment.created_at.desc()).all()
    return {"success": True, "appointments": [_serialize_appt(a, db) for a in rows]}


@router.patch("/{appointment_id}/status")
def update_status(
    appointment_id: int,
    payload: StatusUpdateRequest,
    user: User = Depends(require_roles("hospital", "doctor", "super_admin")),
    db: Session = Depends(get_db),
):
    if payload.status not in {"confirmed", "rejected", "completed"}:
        raise HTTPException(status_code=400, detail="Status must be confirmed, rejected, or completed.")
    a = db.get(Appointment, appointment_id)
    if not a:
        raise HTTPException(status_code=404, detail="Appointment not found.")

    if user.role == "hospital":
        h = db.query(HospitalProfile).filter_by(owner_user_id=user.id).first()
        if not h or h.id != a.hospital_id:
            raise HTTPException(status_code=403, detail="Unauthorized hospital.")
    if user.role == "doctor":
        d = db.query(DoctorProfile).filter_by(user_id=user.id).first()
        if not d or d.id != a.doctor_id:
            raise HTTPException(status_code=403, detail="Unauthorized doctor.")

    a.status = payload.status
    a.status_reason = payload.status_reason.strip()
    slot = db.get(AppointmentSlot, a.slot_id)
    if slot:
        slot.status = "booked" if payload.status in {"confirmed", "completed"} else "available"
    db.add(Notification(user_id=a.patient_user_id, kind="appointment", title=f"Appointment {payload.status.title()}", body=f"Booking {a.booking_ref} is now {payload.status}."))
    db.commit()
    record_audit(db, action=f"appointment.{payload.status}", actor=user, entity_type="appointment", entity_id=a.id)
    return {"success": True, "appointment": _serialize_appt(a, db)}


@router.post("/{appointment_id}/cancel")
def cancel_appointment(appointment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = db.get(Appointment, appointment_id)
    if not a:
        raise HTTPException(status_code=404, detail="Appointment not found.")
    if a.patient_user_id != user.id and user.role != "super_admin":
        raise HTTPException(status_code=403, detail="Only the patient or super admin can cancel this booking.")
    if a.status in {"cancelled", "completed", "rejected"}:
        raise HTTPException(status_code=400, detail=f"Cannot cancel an appointment in '{a.status}' state.")
    a.status = "cancelled"
    slot = db.get(AppointmentSlot, a.slot_id)
    if slot:
        slot.status = "available"
    db.commit()
    record_audit(db, action="appointment.cancelled", actor=user, entity_type="appointment", entity_id=a.id)
    return {"success": True, "appointment": _serialize_appt(a, db)}


@router.post("/{appointment_id}/reschedule")
def reschedule_appointment(
    appointment_id: int,
    payload: RescheduleRequest,
    user: User = Depends(require_roles("patient", "super_admin")),
    db: Session = Depends(get_db),
):
    old = db.get(Appointment, appointment_id)
    if not old or (old.patient_user_id != user.id and user.role != "super_admin"):
        raise HTTPException(status_code=404, detail="Appointment not found.")
    new_slot = _reserve_slot_atomically(db, payload.new_slot_id)
    old.status = "cancelled"
    old_slot = db.get(AppointmentSlot, old.slot_id)
    if old_slot:
        old_slot.status = "available"
    new_ref = f"ARG-{secrets.token_hex(4).upper()}"
    new_appt = Appointment(
        booking_ref=new_ref,
        slot_id=new_slot.id,
        patient_user_id=old.patient_user_id,
        hospital_id=new_slot.hospital_id,
        doctor_id=new_slot.doctor_id,
        status="pending",
        reason_for_visit=old.reason_for_visit,
        symptom_summary_json=old.symptom_summary_json,
        rescheduled_from_id=old.id,
    )
    db.add(new_appt)
    db.commit()
    record_audit(db, action="appointment.rescheduled", actor=user, entity_type="appointment", entity_id=new_appt.id)
    return {"success": True, "appointment": _serialize_appt(new_appt, db)}


@router.put("/{appointment_id}/notes")
def save_consultation_notes(
    appointment_id: int,
    payload: NotesRequest,
    user: User = Depends(require_roles("doctor")),
    db: Session = Depends(get_db),
):
    doc = db.query(DoctorProfile).filter_by(user_id=user.id).first()
    a = db.get(Appointment, appointment_id)
    if not a or not doc or a.doctor_id != doc.id:
        raise HTTPException(status_code=403, detail="Unauthorized access to consultation notes.")
    a.consultation_notes = payload.consultation_notes.strip()
    db.commit()
    record_audit(db, action="doctor.notes_updated", actor=user, entity_type="appointment", entity_id=a.id)
    return {"success": True}
