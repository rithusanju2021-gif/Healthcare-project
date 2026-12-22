"""External AI API providers (Groq GPT-OSS 120B, Google Gemini, OpenAI) with streaming & telemetry."""

from __future__ import annotations

import logging
import time
from typing import Any, Iterator

from app.services.medical_prompts import build_medical_system_prompt, format_grounded_user_prompt

logger = logging.getLogger(__name__)


def _classify_ai_error(exc: Exception) -> str:
    """Classify provider exceptions cleanly for telemetry & fallback decisions without leaking secrets."""
    name = type(exc).__name__.lower()
    text = str(exc).lower()
    if "ratelimit" in name or "429" in text or "quota" in text or "rate limit" in text:
        return "rate_limit"
    if "timeout" in name or "timed out" in text:
        return "timeout"
    if "auth" in name or "401" in text or "invalid api key" in text or "unauthorized" in text:
        return "auth_error"
    if "connection" in name or "connect" in text:
        return "connection_error"
    return type(exc).__name__[:64]


def _extract_groq_error_message(error_type: str) -> str:
    if error_type == "rate_limit":
        return "The AI assistant is temporarily busy due to rate limits. Showing verified local health guidance instead."
    if error_type == "timeout":
        return "The AI assistant took too long to respond. Showing verified local health guidance instead."
    if error_type == "auth_error":
        return "AI API credentials need attention on the server. Showing verified local health guidance instead."
    return "The AI assistant is temporarily unavailable. Showing verified local health guidance instead."


def _build_chat_messages(
    user_message: str,
    context_text: str,
    history: list[dict[str, str]],
    target_lang: str,
    medlineplus_context: str = "",
    clinical_context: str = "",
) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = [
        {"role": "system", "content": build_medical_system_prompt(target_lang)}
    ]
    for turn in history[-10:]:
        role = "user" if turn.get("role") == "user" else "assistant"
        content = (turn.get("content") or "").strip()
        if content:
            messages.append({"role": role, "content": content})

    user_prompt = format_grounded_user_prompt(
        user_message=user_message,
        db_context=context_text,
        medlineplus_context=medlineplus_context,
        clinical_context=clinical_context,
    )
    messages.append({"role": "user", "content": user_prompt})
    return messages


def get_provider_status(config: dict[str, Any]) -> dict[str, Any]:
    """Return non-sensitive readiness flags for configured AI providers."""
    groq_configured = bool((config.get("GROQ_API_KEY") or "").strip())
    gemini_configured = bool((config.get("GEMINI_API_KEY") or "").strip())
    openai_configured = bool((config.get("OPENAI_API_KEY") or "").strip())
    return {
        "mode": config.get("AI_PROVIDER", "auto"),
        "local_nlp": True,
        "groq_configured": groq_configured,
        "groq_model": config.get("GROQ_MODEL", "openai/gpt-oss-120b") if groq_configured else None,
        "gemini_configured": gemini_configured,
        "gemini_model": config.get("GEMINI_MODEL", "gemini-2.5-flash") if gemini_configured else None,
        "openai_configured": openai_configured,
        "openai_model": config.get("OPENAI_MODEL", "gpt-4o-mini") if openai_configured else None,
        "medlineplus_enabled": bool(config.get("MEDLINEPLUS_ENABLED", True)),
    }


def _provider_order(config: dict[str, Any]) -> list[str]:
    mode = (config.get("AI_PROVIDER") or "auto").strip().lower()
    if mode == "local":
        return []
    if mode == "groq":
        return ["groq"]
    if mode == "gemini":
        return ["gemini"]
    if mode == "openai":
        return ["openai"]
    return ["groq", "gemini", "openai"]


def _is_provider_configured(provider: str, config: dict[str, Any]) -> bool:
    key_map = {
        "groq": "GROQ_API_KEY",
        "gemini": "GEMINI_API_KEY",
        "openai": "OPENAI_API_KEY",
    }
    return bool((config.get(key_map.get(provider, "")) or "").strip())


def call_groq(
    user_message: str,
    context_text: str,
    history: list[dict[str, str]],
    target_lang: str,
    config: dict[str, Any],
    medlineplus_context: str = "",
    clinical_context: str = "",
) -> str | None:
    """Call Groq Chat Completions API (openai/gpt-oss-120b) via the official groq SDK."""
    api_key = (config.get("GROQ_API_KEY") or "").strip()
    if not api_key:
        return None
    from groq import Groq

    timeout = float(config.get("GROQ_TIMEOUT_SECONDS", config.get("AI_TIMEOUT_SECONDS", 25)))
    model = (config.get("GROQ_MODEL") or "openai/gpt-oss-120b").strip()
    client = Groq(api_key=api_key, timeout=timeout, max_retries=1)

    messages = _build_chat_messages(
        user_message=user_message,
        context_text=context_text,
        history=history,
        target_lang=target_lang,
        medlineplus_context=medlineplus_context,
        clinical_context=clinical_context,
    )
    completion = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=0.25,
        max_completion_tokens=1200,
    )
    content = (completion.choices[0].message.content or "").strip()
    return content or None


