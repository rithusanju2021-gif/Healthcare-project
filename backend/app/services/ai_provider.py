"""External AI API providers (Google Gemini and OpenAI) for the Hybrid AI engine with telemetry."""

from __future__ import annotations

import logging
import time
from typing import Any

from app.services.language_detection import LANGUAGE_NAMES

logger = logging.getLogger(__name__)


def build_system_prompt(target_lang: str) -> str:
    """Build strict safety- and grounding-focused system instructions."""
    lang_name = LANGUAGE_NAMES.get(target_lang, "English")
    return (
        "You are Arogya AI, a public health awareness assistant for India. "
        "Your ONLY role is sharing clear, verified public health awareness information.\n\n"
        "STRICT RULES:\n"
        "1. Rely strictly on the VERIFIED DATABASE CONTEXT supplied below. Do NOT invent medical facts, "
        "statistics, treatments, or source URLs that are not supported by the context.\n"
        "2. If the verified context does not contain enough information to answer safely, say clearly that "
        "you do not have verified information on that specific topic and advise consulting a qualified doctor.\n"
        "3. NEVER diagnose diseases, NEVER say or imply the user has a disease, NEVER prescribe medicines, "
        "and NEVER suggest medicine dosages.\n"
        "4. If emergency warning signs are mentioned, immediately advise calling emergency services "
        "(112 in India, 108 for an ambulance) or visiting the nearest hospital.\n"
        "5. Keep answers concise, compassionate, and well-structured with short bullet points where helpful.\n"
        f"6. Respond completely and naturally in {lang_name} (language code: {target_lang}).\n"
        "7. Do not output raw HTML tags; use simple markdown (**bold** and '- ' bullets) only."
    )


def _format_context_prompt(
    user_message: str,
    context_text: str,
    history: list[dict[str, str]],
) -> str:
    parts: list[str] = []
    if context_text.strip():
        parts.append(f"VERIFIED DATABASE CONTEXT:\n{context_text.strip()}")
    else:
        parts.append("VERIFIED DATABASE CONTEXT:\n(No strong matching entry was found in the local database.)")

    if history:
        turns = []
        for msg in history[-6:]:
            role = "User" if msg.get("role") == "user" else "Assistant"
            turns.append(f"{role}: {msg.get('content', '').strip()}")
        parts.append("RECENT CONVERSATION HISTORY:\n" + "\n".join(turns))

    parts.append(f"USER QUESTION:\n{user_message.strip()}")
    return "\n\n".join(parts)


def get_provider_status(config: dict[str, Any]) -> dict[str, Any]:
    """Return non-sensitive readiness flags for configured AI providers."""
    gemini_configured = bool((config.get("GEMINI_API_KEY") or "").strip())
    openai_configured = bool((config.get("OPENAI_API_KEY") or "").strip())
    return {
        "mode": config.get("AI_PROVIDER", "auto"),
        "local_nlp": True,
        "gemini_configured": gemini_configured,
        "gemini_model": config.get("GEMINI_MODEL", "gemini-2.5-flash") if gemini_configured else None,
        "openai_configured": openai_configured,
        "openai_model": config.get("OPENAI_MODEL", "gpt-4o-mini") if openai_configured else None,
    }


def call_gemini(
    user_message: str,
    context_text: str,
    history: list[dict[str, str]],
    target_lang: str,
    config: dict[str, Any],
) -> str | None:
    """Call Google Gemini API via the google-genai SDK."""
    api_key = (config.get("GEMINI_API_KEY") or "").strip()
    if not api_key:
        return None
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        model = config.get("GEMINI_MODEL", "gemini-2.5-flash")
        system_prompt = build_system_prompt(target_lang)
        user_prompt = _format_context_prompt(user_message, context_text, history)

        response = client.models.generate_content(
            model=model,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.2,
                max_output_tokens=700,
            ),
        )
        text = (getattr(response, "text", None) or "").strip()
        return text or None
    except Exception as exc:
        logger.warning("Gemini API call failed: %s", exc)
        return None


