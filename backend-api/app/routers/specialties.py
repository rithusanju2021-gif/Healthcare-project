"""Medical specialties & configurable symptom-to-specialty mappings."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import SpecialistMapping, Specialty

router = APIRouter(prefix="/api/specialties", tags=["specialties"])


@router.get("")
def list_specialties(db: Session = Depends(get_db)):
    rows = db.query(Specialty).filter_by(enabled=True).order_by(Specialty.name).all()
    return {
        "success": True,
        "specialties": [
            {"id": s.id, "slug": s.slug, "name": s.name, "description": s.description, "handles": s.handles, "when_to_consult": s.when_to_consult}
            for s in rows
        ],
    }


@router.get("/mappings")
def list_mappings(db: Session = Depends(get_db)):
    rows = db.query(SpecialistMapping).all()
    spec_by_id = {s.id: s for s in db.query(Specialty).all()}
    return {
        "success": True,
        "mappings": [
            {
                "id": m.id,
                "symptom_code": m.symptom_category_or_code,
                "specialty": spec_by_id[m.specialty_id].name if m.specialty_id in spec_by_id else "",
                "specialty_slug": spec_by_id[m.specialty_id].slug if m.specialty_id in spec_by_id else "",
                "rationale": m.rationale,
                "reviewed": m.reviewed,
            }
            for m in rows
        ],
    }


@router.get("/recommend")
def recommend_by_symptom(symptom: str = Query(..., min_length=2), db: Session = Depends(get_db)):
    q = symptom.strip().lower()
    rows = db.query(SpecialistMapping).all()
    spec_by_id = {s.id: s for s in db.query(Specialty).all()}
    matches = []
    for m in rows:
        if q in m.symptom_category_or_code.lower() or q in m.rationale.lower():
            sp = spec_by_id.get(m.specialty_id)
            if sp:
                matches.append({"specialty": sp.name, "slug": sp.slug, "rationale": m.rationale, "when_to_consult": sp.when_to_consult})
    if not matches:
        gp = db.query(Specialty).filter_by(slug="general-physician").first()
        if gp:
            matches.append({"specialty": gp.name, "slug": gp.slug, "rationale": "Recommended starting point for general symptoms.", "when_to_consult": gp.when_to_consult})
    return {"success": True, "recommendations": matches}