def stream_groq(
    user_message: str,
    context_text: str,
    history: list[dict[str, str]],
    target_lang: str,
    config: dict[str, Any],
    medlineplus_context: str = "",
    clinical_context: str = "",
) -> Iterator[str]:
    """Yield text deltas in real time from Groq Chat Completions streaming API."""
    api_key = (config.get("GROQ_API_KEY") or "").strip()
    if not api_key:
        return
    from groq import Groq

    timeout = float(config.get("GROQ_TIMEOUT_SECONDS", config.get("AI_TIMEOUT_SECONDS", 25)))
    model = (config.get("GROQ_MODEL") or "openai/gpt-oss-120b").strip()
    client = Groq(api_key=api_key, timeout=timeout, max_retries=1)

    messages = _build_chat_messages(
        user_message=user_message,
        context_text=context_text,
        history=history,
        target_lang=target_lang,
        medlineplus_context=medlineplus_context,
        clinical_context=clinical_context,
    )
    stream = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=0.25,
        max_completion_tokens=1200,
        stream=True,
    )
    for chunk in stream:
        if not chunk.choices:
            continue
        delta = getattr(chunk.choices[0].delta, "content", None)
        if delta:
            yield delta


def call_gemini(
    user_message: str,
    context_text: str,
    history: list[dict[str, str]],
    target_lang: str,
    config: dict[str, Any],
    medlineplus_context: str = "",
    clinical_context: str = "",
) -> str | None:
    """Call Google Gemini API via the google-genai SDK."""
    api_key = (config.get("GEMINI_API_KEY") or "").strip()
    if not api_key:
        return None
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    model = config.get("GEMINI_MODEL", "gemini-2.5-flash")
    system_prompt = build_medical_system_prompt(target_lang)
    history_text = ""
    if history:
        turns = [
            f"{'User' if m.get('role') == 'user' else 'Assistant'}: {(m.get('content') or '').strip()}"
            for m in history[-8:]
            if (m.get("content") or "").strip()
        ]
        if turns:
            history_text = "RECENT CONVERSATION HISTORY:\n" + "\n".join(turns) + "\n\n"
    user_prompt = history_text + format_grounded_user_prompt(
        user_message=user_message,
        db_context=context_text,
        medlineplus_context=medlineplus_context,
        clinical_context=clinical_context,
    )

    response = client.models.generate_content(
        model=model,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.25,
            max_output_tokens=1000,
        ),
    )
    text = (getattr(response, "text", None) or "").strip()
    return text or None


def call_openai(
    user_message: str,
    context_text: str,
    history: list[dict[str, str]],
    target_lang: str,
    config: dict[str, Any],
    medlineplus_context: str = "",
    clinical_context: str = "",
) -> str | None:
    """Call OpenAI Chat Completions API via the openai SDK."""
    api_key = (config.get("OPENAI_API_KEY") or "").strip()
    if not api_key:
        return None
    from openai import OpenAI

    timeout = float(config.get("AI_TIMEOUT_SECONDS", 25))
    client = OpenAI(api_key=api_key, timeout=timeout)
    model = config.get("OPENAI_MODEL", "gpt-4o-mini")
    messages = _build_chat_messages(
        user_message=user_message,
        context_text=context_text,
        history=history,
        target_lang=target_lang,
        medlineplus_context=medlineplus_context,
        clinical_context=clinical_context,
    )
    completion = client.chat.completions.create(
        model=model,
        temperature=0.25,
        max_tokens=1000,
        messages=messages,
    )
    text = (completion.choices[0].message.content or "").strip()
    return text or None


def generate_with_ai_api_detailed(
    user_message: str,
    context_text: str,
    history: list[dict[str, str]],
    target_lang: str,
    config: dict[str, Any],
    medlineplus_context: str = "",
    clinical_context: str = "",
) -> tuple[str | None, str | None, list[dict[str, Any]]]:
    """Try configured AI API provider(s) and return (reply_text, provider_name, attempts)."""
    attempts: list[dict[str, Any]] = []
    dispatch = {
        "groq": call_groq,
        "gemini": call_gemini,
        "openai": call_openai,
    }

    for provider in _provider_order(config):
        if not _is_provider_configured(provider, config):
            continue
        t0 = time.perf_counter()
        try:
            reply = dispatch[provider](
                user_message,
                context_text,
                history,
                target_lang,
                config,
                medlineplus_context=medlineplus_context,
                clinical_context=clinical_context,
            )
            latency_ms = int((time.perf_counter() - t0) * 1000)
            if reply:
                attempts.append(
                    {"provider": provider, "status": "success", "latency_ms": latency_ms, "error_type": None}
                )
                return reply, provider, attempts
            attempts.append(
                {"provider": provider, "status": "failure", "latency_ms": latency_ms, "error_type": "empty_response"}
            )
        except Exception as exc:
            latency_ms = int((time.perf_counter() - t0) * 1000)
            err_type = _classify_ai_error(exc)
            logger.warning("%s API call failed (%s)", provider, err_type)
            attempts.append(
                {
                    "provider": provider,
                    "status": "failure",
                    "latency_ms": latency_ms,
                    "error_type": err_type,
                    "notice": _extract_groq_error_message(err_type),
                }
            )

    return None, None, attempts


def generate_with_ai_api(
    user_message: str,
    context_text: str,
    history: list[dict[str, str]],
    target_lang: str,
    config: dict[str, Any],
    medlineplus_context: str = "",
) -> tuple[str | None, str | None]:
    """Backward-compatible wrapper returning (reply_text, provider_name)."""
    reply, provider, _ = generate_with_ai_api_detailed(
        user_message, context_text, history, target_lang, config, medlineplus_context=medlineplus_context
    )
    return reply, provider
