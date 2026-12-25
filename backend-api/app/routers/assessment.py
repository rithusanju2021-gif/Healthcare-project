"""Rule-based + Entropy-Weighted Naive Bayes assessment & curated disease catalog router."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Disease, MedicalReference
from app.services.hybrid_engine import extract_structured_symptoms, run_rule_based_assessment

router = APIRouter(prefix="/api/assessment", tags=["assessment"])


class AssessmentRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    language: str = Field(default="auto")
    previous_state: dict | None = None


@router.post("/evaluate")
def evaluate(payload: AssessmentRequest):
    structured = extract_structured_symptoms(payload.message, fallback_lang="en")
    if payload.language != "auto":
        structured["language"] = payload.language
    result = run_rule_based_assessment(structured, payload.previous_state)
    return {"success": True, "structured": structured, "assessment": result}


@router.get("/diseases")
def list_diseases(lang: str = Query(default="en"), db: Session = Depends(get_db)):
    refs = {r.id: r for r in db.query(MedicalReference).all()}
    rows = db.query(Disease).order_by(Disease.name).all()
    out = []
    for d in rows:
        tr = json.loads(d.translations_json or "{}").get(lang) if lang != "en" else None
        ref = refs.get(d.reference_id) if d.reference_id else None
        out.append({
            "slug": d.slug,
            "name": (tr or {}).get("name") or d.name,
            "category": (tr or {}).get("category") or d.category,
            "description": (tr or {}).get("description") or d.description,
            "care_guidance": d.care_guidance,
            "reviewed_date": d.reviewed_date,
            "reference": {"name": ref.name, "url": ref.url, "limitations": ref.limitations} if ref else None,
        })
    return {"success": True, "language": lang, "count": len(out), "diseases": out}
