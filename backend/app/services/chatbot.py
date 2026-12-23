"""Hybrid AI healthcare assistant orchestrator combining:
- Negation-aware emergency & self-harm short-circuiting (112 / 108 / Tele-MANAS 14416)
- Persistent structured consultation memory (symptom_records)
- Entropy-weighted Naive Bayes disease scoring + progressive follow-ups
- Specialist & diagnostic-test discussion engines (non-diagnostic, zero fake data)
- Multi-turn follow-up resolution for local NLP mode
- Groq GPT-OSS 120B (with streaming SSE), Gemini/OpenAI, MedlinePlus RAG & local NLP fallback
- Privacy-minimized emergency_alerts telemetry
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Iterator

from flask import current_app

from app.extensions import db
from app.models import (
    ChatMessage,
    ChatSession,
    Disease,
    DoctorRecommendation,
    EmergencyAlert,
    PossibleCondition,
    RecommendedTest,
    SymptomRecord,
    User,
    utcnow,
)
from app.services.ai_provider import (
    _classify_ai_error,
    _extract_groq_error_message,
    generate_with_ai_api_detailed,
    stream_groq,
)
from app.modules import (
    knowledge_repository,
    safety_module,
    user_interaction_module,
)
from app.services.audit import record_ai_telemetry, record_disease_search
from app.services import hospitals as hosp_svc
from app.services.language_detection import LANGUAGE_NAMES, detect_language
from app.services.medlineplus import retrieve_medlineplus
from app.services.nlp_engine import (
    DISEASE_ALIASES,
    OFF_TOPIC_REDIRECTS,
    SECTION_LABELS,
    detect_intents,
)
from app.services.symptom_analyzer import (
    CONDITION_PROFILES,
    SYMPTOM_LEXICON,
    answer_specialist_question,
    answer_test_question,
    build_consultation_expandables,
    format_consultation_text_reply,
    is_unrelated_query,
    merge_and_analyze_consultation,
)
from app.services.translation import translate_text

logger = logging.getLogger(__name__)


class SessionAccessError(PermissionError):
    """Raised when a caller attempts to access a private session belonging to another user."""


def _get_or_create_session(session_id: str, user: User | None, language: str, title_hint: str) -> ChatSession:
    chat_session = ChatSession.query.filter_by(session_id=session_id).first()
    if chat_session is not None:
        if chat_session.user_id is not None:
            if user is None or chat_session.user_id != user.id:
                raise SessionAccessError("You do not have permission to access this conversation session.")
        return chat_session

    title = title_hint.strip()
    if len(title) > 50:
        title = title[:47] + "..."
    chat_session = ChatSession(
        session_id=session_id,
        user_id=user.id if user else None,
        title=title or "New chat",
        language=language,
    )
    db.session.add(chat_session)
    db.session.flush()
    return chat_session


def _load_recent_history(chat_session: ChatSession, max_turns: int) -> list[dict[str, str]]:
    messages = chat_session.messages[-(max_turns * 2):]
    return [{"role": m.role, "content": m.content} for m in messages]


def _load_symptom_state(chat_session: ChatSession) -> dict[str, Any] | None:
    rec = SymptomRecord.query.filter_by(session_pk=chat_session.id).first()
    return rec.to_dict() if rec is not None else None


def _persist_clinical_records(
    chat_session: ChatSession,
    user: User | None,
    analysis: dict[str, Any] | None,
    target_lang: str,
    emergency: bool,
    self_harm: bool,
    matched_category: str,
) -> None:
    """Persist structured symptom consultation state, possibilities, specialists, tests, and alerts."""
    try:
        if emergency:
            db.session.add(
                EmergencyAlert(
                    session_pk=chat_session.id,
                    user_id=user.id if user else None,
                    alert_type="self_harm" if self_harm else "medical_emergency",
                    matched_category=(matched_category or "red_flag")[:80],
                    language=target_lang[:10],
                    urgency_level="emergency",
                )
            )

        if analysis and analysis.get("active"):
            st = analysis["state"]
            rec = SymptomRecord.query.filter_by(session_pk=chat_session.id).first()
            if rec is None:
                rec = SymptomRecord(session_pk=chat_session.id, user_id=user.id if user else None)
                db.session.add(rec)
            rec.primary_symptoms_json = json.dumps(st["primary_symptoms"], ensure_ascii=False)
            rec.secondary_symptoms_json = json.dumps(st["secondary_symptoms"], ensure_ascii=False)
            rec.negated_symptoms_json = json.dumps(st["negated_symptoms"], ensure_ascii=False)
            rec.duration_text = (st.get("duration_text") or "")[:80]
            rec.duration_days = st.get("duration_days")
            rec.severity = (st.get("severity") or "unspecified")[:24]
            rec.age_group = (st.get("age_group") or "unspecified")[:24]
            rec.medical_history_json = json.dumps(st.get("medical_history") or [], ensure_ascii=False)
            rec.risk_factors_json = json.dumps(st.get("risk_factors") or [], ensure_ascii=False)
            rec.followups_asked_json = json.dumps(st.get("followups_asked") or [], ensure_ascii=False)
            rec.measured_temp = (st.get("measured_temp") or "")[:32]
            rec.consultation_stage = "emergency" if emergency else analysis["stage"]
            rec.urgency_level = "emergency" if emergency else analysis["urgency_level"]
            rec.language = target_lang[:10]
            rec.updated_at = utcnow()

            # Refresh latest snapshot of possibilities, specialists, and tests for this consultation
            PossibleCondition.query.filter_by(session_pk=chat_session.id).delete()
            for c in analysis.get("possible_conditions") or []:
                db.session.add(
                    PossibleCondition(
                        session_pk=chat_session.id,
                        user_id=user.id if user else None,
                        condition_slug=c["slug"][:80],
                        condition_name=c["name"][:150],
                        score=float(c["score"]),
                        matching_symptoms_json=json.dumps(c["matching_symptoms"], ensure_ascii=False),
                        missing_symptoms_json=json.dumps(c["missing_symptoms"], ensure_ascii=False),
                        rationale=c.get("rationale") or "",
                        urgency_level=c.get("urgency_level") or "routine",
                    )
                )

            DoctorRecommendation.query.filter_by(session_pk=chat_session.id).delete()
            for d in analysis.get("doctor_recommendations") or []:
                db.session.add(
                    DoctorRecommendation(
                        session_pk=chat_session.id,
                        user_id=user.id if user else None,
                        specialist=d["specialist"][:120],
                        reason=d.get("reason") or "",
                        when_to_consult=(d.get("when_to_consult") or "")[:255],
                        urgency_level=d.get("urgency_level") or "routine",
                    )
                )

            RecommendedTest.query.filter_by(session_pk=chat_session.id).delete()
            for t in analysis.get("recommended_tests") or []:
                db.session.add(
                    RecommendedTest(
                        session_pk=chat_session.id,
                        user_id=user.id if user else None,
                        test_name=t["test_name"][:160],
                        what_it_checks=t.get("what_it_checks") or "",
                        why_considered=t.get("why_considered") or "",
                        recommended_by=(t.get("recommended_by") or "General Physician")[:120],
                        requires_evaluation=bool(t.get("requires_evaluation", True)),
                    )
                )

        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        logger.warning("Failed to persist clinical consultation records: %s", type(exc).__name__)


def _infer_followup_disease(query: str, recent_history: list[dict[str, str]]) -> str | None:
    """Resolve implicit pronoun/follow-up queries ('how to prevent it?', 'warning signs?') using history."""
    if not recent_history:
        return None
    low = (query or "").lower()
    intents = detect_intents(low)
    has_pronoun = bool(re.search(r"\b(it|this|that|same|them|about warning|what about)\b", low))
    if not intents and not has_pronoun:
        return None
    # Check if query already names a disease
    for slug, aliases in DISEASE_ALIASES.items():
        if slug in low or any(a in low for a in aliases if len(a) > 3):
            return None
    # Search most recent turns for a known disease slug/name
    for turn in reversed(recent_history[-6:]):
        txt = (turn.get("content") or "").lower()
        for slug, aliases in DISEASE_ALIASES.items():
            if slug in txt or any(a in txt for a in aliases if len(a) > 4):
                return slug
    return None


def _build_clinical_context_for_llm(analysis: dict[str, Any] | None) -> str:
    if not analysis or not analysis.get("active"):
        return ""
    d = analysis["display"]
    lines = [
        f"Stage: {analysis['stage']} | Urgency: {analysis['urgency_level']}",
        f"Primary symptoms: {', '.join(d['primary_symptoms']) or 'none'}",
        f"Secondary symptoms: {', '.join(d['secondary_symptoms']) or 'none'}",
        f"Explicitly negated (absent): {', '.join(d['negated_symptoms']) or 'none'}",
        f"Duration: {d['duration_text'] or 'not yet provided'} | Severity: {d['severity']} | Age group: {d['age_group']}",
    ]
    if d["measured_temp"]:
        lines.append(f"Measured temperature: {d['measured_temp']}")
    if d["medical_history"]:
        lines.append(f"Volunteered medical history: {', '.join(d['medical_history'])}")
    if d["risk_factors"]:
        lines.append(f"Risk factors mentioned: {', '.join(d['risk_factors'])}")
    if analysis["possible_conditions"]:
        conds = "; ".join(
            f"{c['name']} (matched: {', '.join(c['matching_symptoms'])}; score: {c['score']})"
            for c in analysis["possible_conditions"][:4]
        )
        lines.append(f"Naive Bayes preliminary possibilities (NOT confirmed diagnosis): {conds}")
    if analysis["follow_up_questions"]:
        lines.append(f"Suggested next progressive question(s) (ask 1-2 only, do NOT dump all): {' | '.join(analysis['follow_up_questions'])}")
    if analysis["doctor_recommendations"]:
        lines.append("Recommended specialist(s): " + ", ".join(s["specialist"] for s in analysis["doctor_recommendations"]))
    if analysis["recommended_tests"]:
        lines.append("Tests doctor may consider: " + ", ".join(t["test_name"] for t in analysis["recommended_tests"]))
    return "\n".join(lines)


def _merge_sources(
    db_sources: list[dict[str, str]],
    medlineplus_sources: list[dict[str, str]],
) -> list[dict[str, str]]:
    seen: set[str] = set()
    merged: list[dict[str, str]] = []
    for src in db_sources:
        url = (src.get("url") or "").strip()
        if url and url in seen:
            continue
        if url:
            seen.add(url)
        item = dict(src)
        item.setdefault("source_type", "database")
        merged.append(item)
    for src in medlineplus_sources:
        url = (src.get("url") or "").strip()
        if url and url in seen:
            continue
        if url:
            seen.add(url)
        merged.append(dict(src))
    return merged


def _has_configured_llm(cfg: dict[str, Any]) -> bool:
    mode = (cfg.get("AI_PROVIDER") or "auto").strip().lower()
    if mode == "local":
        return False
    if mode == "groq":
        return bool((cfg.get("GROQ_API_KEY") or "").strip())
    if mode == "gemini":
        return bool((cfg.get("GEMINI_API_KEY") or "").strip())
    if mode == "openai":
        return bool((cfg.get("OPENAI_API_KEY") or "").strip())
    return any(
        bool((cfg.get(k) or "").strip())
        for k in ("GROQ_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY")
    )


def _persist_turn(
    chat_session: ChatSession,
    user: User | None,
    cleaned_message: str,
    reply_text: str,
    target_lang: str,
    detected_lang: str,
    sources: list[dict[str, str]],
    engine_used: str,
    emergency: bool,
    safety_flags: list[str],
    ai_attempts: list[dict[str, Any]],
    matched_disease_id: int | None,
    matched_disease_name: str,
) -> ChatMessage:
    user_msg = ChatMessage(
        session_pk=chat_session.id,
        role="user",
        content=cleaned_message,
        language=target_lang,
        detected_language=detected_lang,
        sources_json="[]",
        engine="user",
        emergency=emergency,
        safety_flags_json=json.dumps(safety_flags),
    )
    ai_msg = ChatMessage(
        session_pk=chat_session.id,
        role="ai",
        content=reply_text,
        language=target_lang,
        detected_language=detected_lang,
        sources_json=json.dumps(sources),
        engine=engine_used,
        emergency=emergency,
        safety_flags_json=json.dumps(safety_flags),
    )
    chat_session.language = target_lang
    chat_session.updated_at = utcnow()
    if user is not None:
        user.last_active_at = utcnow()
    db.session.add(user_msg)
    db.session.add(ai_msg)
    db.session.commit()

    for att in ai_attempts:
        record_ai_telemetry(
            engine=att["provider"],
            provider_attempted=att["provider"],
            status=att["status"],
            latency_ms=att["latency_ms"],
            error_type=att["error_type"],
            language=target_lang,
            session_id=chat_session.session_id,
        )
    if engine_used in {"nlp", "naive_bayes"}:
        record_ai_telemetry(
            engine=engine_used,
            provider_attempted=None,
            status="fallback" if ai_attempts else "success",
            latency_ms=None,
            error_type=None,
            language=target_lang,
            session_id=chat_session.session_id,
        )
    elif engine_used == "safety":
        record_ai_telemetry(
            engine="safety",
            provider_attempted=None,
            status="success",
            language=target_lang,
            session_id=chat_session.session_id,
        )

    if matched_disease_id is not None and matched_disease_name:
        record_disease_search(
            query_text=cleaned_message[:120],
            matched_disease_id=matched_disease_id,
            disease_name=matched_disease_name,
            language=target_lang,
            source="chat",
        )
    return ai_msg


def _attach_db_sources_for_conditions(conditions: list[dict[str, Any]]) -> list[dict[str, str]]:
    return knowledge_repository.get_sources_for_conditions(conditions)


def _detect_explicit_language_request(text: str) -> tuple[str | None, bool]:
    named = set()
    for slug, aliases in DISEASE_ALIASES.items():
        named.add(slug)
        named.update(a for a in aliases if len(a) > 3)
    return user_interaction_module.detect_language_switch(text, named_topics=named)


def _parse_hospital_intent(text: str) -> dict[str, Any] | None:
    return user_interaction_module.parse_hospital_request(text)


def _resolve_inline_hospitals(
    intent: dict[str, Any],
    lat: float | None,
    lon: float | None,
    config: dict[str, Any],
) -> tuple[str, dict[str, Any] | None, bool]:
    """Run real hospital discovery (never fabricated) and return (short_reply, hospitals_payload, request_location)."""
    ftype = intent["facility_type"]
    loc_query = intent["location_query"]
    resolved_label = ""

    if lat is not None and lon is not None:
        center_lat, center_lon = lat, lon
        resolved_label = "your current location"
    elif loc_query:
        try:
            center_lat, center_lon, resolved_label = hosp_svc.geocode_location(loc_query)
        except hosp_svc.HospitalServiceError as exc:
            return (
                f"I couldn't look up **{loc_query}** right now ({exc}). "
                "Please double-check the city or 6-digit PIN code, or open the **Hospitals** page to try again.",
                None,
                False,
            )
    else:
        label = "government hospitals" if ftype == "government" else ("private hospitals" if ftype == "private" else "hospitals")
        return (
            f"Sure! Tap **Share My Location** below so I can find real nearby **{label}**, "
            "or type your city, area, or 6-digit PIN code (for example, *\"hospitals in Coimbatore\"*).",
            None,
            True,
        )

    try:
        res = hosp_svc.discover_nearby_hospitals(
            center_lat,
            center_lon,
            radius_m=8000,
            facility_type=ftype,
            config=config,
        )
    except hosp_svc.HospitalServiceError as exc:
        return (
            f"The live hospital map service is temporarily unavailable ({exc}). "
            "I never list fabricated hospitals — please try again shortly or call **112 / 108** in an emergency.",
            None,
            False,
        )

    res["resolved_location"] = resolved_label
    res["facility_filter"] = ftype
    g_cnt = len(res.get("government_hospitals") or [])
    p_cnt = len(res.get("private_hospitals") or [])
    total = g_cnt + p_cnt
    if total == 0:
        reply = (
            f"I didn't find any matching **{ftype if ftype != 'all' else 'verified'}** hospitals within "
            f"{res['radius_km']} km of **{resolved_label}** in live map data ({res['source']}). "
            "Try searching a wider area or a nearby city on the **Hospitals** page."
        )
    else:
        parts = []
        if ftype in {"all", "government"}:
            parts.append(f"**{g_cnt} government**")
        if ftype in {"all", "private"}:
            parts.append(f"**{p_cnt} private**")
        reply = (
            f"I found {' and '.join(parts)} real hospital{'s' if total != 1 else ''} near **{resolved_label}** "
            f"(source: {res['source']}). Please confirm availability and phone details directly before visiting."
        )
    return reply, res, False


def _structured_payload(
    analysis: dict[str, Any] | None,
    emergency: bool = False,
    *,
    expandable_sections: list[dict[str, Any]] | None = None,
    doctor_recommendations: list[dict[str, Any]] | None = None,
    recommended_tests: list[dict[str, Any]] | None = None,
    follow_up_questions: list[str] | None = None,
    hospitals: dict[str, Any] | None = None,
    request_location: bool = False,
    show_hospitals: bool | None = None,
) -> dict[str, Any]:
    if not analysis or not analysis.get("active"):
        return {
            "symptom_analysis": None,
            "follow_up_questions": list(follow_up_questions or []),
            "possible_conditions": [],
            "doctor_recommendations": list(doctor_recommendations or []),
            "recommended_tests": list(recommended_tests or []),
            "expandable_sections": list(expandable_sections or []),
            "explainability": None,
            "hospitals": hospitals,
            "request_location": bool(request_location),
            "show_hospitals": bool(emergency if show_hospitals is None else (emergency or show_hospitals)),
            "safety_module_checked": True,
        }
    return {
        "symptom_analysis": analysis["display"],
        "follow_up_questions": list(follow_up_questions if follow_up_questions is not None else analysis["follow_up_questions"]),
        "possible_conditions": analysis["possible_conditions"],
        "doctor_recommendations": list(doctor_recommendations if doctor_recommendations is not None else analysis["doctor_recommendations"]),
        "recommended_tests": list(recommended_tests if recommended_tests is not None else analysis["recommended_tests"]),
        "expandable_sections": list(expandable_sections if expandable_sections is not None else build_consultation_expandables(analysis)),
        "explainability": analysis.get("explainability"),
        "hospitals": hospitals,
        "request_location": bool(request_location),
        "show_hospitals": bool(emergency or analysis["show_hospitals"] or show_hospitals),
        "safety_module_checked": True,
    }


def _prepare_context(
    cleaned_message: str,
    requested_language: str | None,
    session_id: str,
    user: User | None,
    lat: float | None = None,
    lon: float | None = None,
) -> dict[str, Any]:
    cfg = current_app.config
    min_ctx = float(cfg.get("NLP_CONTEXT_MIN_SCORE", 0.14))
    max_turns = int(cfg.get("MAX_HISTORY_TURNS", 8))

    detected_lang, detect_conf = detect_language(cleaned_message, fallback="en")
    explicit_lang, is_prev_lang_switch = _detect_explicit_language_request(cleaned_message)
    if explicit_lang:
        target_lang = explicit_lang
    else:
        target_lang = requested_language if (requested_language and requested_language != "auto") else detected_lang

    chat_session = _get_or_create_session(session_id, user, target_lang, cleaned_message)
    recent_history = _load_recent_history(chat_session, max_turns)

    # 1. Module 7 — Negation-aware emergency & self-harm check BEFORE hospital lookup, scoring, or LLM calls
    safety_check = safety_module.check_input(cleaned_message)
    safety_flags: list[str] = list(safety_check["flags"])
    emergency = bool(safety_check["emergency"])
    self_harm = bool(safety_check["self_harm"])
    matched_cat = safety_check.get("matched_category") or ""

    if self_harm or emergency:
        return {
            "short_circuit": True,
            "chat_session": chat_session,
            "detected_lang": detected_lang,
            "detect_conf": detect_conf,
            "target_lang": target_lang,
            "safety_check": safety_check,
            "safety_flags": safety_flags,
            "emergency": True,
            "self_harm": self_harm,
            "matched_category": matched_cat,
            "analysis": None,
            "reply_text": safety_module.emergency_notice(target_lang, self_harm=self_harm),
            "sources": [],
            "engine_used": "safety",
            "translated": True,
            "expandable_sections": [],
            "doctor_recommendations": [],
            "recommended_tests": [],
            "follow_up_questions": [],
            "hospitals": None,
            "request_location": False,
        }

    # 2. Inline verified hospital discovery (real Overpass/Nominatim/Google Places only — zero fakes)
    hosp_intent = _parse_hospital_intent(cleaned_message)
    if hosp_intent is not None:
        h_reply, h_data, req_loc = _resolve_inline_hospitals(hosp_intent, lat, lon, cfg)
        return {
            "short_circuit": True,
            "chat_session": chat_session,
            "detected_lang": detected_lang,
            "detect_conf": detect_conf,
            "target_lang": target_lang,
            "safety_check": safety_check,
            "safety_flags": safety_flags,
            "emergency": False,
            "self_harm": False,
            "matched_category": "",
            "analysis": None,
            "reply_text": safety_module.attach_disclaimer(h_reply, target_lang),
            "sources": [],
            "engine_used": "hospitals",
            "translated": True,
            "expandable_sections": [],
            "doctor_recommendations": [],
            "recommended_tests": [],
            "follow_up_questions": [],
            "hospitals": h_data,
            "request_location": req_loc,
        }

    # 3. Direct explicit follow-up language switch ("Can you explain this in Malayalam?")
    prev_ai_text = ""
    if is_prev_lang_switch and explicit_lang and recent_history:
        for turn in reversed(recent_history):
            if turn.get("role") == "ai" and turn.get("content"):
                prev_ai_text = turn["content"]
                break

    # 4. Specialist comparison / 'which doctor' & screening test Q&A (all 15 specialties)
    spec_qa = None if is_prev_lang_switch else answer_specialist_question(cleaned_message, language=target_lang)
    test_qa = None if (is_prev_lang_switch or spec_qa) else answer_test_question(cleaned_message, language=target_lang)

    # 5. Structured Symptom Analysis + Entropy-Weighted Naive Bayes Consultation State
    #    Topic-switch guard: do not pollute standalone Q&A (diet, doctor compare, lang switch) with stale fever state
    prev_state = _load_symptom_state(chat_session)
    reset_topic = bool(re.search(r"\b(new topic|different question|forget that|start over|change topic)\b", cleaned_message, re.IGNORECASE))
    if spec_qa or test_qa or is_prev_lang_switch:
        analysis = {"active": False, "has_new_clinical_signal": False, "new_present_ids": [], "new_negated_ids": [], "state": prev_state or {}, "display": {}, "stage": "info", "urgency_level": "routine", "follow_up_questions": [], "possible_conditions": [], "doctor_recommendations": [], "recommended_tests": [], "show_hospitals": False}
    else:
        analysis = merge_and_analyze_consultation(cleaned_message, None if reset_topic else prev_state, language=target_lang)

    # 6. Multi-turn follow-up disease resolution for local NLP mode
    followup_slug = _infer_followup_disease(cleaned_message, recent_history)
    if is_prev_lang_switch and prev_ai_text and not followup_slug:
        low_prev = prev_ai_text.lower()
        for slug, aliases in DISEASE_ALIASES.items():
            if slug in low_prev or any(a in low_prev for a in aliases if len(a) > 4):
                followup_slug = slug
                break
    nlp_query = f"{followup_slug} {cleaned_message}" if followup_slug else cleaned_message

    nlp_result = knowledge_repository.search_and_retrieve(
        nlp_query,
        target_lang=target_lang,
        english_query=None,
        min_context_score=min_ctx,
    )

    # Only invoke external translation if local DB didn't match well and non-English
    english_query = None
    if (
        detected_lang != "en"
        and nlp_result.get("matched_type") == "none"
        and not analysis["active"]
        and not spec_qa
        and not test_qa
        and cfg.get("TRANSLATION_PROVIDER", "auto") != "none"
    ):
        q_tr = translate_text(cleaned_message, target_lang="en", source_lang=detected_lang, config=cfg)
        if q_tr.translated:
            english_query = q_tr.text
            nlp_result = knowledge_repository.search_and_retrieve(
                cleaned_message,
                target_lang=target_lang,
                english_query=english_query,
                min_context_score=min_ctx,
            )

    has_health_kw = (
        nlp_result.get("matched_type") in {"disease", "faq", "health_info"}
        or bool(analysis["has_new_clinical_signal"])
        or bool(spec_qa)
        or bool(test_qa)
        or bool(is_prev_lang_switch and prev_ai_text)
        or bool(detect_intents(cleaned_message))
        or bool(re.search(r"\b(doctor|specialist|hospital|test|blood|health|vaccine|diet|nutrition|exercise|sleep|medicine|tablet|fever|pain|symptom|cardio|neuro|skin|kidney|dental|ent)\b", cleaned_message, re.IGNORECASE))
    )
    unrelated = is_unrelated_query(cleaned_message, analysis["new_present_ids"], has_health_kw)

    matched_disease_id: int | None = None
    matched_disease_name = ""
    if nlp_result.get("matched_type") == "disease" and nlp_result.get("matched_id"):
        matched_disease_id = int(nlp_result["matched_id"])
        d_obj = db.session.get(Disease, matched_disease_id)
        if d_obj is not None:
            matched_disease_name = d_obj.name
    elif analysis["active"] and analysis["possible_conditions"]:
        top_slug = analysis["possible_conditions"][0]["slug"]
        d_obj = Disease.query.filter_by(slug=top_slug).first()
        if d_obj is not None:
            matched_disease_id = d_obj.id
            matched_disease_name = d_obj.name

    # Retrieve additional trusted health topic excerpts from MedlinePlus (separate module)
    mp_context, mp_sources = "", []
    if not unrelated and nlp_result.get("matched_type") != "greeting" and not spec_qa and not test_qa:
        mp_query = english_query if english_query else (cleaned_message if detected_lang == "en" else "")
        if not mp_query and analysis["active"]:
            mp_query = " ".join(SYMPTOM_LEXICON[s]["label"] for s in analysis["state"]["primary_symptoms"][:2] if s in SYMPTOM_LEXICON)
        if mp_query:
            mp_context, mp_sources = retrieve_medlineplus(mp_query, config=cfg, max_results=3)

    db_sources = list(nlp_result.get("sources") or [])
    if analysis["active"] and analysis["possible_conditions"]:
        db_sources = _merge_sources(db_sources, _attach_db_sources_for_conditions(analysis["possible_conditions"]))
    sources = _merge_sources(db_sources, mp_sources)

    db_ctx_text = nlp_result.get("context_text") or ""
    if spec_qa:
        db_ctx_text = f"SPECIALIST GUIDANCE:\n{spec_qa['reply']}\n\n{db_ctx_text}".strip()
    elif test_qa:
        db_ctx_text = f"DIAGNOSTIC TEST GUIDANCE:\n{test_qa['reply']}\n\n{db_ctx_text}".strip()
    elif is_prev_lang_switch and prev_ai_text:
        db_ctx_text = f"PREVIOUS ASSISTANT MESSAGE TO EXPLAIN IN {LANGUAGE_NAMES.get(target_lang, target_lang)}:\n{prev_ai_text}".strip()

    return {
        "short_circuit": False,
        "chat_session": chat_session,
        "recent_history": recent_history,
        "detected_lang": detected_lang,
        "detect_conf": detect_conf,
        "target_lang": target_lang,
        "explicit_lang": explicit_lang,
        "is_prev_lang_switch": is_prev_lang_switch,
        "prev_ai_text": prev_ai_text,
        "spec_qa": spec_qa,
        "test_qa": test_qa,
        "safety_check": safety_check,
        "safety_flags": safety_flags,
        "emergency": False,
        "self_harm": False,
        "matched_category": "",
        "analysis": analysis,
        "unrelated": unrelated,
        "clinical_context": _build_clinical_context_for_llm(analysis),
        "nlp_result": nlp_result,
        "db_context": db_ctx_text,
        "mp_context": mp_context,
        "sources": [] if unrelated else sources,
        "matched_disease_id": None if unrelated else matched_disease_id,
        "matched_disease_name": "" if unrelated else matched_disease_name,
    }


_PERSONAL_SYMPTOM_RE = re.compile(
    r"\b(i have|i am having|i'?m having|i feel|my |i got|experiencing|suffering|since \d|for \d|"
    r"enakku|enaku|mujhe|mera|naaku|naku|nanage|nange|enikku|eniku|amar|mala)\b|"
    r"எனக்கு|मुझे|నాకు|ನನಗೆ|എനിക്ക്|আমার|मला",
    re.IGNORECASE,
)


def _select_local_reply(prep: dict[str, Any], raw_message: str = "") -> tuple[str, str, str]:
    """Return (reply_text, engine_used, reply_lang) using specialist/test QA, Naive Bayes, or NLP."""
    target_lang = prep["target_lang"]
    nlp_result = prep["nlp_result"]
    analysis = prep["analysis"]

    if prep.get("unrelated"):
        return OFF_TOPIC_REDIRECTS.get(target_lang, OFF_TOPIC_REDIRECTS["en"]), "nlp", target_lang

    # Direct specialist comparison / 'which doctor' answers (15 specialties, zero fake doctors)
    if prep.get("spec_qa"):
        return prep["spec_qa"]["reply"], "nlp", "en"

    # Direct screening/diagnostic test guidance (for discussion with doctor)
    if prep.get("test_qa"):
        return prep["test_qa"]["reply"], "nlp", "en"

    # Explicit follow-up language switch ("Can you explain this in Malayalam?")
    if prep.get("is_prev_lang_switch") and prep.get("prev_ai_text"):
        if nlp_result.get("matched_type") == "disease" and nlp_result.get("reply_language") == target_lang:
            return nlp_result["reply"], "nlp", target_lang
        # Honest translation attempt of previous reply (never falsely claims English is translated)
        return prep["prev_ai_text"], "nlp", "en"

    # Pure negation message (e.g. "no fever", "I have no fever") — never match negated disease!
    if analysis and analysis["new_negated_ids"] and not analysis["new_present_ids"] and nlp_result.get("matched_type") != "disease":
        ruled_out = ", ".join(SYMPTOM_LEXICON[s]["label"] for s in analysis["new_negated_ids"] if s in SYMPTOM_LEXICON)
        return (
            f"Got it — no {ruled_out}. What symptoms are you currently experiencing, and for how many days?",
            "naive_bayes",
            target_lang,
        )

    has_personal = bool(_PERSONAL_SYMPTOM_RE.search(raw_message or ""))
    is_encyclopedic = nlp_result.get("matched_type") == "disease" and not has_personal and nlp_result.get("confidence", 0) >= 0.64

    if analysis and analysis["active"] and analysis["has_new_clinical_signal"] and not is_encyclopedic:
        return format_consultation_text_reply(analysis, language=target_lang, user_message=raw_message), "naive_bayes", target_lang

    return nlp_result["reply"], "nlp", nlp_result.get("reply_language", target_lang)


def _extract_ui_extras(prep: dict[str, Any]) -> dict[str, Any]:
    spec_qa = prep.get("spec_qa")
    test_qa = prep.get("test_qa")
    nlp_res = prep.get("nlp_result") or {}
    if prep.get("unrelated"):
        return {}
    if spec_qa:
        return {
            "doctor_recommendations": spec_qa.get("doctor_recommendations") or [],
            "expandable_sections": spec_qa.get("expandable_sections") or [],
            "follow_up_questions": spec_qa.get("follow_up_questions") or [],
            "show_hospitals": bool(spec_qa.get("show_hospitals")),
        }
    if test_qa:
        return {
            "recommended_tests": test_qa.get("recommended_tests") or [],
            "expandable_sections": test_qa.get("expandable_sections") or [],
            "follow_up_questions": test_qa.get("follow_up_questions") or [],
        }
    analysis = prep.get("analysis")
    if analysis and analysis.get("active") and not (
        nlp_res.get("matched_type") == "disease" and not analysis.get("has_new_clinical_signal")
    ):
        return {
            "expandable_sections": build_consultation_expandables(analysis),
        }
    return {
        "expandable_sections": nlp_res.get("expandable_sections") or [],
        "follow_up_questions": nlp_res.get("follow_up_questions") or [],
    }


def _finalize_reply(
    raw_reply: str,
    nlp_lang: str,
    target_lang: str,
    safety_check: dict[str, Any],
    safety_flags: list[str],
    emergency: bool,
    nlp_matched_type: str,
    engine_used: str,
    fallback_notice: str | None = None,
) -> tuple[str, bool]:
    cfg = current_app.config
    reply_text, was_modified, out_flags = safety_module.validate_output(raw_reply, target_lang)
    if was_modified:
        safety_flags.extend(out_flags)

    translated = True
    if nlp_lang != target_lang:
        tr_result = translate_text(reply_text, target_lang=target_lang, source_lang=nlp_lang, config=cfg)
        if tr_result.translated:
            reply_text = tr_result.text
        else:
            translated = False
            note = SECTION_LABELS["en"]["not_translated_note"]
            if note not in reply_text:
                reply_text = f"{reply_text}\n\n*{note}*"

    prefixes: list[str] = []
    if emergency:
        prefixes.append(safety_module.emergency_notice(target_lang, self_harm=False))
    if safety_check["asks_prescription"]:
        prefixes.append(safety_module.prescription_refusal(target_lang))
    if safety_check["asks_diagnosis"]:
        prefixes.append(safety_module.diagnosis_refusal(target_lang))

    if prefixes:
        if (safety_check["asks_diagnosis"] or safety_check["asks_prescription"]) and nlp_matched_type == "none" and engine_used == "nlp":
            reply_text = "\n\n".join(prefixes)
        else:
            reply_text = "\n\n".join(prefixes + [reply_text])

    if fallback_notice and engine_used in {"nlp", "naive_bayes"}:
        reply_text = f"*{fallback_notice}*\n\n{reply_text}"

    reply_text = safety_module.attach_disclaimer(reply_text, target_lang)
    return reply_text, translated


def process_chat_message(
    message: str,
    requested_language: str | None,
    session_id: str,
    user: User | None = None,
    lat: float | None = None,
    lon: float | None = None,
) -> dict[str, Any]:
    """Run the hybrid healthcare assistant pipeline and return structured JSON dict."""
    cleaned_message = (message or "").strip()
    if not cleaned_message:
        raise ValueError("Message cannot be empty.")

    cfg = current_app.config
    threshold = float(cfg.get("NLP_CONFIDENCE_THRESHOLD", 0.58))
    ai_mode = (cfg.get("AI_PROVIDER") or "auto").strip().lower()

    prep = _prepare_context(cleaned_message, requested_language, session_id, user, lat=lat, lon=lon)
    if prep["short_circuit"]:
        if prep["emergency"]:
            _persist_clinical_records(
                prep["chat_session"], user, None, prep["target_lang"],
                emergency=True, self_harm=prep["self_harm"], matched_category=prep["matched_category"],
            )
        ai_msg = _persist_turn(
            chat_session=prep["chat_session"],
            user=user,
            cleaned_message=cleaned_message,
            reply_text=prep["reply_text"],
            target_lang=prep["target_lang"],
            detected_lang=prep["detected_lang"],
            sources=[],
            engine_used=prep["engine_used"],
            emergency=prep["emergency"],
            safety_flags=prep["safety_flags"],
            ai_attempts=[],
            matched_disease_id=None,
            matched_disease_name="",
        )
        return {
            "success": True,
            "reply": prep["reply_text"],
            "message_id": ai_msg.id,
            "language": prep["target_lang"],
            "detected_language": prep["detected_lang"],
            "language_confidence": prep["detect_conf"],
            "translated": True,
            "sources": [],
            "session_id": prep["chat_session"].session_id,
            "emergency": prep["emergency"],
            "safety_flags": prep["safety_flags"],
            "engine": prep["engine_used"],
            "model": None,
            "disclaimer": safety_module.disclaimer(prep["target_lang"]),
            **_structured_payload(
                None,
                emergency=prep["emergency"],
                hospitals=prep.get("hospitals"),
                request_location=bool(prep.get("request_location")),
                show_hospitals=bool(prep.get("hospitals") or prep.get("request_location")),
            ),
        }

    nlp_result = prep["nlp_result"]
    confidence = float(nlp_result.get("confidence", 0.0))
    needs_llm = bool(nlp_result.get("needs_llm", False))
    matched_type = nlp_result.get("matched_type", "none")

    has_groq = bool((cfg.get("GROQ_API_KEY") or "").strip()) and ai_mode in {"auto", "groq"}
    prefer_llm = ai_mode in {"groq", "gemini", "openai"} and matched_type != "greeting"
    use_llm = (
        not prep.get("unrelated")
        and _has_configured_llm(cfg)
        and matched_type != "greeting"
        and (prefer_llm or has_groq or needs_llm or confidence < threshold or len(prep["recent_history"]) > 0 or prep["analysis"]["active"])
    )

    ai_attempts: list[dict[str, Any]] = []
    raw_reply = ""
    engine_used = "nlp"
    nlp_lang = nlp_result.get("reply_language", prep["target_lang"])
    fallback_notice = None

    if use_llm:
        llm_reply, llm_provider, ai_attempts = generate_with_ai_api_detailed(
            user_message=cleaned_message,
            context_text=prep["db_context"],
            history=prep["recent_history"],
            target_lang=prep["target_lang"],
            config=cfg,
            medlineplus_context=prep["mp_context"],
            clinical_context=prep["clinical_context"],
        )
        if llm_reply and llm_provider:
            raw_reply = llm_reply
            engine_used = llm_provider
            nlp_lang = prep["target_lang"]
        elif ai_attempts:
            fallback_notice = ai_attempts[-1].get("notice")

    if not raw_reply:
        raw_reply, engine_used, nlp_lang = _select_local_reply(prep, cleaned_message)

    final_reply, translated = _finalize_reply(
        raw_reply=raw_reply,
        nlp_lang=nlp_lang,
        target_lang=prep["target_lang"],
        safety_check=prep["safety_check"],
        safety_flags=prep["safety_flags"],
        emergency=False,
        nlp_matched_type=matched_type,
        engine_used=engine_used,
        fallback_notice=fallback_notice,
    )

    if not prep.get("unrelated"):
        _persist_clinical_records(
            prep["chat_session"], user, prep["analysis"], prep["target_lang"],
            emergency=False, self_harm=False, matched_category="",
        )

    ai_msg = _persist_turn(
        chat_session=prep["chat_session"],
        user=user,
        cleaned_message=cleaned_message,
        reply_text=final_reply,
        target_lang=prep["target_lang"],
        detected_lang=prep["detected_lang"],
        sources=prep["sources"],
        engine_used=engine_used,
        emergency=False,
        safety_flags=prep["safety_flags"],
        ai_attempts=ai_attempts,
        matched_disease_id=prep["matched_disease_id"],
        matched_disease_name=prep["matched_disease_name"],
    )

    model_used = None
    if engine_used == "groq":
        model_used = cfg.get("GROQ_MODEL", "openai/gpt-oss-120b")
    elif engine_used == "gemini":
        model_used = cfg.get("GEMINI_MODEL", "gemini-2.5-flash")
    elif engine_used == "openai":
        model_used = cfg.get("OPENAI_MODEL", "gpt-4o-mini")

    return {
        "success": True,
        "reply": final_reply,
        "message_id": ai_msg.id,
        "language": prep["target_lang"],
        "detected_language": prep["detected_lang"],
        "language_confidence": prep["detect_conf"],
        "translated": translated,
        "sources": prep["sources"],
        "session_id": prep["chat_session"].session_id,
        "emergency": False,
        "safety_flags": prep["safety_flags"],
        "engine": engine_used,
        "model": model_used,
        "disclaimer": safety_module.disclaimer(prep["target_lang"]),
        **_structured_payload(
            None if prep.get("unrelated") else prep["analysis"],
            emergency=False,
            **_extract_ui_extras(prep),
        ),
    }


def stream_chat_message(
    message: str,
    requested_language: str | None,
    session_id: str,
    user: User | None = None,
    lat: float | None = None,
    lon: float | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield structured SSE events ('meta', 'delta', 'done') streaming Groq tokens live."""
    cleaned_message = (message or "").strip()
    if not cleaned_message:
        yield {"event": "error", "data": {"message": "Message cannot be empty."}}
        return

    cfg = current_app.config
    ai_mode = (cfg.get("AI_PROVIDER") or "auto").strip().lower()
    prep = _prepare_context(cleaned_message, requested_language, session_id, user, lat=lat, lon=lon)

    yield {
        "event": "meta",
        "data": {
            "session_id": prep["chat_session"].session_id,
            "detected_language": prep["detected_lang"],
            "language": prep["target_lang"],
            "emergency": prep["emergency"],
        },
    }

    if prep["short_circuit"]:
        if prep["emergency"]:
            _persist_clinical_records(
                prep["chat_session"], user, None, prep["target_lang"],
                emergency=True, self_harm=prep["self_harm"], matched_category=prep["matched_category"],
            )
        ai_msg = _persist_turn(
            chat_session=prep["chat_session"],
            user=user,
            cleaned_message=cleaned_message,
            reply_text=prep["reply_text"],
            target_lang=prep["target_lang"],
            detected_lang=prep["detected_lang"],
            sources=[],
            engine_used=prep["engine_used"],
            emergency=prep["emergency"],
            safety_flags=prep["safety_flags"],
            ai_attempts=[],
            matched_disease_id=None,
            matched_disease_name="",
        )
        yield {
            "event": "done",
            "data": {
                "success": True,
                "reply": prep["reply_text"],
                "message_id": ai_msg.id,
                "language": prep["target_lang"],
                "detected_language": prep["detected_lang"],
                "translated": True,
                "sources": [],
                "session_id": prep["chat_session"].session_id,
                "emergency": prep["emergency"],
                "safety_flags": prep["safety_flags"],
                "engine": prep["engine_used"],
                "model": None,
                "disclaimer": safety_module.disclaimer(prep["target_lang"]),
                **_structured_payload(
                    None,
                    emergency=prep["emergency"],
                    hospitals=prep.get("hospitals"),
                    request_location=bool(prep.get("request_location")),
                    show_hospitals=bool(prep.get("hospitals") or prep.get("request_location")),
                ),
            },
        }
        return

    nlp_result = prep["nlp_result"]
    matched_type = nlp_result.get("matched_type", "none")
    can_stream_groq = (
        not prep.get("unrelated")
        and bool((cfg.get("GROQ_API_KEY") or "").strip())
        and ai_mode in {"auto", "groq"}
        and matched_type != "greeting"
    )

    ai_attempts: list[dict[str, Any]] = []
    streamed_chunks: list[str] = []
    engine_used = "nlp"
    nlp_lang = nlp_result.get("reply_language", prep["target_lang"])
    fallback_notice = None

    if can_stream_groq:
        t0 = time.perf_counter()
        try:
            for delta in stream_groq(
                user_message=cleaned_message,
                context_text=prep["db_context"],
                history=prep["recent_history"],
                target_lang=prep["target_lang"],
                config=cfg,
                medlineplus_context=prep["mp_context"],
                clinical_context=prep["clinical_context"],
            ):
                streamed_chunks.append(delta)
                yield {"event": "delta", "data": {"text": delta}}
            latency_ms = int((time.perf_counter() - t0) * 1000)
            if streamed_chunks:
                engine_used = "groq"
                nlp_lang = prep["target_lang"]
                ai_attempts.append(
                    {"provider": "groq", "status": "success", "latency_ms": latency_ms, "error_type": None}
                )
            else:
                ai_attempts.append(
                    {"provider": "groq", "status": "failure", "latency_ms": latency_ms, "error_type": "empty_response"}
                )
        except Exception as exc:
            latency_ms = int((time.perf_counter() - t0) * 1000)
            err_type = _classify_ai_error(exc)
            logger.warning("Groq streaming failed (%s)", err_type)
            fallback_notice = _extract_groq_error_message(err_type)
            ai_attempts.append(
                {"provider": "groq", "status": "failure", "latency_ms": latency_ms, "error_type": err_type}
            )

    raw_reply = "".join(streamed_chunks).strip()
    if not raw_reply and not prep.get("unrelated"):
        if ai_mode in {"auto", "gemini", "openai"} and matched_type != "greeting":
            llm_reply, llm_provider, extra_attempts = generate_with_ai_api_detailed(
                user_message=cleaned_message,
                context_text=prep["db_context"],
                history=prep["recent_history"],
                target_lang=prep["target_lang"],
                config={
                    **cfg,
                    "AI_PROVIDER": "gemini" if ai_mode == "gemini" else ("openai" if ai_mode == "openai" else "auto"),
                    "GROQ_API_KEY": "",
                },
                medlineplus_context=prep["mp_context"],
                clinical_context=prep["clinical_context"],
            )
            ai_attempts.extend(extra_attempts)
            if llm_reply and llm_provider:
                raw_reply = llm_reply
                engine_used = llm_provider
                nlp_lang = prep["target_lang"]
                fallback_notice = None

    if not raw_reply:
        raw_reply, engine_used, nlp_lang = _select_local_reply(prep, cleaned_message)

    final_reply, translated = _finalize_reply(
        raw_reply=raw_reply,
        nlp_lang=nlp_lang,
        target_lang=prep["target_lang"],
        safety_check=prep["safety_check"],
        safety_flags=prep["safety_flags"],
        emergency=False,
        nlp_matched_type=matched_type,
        engine_used=engine_used,
        fallback_notice=fallback_notice,
    )

    if not prep.get("unrelated"):
        _persist_clinical_records(
            prep["chat_session"], user, prep["analysis"], prep["target_lang"],
            emergency=False, self_harm=False, matched_category="",
        )

    ai_msg = _persist_turn(
        chat_session=prep["chat_session"],
        user=user,
        cleaned_message=cleaned_message,
        reply_text=final_reply,
        target_lang=prep["target_lang"],
        detected_lang=prep["detected_lang"],
        sources=prep["sources"],
        engine_used=engine_used,
        emergency=False,
        safety_flags=prep["safety_flags"],
        ai_attempts=ai_attempts,
        matched_disease_id=prep["matched_disease_id"],
        matched_disease_name=prep["matched_disease_name"],
    )

    model_used = None
    if engine_used == "groq":
        model_used = cfg.get("GROQ_MODEL", "openai/gpt-oss-120b")
    elif engine_used == "gemini":
        model_used = cfg.get("GEMINI_MODEL", "gemini-2.5-flash")
    elif engine_used == "openai":
        model_used = cfg.get("OPENAI_MODEL", "gpt-4o-mini")

    yield {
        "event": "done",
        "data": {
            "success": True,
            "reply": final_reply,
            "message_id": ai_msg.id,
            "language": prep["target_lang"],
            "detected_language": prep["detected_lang"],
            "language_confidence": prep["detect_conf"],
            "translated": translated,
            "sources": prep["sources"],
            "session_id": prep["chat_session"].session_id,
            "emergency": False,
            "safety_flags": prep["safety_flags"],
            "engine": engine_used,
            "model": model_used,
            "disclaimer": safety_module.disclaimer(prep["target_lang"]),
            **_structured_payload(
                None if prep.get("unrelated") else prep["analysis"],
                emergency=False,
                **_extract_ui_extras(prep),
            ),
        },
    }
