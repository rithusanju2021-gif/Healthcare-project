"""Hybrid AI & NLP Healthcare Intelligence Engine for FastAPI.

Reuses the verified 7-module research-paper core from backend/app/modules/
and extends NLP extraction with body-location & patient-intent detection plus
an explicit rule-based medical assessment engine and safe LLM explanation layer.

NOTE: The LLM is strictly for plain-language explanation, follow-up phrasing, and
translation — NEVER as a diagnostic authority or prescription generator.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from app.config import get_settings

logger = logging.getLogger(__name__)

from app.modules.adaptive_response import adaptive_response_module
from app.modules.probabilistic_scoring import probabilistic_scorer
from app.modules.safety_disclaimer import safety_module
from app.modules.semantic_interpretation import semantic_interpreter
from app.modules.symptom_disease_mapping import symptom_disease_mapping
from app.modules.user_interaction import user_interaction_module
from app.clinical import hospitals as hosp_svc
from app.clinical.symptom_analyzer import (
    FOLLOWUP_QUESTIONS,
    answer_specialist_question,
    answer_test_question,
    format_consultation_text_reply,
    recommend_specialists,
    recommend_tests,
)

BODY_LOCATION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("head", re.compile(r"\b(head|forehead|temple|scalp|t[eê]te)\b|தலை|सिर|తల|തല|ತಲೆ|رأس|صداع", re.IGNORECASE)),
    ("eyes", re.compile(r"\b(eye|eyes|behind my eyes|behind eyes|yeux|oeil)\b|கண்|आँख|ఆंख|కళ్ళ|കണ്ണ്|ಕಣ್ಣು|عين", re.IGNORECASE)),
    ("chest", re.compile(r"\b(chest|heart|poitrine|cœur|coeur)\b|நெஞ்சு|सीने|छाती|ఛాతీ|നെഞ്ച്|ಎದೆ|صدر", re.IGNORECASE)),
    ("throat", re.compile(r"\b(throat|neck|tonsil|gorge|cou)\b|தொண்டை|गले|గొంతు|തൊണ്ട|ಗಂಟಲು|حلق", re.IGNORECASE)),
    ("stomach_abdomen", re.compile(r"\b(stomach|abdomen|belly|tummy|ventre|estomac)\b|வயிறு|पेट|కడుపు|വയർ|ಹೊಟ್ಟೆ|معدة|بطن", re.IGNORECASE)),
    ("joints", re.compile(r"\b(joint|joints|knee|ankle|wrist|elbow|shoulder|back|articulation|dos)\b|மூட்டு|जोड़ों|కీళ్ల|സന്ധി|ಕೀಲು|مفصل", re.IGNORECASE)),
    ("skin", re.compile(r"\b(skin|arm|leg|face|rash|peau)\b|தோல்|त्वचा|చర్మం|ചർമ്മം|ಚರ್ಮ|جلد", re.IGNORECASE)),
    ("ear_nose", re.compile(r"\b(ear|nose|sinus|oreille|nez)\b|காது|மூக்கு|कान|नाक|أذن|أنف", re.IGNORECASE)),
    ("urinary", re.compile(r"\b(urine|urinating|bladder|kidney|urinaire|rein)\b|சிறுநீர்|पेशाब|మూత్ర|بول", re.IGNORECASE)),
]


def detect_body_locations(text: str) -> list[str]:
    return [name for name, pat in BODY_LOCATION_PATTERNS if pat.search(text or "")]


_SPECIALTY_QUERY_RULES: list[tuple[str, str, re.Pattern[str]]] = [
    ("dermatologist", "Dermatologist", re.compile(r"\b(skin|rash|itch|allergy|eczema|acne|dermat|blister|fungal|hives)\b", re.IGNORECASE)),
    ("cardiologist", "Cardiologist", re.compile(r"\b(heart|cardio|bp|blood pressure|palpitation|hypertension)\b", re.IGNORECASE)),
    ("pulmonologist", "Pulmonologist", re.compile(r"\b(lung|asthma|wheez|copd|pulmon|chest infection|persistent cough|tuberculosis|tb)\b", re.IGNORECASE)),
    ("neurologist", "Neurologist", re.compile(r"\b(brain|nerve|migraine|neuro|vertigo|seizure history|numbness)\b", re.IGNORECASE)),
    ("orthopedic", "Orthopedic Specialist", re.compile(r"\b(bone|joint|knee|fracture|back pain|spine|ortho|arthritis)\b", re.IGNORECASE)),
    ("pediatrician", "Pediatrician", re.compile(r"\b(child|baby|infant|kid|toddler|pediatr|paediatr)\b", re.IGNORECASE)),
    ("gynecologist", "Gynecologist", re.compile(r"\b(pregnan|period|menstru|gynec|gynaec|matern|women'?s health|pcos)\b", re.IGNORECASE)),
    ("ent", "ENT Specialist", re.compile(r"\b(ear|nose|throat|sinus|tonsil|ent)\b", re.IGNORECASE)),
    ("ophthalmologist", "Ophthalmologist", re.compile(r"\b(eye|vision|blurry|cataract|red eye|ophthalm)\b", re.IGNORECASE)),
    ("dentist", "Dentist", re.compile(r"\b(tooth|teeth|gum|dental|dentist|cavity)\b", re.IGNORECASE)),
    ("psychiatrist", "Psychiatrist", re.compile(r"\b(mental|anxiety|depress|stress|insomnia|psychiatr|panic)\b", re.IGNORECASE)),
    ("gastroenterologist", "Gastroenterologist", re.compile(r"\b(stomach|acidity|ulcer|liver|digest|gastro|diarrhea|constipation)\b", re.IGNORECASE)),
    ("endocrinologist", "Endocrinologist", re.compile(r"\b(diabetes|sugar|thyroid|hormone|endocrin)\b", re.IGNORECASE)),
    ("nephrologist", "Nephrologist", re.compile(r"\b(kidney|renal|urine|urinary|dialysis|nephro)\b", re.IGNORECASE)),
    ("oncologist", "Oncologist", re.compile(r"\b(cancer|tumor|oncolog|chemo)\b", re.IGNORECASE)),
]


def _infer_specialty_from_query(text: str) -> dict[str, str] | None:
    for key, label, pat in _SPECIALTY_QUERY_RULES:
        if pat.search(text or ""):
            return {"key": key, "label": label}
    return None


def detect_patient_intent(text: str, has_symptoms: bool, hosp_intent: dict | None, emergency: bool) -> str:
    low = (text or "").lower()
    if emergency:
        return "emergency"
    if hosp_intent:
        return "hospital_search"
    if re.search(r"\b(book|appointment|slot|schedule a visit)\b", low):
        return "appointment_booking"
    if re.search(r"\b(report|lab result|blood report|pdf|cbc report|hba1c report)\b", low):
        return "report_inquiry"
    if re.search(r"\b(which doctor|specialist|difference between|compare)\b", low):
        return "specialist_recommendation"
    if re.search(r"\b(which test|what test|screening|medical test)\b", low):
        return "test_inquiry"
    if re.search(r"\b(prevent|prevention|avoid|precaution|vaccine|diet|hygiene|health tips)\b", low):
        return "prevention_awareness"
    if has_symptoms:
        return "symptom_assessment"
    if re.search(r"\b(hi|hello|hey|vanakkam|namaste|namaskaram|namaskara)\b", low):
        return "greeting"
    return "general_health_query"


def extract_structured_symptoms(message: str, fallback_lang: str = "en") -> dict[str, Any]:
    """Full NLP structured symptom JSON (symptoms, duration, severity, body locations, negation, intent)."""
    interp = semantic_interpreter.interpret(message, fallback_lang=fallback_lang)
    body_locations = detect_body_locations(message)
    safety = safety_module.check_input(message)
    hosp_intent = user_interaction_module.parse_hospital_request(message)
    intent = detect_patient_intent(message, bool(interp.present_symptoms), hosp_intent, bool(safety["emergency"]))

    return {
        "symptoms": [s.symptom_id for s in interp.present_symptoms],
        "symptom_details": [s.__dict__ for s in interp.present_symptoms],
        "negated_symptoms": [s.symptom_id for s in interp.negated_symptoms],
        "duration": interp.duration_text,
        "duration_days": interp.duration_days,
        "severity": interp.severity,
        "age_group": interp.age_group,
        "measured_temp": interp.measured_temp,
        "body_locations": body_locations,
        "language": interp.detected_language,
        "language_confidence": interp.language_confidence,
        "intent": intent,
        "associated_symptom_groups": interp.associated_symptom_groups,
        "additional_context": list(interp.medical_history) + list(interp.risk_factors),
        "skipped": interp.skipped,
        "safety_flags": safety["flags"],
        "emergency": bool(safety["emergency"]),
        "self_harm": bool(safety["self_harm"]),
    }


# Localized quick-reply buttons for Yes / No / Not sure follow-ups
QUICK_REPLIES_I18N: dict[str, list[str]] = {
    "en": ["Yes", "No", "Not sure"],
    "ta": ["ஆம்", "இல்லை", "உறுதியாக தெரியவில்லை"],
    "hi": ["हाँ", "नहीं", "पता नहीं"],
    "te": ["అవును", "కాదు", "ఖచ్చితంగా తెలియదు"],
    "kn": ["ಹೌದು", "ಇಲ್ಲ", "ಖಚಿತವಾಗಿ ಗೊತ್ತಿಲ್ಲ"],
    "ml": ["അതെ", "ഇല്ല", "ഉറപ്പില്ല"],
    "ar": ["نعم", "لا", "غير متأكد"],
    "fr": ["Oui", "Non", "Pas sûr"],
}

_YES_RE = re.compile(r"^\s*(yes|yep|yeah|y|haan|ha|aam|avunu|athe|howdu|oui|ஆம்|हाँ|అవును|അതെ|ಹೌದು|نعم)[\s.!?,]*$", re.IGNORECASE)
_NO_RE = re.compile(r"^\s*(no|nope|nah|n|nahi|nahin|illa|illai|ledu|non|இல்லை|नहीं|లేదు|ഇല്ല|ಇಲ್ಲ|لا)[\s.!?,]*$", re.IGNORECASE)
_UNSURE_RE = re.compile(r"^\s*(not sure|maybe|unsure|skip|don'?t know|dont know|pata nahi|theriyala|pas s[uû]r|غير متأكد|உறுதியாக தெரியவில்லை|पता नहीं)[\s.!?,]*$", re.IGNORECASE)


def _format_plain_summary(assessment: dict[str, Any], language: str) -> str:
    """Short, warm, everyday-language reply (1-3 sentences, ~20-45 words, zero jargon)."""
    st = assessment.get("state") or {}
    present = [symptom_disease_mapping.get_symptom_label(s).lower() for s in (st.get("primary_symptoms", []) + st.get("secondary_symptoms", []))]
    dur = st.get("duration_text") or ""
    fq = assessment.get("follow_up_questions") or []
    urgency = assessment.get("urgency_level", "routine")

    sym_str = ", ".join(present[:3]) if present else "your symptoms"
    if dur:
        first = f"Your symptoms include {sym_str} for {dur}."
    else:
        first = f"I noted {sym_str}."

    if fq:
        second = "A medical check-up may be helpful. " if urgency in {"prompt", "urgent"} else "Let me ask one quick thing. "
        return f"{first}\n\n{second}{fq[0]}"

    conds = [c["name"] for c in (assessment.get("possible_conditions") or [])[:2]]
    if conds:
        return f"{first}\n\nA doctor can evaluate possible causes such as {', '.join(conds)}. Please arrange a check-up if symptoms continue."
    return f"{first}\n\nPlease consider seeing a doctor if symptoms continue or get worse."


def _build_plain_why(assessment: dict[str, Any]) -> str:
    conds = assessment.get("possible_conditions") or []
    if not conds:
        return "This guidance is based on the symptoms you shared and general public health awareness rules."
    top = conds[0]
    matched = ", ".join(top.get("matching_symptoms") or [])
    return f"These possibilities are listed because your reported symptoms ({matched or 'shared signs'}) overlap with them. Only a doctor can confirm the cause."


def _build_when_to_seek_help(assessment: dict[str, Any]) -> str:
    if assessment.get("urgency_level") == "urgent":
        return "Please seek same-day medical care. Call 112 or 108 right away if chest pain, trouble breathing, heavy bleeding, confusion, or fainting occurs."
    if assessment.get("urgency_level") == "prompt":
        return "Arrange a doctor visit within 24 hours, especially if fever continues past 3 days. Call 112 or 108 immediately for any severe warning signs."
    return "See a doctor if symptoms worsen, last more than 2–3 days, or new warning signs appear. Call 112 or 108 for emergencies."


def _apply_yes_no_reply(message: str, previous_state: dict[str, Any] | None) -> tuple[list[str], list[str], bool]:
    """Interpret 'Yes' / 'No' / 'Not sure' against the last asked follow-up symptom key."""
    last_key = (previous_state or {}).get("last_asked_key") or ""
    if not last_key or last_key not in symptom_disease_mapping.symptom_lexicon:
        return [], [], False
    if _YES_RE.match(message or ""):
        return [last_key], [], True
    if _NO_RE.match(message or ""):
        return [], [last_key], True
    if _UNSURE_RE.match(message or ""):
        return [], [], True
    return [], [], False


def run_rule_based_assessment(structured: dict[str, Any], previous_state: dict[str, Any] | None = None, raw_message: str = "") -> dict[str, Any]:
    """Independent rule-based + Entropy-Weighted Naive Bayes assessment (NEVER a confirmed diagnosis)."""
    if structured["emergency"] or structured["self_harm"]:
        return {
            "emergency": True,
            "self_harm": bool(structured["self_harm"]),
            "urgency_level": "emergency",
            "is_diagnosis": False,
            "safety_rules_triggered": structured["safety_flags"],
            "possible_conditions": [],
            "doctor_recommendations": [],
            "recommended_tests": [],
            "follow_up_questions": [],
            "quick_replies": [],
            "missing_information": [],
            "why_summary": "",
            "when_to_seek_help": "Call 112 or 108 immediately, or visit the nearest emergency hospital.",
            "explanation": safety_module.emergency_notice(structured["language"], self_harm=bool(structured["self_harm"])),
            "disclaimer": safety_module.disclaimer(structured["language"]),
        }

    # Merge with persistent consultation state
    st = {
        "primary_symptoms": list((previous_state or {}).get("primary_symptoms") or []),
        "secondary_symptoms": list((previous_state or {}).get("secondary_symptoms") or []),
        "negated_symptoms": list((previous_state or {}).get("negated_symptoms") or []),
        "duration_text": (previous_state or {}).get("duration_text") or "",
        "duration_days": (previous_state or {}).get("duration_days"),
        "severity": (previous_state or {}).get("severity") or "unspecified",
        "age_group": (previous_state or {}).get("age_group") or "unspecified",
        "medical_history": list((previous_state or {}).get("medical_history") or []),
        "risk_factors": list((previous_state or {}).get("risk_factors") or []),
        "followups_asked": list((previous_state or {}).get("followups_asked") or []),
        "measured_temp": (previous_state or {}).get("measured_temp") or "",
        "last_asked_key": (previous_state or {}).get("last_asked_key") or "",
    }
    yn_pos, yn_neg, yn_hit = _apply_yes_no_reply(raw_message, previous_state)
    all_new_pos = list(structured["symptoms"]) + [s for s in yn_pos if s not in structured["symptoms"]]
    all_new_neg = list(structured["negated_symptoms"]) + [s for s in yn_neg if s not in structured["negated_symptoms"]]

    for sid in all_new_pos:
        if sid in st["negated_symptoms"]:
            st["negated_symptoms"].remove(sid)
        if sid not in st["primary_symptoms"] and sid not in st["secondary_symptoms"]:
            (st["primary_symptoms"] if len(st["primary_symptoms"]) < 2 else st["secondary_symptoms"]).append(sid)
    for sid in all_new_neg:
        if sid in st["primary_symptoms"]:
            st["primary_symptoms"].remove(sid)
        if sid in st["secondary_symptoms"]:
            st["secondary_symptoms"].remove(sid)
        if sid not in st["negated_symptoms"]:
            st["negated_symptoms"].append(sid)
    if yn_hit:
        st["last_asked_key"] = ""
    if structured["duration"]:
        st["duration_text"] = structured["duration"]
        st["duration_days"] = structured["duration_days"]
    if structured["severity"] != "unspecified":
        st["severity"] = structured["severity"]
    if structured["age_group"] != "unspecified":
        st["age_group"] = structured["age_group"]
    if structured["measured_temp"]:
        st["measured_temp"] = structured["measured_temp"]

    all_present = st["primary_symptoms"] + st["secondary_symptoms"]
    conditions = probabilistic_scorer.score_conditions(
        present_symptoms=all_present,
        negated_symptoms=st["negated_symptoms"],
        duration_days=st["duration_days"],
        age_group=st["age_group"],
        severity=st["severity"],
    )

    missing_info: list[str] = []
    if all_present and not st["duration_text"]:
        missing_info.append("duration")
    if all_present and st["severity"] == "unspecified":
        missing_info.append("severity")
    if all_present and st["age_group"] == "unspecified":
        missing_info.append("age_group")

    # Rule-based escalation checks
    rules_triggered: list[str] = []
    urgency = "routine"
    if st["duration_days"] and st["duration_days"] >= 3 and "fever" in all_present:
        urgency = "prompt"
        rules_triggered.append("fever_duration_gte_3_days")
    if st["duration_days"] and st["duration_days"] >= 14 and "cough" in all_present:
        urgency = "prompt"
        rules_triggered.append("persistent_cough_gte_14_days_tb_screen")
    if st["severity"] == "severe":
        urgency = "urgent"
        rules_triggered.append("severe_reported_symptom")
    if st["age_group"] in {"infant", "pregnant", "elderly"} and all_present:
        urgency = "prompt" if urgency == "routine" else urgency
        rules_triggered.append(f"high_priority_age_group_{st['age_group']}")
    if any(c["urgency_level"] == "urgent" for c in conditions[:2]):
        urgency = "urgent"
        rules_triggered.append("high_urgency_candidate_overlap")

    enough = (
        len(all_present) >= 3
        or (len(all_present) >= 2 and st["duration_days"] is not None)
        or (len(all_present) >= 1 and len(st["followups_asked"]) >= 3)
        or (yn_hit and len(st["followups_asked"]) >= 2)
        or st["severity"] == "severe"
    )
    stage = "assessment" if (all_present and enough) else ("gathering" if all_present else "info")
    asked_keys, followups = ([], [])
    quick_replies: list[str] = []
    if all_present and not enough:
        asked_keys, followups = adaptive_response_module.select_best_followup(
            st, conditions, FOLLOWUP_QUESTIONS, language=structured["language"], max_questions=1
        )
        for k in asked_keys:
            if k not in st["followups_asked"]:
                st["followups_asked"].append(k)
        if asked_keys:
            st["last_asked_key"] = asked_keys[0]
            # Show Yes / No / Not sure quick reply chips for binary symptom questions
            if asked_keys[0] not in {"duration", "age_group"}:
                quick_replies = QUICK_REPLIES_I18N.get(structured["language"], QUICK_REPLIES_I18N["en"])

    specs = recommend_specialists(all_present, conditions, st["age_group"], st["medical_history"]) if (all_present and enough) else []
    tests = recommend_tests(all_present, conditions, st["duration_days"]) if (all_present and enough) else []
    explainability = adaptive_response_module.build_explainability_summary(conditions)

    result_obj = {
        "emergency": False,
        "self_harm": False,
        "stage": stage,
        "urgency_level": urgency,
        "is_diagnosis": False,
        "safety_rules_triggered": rules_triggered,
        "missing_information": missing_info,
        "state": st,
        "possible_conditions": conditions,
        "doctor_recommendations": specs,
        "recommended_tests": tests,
        "follow_up_questions": followups,
        "quick_replies": quick_replies,
        "explainability": explainability,
        "disclaimer": safety_module.disclaimer(structured["language"]),
    }
    result_obj["why_summary"] = _build_plain_why(result_obj)
    result_obj["when_to_seek_help"] = _build_when_to_seek_help(result_obj)
    return result_obj


def _explain_with_groq(user_message: str, assessment: dict[str, Any], language: str) -> str | None:
    """Optional Groq explanation wrapper — strictly explains verified structured assessment."""
    settings = get_settings()
    if not settings.groq_api_key or settings.ai_provider.lower() == "local":
        return None
    try:
        from groq import Groq

        client = Groq(api_key=settings.groq_api_key, timeout=settings.ai_timeout_seconds)
        cond_names = ", ".join(c["name"] for c in assessment.get("possible_conditions", [])[:3]) or "none yet"
        fq = assessment.get("follow_up_questions", [])
        sys_prompt = (
            "You are Arogya AI, an educational public health assistant (NOT a doctor). "
            f"Reply warmly and briefly (1-3 sentences max) in language code '{language}'. "
            "Never diagnose, never prescribe medicines/dosages, never invent hospitals/doctors. "
            "Ask AT MOST ONE follow-up question if provided."
        )
        user_prompt = (
            f"Patient message: {user_message}\n"
            f"Structured assessment (non-diagnostic): urgency={assessment.get('urgency_level')}, "
            f"preliminary_conditions={cond_names}, suggested_followup={fq[0] if fq else 'none'}"
        )
        res = client.chat.completions.create(
            model=settings.groq_model,
            messages=[{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_prompt}],
            temperature=0.3,
            max_tokens=260,
        )
        raw = (res.choices[0].message.content or "").strip()
        if not raw:
            return None
        safe_txt, _mod, _flags = safety_module.validate_output(raw, language)
        return safe_txt
    except Exception as exc:
        logger.warning("Groq explanation fallback (%s)", type(exc).__name__)
        return None


def generate_chat_response(
    message: str,
    requested_language: str,
    previous_state: dict[str, Any] | None,
    *,
    lat: float | None = None,
    lon: float | None = None,
) -> dict[str, Any]:
    """Full hybrid pipeline: NLP -> Safety -> Rules/Entropy NB -> Hospitals/Specialists -> Optional LLM."""
    req = user_interaction_module.normalize_request(
        message=message,
        requested_language=requested_language,
        session_id="tmp",
        lat=lat,
        lon=lon,
    )
    structured = extract_structured_symptoms(req.message, fallback_lang="en")
    target_lang = req.explicit_language or (
        req.requested_language if req.requested_language != "auto" else structured["language"]
    )
    structured["language"] = target_lang

    # 1. Immediate emergency priority — NEVER delayed by hospitals or LLM
    if structured["emergency"] or structured["self_harm"]:
        return {
            "reply": safety_module.emergency_notice(target_lang, self_harm=structured["self_harm"]),
            "language": target_lang,
            "detected_language": structured["language"],
            "engine": "safety",
            "emergency": True,
            "structured": structured,
            "assessment": run_rule_based_assessment(structured, None),
            "hospitals": None,
            "request_location": False,
            "expandable_sections": [],
            "disclaimer": safety_module.disclaimer(target_lang),
        }

    # 2. Inline verified hospital + specialty-aware discovery (real OSM/Nominatim only)
    if req.hospital_intent:
        hi = req.hospital_intent
        detected_spec = _infer_specialty_from_query(req.message)
        spec_key = detected_spec["key"] if detected_spec else ""
        spec_label = detected_spec["label"] if detected_spec else ""
        spec_lead = f"A **{spec_label}** is typically the relevant specialist for this concern. " if spec_label else ""

        if lat is not None and lon is not None:
            try:
                h_res = hosp_svc.discover_nearby_hospitals(
                    lat, lon, facility_type=hi["facility_type"], specialty=spec_key,
                    config={"HOSPITALS_TIMEOUT_SECONDS": get_settings().hospitals_timeout_seconds, "GOOGLE_MAPS_API_KEY": get_settings().google_maps_api_key},
                )
                spec_note = (
                    f" ({h_res['specialty_verified_matches']} explicitly tagged for {spec_label} in OpenStreetMap; confirm specialist availability by phone.)"
                    if spec_label
                    else " Confirm specialist availability and hours by phone before visiting."
                )
                return {
                    "reply": safety_module.attach_disclaimer(
                        f"{spec_lead}Found {h_res['count']} real nearby facility/facilities ({h_res['source']}).{spec_note}",
                        target_lang,
                    ),
                    "language": target_lang,
                    "detected_language": structured["language"],
                    "engine": "hospitals",
                    "emergency": False,
                    "structured": structured,
                    "assessment": {"doctor_recommendations": [{"specialist": spec_label}] if spec_label else [], "is_diagnosis": False},
                    "hospitals": h_res,
                    "request_location": False,
                    "expandable_sections": [],
                    "disclaimer": safety_module.disclaimer(target_lang),
                }
            except Exception:
                return {
                    "reply": safety_module.attach_disclaimer(
                        f"{spec_lead}Live hospital lookup is temporarily unavailable. I never display fabricated hospitals — please try again shortly or call 112 / 108 in an emergency.",
                        target_lang,
                    ),
                    "language": target_lang,
                    "detected_language": structured["language"],
                    "engine": "hospitals",
                    "emergency": False,
                    "structured": structured,
                    "assessment": None,
                    "hospitals": None,
                    "request_location": False,
                    "expandable_sections": [],
                    "disclaimer": safety_module.disclaimer(target_lang),
                }
        if hi["location_query"]:
            try:
                glat, glon, label = hosp_svc.geocode_location(hi["location_query"])
                h_res = hosp_svc.discover_nearby_hospitals(
                    glat, glon, facility_type=hi["facility_type"], specialty=spec_key,
                    config={"HOSPITALS_TIMEOUT_SECONDS": get_settings().hospitals_timeout_seconds, "GOOGLE_MAPS_API_KEY": get_settings().google_maps_api_key},
                )
                h_res["resolved_location"] = label
                spec_note = (
                    f" ({h_res['specialty_verified_matches']} tagged for {spec_label} in OpenStreetMap — confirm specialist availability by phone.)"
                    if spec_label
                    else ""
                )
                return {
                    "reply": safety_module.attach_disclaimer(
                        f"{spec_lead}Found {h_res['count']} real healthcare facility/facilities near **{label}** ({h_res['source']}).{spec_note}",
                        target_lang,
                    ),
                    "language": target_lang,
                    "detected_language": structured["language"],
                    "engine": "hospitals",
                    "emergency": False,
                    "structured": structured,
                    "assessment": {"doctor_recommendations": [{"specialist": spec_label}] if spec_label else [], "is_diagnosis": False},
                    "hospitals": h_res,
                    "request_location": False,
                    "expandable_sections": [],
                    "disclaimer": safety_module.disclaimer(target_lang),
                }
            except Exception:
                pass
        ask_loc = (
            f"{spec_lead}May I access your current location to find nearby hospitals or clinics? You can also type your city or PIN code."
        )
        return {
            "reply": safety_module.attach_disclaimer(ask_loc, target_lang),
            "language": target_lang,
            "detected_language": structured["language"],
            "engine": "hospitals",
            "emergency": False,
            "structured": structured,
            "assessment": {"doctor_recommendations": [{"specialist": spec_label}] if spec_label else [], "is_diagnosis": False},
            "hospitals": None,
            "request_location": True,
            "expandable_sections": [],
            "disclaimer": safety_module.disclaimer(target_lang),
        }

    # 3. Direct specialist or test educational guidance
    spec_qa = answer_specialist_question(req.message, target_lang)
    if spec_qa:
        return {
            "reply": safety_module.attach_disclaimer(spec_qa["reply"], target_lang),
            "language": target_lang,
            "detected_language": structured["language"],
            "engine": "knowledge_base",
            "emergency": False,
            "structured": structured,
            "assessment": {"doctor_recommendations": spec_qa["doctor_recommendations"], "is_diagnosis": False},
            "hospitals": None,
            "request_location": False,
            "expandable_sections": spec_qa["expandable_sections"],
            "disclaimer": safety_module.disclaimer(target_lang),
        }

    test_qa = answer_test_question(req.message, target_lang)
    if test_qa:
        return {
            "reply": safety_module.attach_disclaimer(test_qa["reply"], target_lang),
            "language": target_lang,
            "detected_language": structured["language"],
            "engine": "knowledge_base",
            "emergency": False,
            "structured": structured,
            "assessment": {"recommended_tests": test_qa["recommended_tests"], "is_diagnosis": False},
            "hospitals": None,
            "request_location": False,
            "expandable_sections": test_qa["expandable_sections"],
            "disclaimer": safety_module.disclaimer(target_lang),
        }

    # 4. Structured Assessment (Rule Engine + Entropy-Weighted Naive Bayes)
    assessment = run_rule_based_assessment(structured, None if req.reset_topic else previous_state, raw_message=req.message)
    reply_text = ""
    expandable: list[dict[str, str]] = []
    engine_used = "hybrid_local"

    low_msg = req.message.lower()
    if assessment.get("state", {}).get("primary_symptoms"):
        llm_txt = _explain_with_groq(req.message, assessment, target_lang)
        if llm_txt:
            reply_text = llm_txt
            engine_used = "hybrid_groq"
        else:
            reply_text = _format_plain_summary(assessment, target_lang)
    else:
        # Check curated public health topics (disease info, health tips, medicine safety, emergency signs)
        topic_reply = _curated_topic_reply(low_msg, target_lang)
        if topic_reply:
            reply_text, expandable = topic_reply
            engine_used = "knowledge_base"
        else:
            greetings = {
                "en": "Hello! Tell me how you're feeling, ask about diseases, prevention, doctors, or tests, or find nearby hospitals.",
                "ta": "வணக்கம்! உங்கள் அறிகுறிகளைச் சொல்லுங்கள், நோய்கள், மருத்துவர்கள் அல்லது அருகிலுள்ள மருத்துவமனைகள் பற்றி கேளுங்கள்.",
                "hi": "नमस्ते! अपने लक्षण बताएं, रोगों, बचाव, डॉक्टरों या नज़दीकी अस्पतालों के बारे में पूछें।",
                "te": "నమస్కారం! మీ లక్షణాలు చెప్పండి, వ్యాధులు, వైద్యులు లేదా సమీప ఆసుపత్రుల గురించి అడగండి.",
                "kn": "ನಮಸ್ಕಾರ! ನಿಮ್ಮ ಲಕ್ಷಣಗಳನ್ನು ತಿಳಿಸಿ, ರೋಗಗಳು, ವೈದ್ಯರು ಅಥವಾ ಹತ್ತಿರದ ಆಸ್ಪತ್ರೆಗಳ ಬಗ್ಗೆ ಕೇಳಿ.",
                "ml": "നമസ്കാരം! നിങ്ങളുടെ ലക്ഷണങ്ങൾ പറയൂ, രോഗങ്ങൾ, ഡോക്ടർമാർ, അല്ലെങ്കിൽ സമീപ ആശുപത്രികളെക്കുറിച്ച് ചോദിക്കൂ.",
                "ar": "مرحباً! أخبرني بما تشعر به، أو اسأل عن الأمراض والوقاية والأطباء أو المستشفيات القريبة.",
                "fr": "Bonjour ! Décrivez vos symptômes, ou posez vos questions sur les maladies, la prévention, les médecins ou les hôpitaux proches.",
            }
            reply_text = greetings.get(target_lang, greetings["en"])
            engine_used = "knowledge_base"

    reply_text = safety_module.attach_disclaimer(reply_text, target_lang)
    return {
        "reply": reply_text,
        "language": target_lang,
        "detected_language": structured["language"],
        "engine": engine_used,
        "emergency": False,
        "structured": structured,
        "assessment": assessment,
        "hospitals": None,
        "request_location": False,
        "expandable_sections": expandable,
        "disclaimer": safety_module.disclaimer(target_lang),
    }


def _curated_topic_reply(low_msg: str, lang: str) -> tuple[str, list[dict[str, str]]] | None:
    """Grounded educational replies from verified public-health rules for quick-action queries."""
    # Emergency warning signs overview
    if any(k in low_msg for k in ("warning sign", "emergency guidance", "when is it an emergency", "signes d'urgence", "علامات الطوارئ")):
        short = {
            "en": "Call **112** or **108** immediately for chest pain, trouble breathing, stroke signs (face drooping, weakness), seizures, heavy bleeding, or fainting.",
            "ta": "நெஞ்சு வலி, மூச்சுத் திணறல், பக்கவாத அறிகுறிகள், வலிப்பு, அதிக ரத்தப்போக்கு அல்லது மயக்கம் இருந்தால் உடனே **112** / **108** அழைக்கவும்.",
            "hi": "सीने में दर्द, सांस की तकलीफ, स्ट्रोक के लक्षण, दौरे, भारी रक्तस्राव या बेहोशी होने पर तुरंत **112** / **108** कॉल करें।",
            "te": "ఛాతీ నొప్పి, శ్వాస సమస్య, స్ట్రోక్ లక్షణాలు, మూర్ఛ లేదా తీవ్ర రక్తస్రావం ఉంటే వెంటనే **112** / **108** కాల్ చేయండి.",
            "kn": "ಎದೆ ನೋವು, ಉಸಿರಾಟದ ತೊಂದರೆ, ಪಾರ್ಶ್ವವಾಯು ಲಕ್ಷಣಗಳು, ಫಿಟ್ಸ್ ಅಥವಾ ತೀವ್ರ ರಕ್ತಸ್ರಾವ ಇದ್ದರೆ ತಕ್ಷಣ **112** / **108** ಕರೆ ಮಾಡಿ.",
            "ml": "നെഞ്ചുവേദന, ശ്വാസംമുട്ടൽ, സ്ട്രോക്ക് ലക്ഷണങ്ങൾ, അപസ്മാരം, അല്ലെങ്കിൽ രക്തസ്രാവം ഉണ്ടെങ്കിൽ ഉടൻ **112** / **108** വിളിക്കുക.",
            "ar": "اتصل فوراً بـ **112** أو **108** في حالات ألم الصدر، ضيق التنفس، علامات السكتة الدماغية، التشنجات، النزيف الشديد أو الإغماء.",
            "fr": "Appelez immédiatement le **112** ou **108** en cas de douleur thoracique, difficulté à respirer, signes d'AVC, convulsions, hémorragie ou évanouissement.",
        }
        return short.get(lang, short["en"]), [
            {"title": "Mental health crisis helpline (India)", "content": "For emotional crisis or suicidal thoughts, call Tele-MANAS at **14416** (24×7, free, confidential)."},
        ]

    # Medicine safety info (NEVER prescribe or recommend dosages!)
    if any(k in low_msg for k in ("medicine", "medication", "tablet", "drug safety", "médicament", "دواء")):
        short = {
            "en": "I cannot prescribe medicines or suggest dosages. Always ask a licensed doctor or pharmacist before starting, changing, or stopping any medication.",
            "ta": "என்னால் மருந்துகளையோ அளவுகளையோ பரிந்துரைக்க முடியாது. எந்த மருந்தையும் தொடங்கும் முன் மருத்துவர் அல்லது மருந்தாளரிடம் கேளுங்கள்.",
            "hi": "मैं दवाइयाँ या खुराक नहीं बता सकता। कोई भी दवा शुरू करने, बदलने या रोकने से पहले डॉक्टर या फार्मासिस्ट से सलाह लें।",
            "te": "నేను మందులు లేదా మోతాదు సూచించలేను. ఏ మందైనా తీసుకునే ముందు వైద్యుడిని లేదా ఫార్మసిస్ట్‌ను సంప్రదించండి.",
            "kn": "ನಾನು ಔಷಧಿ ಅಥವಾ ಪ್ರಮಾಣವನ್ನು ಸೂಚಿಸಲಾರೆ. ಯಾವುದೇ ಔಷಧಿ ಪ್ರಾರಂಭಿಸುವ ಮೊದಲು ವೈದ್ಯರು ಅಥವಾ ಔಷಧಿಕಾರರನ್ನು ಕೇಳಿ.",
            "ml": "എനിക്ക് മരുന്നുകളോ അളവോ നിർദ്ദേശിക്കാനാവില്ല. ഏത് മരുന്നും കഴിക്കുന്നതിന് മുമ്പ് ഡോക്ടറോട് ചോദിക്കുക.",
            "ar": "لا أستطيع وصف الأدوية أو الجرعات. استشر دائماً طبيباً أو صيدلانياً قبل بدء أو تغيير أو إيقاف أي دواء.",
            "fr": "Je ne peux pas prescrire de médicaments ni indiquer de dosages. Consultez toujours un médecin ou un pharmacien avant tout traitement.",
        }
        return short.get(lang, short["en"]), [
            {"title": "Safe medicine checklist", "content": "• Share allergies and current medicines with your doctor.\n• Never take leftover antibiotics.\n• Follow only the dose printed on your prescription."},
        ]

    # Daily health & prevention tips
    if any(k in low_msg for k in ("health tip", "prevention tip", "daily health", "hygiene", "prevent infection", "conseils santé", "نصائح صحية")):
        short = {
            "en": "Core daily habits protect against many infections: drink safe water, wash hands with soap, sleep 7–8 hours, eat balanced meals, and prevent standing water near home.",
            "ta": "பாதுகாப்பான குடிநீர், சோப்பு போட்டு கை கழுவுதல், 7–8 மணி நேர தூக்கம், சமச்சீர் உணவு, மற்றும் தேங்கிய நீரை அகற்றுதல் ஆகியவை தொற்றுகளைத் தடுக்கும்.",
            "hi": "स्वच्छ पानी पिएं, साबुन से हाथ धोएं, 7–8 घंटे सोएं, संतुलित आहार लें और घर के आसपास पानी जमा न होने दें।",
            "te": "సురక్షిత నీరు త్రాగండి, సబ్బుతో చేతులు కడగండి, 7–8 గంటలు నిద్రపోండి, సమతుల ఆహారం తీసుకోండి మరియు నీరు నిల్వ ఉండకుండా చూసుకోండి.",
            "kn": "ಶುದ್ಧ ನೀರು ಕುಡಿಯಿರಿ, ಸಾಬೂನಿನಿಂದ ಕೈ ತೊಳೆಯಿರಿ, 7–8 ಗಂಟೆ ನಿದ್ರೆ ಮಾಡಿ, ಸಮತೋಲಿತ ಆಹಾರ ಸೇವಿಸಿ ಮತ್ತು ನೀರು ನಿಲ್ಲದಂತೆ ನೋಡಿಕೊಳ್ಳಿ.",
            "ml": "ശുദ്ധജലം കുടിക്കുക, സോപ്പിട്ട് കൈ കഴുകുക, 7–8 മണിക്കൂർ ഉറങ്ങുക, സമീകൃത ആഹാരം കഴിക്കുക, വെള്ളം കെട്ടിക്കിടക്കുന്നത് തടയുക.",
            "ar": "اشرب ماءً آمناً، واغسل يديك بالصابون، ونم 7–8 ساعات، وتناول غذاءً متوازناً، وتجنب المياه الراكدة حول المنزل.",
            "fr": "Buvez de l'eau potable, lavez-vous les mains au savon, dormez 7 à 8 heures, mangez équilibré et éliminez l'eau stagnante.",
        }
        return short.get(lang, short["en"]), [
            {"title": "Prevention & screening", "content": "• Stay up to date with recommended vaccines.\n• Check blood pressure and blood sugar regularly if over 30 or at risk."},
        ]

    # Disease catalog lookup from curated JSON knowledge repository
    conds = symptom_disease_mapping.condition_profiles
    for slug, prof in conds.items():
        name_low = prof.get("name", "").lower()
        if slug.replace("_", " ") in low_msg or (name_low and name_low in low_msg):
            syms = [symptom_disease_mapping.get_symptom_label(s) for s in list(prof.get("symptoms", {}).keys())[:5]]
            short_txt = f"**{prof['name']}:** {prof.get('rationale', '')}"
            return short_txt, [
                {"title": "Common associated symptoms", "content": ", ".join(syms) if syms else "Consult a physician for details."},
                {"title": "Recommended specialist & source", "content": f"Specialist: {prof.get('specialist', 'General Physician')}. Source: WHO / MoHFW public health awareness catalog."},
            ]

    if "disease information" in low_msg or "common disease" in low_msg:
        names = ", ".join(p["name"] for p in list(conds.values())[:8])
        return f"I can share verified awareness info on common conditions including **{names}**, and more. Ask about any disease name or open the Diseases library.", [
            {"title": "Available topics", "content": ", ".join(p["name"] for p in conds.values())},
        ]
    return None
