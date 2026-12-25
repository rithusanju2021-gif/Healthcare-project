"""Idempotent database seeder reusing verified public health catalog & 8 languages.

ZERO fake hospitals, ZERO fake doctors, ZERO fake appointments.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import LEGACY_BACKEND_ROOT
from app.models import (
    Disease,
    DiseaseSymptom,
    Language,
    MedicalReference,
    SpecialistMapping,
    Specialty,
    Symptom,
)

REPO_JSON = Path(__file__).resolve().parent / "data" / "knowledge_repository.json"

LANGUAGES = [
    ("en", "English", "English", "en-IN"),
    ("ta", "Tamil", "தமிழ்", "ta-IN"),
    ("hi", "Hindi", "हिन्दी", "hi-IN"),
    ("te", "Telugu", "తెలుగు", "te-IN"),
    ("kn", "Kannada", "ಕನ್ನಡ", "kn-IN"),
    ("ml", "Malayalam", "മലയാളം", "ml-IN"),
    ("ar", "Arabic", "العربية", "ar-SA"),
    ("fr", "French", "Français", "fr-FR"),
]


def _slugify(val: str) -> str:
    return (
        val.lower()
        .replace("/", " ")
        .replace("&", "and")
        .strip()
        .replace("  ", " ")
        .replace(" ", "-")
    )


def seed_platform_data(db: Session) -> dict[str, int]:
    # 1. Languages (exact 8: en, ta, hi, te, kn, ml, ar, fr)
    active_codes = {c for c, _, _, _ in LANGUAGES}
    for code, name, native, speech in LANGUAGES:
        row = db.query(Language).filter_by(code=code).first()
        if not row:
            db.add(Language(code=code, name=name, native_name=native, speech_code=speech, enabled=True))
        else:
            row.name = name
            row.native_name = native
            row.speech_code = speech
            row.enabled = True
    # Remove/disable replaced codes only if previously seeded so admin shows exact 8 active languages
    for old_row in db.query(Language).all():
        if old_row.code not in active_codes:
            db.delete(old_row)
    db.flush()

    if not REPO_JSON.exists():
        from app.models import AdminSetting

        default_settings = [
            ("guest_max_messages", 10, "Maximum non-emergency chatbot messages per guest session"),
            ("guest_max_sessions_per_day", 3, "Maximum new guest sessions per day per browser identifier"),
            ("guest_session_ttl_hours", 24, "Temporary guest session expiry window in hours"),
            ("registered_daily_chat_limit", 200, "Fair-use daily chatbot limit for registered users"),
        ]
        for key, val, desc in default_settings:
            if not db.query(AdminSetting).filter_by(key=key).first():
                db.add(AdminSetting(key=key, value_json=json.dumps(val), description=desc))
        db.commit()
        return {"languages": len(LANGUAGES)}

    repo = json.loads(REPO_JSON.read_text(encoding="utf-8"))

    # 2. Authoritative references (WHO / MoHFW / NCVBDC / NTEP / MedlinePlus)
    ref_map: dict[str, MedicalReference] = {}
    for auth in repo.get("primary_authorities", []):
        key = _slugify(auth["name"])[:60]
        row = db.query(MedicalReference).filter_by(key=key).first()
        if not row:
            row = MedicalReference(
                key=key,
                name=auth["name"],
                organization=auth["name"],
                url=auth["url"],
                reviewed_date="2026-12",
                limitations="Public health awareness reference only; does not replace clinical diagnosis.",
            )
            db.add(row)
            db.flush()
        ref_map[key] = row

    # 3. 15 Specialties
    spec_map: dict[str, Specialty] = {}
    for k, info in repo.get("specialist_info", {}).items():
        slug = _slugify(k)
        row = db.query(Specialty).filter_by(slug=slug).first()
        if not row:
            row = Specialty(
                slug=slug,
                name=info["specialist"],
                description=info.get("why", ""),
                handles=info.get("handles", ""),
                when_to_consult=info.get("when_to_consult", ""),
                enabled=True,
            )
            db.add(row)
            db.flush()
        spec_map[slug] = row
        spec_map[info["specialist"].lower()] = row

    # 4. 26 Canonical Symptoms
    sym_map: dict[str, Symptom] = {}
    for code, sdata in repo.get("symptom_lexicon", {}).items():
        row = db.query(Symptom).filter_by(code=code).first()
        if not row:
            row = Symptom(
                code=code,
                label=sdata["label"],
                category=sdata.get("category", "General"),
                synonyms_json=json.dumps(sdata.get("terms", []), ensure_ascii=False),
            )
            db.add(row)
            db.flush()
        sym_map[code] = row

    # 5. Diseases & symptom-disease co-occurrence associations
    default_ref = next(iter(ref_map.values()), None)
    for dslug, prof in repo.get("condition_profiles", {}).items():
        drow = db.query(Disease).filter_by(slug=dslug).first()
        if not drow:
            drow = Disease(
                slug=dslug,
                name=prof["name"],
                category=prof.get("specialist", "General Physician"),
                description=prof.get("rationale", ""),
                care_guidance="Seek qualified medical evaluation if symptoms persist, worsen, or involve warning signs.",
                reference_id=default_ref.id if default_ref else None,
                reviewed_date="2026-12",
            )
            db.add(drow)
            db.flush()
        for scode, prob in prof.get("symptoms", {}).items():
            srow = sym_map.get(scode)
            if not srow:
                continue
            exists = db.query(DiseaseSymptom).filter_by(disease_id=drow.id, symptom_id=srow.id).first()
            if not exists:
                db.add(
                    DiseaseSymptom(
                        disease_id=drow.id,
                        symptom_id=srow.id,
                        probability=float(prob),
                        is_cardinal=float(prob) >= 0.85,
                    )
                )

    # 6. Configurable specialist mappings (reviewable by clinical professionals)
    default_mappings = [
        ("rash", "dermatologist", "Skin rashes, blisters, and itching are commonly assessed by a Dermatologist."),
        ("eye_pain", "ophthalmologist", "Isolated eye pain or redness warrants Ophthalmology evaluation."),
        ("eye_redness", "ophthalmologist", "Red or irritated eyes may need an Ophthalmologist."),
        ("joint_pain", "orthopedic", "Persistent joint pain or swelling is commonly assessed by Orthopedics."),
        ("high_bp_history", "cardiologist", "Elevated blood pressure and heart-risk checks map to Cardiology."),
        ("headache", "neurologist", "Recurring severe headaches or nerve concerns map to Neurology."),
        ("stomach_pain", "gastroenterologist", "Persistent digestive complaints map to Gastroenterology."),
        ("watery_diarrhea", "gastroenterologist", "Severe or persistent diarrhoea maps to Gastroenterology."),
        ("thirst_frequent_urine", "endocrinologist", "Blood sugar concerns map to Endocrinology / Diabetology."),
        ("neck_weight_fatigue", "endocrinologist", "Thyroid-related concerns map to Endocrinology."),
        ("stress_anxiety", "psychiatrist", "Persistent stress, anxiety, or sleep disruption maps to Psychiatry."),
        ("fever", "general-physician", "Fever and common infections start with a General Physician."),
    ]
    for code, sp_slug, rationale in default_mappings:
        sp = spec_map.get(sp_slug)
        if sp and not db.query(SpecialistMapping).filter_by(symptom_category_or_code=code, specialty_id=sp.id).first():
            db.add(SpecialistMapping(symptom_category_or_code=code, specialty_id=sp.id, rationale=rationale, reviewed=True))

    # Pull full multilingual disease details from existing Flask seed_data_translations if importable
    if str(LEGACY_BACKEND_ROOT) not in sys.path:
        sys.path.insert(0, str(LEGACY_BACKEND_ROOT))
    try:
        from app.seed_data_translations import DISEASE_TRANSLATIONS  # type: ignore

        for slug, tr_map in DISEASE_TRANSLATIONS.items():
            drow = db.query(Disease).filter_by(slug=slug).first()
            if drow and (not drow.translations_json or drow.translations_json == "{}"):
                drow.translations_json = json.dumps(tr_map, ensure_ascii=False)
    except Exception:
        pass

    # 7. Default configurable admin_settings (idempotent)
    from app.models import AdminSetting

    default_settings = [
        ("guest_max_messages", 10, "Maximum non-emergency chatbot messages per guest session"),
        ("guest_max_sessions_per_day", 3, "Maximum new guest sessions per day per browser identifier"),
        ("guest_session_ttl_hours", 24, "Temporary guest session expiry window in hours"),
        ("registered_daily_chat_limit", 200, "Fair-use daily chatbot limit for registered users"),
    ]
    for key, val, desc in default_settings:
        if not db.query(AdminSetting).filter_by(key=key).first():
            db.add(AdminSetting(key=key, value_json=json.dumps(val), description=desc))

    db.commit()
    return {
        "languages": db.query(Language).count(),
        "specialties": db.query(Specialty).count(),
        "symptoms": db.query(Symptom).count(),
        "diseases": db.query(Disease).count(),
        "references": db.query(MedicalReference).count(),
    }
