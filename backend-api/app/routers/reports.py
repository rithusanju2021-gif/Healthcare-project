"""Medical Report Analyzer router (private upload, OCR/PDF parse, signed URLs, owner/doctor ACL)."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Appointment, DoctorProfile, MedicalReport, User, iso_utc, utcnow
from app.security import client_ip, get_current_user, rate_limiter, record_audit
from app.services.i18n import REPORT_DISCLAIMER
from app.services.report_analyzer import explain_report, extract_text_from_report, parse_lab_values
from app.services.storage import (
    create_signed_download_url,
    read_local_private_file,
    save_private_file,
    verify_local_signature,
)

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.post("/upload", status_code=201)
async def upload_report(
    request: Request,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"upload:{client_ip(request)}", get_settings().rate_limit_upload_per_min)
    content = await file.read()
    meta = save_private_file(content, user.id, file.filename or "report.pdf", file.content_type or "")

    raw_text, ocr_engine = extract_text_from_report(content, str(meta["content_type"]))
    report_date, parsed_tests = parse_lab_values(raw_text)
    explanation = explain_report(parsed_tests, ocr_engine, user.preferred_language)

    rep = MedicalReport(
        patient_user_id=user.id,
        original_filename=str(meta["safe_filename"]),
        storage_bucket=str(meta["storage_bucket"]),
        storage_path=str(meta["storage_path"]),
        content_type=str(meta["content_type"]),
        size_bytes=int(meta["size_bytes"]),
        sha256_hash=str(meta["sha256_hash"]),
        report_date=report_date,
        raw_text=raw_text[:20000],
        extracted_tests_json=json.dumps(parsed_tests, ensure_ascii=False),
        explanation=explanation,
        ocr_engine=ocr_engine,
    )
    db.add(rep)
    db.commit()
    record_audit(db, action="report.uploaded", actor=user, entity_type="medical_report", entity_id=rep.id)
    return {
        "success": True,
        "report": {
            "id": rep.id,
            "filename": rep.original_filename,
            "content_type": rep.content_type,
            "size_bytes": rep.size_bytes,
            "report_date": rep.report_date,
            "ocr_engine": rep.ocr_engine,
            "extracted_tests": parsed_tests,
            "explanation": rep.explanation,
            "disclaimer": REPORT_DISCLAIMER.get(user.preferred_language, REPORT_DISCLAIMER["en"]),
            "created_at": iso_utc(rep.created_at),
        },
    }


@router.get("/mine")
def list_my_reports(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(MedicalReport)
        .filter(MedicalReport.patient_user_id == user.id, MedicalReport.deleted_at.is_(None))
        .order_by(MedicalReport.created_at.desc())
        .all()
    )
    return {
        "success": True,
        "reports": [
            {
                "id": r.id,
                "filename": r.original_filename,
                "report_date": r.report_date,
                "ocr_engine": r.ocr_engine,
                "extracted_tests": json.loads(r.extracted_tests_json or "[]"),
                "explanation": r.explanation,
                "created_at": iso_utc(r.created_at),
            }
            for r in rows
        ],
    }


@router.get("/{report_id}/signed-url")
def get_signed_url(report_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rep = db.query(MedicalReport).filter(MedicalReport.id == report_id, MedicalReport.deleted_at.is_(None)).first()
    if not rep:
        raise HTTPException(status_code=404, detail="Medical report not found.")
    allowed = rep.patient_user_id == user.id or user.role == "super_admin"
    if not allowed and user.role == "doctor":
        doc = db.query(DoctorProfile).filter_by(user_id=user.id).first()
        if doc:
            allowed = db.query(Appointment).filter(
                Appointment.doctor_id == doc.id,
                Appointment.patient_user_id == rep.patient_user_id,
                Appointment.status.in_(["pending", "confirmed", "completed"]),
            ).first() is not None
    if not allowed:
        raise HTTPException(status_code=403, detail="Unauthorized access to medical report.")

    url = create_signed_download_url(rep.storage_bucket, rep.storage_path, expires_in=300)
    record_audit(db, action="report.signed_url_issued", actor=user, entity_type="medical_report", entity_id=rep.id)
    return {"success": True, "signed_url": url, "expires_in_seconds": 300}


@router.get("/download")
def download_local_signed(path: str = Query(...), exp: int = Query(...), sig: str = Query(...), db: Session = Depends(get_db)):
    if not verify_local_signature(path, exp, sig):
        raise HTTPException(status_code=403, detail="Invalid or expired signed URL.")
    rep = db.query(MedicalReport).filter_by(storage_path=path, storage_bucket="local-private").first()
    if not rep or rep.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Medical report not found.")
    raw = read_local_private_file(path)
    return Response(content=raw, media_type=rep.content_type, headers={"Content-Disposition": f'attachment; filename="{rep.original_filename}"'})


@router.delete("/{report_id}")
def delete_report(report_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rep = db.query(MedicalReport).filter(MedicalReport.id == report_id, MedicalReport.patient_user_id == user.id).first()
    if not rep:
        raise HTTPException(status_code=404, detail="Report not found.")
    rep.deleted_at = utcnow()
    db.commit()
    record_audit(db, action="report.deleted", actor=user, entity_type="medical_report", entity_id=rep.id)
    return {"success": True}
