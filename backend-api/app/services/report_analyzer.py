"""Medical Report Analyzer (PDF text + optional Tesseract OCR + reference-range highlighter).

Never diagnoses conditions — highlights values outside the laboratory's stated
reference range and reminds patients to review results with a qualified doctor.
"""

from __future__ import annotations

import io
import re
from typing import Any

from app.services.i18n import REPORT_DISCLAIMER

_DATE_RE = re.compile(r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2})\b")
# Matches common lab rows like: "Hemoglobin   11.2   g/dL   12.0 - 16.0"
_LAB_ROW_RE = re.compile(
    r"^\s*([A-Za-z][A-Za-z0-9 ()/%.\-]{2,42}?)\s{1,}(?:[:\-]\s*)?"
    r"(\d+(?:\.\d+)?)\s*"
    r"([a-zA-Z/%µμ^0-9]+(?:/[a-zA-Z0-9]+)?)\s*"
    r"(?:ref(?:erence)?\.?\s*(?:range)?[:\s]*)?"
    r"(\d+(?:\.\d+)?)\s*(?:-|to|–)\s*(\d+(?:\.\d+)?)",
    re.IGNORECASE,
)


def extract_text_from_report(content: bytes, content_type: str) -> tuple[str, str]:
    """Return (extracted_text, ocr_engine_used)."""
    if content_type == "application/pdf":
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(content))
            pages = [p.extract_text() or "" for p in reader.pages[:15]]
            text = "\n".join(pages).strip()
            if text:
                return text, "pypdf"
        except Exception:
            pass
        return "", "pdf_no_embedded_text"

    # Images: use pytesseract ONLY if installed locally with Tesseract binary
    try:
        from PIL import Image
        import pytesseract  # type: ignore

        img = Image.open(io.BytesIO(content))
        txt = pytesseract.image_to_string(img).strip()
        return txt, "pytesseract"
    except Exception:
        return "", "ocr_unavailable_install_tesseract"


def parse_lab_values(raw_text: str) -> tuple[str, list[dict[str, Any]]]:
    report_date = ""
    date_m = _DATE_RE.search(raw_text or "")
    if date_m:
        report_date = date_m.group(1)

    parsed: list[dict[str, Any]] = []
    for line in (raw_text or "").splitlines():
        m = _LAB_ROW_RE.match(line.strip())
        if not m:
            continue
        name, val_s, unit, low_s, high_s = m.groups()
        val, low, high = float(val_s), float(low_s), float(high_s)
        if low > high:
            low, high = high, low
        flag = "low" if val < low else ("high" if val > high else "within_range")
        parsed.append({
            "test_name": name.strip(" :-"),
            "value": val,
            "unit": unit.strip(),
            "reference_low": low,
            "reference_high": high,
            "reference_range": f"{low_s} - {high_s}",
            "status": flag,
        })
    return report_date, parsed


def explain_report(parsed_tests: list[dict[str, Any]], ocr_engine: str, language: str = "en") -> str:
    disc = REPORT_DISCLAIMER.get(language, REPORT_DISCLAIMER["en"])
    if not parsed_tests:
        if ocr_engine == "ocr_unavailable_install_tesseract":
            return (
                "Image stored securely, but local OCR (Tesseract) is not installed on this server. "
                f"Upload a text-based PDF or configure Tesseract OCR in production. {disc}"
            )
        return (
            "Your report was stored securely, though no structured numeric lab rows with reference ranges "
            f"were detected automatically. Please share the original report with your doctor. {disc}"
        )
    outside = [t for t in parsed_tests if t["status"] in {"low", "high"}]
    if not outside:
        return (
            f"Extracted **{len(parsed_tests)}** lab item(s); all parsed values appear within the stated reference ranges "
            f"printed on the report. {disc}"
        )
    summary = ", ".join(f"{t['test_name']} ({t['status']}: {t['value']} {t['unit']}, ref {t['reference_range']})" for t in outside[:5])
    return (
        f"Extracted **{len(parsed_tests)}** lab item(s). **{len(outside)}** value(s) fall outside the printed "
        f"laboratory reference range and merit discussion with a doctor: {summary}. {disc}"
    )
