"""Hospital discovery (real OSM/Places + verified registered hospitals) & Hospital Portal management."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import (
    DoctorProfile,
    HospitalDoctor,
    HospitalFacility,
    HospitalProfile,
    Specialty,
    User,
    VerificationRequest,
    iso_utc,
)
from app.security import record_audit, require_roles

from app.clinical import hospitals as hosp_svc

router = APIRouter(prefix="/api/hospitals", tags=["hospitals"])


def _serialize_hospital(h: HospitalProfile, db: Session) -> dict:
    facs = [f.facility_name for f in h.facilities if f.available]
    return {
        "id": h.id,
        "name": h.name,
        "registration_number": h.registration_number,
        "facility_type": h.facility_type,
        "address": h.address,
        "city": h.city,
        "state": h.state,
        "pincode": h.pincode,
        "lat": h.lat,
        "lon": h.lon,
        "phone": h.phone,
        "email": h.email,
        "operating_hours": h.operating_hours,
        "emergency_capable": h.emergency_capable,
        "specialties": json.loads(h.specialties_json or "[]"),
        "facilities": facs,
        "verification_status": h.verification_status,
        "verified_at": iso_utc(h.verified_at),
        "directions_url": f"https://www.google.com/maps/dir/?api=1&destination={h.lat},{h.lon}" if (h.lat is not None and h.lon is not None) else "",
    }


@router.get("/reverse-geocode")
def reverse_geo(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
):
    settings = get_settings()
    info = hosp_svc.reverse_geocode_structured(lat, lon, timeout=min(10.0, settings.hospitals_timeout_seconds))
    return {"success": True, **info}


@router.get("/nearby")
def nearby(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    radius: int = Query(default=8000, ge=1000, le=25000),
    type: str = Query(default="all"),
    specialty: str = Query(default=""),
    q: str = Query(default=""),
):
    settings = get_settings()
    try:
        res = hosp_svc.discover_nearby_hospitals(
            lat, lon, radius_m=radius, query=q, facility_type=type, specialty=specialty,
            config={"HOSPITALS_TIMEOUT_SECONDS": settings.hospitals_timeout_seconds, "GOOGLE_MAPS_API_KEY": settings.google_maps_api_key},
        )
        geo = hosp_svc.reverse_geocode_structured(lat, lon, timeout=min(6.0, settings.hospitals_timeout_seconds))
        return {"success": True, "resolved_location": geo["label"], "location_details": geo, **res}
    except hosp_svc.HospitalServiceError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))


@router.get("/search")
def search(
    location: str = Query(..., min_length=2),
    radius: int = Query(default=8000, ge=1000, le=25000),
    type: str = Query(default="all"),
    specialty: str = Query(default=""),
    q: str = Query(default=""),
):
    settings = get_settings()
    try:
        glat, glon, label = hosp_svc.geocode_location(location, timeout=settings.hospitals_timeout_seconds)
        res = hosp_svc.discover_nearby_hospitals(
            glat, glon, radius_m=radius, query=q, facility_type=type, specialty=specialty,
            config={"HOSPITALS_TIMEOUT_SECONDS": settings.hospitals_timeout_seconds, "GOOGLE_MAPS_API_KEY": settings.google_maps_api_key},
        )
        return {"success": True, "resolved_location": label, **res}
    except hosp_svc.HospitalServiceError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))


@router.get("/verified")
def list_verified(
    city: str = Query(default=""),
    facility_type: str = Query(default="all"),
    specialty: str = Query(default=""),
    facility: str = Query(default=""),
    db: Session = Depends(get_db),
):
    """List ONLY super-admin verified registered hospitals (never unverified or fake)."""
    rows = (
        db.query(HospitalProfile)
        .filter(HospitalProfile.verification_status == "verified", HospitalProfile.deleted_at.is_(None))
        .all()
    )
    out = []
    for h in rows:
        if city and city.lower() not in f"{h.city} {h.address} {h.pincode}".lower():
            continue
        if facility_type in {"government", "private"} and h.facility_type != facility_type:
            continue
        data = _serialize_hospital(h, db)
        if specialty and not any(specialty.lower() in s.lower() for s in data["specialties"]):
            continue
        if facility and not any(facility.lower() in f.lower() for f in data["facilities"]):
            continue
        out.append(data)
    return {
        "success": True,
        "count": len(out),
        "government_hospitals": [h for h in out if h["facility_type"] == "government"],
        "private_hospitals": [h for h in out if h["facility_type"] == "private"],
        "hospitals": out,
    }


@router.get("/{hospital_id}/doctors")
def hospital_doctors(hospital_id: int, db: Session = Depends(get_db)):
    h = db.query(HospitalProfile).filter(HospitalProfile.id == hospital_id, HospitalProfile.verification_status == "verified").first()
    if not h:
        raise HTTPException(status_code=404, detail="Verified hospital not found.")
    links = db.query(HospitalDoctor).filter_by(hospital_id=h.id, active=True).all()
    out = []
    for lk in links:
        doc = db.query(DoctorProfile).filter(DoctorProfile.id == lk.doctor_id, DoctorProfile.verification_status == "verified", DoctorProfile.deleted_at.is_(None)).first()
        if not doc:
            continue
        sp = db.get(Specialty, doc.specialty_id) if doc.specialty_id else None
        out.append({
            "id": doc.id,
            "full_name": doc.full_name,
            "qualifications": doc.qualifications,
            "specialty": sp.name if sp else "",
            "experience_years": doc.experience_years,
            "consultation_fee": doc.consultation_fee,
            "consultation_mode": doc.consultation_mode,
            "department": lk.department,
            "verification_status": doc.verification_status,
        })
    return {"success": True, "hospital_id": h.id, "doctors": out}


class HospitalProfileUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=220)
    registration_number: str = ""
    facility_type: str = "private"
    address: str = ""
    city: str = ""
    state: str = ""
    pincode: str = ""
    lat: float | None = None
    lon: float | None = None
    phone: str = ""
    email: str = ""
    operating_hours: str = ""
    emergency_capable: bool = False
    specialties: list[str] = Field(default_factory=list)
    facilities: list[str] = Field(default_factory=list)


@router.get("/portal/me")
def my_hospital(user: User = Depends(require_roles("hospital")), db: Session = Depends(get_db)):
    h = db.query(HospitalProfile).filter_by(owner_user_id=user.id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Hospital profile not found.")
    return {"success": True, "hospital": _serialize_hospital(h, db)}


@router.put("/portal/me")
def update_my_hospital(payload: HospitalProfileUpdate, user: User = Depends(require_roles("hospital")), db: Session = Depends(get_db)):
    if payload.facility_type not in {"government", "private"}:
        raise HTTPException(status_code=400, detail="facility_type must be government or private.")
    h = db.query(HospitalProfile).filter_by(owner_user_id=user.id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Hospital profile not found.")
    h.name = payload.name.strip()
    h.registration_number = payload.registration_number.strip()
    h.facility_type = payload.facility_type
    h.address = payload.address.strip()
    h.city = payload.city.strip()
    h.state = payload.state.strip()
    h.pincode = payload.pincode.strip()
    h.lat = payload.lat
    h.lon = payload.lon
    h.phone = payload.phone.strip()
    h.email = payload.email.strip()
    h.operating_hours = payload.operating_hours.strip()
    h.emergency_capable = payload.emergency_capable
    h.specialties_json = json.dumps(payload.specialties, ensure_ascii=False)
    db.query(HospitalFacility).filter_by(hospital_id=h.id).delete()
    for fname in payload.facilities:
        if fname.strip():
            db.add(HospitalFacility(hospital_id=h.id, facility_name=fname.strip(), available=True))
    db.commit()
    record_audit(db, action="hospital.profile_updated", actor=user, entity_type="hospital", entity_id=h.id)
    return {"success": True, "hospital": _serialize_hospital(h, db)}


@router.post("/portal/verification-request", status_code=201)
def request_hospital_verification(user: User = Depends(require_roles("hospital")), db: Session = Depends(get_db)):
    h = db.query(HospitalProfile).filter_by(owner_user_id=user.id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Hospital profile not found.")
    vr = VerificationRequest(entity_type="hospital", entity_id=h.id, submitted_by_user_id=user.id, status="pending")
    db.add(vr)
    db.commit()
    return {"success": True, "verification_request_id": vr.id, "status": "pending"}
