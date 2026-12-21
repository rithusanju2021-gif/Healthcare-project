"""Hybrid AI chatbot orchestrator combining Python NLP, Gemini/OpenAI APIs, safety, telemetry, and translation."""

from __future__ import annotations

import json
import logging
from typing import Any

from flask import current_app

from app.extensions import db
from app.models import ChatMessage, ChatSession, Disease, User, utcnow
from app.services.ai_provider import generate_with_ai_api_detailed
from app.services.audit import record_ai_telemetry, record_disease_search
from app.services.language_detection import detect_language
from app.services.nlp_engine import SECTION_LABELS, nlp_engine
from app.services.safety import (
    check_user_message,
    ensure_disclaimer,
    get_diagnosis_refusal,
    get_disclaimer,
    get_emergency_notice,
    get_prescription_refusal,
    validate_bot_response,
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


def process_chat_message(
    message: str,
    requested_language: str | None,
    session_id: str,
    user: User | None = None,
) -> dict[str, Any]:
    """Run the hybrid public health chatbot pipeline, record telemetry, and persist history."""
    cleaned_message = (message or "").strip()
    if not cleaned_message:
        raise ValueError("Message cannot be empty.")

    cfg = current_app.config
    threshold = float(cfg.get("NLP_CONFIDENCE_THRESHOLD", 0.58))
    min_ctx = float(cfg.get("NLP_CONTEXT_MIN_SCORE", 0.14))
    max_turns = int(cfg.get("MAX_HISTORY_TURNS", 6))
    ai_mode = (cfg.get("AI_PROVIDER") or "auto").strip().lower()

    # 1-2. Detect input language & determine response language
    detected_lang, detect_conf = detect_language(cleaned_message, fallback="en")
    if requested_language and requested_language != "auto":
        target_lang = requested_language
    else:
        target_lang = detected_lang

    # Enforce session ownership before reading or writing any history
    chat_session = _get_or_create_session(session_id, user, target_lang, cleaned_message)
    recent_history = _load_recent_history(chat_session, max_turns)

    # 3. Safety check on user input (emergency, self-harm, diagnosis, prescription)
    safety_check = check_user_message(cleaned_message)
    safety_flags: list[str] = list(safety_check["flags"])
    emergency = bool(safety_check["emergency"])
    self_harm = bool(safety_check["self_harm"])

    ai_attempts: list[dict[str, Any]] = []
    matched_disease_id: int | None = None
    matched_disease_name = ""

    if self_harm:
        reply_text = ensure_disclaimer(get_emergency_notice(target_lang, self_harm=True), target_lang)
        sources: list[dict[str, str]] = []
        engine_used = "safety"
        translated = True
    else:
        # 4. Translate question to English for cross-lingual search when needed
        english_query = None
        if detected_lang != "en":
            q_tr = translate_text(cleaned_message, target_lang="en", source_lang=detected_lang, config=cfg)
            if q_tr.translated:
                english_query = q_tr.text

        # 5. Search verified health database using Python NLP
        nlp_result = nlp_engine.search_and_respond(
            cleaned_message,
            target_lang=target_lang,
            english_query=english_query,
            min_context_score=min_ctx,
        )
        sources = list(nlp_result.get("sources") or [])
        context_text = nlp_result.get("context_text") or ""
        confidence = float(nlp_result.get("confidence", 0.0))
        needs_llm = bool(nlp_result.get("needs_llm", False))
        nlp_lang = nlp_result.get("reply_language", target_lang)
        translated = bool(nlp_result.get("translated", True))

        if nlp_result.get("matched_type") == "disease" and nlp_result.get("matched_id"):
            matched_disease_id = int(nlp_result["matched_id"])
            matched_d = db.session.get(Disease, matched_disease_id)
            if matched_d is not None:
                matched_disease_name = matched_d.name

        # 6-7. Decide between local NLP answer and external AI API (Gemini/OpenAI)
        reply_text = ""
        engine_used = "nlp"

        has_context_question = len(recent_history) > 0 and confidence < 0.75
        prefer_llm = ai_mode in {"gemini", "openai"} and nlp_result.get("matched_type") != "greeting"
        use_llm = (
            prefer_llm
            or (ai_mode == "auto" and (needs_llm or confidence < threshold or has_context_question))
        ) and not (nlp_result.get("matched_type") == "greeting")

        if use_llm:
            llm_reply, llm_provider, ai_attempts = generate_with_ai_api_detailed(
                user_message=cleaned_message,
                context_text=context_text,
                history=recent_history,
                target_lang=target_lang,
                config=cfg,
            )
            if llm_reply and llm_provider:
                reply_text = llm_reply
                engine_used = llm_provider
                nlp_lang = target_lang
                translated = True

        # Automatic fallback to local NLP engine when LLM is skipped or unavailable
        if not reply_text:
            reply_text = nlp_result["reply"]
            engine_used = "nlp"

        # 8. Validate generated response against medical safety rules
        reply_text, was_modified, out_flags = validate_bot_response(reply_text, target_lang)
        if was_modified:
            safety_flags.extend(out_flags)

        # 9. Translate answer honestly when reply language differs from requested language
        if nlp_lang != target_lang:
            tr_result = translate_text(reply_text, target_lang=target_lang, source_lang=nlp_lang, config=cfg)
            if tr_result.translated:
                reply_text = tr_result.text
                translated = True
            else:
                translated = False
                note = SECTION_LABELS["en"]["not_translated_note"]
                if note not in reply_text:
                    reply_text = f"{reply_text}\n\n*{note}*"

        # Prepend explicit emergency / diagnosis / prescription notices
        prefixes: list[str] = []
        if emergency:
            prefixes.append(get_emergency_notice(target_lang, self_harm=False))
        if safety_check["asks_prescription"]:
            prefixes.append(get_prescription_refusal(target_lang))
        if safety_check["asks_diagnosis"]:
            prefixes.append(get_diagnosis_refusal(target_lang))

        if prefixes:
            if safety_check["asks_diagnosis"] or safety_check["asks_prescription"]:
                if nlp_result.get("matched_type") == "none" and engine_used == "nlp":
                    reply_text = "\n\n".join(prefixes)
                else:
                    reply_text = "\n\n".join(prefixes + [reply_text])
            else:
                reply_text = "\n\n".join(prefixes + [reply_text])

        reply_text = ensure_disclaimer(reply_text, target_lang)

    # 10. Persist user message and assistant reply in SQLite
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

    # Record non-sensitive telemetry & disease topic stats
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
    if engine_used == "nlp":
        fallback_status = "fallback" if ai_attempts else "success"
        record_ai_telemetry(
            engine="nlp",
            provider_attempted=None,
            status=fallback_status,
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

    return {
        "success": True,
        "reply": reply_text,
        "message_id": ai_msg.id,
        "language": target_lang,
        "detected_language": detected_lang,
        "language_confidence": detect_conf,
        "translated": translated,
        "sources": sources,
        "session_id": chat_session.session_id,
        "emergency": emergency,
        "safety_flags": safety_flags,
        "engine": engine_used,
        "disclaimer": get_disclaimer(target_lang),
    }