def call_openai(
    user_message: str,
    context_text: str,
    history: list[dict[str, str]],
    target_lang: str,
    config: dict[str, Any],
) -> str | None:
    """Call OpenAI Chat Completions API via the openai SDK."""
    api_key = (config.get("OPENAI_API_KEY") or "").strip()
    if not api_key:
        return None
    try:
        from openai import OpenAI

        timeout = float(config.get("AI_TIMEOUT_SECONDS", 20))
        client = OpenAI(api_key=api_key, timeout=timeout)
        model = config.get("OPENAI_MODEL", "gpt-4o-mini")

        messages: list[dict[str, str]] = [{"role": "system", "content": build_system_prompt(target_lang)}]
        if context_text.strip():
            messages.append(
                {
                    "role": "system",
                    "content": f"VERIFIED DATABASE CONTEXT:\n{context_text.strip()}",
                }
            )
        else:
            messages.append(
                {
                    "role": "system",
                    "content": (
                        "No verified database entry matched strongly. Do not invent facts; "
                        "state clearly what you cannot confirm and advise consulting a healthcare professional."
                    ),
                }
            )

        for turn in history[-6:]:
            role = "user" if turn.get("role") == "user" else "assistant"
            content = (turn.get("content") or "").strip()
            if content:
                messages.append({"role": role, "content": content})

        messages.append({"role": "user", "content": user_message.strip()})

        completion = client.chat.completions.create(
            model=model,
            temperature=0.2,
            max_tokens=700,
            messages=messages,
        )
        text = (completion.choices[0].message.content or "").strip()
        return text or None
    except Exception as exc:
        logger.warning("OpenAI API call failed: %s", exc)
        return None


def generate_with_ai_api_detailed(
    user_message: str,
    context_text: str,
    history: list[dict[str, str]],
    target_lang: str,
    config: dict[str, Any],
) -> tuple[str | None, str | None, list[dict[str, Any]]]:
    """Try configured AI API provider(s) and return (reply_text, provider_name, attempts)."""
    mode = (config.get("AI_PROVIDER") or "auto").strip().lower()
    attempts: list[dict[str, Any]] = []
    if mode == "local":
        return None, None, attempts

    if mode == "gemini":
        order = ["gemini"]
    elif mode == "openai":
        order = ["openai"]
    else:
        order = ["gemini", "openai"]

    key_map = {"gemini": "GEMINI_API_KEY", "openai": "OPENAI_API_KEY"}
    dispatch = {"gemini": call_gemini, "openai": call_openai}

    for provider in order:
        if not (config.get(key_map[provider]) or "").strip():
            continue
        t0 = time.perf_counter()
        try:
            reply = dispatch[provider](user_message, context_text, history, target_lang, config)
            latency_ms = int((time.perf_counter() - t0) * 1000)
            if reply:
                attempts.append(
                    {"provider": provider, "status": "success", "latency_ms": latency_ms, "error_type": None}
                )
                return reply, provider, attempts
            attempts.append(
                {"provider": provider, "status": "failure", "latency_ms": latency_ms, "error_type": "empty_or_error"}
            )
        except Exception as exc:
            latency_ms = int((time.perf_counter() - t0) * 1000)
            attempts.append(
                {"provider": provider, "status": "failure", "latency_ms": latency_ms, "error_type": type(exc).__name__}
            )

    return None, None, attempts


def generate_with_ai_api(
    user_message: str,
    context_text: str,
    history: list[dict[str, str]],
    target_lang: str,
    config: dict[str, Any],
) -> tuple[str | None, str | None]:
    """Backward-compatible wrapper returning (reply_text, provider_name)."""
    reply, provider, _ = generate_with_ai_api_detailed(user_message, context_text, history, target_lang, config)
    return reply, provider
