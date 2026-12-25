"""Eight-language metadata, medical terminology glossaries & validation dictionaries."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.services.i18n import (
    LANGUAGE_CODES,
    LANGUAGES,
    MEDICAL_GLOSSARY,
    REPORT_DISCLAIMER,
    VALIDATION_ERRORS,
)

router = APIRouter(prefix="/api/languages", tags=["languages"])


@router.get("")
def list_languages():
    return {"success": True, "languages": LANGUAGES, "count": len(LANGUAGES)}


@router.get("/{code}/glossary")
def get_glossary(code: str):
    c = code.strip().lower()
    if c not in LANGUAGE_CODES:
        raise HTTPException(status_code=404, detail="Unsupported language code.")
    return {
        "success": True,
        "language": c,
        "glossary": MEDICAL_GLOSSARY.get(c, MEDICAL_GLOSSARY["en"]),
        "validation_errors": VALIDATION_ERRORS.get(c, VALIDATION_ERRORS["en"]),
        "report_disclaimer": REPORT_DISCLAIMER.get(c, REPORT_DISCLAIMER["en"]),
    }
