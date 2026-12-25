"""Structured NLP symptom extraction & catalog router."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Symptom
from app.services.hybrid_engine import extract_structured_symptoms

router = APIRouter(prefix="/api/symptoms", tags=["symptoms"])


class SymptomExtractRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    fallback_language: str = Field(default="en")


@router.post("/extract")
def extract(payload: SymptomExtractRequest):
    data = extract_structured_symptoms(payload.message, fallback_lang=payload.fallback_language)
    return {"success": True, "extracted": data}


@router.get("/catalog")
def catalog(db: Session = Depends(get_db)):
    rows = db.query(Symptom).order_by(Symptom.category, Symptom.label).all()
    return {
        "success": True,
        "count": len(rows),
        "symptoms": [
            {"code": s.code, "label": s.label, "category": s.category, "synonyms_count": len(json.loads(s.synonyms_json or "[]"))}
            for s in rows
        ],
    }
