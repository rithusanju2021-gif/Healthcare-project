"""Private file storage adapter (Supabase Storage signed URLs in prod, private local disk in dev).

Security controls:
- Strict MIME + magic-byte verification (PDF, PNG, JPEG only)
- Max file size enforcement
- SHA-256 checksum & UUID object keys (prevents path traversal)
- Private bucket ONLY — never exposes public unauthenticated URLs
"""

from __future__ import annotations

import hashlib
import hmac
import re
import time
import uuid
from pathlib import Path

import requests
from fastapi import HTTPException, status

from app.config import get_settings

ALLOWED_TYPES = {
    "application/pdf": ".pdf",
    "image/png": ".png",
    "image/jpeg": ".jpg",
}


def validate_magic_bytes(content: bytes, declared_type: str) -> str:
    """Validate file header magic bytes instead of trusting Content-Type alone."""
    if content.startswith(b"%PDF-"):
        return "application/pdf"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Only valid PDF, PNG, or JPEG medical report files are allowed.",
    )


def sanitize_filename(name: str) -> str:
    base = Path(name or "report").name
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]+", "_", base).strip()
    return (cleaned or "report")[:180]


def save_private_file(content: bytes, owner_user_id: int, filename: str, declared_type: str) -> dict[str, str | int]:
    settings = get_settings()
    max_bytes = settings.max_report_upload_mb * 1024 * 1024
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.max_report_upload_mb} MB limit.")

    detected_type = validate_magic_bytes(content, declared_type)
    ext = ALLOWED_TYPES[detected_type]
    object_path = f"patient_{owner_user_id}/{uuid.uuid4().hex}{ext}"
    sha = hashlib.sha256(content).hexdigest()

    # Use Supabase Storage if server-side secret key & URL are configured
    if settings.supabase_url and settings.supabase_secret_key:
        bucket = settings.supabase_storage_bucket
        url = f"{settings.supabase_url.rstrip('/')}/storage/v1/object/{bucket}/{object_path}"
        resp = requests.post(
            url,
            data=content,
            headers={
                "Authorization": f"Bearer {settings.supabase_secret_key}",
                "apikey": settings.supabase_secret_key,
                "Content-Type": detected_type,
                "x-upsert": "false",
            },
            timeout=20,
        )
        if resp.status_code >= 300:
            raise HTTPException(status_code=502, detail="Failed to store report in private Supabase Storage.")
        return {
            "storage_bucket": bucket,
            "storage_path": object_path,
            "content_type": detected_type,
            "size_bytes": len(content),
            "sha256_hash": sha,
            "safe_filename": sanitize_filename(filename),
        }

    # Private local-disk fallback for development/testing
    root = Path(settings.local_upload_dir).resolve()
    target = (root / object_path).resolve()
    if root not in target.parents:
        raise HTTPException(status_code=400, detail="Invalid storage path.")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    return {
        "storage_bucket": "local-private",
        "storage_path": object_path,
        "content_type": detected_type,
        "size_bytes": len(content),
        "sha256_hash": sha,
        "safe_filename": sanitize_filename(filename),
    }


def create_signed_download_url(storage_bucket: str, storage_path: str, expires_in: int = 300) -> str:
    """Create a short-lived signed URL (Supabase Storage or local HMAC token)."""
    settings = get_settings()
    if storage_bucket != "local-private" and settings.supabase_url and settings.supabase_secret_key:
        url = f"{settings.supabase_url.rstrip('/')}/storage/v1/object/sign/{storage_bucket}/{storage_path}"
        resp = requests.post(
            url,
            json={"expiresIn": expires_in},
            headers={
                "Authorization": f"Bearer {settings.supabase_secret_key}",
                "apikey": settings.supabase_secret_key,
            },
            timeout=15,
        )
        if resp.status_code == 200:
            signed_rel = resp.json().get("signedURL") or resp.json().get("signedUrl") or ""
            if signed_rel:
                return f"{settings.supabase_url.rstrip('/')}/storage/v1{signed_rel}"
    exp = int(time.time()) + expires_in
    sig = hmac.new(
        settings.effective_secret_key.encode("utf-8"),
        f"{storage_path}:{exp}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"/api/reports/download?path={storage_path}&exp={exp}&sig={sig}"


def verify_local_signature(storage_path: str, exp: int, sig: str) -> bool:
    if exp < int(time.time()):
        return False
    expected = hmac.new(
        get_settings().effective_secret_key.encode("utf-8"),
        f"{storage_path}:{exp}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, sig)


def read_local_private_file(storage_path: str) -> bytes:
    root = Path(get_settings().local_upload_dir).resolve()
    target = (root / storage_path).resolve()
    if root not in target.parents or not target.exists():
        raise HTTPException(status_code=404, detail="Report file not found.")
    return target.read_bytes()
