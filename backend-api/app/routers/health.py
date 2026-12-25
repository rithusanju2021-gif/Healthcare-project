"""Health check & platform readiness router (zero secrets)."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Disease, Language, Specialty
from app.services.hybrid_engine import symptom_disease_mapping
from app.services.ml_service import OptionalMLClassifierService

router = APIRouter(prefix="/api", tags=["health"])
ml_service = OptionalMLClassifierService(symptom_disease_mapping.get_all_symptom_ids())


@router.get("/health")
def health(db: Session = Depends(get_db)):
    settings = get_settings()
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
        counts = {
            "languages": db.query(Language).count(),
            "diseases": db.query(Disease).count(),
            "specialties": db.query(Specialty).count(),
        }
    except Exception:
        db_ok = False
        counts = {}
    return {
        "success": db_ok,
        "status": "ok" if db_ok else "degraded",
        "service": "Arogya AI Smart Healthcare Platform API (FastAPI)",
        "database": "connected" if db_ok else "unavailable",
        "database_dialect": settings.db_dialect,
        "counts": counts,
        "supported_languages": list(settings.supported_languages),
        "llm_configured": bool(settings.groq_api_key or settings.gemini_api_key or settings.openai_api_key),
        "supabase_storage_configured": bool(settings.supabase_url and settings.supabase_secret_key),
        "ml_service": ml_service.status(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
