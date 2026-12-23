"""API health check and status endpoint."""

from __future__ import annotations

from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify
from sqlalchemy import text

from app.extensions import db
from app.models import Disease, FAQ, Language
from app.services.ai_provider import get_provider_status
from app.services.email_service import get_email_status
from app.services.safety import DISCLAIMER_EN
from app.services.sms import get_sms_status

health_bp = Blueprint("health", __name__)


@health_bp.get("/api/health")
def health_check():
    """Verify server and database availability without exposing secrets."""
    db_status = "connected"
    db_dialect = db.engine.dialect.name if db.engine else "unknown"
    disease_count = 0
    faq_count = 0
    enabled_langs: list[str] = []
    http_status = 200

    try:
        db.session.execute(text("SELECT 1"))
        disease_count = Disease.query.count()
        faq_count = FAQ.query.count()
        enabled_langs = [l.code for l in Language.query.filter_by(enabled=True).order_by(Language.id).all()]
    except Exception:
        db_status = "unavailable"
        http_status = 503

    return (
        jsonify(
            {
                "success": db_status == "connected",
                "status": "ok" if db_status == "connected" else "degraded",
                "service": "Arogya AI Public Health Chatbot API",
                "database": db_status,
                "database_dialect": db_dialect,
                "counts": {"diseases": disease_count, "faqs": faq_count},
                "supported_languages": enabled_langs or list(current_app.config.get("SUPPORTED_LANGUAGES", ())),
                "ai_providers": get_provider_status(current_app.config),
                "sms_provider": get_sms_status(current_app.config),
                "email_provider": get_email_status(current_app.config),
                "disclaimer": DISCLAIMER_EN,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        ),
        http_status,
    )


@health_bp.get("/api/architecture/modules")
def architecture_modules():
    """Return live metadata for the 7 independent research-paper architecture modules."""
    from app.modules import get_architecture_overview

    return jsonify(get_architecture_overview())
