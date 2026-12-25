"""Doctor availability & appointment slot generation router (timezone-aware)."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    AppointmentSlot,
    DoctorAvailability,
    DoctorProfile,
    HospitalDoctor,
    HospitalProfile,
    User,
    iso_utc,
)
from app.security import require_roles

router = APIRouter(prefix="/api/availability", tags=["availability"])


class AvailabilityCreate(BaseModel):
    doctor_id: int
    hospital_id: int
    weekday: int = Field(ge=0, le=6)
    start_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    end_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    slot_minutes: int = Field(default=20, ge=10, le=120)
    timezone: str = "Asia/Kolkata"


class GenerateSlotsRequest(BaseModel):
    doctor_id: int
    hospital_id: int
    start_date: date
    days: int = Field(default=7, ge=1, le=30)


@router.post("", status_code=201)
def create_availability(
    payload: AvailabilityCreate,
    user: User = Depends(require_roles("hospital", "doctor", "super_admin")),
    db: Session = Depends(get_db),
):
    if user.role == "hospital":
        h = db.query(HospitalProfile).filter_by(id=payload.hospital_id, owner_user_id=user.id).first()
        if not h:
            raise HTTPException(status_code=403, detail="You can only manage availability for your own hospital.")
    if user.role == "doctor":
        d = db.query(DoctorProfile).filter_by(id=payload.doctor_id, user_id=user.id).first()
        if not d:
            raise HTTPException(status_code=403, detail="You can only manage your own availability.")

    # Ensure affiliation link exists
    if not db.query(HospitalDoctor).filter_by(hospital_id=payload.hospital_id, doctor_id=payload.doctor_id).first():
        db.add(HospitalDoctor(hospital_id=payload.hospital_id, doctor_id=payload.doctor_id, active=True))

    av = DoctorAvailability(
        doctor_id=payload.doctor_id,
        hospital_id=payload.hospital_id,
        weekday=payload.weekday,
        start_time=payload.start_time,
        end_time=payload.end_time,
        slot_minutes=payload.slot_minutes,
        timezone=payload.timezone,
    )
    db.add(av)
    db.commit()
    return {"success": True, "id": av.id}


@router.post("/slots/generate", status_code=201)
def generate_slots(
    payload: GenerateSlotsRequest,
    user: User = Depends(require_roles("hospital", "doctor", "super_admin")),
    db: Session = Depends(get_db),
):
    rules = (
        db.query(DoctorAvailability)
        .filter_by(doctor_id=payload.doctor_id, hospital_id=payload.hospital_id, active=True)
        .all()
    )
    if not rules:
        raise HTTPException(status_code=400, detail="No active availability rules found for this doctor and hospital.")

    created = 0
    for offset in range(payload.days):
        cur_day = payload.start_date + timedelta(days=offset)
        for r in rules:
            if cur_day.weekday() != r.weekday:
                continue
            tz = ZoneInfo(r.timezone or "Asia/Kolkata")
            sh, sm = map(int, r.start_time.split(":"))
            eh, em = map(int, r.end_time.split(":"))
            cur_dt = datetime.combine(cur_day, time(sh, sm), tzinfo=tz)
            end_dt = datetime.combine(cur_day, time(eh, em), tzinfo=tz)
            while cur_dt + timedelta(minutes=r.slot_minutes) <= end_dt:
                slot_start = cur_dt.astimezone(timezone.utc)
                slot_end = (cur_dt + timedelta(minutes=r.slot_minutes)).astimezone(timezone.utc)
                exists = (
                    db.query(AppointmentSlot)
                    .filter_by(doctor_id=payload.doctor_id, hospital_id=payload.hospital_id, starts_at=slot_start)
                    .first()
                )
                if not exists:
                    db.add(AppointmentSlot(doctor_id=payload.doctor_id, hospital_id=payload.hospital_id, starts_at=slot_start, ends_at=slot_end, status="available"))
                    created += 1
                cur_dt += timedelta(minutes=r.slot_minutes)
    db.commit()
    return {"success": True, "slots_created": created}


@router.get("/slots")
def list_slots(
    doctor_id: int = Query(...),
    hospital_id: int | None = Query(default=None),
    only_available: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    q = db.query(AppointmentSlot).filter(AppointmentSlot.doctor_id == doctor_id)
    if hospital_id is not None:
        q = q.filter(AppointmentSlot.hospital_id == hospital_id)
    if only_available:
        q = q.filter(AppointmentSlot.status == "available")
    rows = q.order_by(AppointmentSlot.starts_at.asc()).limit(120).all()
    return {
        "success": True,
        "slots": [
            {"id": s.id, "doctor_id": s.doctor_id, "hospital_id": s.hospital_id, "starts_at": iso_utc(s.starts_at), "ends_at": iso_utc(s.ends_at), "status": s.status}
            for s in rows
        ],
    }
