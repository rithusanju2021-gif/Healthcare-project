"""Hybrid AI chatbot orchestrator combining Groq GPT-OSS 120B, Gemini/OpenAI,
local Python NLP fallback, MedlinePlus retrieval, safety guardrails, and streaming.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Iterator

from flask import current_app

from app.extensions import db
from app.models import ChatMessage, ChatSession, Disease, User, utcnow
from app.services.ai_provider import (
    _classify_ai_error,
    _extract_groq_error_message,
    generate_with_ai_api_detailed,
    stream_groq,
)
from app.services.audit import record_ai_telemetry, record_disease_search
from app.services.language_detection import detect_language
from app.services.medlineplus import retrieve_medlineplus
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
    if engine_used == "nlp":
        record_ai_telemetry(
            engine="nlp",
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


def _prepare_context(cleaned_message: str, requested_language: str | None, session_id: str, user: User | None) -> dict[str, Any]:
    cfg = current_app.config
    min_ctx = float(cfg.get("NLP_CONTEXT_MIN_SCORE", 0.14))
    max_turns = int(cfg.get("MAX_HISTORY_TURNS", 8))

    detected_lang, detect_conf = detect_language(cleaned_message, fallback="en")
    target_lang = requested_language if (requested_language and requested_language != "auto") else detected_lang

    chat_session = _get_or_create_session(session_id, user, target_lang, cleaned_message)
    recent_history = _load_recent_history(chat_session, max_turns)

    safety_check = check_user_message(cleaned_message)
    safety_flags: list[str] = list(safety_check["flags"])
    emergency = bool(safety_check["emergency"])
    self_harm = bool(safety_check["self_harm"])

    if self_harm or emergency:
        # Acute emergencies must NEVER wait on external LLM/MedlinePlus calls or attach unrelated disease links.
        return {
            "short_circuit": True,
            "chat_session": chat_session,
            "detected_lang": detected_lang,
            "detect_conf": detect_conf,
            "target_lang": target_lang,
            "safety_check": safety_check,
            "safety_flags": safety_flags,
            "emergency": True,
            "reply_text": ensure_disclaimer(
                get_emergency_notice(target_lang, self_harm=self_harm),
                target_lang,
            ),
            "sources": [],
            "engine_used": "safety",
            "translated": True,
        }

    english_query = None
    if detected_lang != "en":
        q_tr = translate_text(cleaned_message, target_lang="en", source_lang=detected_lang, config=cfg)
        if q_tr.translated:
            english_query = q_tr.text

    nlp_result = nlp_engine.search_and_respond(
        cleaned_message,
        target_lang=target_lang,
        english_query=english_query,
        min_context_score=min_ctx,
    )
    matched_disease_id: int | None = None
    matched_disease_name = ""
    if nlp_result.get("matched_type") == "disease" and nlp_result.get("matched_id"):
        matched_disease_id = int(nlp_result["matched_id"])
        d_obj = db.session.get(Disease, matched_disease_id)
        if d_obj is not None:
            matched_disease_name = d_obj.name

    # Retrieve additional trusted health topic excerpts from MedlinePlus (separate module)
    mp_context, mp_sources = "", []
    if nlp_result.get("matched_type") != "greeting":
        mp_query = english_query if english_query else (cleaned_message if detected_lang == "en" else "")
        if mp_query:
            mp_context, mp_sources = retrieve_medlineplus(mp_query, config=cfg, max_results=3)

    sources = _merge_sources(list(nlp_result.get("sources") or []), mp_sources)

    return {
        "short_circuit": False,
        "chat_session": chat_session,
        "recent_history": recent_history,
        "detected_lang": detected_lang,
        "detect_conf": detect_conf,
        "target_lang": target_lang,
        "safety_check": safety_check,
        "safety_flags": safety_flags,
        "emergency": emergency,
        "nlp_result": nlp_result,
        "db_context": nlp_result.get("context_text") or "",
        "mp_context": mp_context,
        "sources": sources,
        "matched_disease_id": matched_disease_id,
        "matched_disease_name": matched_disease_name,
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
    reply_text, was_modified, out_flags = validate_bot_response(raw_reply, target_lang)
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
        prefixes.append(get_emergency_notice(target_lang, self_harm=False))
    if safety_check["asks_prescription"]:
        prefixes.append(get_prescription_refusal(target_lang))
    if safety_check["asks_diagnosis"]:
        prefixes.append(get_diagnosis_refusal(target_lang))

    if prefixes:
        if (safety_check["asks_diagnosis"] or safety_check["asks_prescription"]) and nlp_matched_type == "none" and engine_used == "nlp":
            reply_text = "\n\n".join(prefixes)
        else:
            reply_text = "\n\n".join(prefixes + [reply_text])

    if fallback_notice and engine_used == "nlp":
        reply_text = f"*{fallback_notice}*\n\n{reply_text}"

    reply_text = ensure_disclaimer(reply_text, target_lang)
    return reply_text, translated


def process_chat_message(
    message: str,
    requested_language: str | None,
    session_id: str,
    user: User | None = None,
) -> dict[str, Any]:
    """Run the hybrid public health chatbot pipeline, persist conversation, and return JSON dict."""
    cleaned_message = (message or "").strip()
    if not cleaned_message:
        raise ValueError("Message cannot be empty.")

    cfg = current_app.config
    threshold = float(cfg.get("NLP_CONFIDENCE_THRESHOLD", 0.58))
    ai_mode = (cfg.get("AI_PROVIDER") or "auto").strip().lower()

    prep = _prepare_context(cleaned_message, requested_language, session_id, user)
    if prep["short_circuit"]:
        ai_msg = _persist_turn(
            chat_session=prep["chat_session"],
            user=user,
            cleaned_message=cleaned_message,
            reply_text=prep["reply_text"],
            target_lang=prep["target_lang"],
            detected_lang=prep["detected_lang"],
            sources=[],
            engine_used="safety",
            emergency=True,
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
            "emergency": True,
            "safety_flags": prep["safety_flags"],
            "engine": "safety",
            "model": None,
            "disclaimer": get_disclaimer(prep["target_lang"]),
        }

    nlp_result = prep["nlp_result"]
    confidence = float(nlp_result.get("confidence", 0.0))
    needs_llm = bool(nlp_result.get("needs_llm", False))
    matched_type = nlp_result.get("matched_type", "none")

    # Prefer Groq/LLM when configured for richer conversational & 16-topic awareness answers
    has_groq = bool((cfg.get("GROQ_API_KEY") or "").strip()) and ai_mode in {"auto", "groq"}
    prefer_llm = ai_mode in {"groq", "gemini", "openai"} and matched_type != "greeting"
    use_llm = _has_configured_llm(cfg) and matched_type != "greeting" and (
        prefer_llm
        or has_groq
        or needs_llm
        or confidence < threshold
        or len(prep["recent_history"]) > 0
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
        )
        if llm_reply and llm_provider:
            raw_reply = llm_reply
            engine_used = llm_provider
            nlp_lang = prep["target_lang"]
        elif ai_attempts:
            fallback_notice = ai_attempts[-1].get("notice")

    if not raw_reply:
        raw_reply = nlp_result["reply"]
        engine_used = "nlp"

    final_reply, translated = _finalize_reply(
        raw_reply=raw_reply,
        nlp_lang=nlp_lang,
        target_lang=prep["target_lang"],
        safety_check=prep["safety_check"],
        safety_flags=prep["safety_flags"],
        emergency=prep["emergency"],
        nlp_matched_type=matched_type,
        engine_used=engine_used,
        fallback_notice=fallback_notice,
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
        emergency=prep["emergency"],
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
        "emergency": prep["emergency"],
        "safety_flags": prep["safety_flags"],
        "engine": engine_used,
        "model": model_used,
        "disclaimer": get_disclaimer(prep["target_lang"]),
    }


def stream_chat_message(
    message: str,
    requested_language: str | None,
    session_id: str,
    user: User | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield structured SSE events ('meta', 'delta', 'done') streaming Groq tokens live."""
    cleaned_message = (message or "").strip()
    if not cleaned_message:
        yield {"event": "error", "data": {"message": "Message cannot be empty."}}
        return

    cfg = current_app.config
    ai_mode = (cfg.get("AI_PROVIDER") or "auto").strip().lower()
    prep = _prepare_context(cleaned_message, requested_language, session_id, user)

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
        ai_msg = _persist_turn(
            chat_session=prep["chat_session"],
            user=user,
            cleaned_message=cleaned_message,
            reply_text=prep["reply_text"],
            target_lang=prep["target_lang"],
            detected_lang=prep["detected_lang"],
            sources=[],
            engine_used="safety",
            emergency=True,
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
                "emergency": True,
                "safety_flags": prep["safety_flags"],
                "engine": "safety",
                "model": None,
                "disclaimer": get_disclaimer(prep["target_lang"]),
            },
        }
        return

    nlp_result = prep["nlp_result"]
    matched_type = nlp_result.get("matched_type", "none")
    can_stream_groq = (
        bool((cfg.get("GROQ_API_KEY") or "").strip())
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
    if not raw_reply:
        # Try other configured providers (non-stream) or local NLP fallback
        if ai_mode in {"auto", "gemini", "openai"} and matched_type != "greeting":
            llm_reply, llm_provider, extra_attempts = generate_with_ai_api_detailed(
                user_message=cleaned_message,
                context_text=prep["db_context"],
                history=prep["recent_history"],
                target_lang=prep["target_lang"],
                config={**cfg, "AI_PROVIDER": "gemini" if ai_mode == "gemini" else ("openai" if ai_mode == "openai" else "auto"), "GROQ_API_KEY": ""},
                medlineplus_context=prep["mp_context"],
            )
            ai_attempts.extend(extra_attempts)
            if llm_reply and llm_provider:
                raw_reply = llm_reply
                engine_used = llm_provider
                nlp_lang = prep["target_lang"]
                fallback_notice = None

    if not raw_reply:
        raw_reply = nlp_result["reply"]
        engine_used = "nlp"

    final_reply, translated = _finalize_reply(
        raw_reply=raw_reply,
        nlp_lang=nlp_lang,
        target_lang=prep["target_lang"],
        safety_check=prep["safety_check"],
        safety_flags=prep["safety_flags"],
        emergency=prep["emergency"],
        nlp_matched_type=matched_type,
        engine_used=engine_used,
        fallback_notice=fallback_notice,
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
        emergency=prep["emergency"],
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
            "emergency": prep["emergency"],
            "safety_flags": prep["safety_flags"],
            "engine": engine_used,
            "model": model_used,
            "disclaimer": get_disclaimer(prep["target_lang"]),
        },
    }
