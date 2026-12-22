"""Multilingual translation service for English, Tamil, Hindi, Telugu, Malayalam, and Kannada.

Uses real translation providers (Gemini, OpenAI, or LibreTranslate) when configured.
Never claims English text has been translated when no translation provider is available.
"""

from __future__ import annotations

import logging
from typing import Any

import requests

from app.services.language_detection import LANGUAGE_NAMES

logger = logging.getLogger(__name__)


class TranslationResult:
    """Structured result from a translation attempt."""

    def __init__(self, text: str, translated: bool, source_lang: str, target_lang: str, provider: str):
        self.text = text
        self.translated = translated
        self.source_lang = source_lang
        self.target_lang = target_lang
        self.provider = provider

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "translated": self.translated,
            "source_lang": self.source_lang,
            "target_lang": self.target_lang,
            "provider": self.provider,
        }


def _translate_with_groq(text: str, source_lang: str, target_lang: str, config: dict) -> str | None:
    api_key = (config.get("GROQ_API_KEY") or "").strip()
    if not api_key:
        return None
    try:
        from groq import Groq

        timeout = float(config.get("GROQ_TIMEOUT_SECONDS", config.get("AI_TIMEOUT_SECONDS", 20)))
        client = Groq(api_key=api_key, timeout=timeout, max_retries=1)
        model = config.get("GROQ_MODEL", "openai/gpt-oss-120b")
        target_name = LANGUAGE_NAMES.get(target_lang, target_lang)
        source_name = LANGUAGE_NAMES.get(source_lang, source_lang)
        completion = client.chat.completions.create(
            model=model,
            temperature=0.1,
            max_completion_tokens=600,
            messages=[
                {
                    "role": "system",
                    "content": (
                        f"You are a precise medical translator. Translate from {source_name} to {target_name}. "
                        "Preserve markdown formatting, phone numbers (112, 108, 14416), and URLs verbatim. "
                        "Never add, remove, or change medical facts. Output only the translated text."
                    ),
                },
                {"role": "user", "content": text},
            ],
        )
        result = (completion.choices[0].message.content or "").strip()
        return result or None
    except Exception as exc:
        logger.warning("Groq translation failed (%s -> %s): %s", source_lang, target_lang, type(exc).__name__)
        return None


def _translate_with_gemini(text: str, source_lang: str, target_lang: str, config: dict) -> str | None:
    api_key = (config.get("GEMINI_API_KEY") or "").strip()
    if not api_key:
        return None
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        model = config.get("GEMINI_MODEL", "gemini-2.5-flash")
        target_name = LANGUAGE_NAMES.get(target_lang, target_lang)
        source_name = LANGUAGE_NAMES.get(source_lang, source_lang)
        prompt = (
            f"Translate the following public health text accurately from {source_name} into {target_name}. "
            "Preserve markdown formatting (**bold**, bullet lists), numbers (like 112, 108), and URLs verbatim. "
            "Do not add, remove, or alter medical facts. Return ONLY the translated text.\n\n"
            f"{text}"
        )
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.1),
        )
        result = (getattr(response, "text", None) or "").strip()
        return result or None
    except Exception as exc:
        logger.warning("Gemini translation failed (%s -> %s): %s", source_lang, target_lang, exc)
        return None


def _translate_with_openai(text: str, source_lang: str, target_lang: str, config: dict) -> str | None:
    api_key = (config.get("OPENAI_API_KEY") or "").strip()
    if not api_key:
        return None
    try:
        from openai import OpenAI

        timeout = float(config.get("AI_TIMEOUT_SECONDS", 20))
        client = OpenAI(api_key=api_key, timeout=timeout)
        model = config.get("OPENAI_MODEL", "gpt-4o-mini")
        target_name = LANGUAGE_NAMES.get(target_lang, target_lang)
        source_name = LANGUAGE_NAMES.get(source_lang, source_lang)
        completion = client.chat.completions.create(
            model=model,
            temperature=0.1,
            messages=[
                {
                    "role": "system",
                    "content": (
                        f"You are a precise medical translator. Translate from {source_name} to {target_name}. "
                        "Preserve markdown formatting, phone numbers (112, 108), and URLs verbatim. "
                        "Never add, remove, or change medical facts. Output only the translation."
                    ),
                },
                {"role": "user", "content": text},
            ],
        )
        result = (completion.choices[0].message.content or "").strip()
        return result or None
    except Exception as exc:
        logger.warning("OpenAI translation failed (%s -> %s): %s", source_lang, target_lang, exc)
        return None


def _translate_with_libretranslate(text: str, source_lang: str, target_lang: str, config: dict) -> str | None:
    base_url = (config.get("LIBRETRANSLATE_URL") or "").strip().rstrip("/")
    if not base_url:
        return None
    try:
        payload: dict[str, Any] = {
            "q": text,
            "source": source_lang,
            "target": target_lang,
            "format": "text",
        }
        api_key = (config.get("LIBRETRANSLATE_API_KEY") or "").strip()
        if api_key:
            payload["api_key"] = api_key
        timeout = float(config.get("AI_TIMEOUT_SECONDS", 20))
        resp = requests.post(f"{base_url}/translate", json=payload, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        result = (data.get("translatedText") or "").strip()
        return result or None
    except Exception as exc:
        logger.warning("LibreTranslate failed (%s -> %s): %s", source_lang, target_lang, exc)
        return None


def translate_text(
    text: str,
    target_lang: str,
    source_lang: str = "en",
    config: dict | None = None,
) -> TranslationResult:
    """Translate text between supported languages using configured live providers."""
    cleaned = (text or "").strip()
    src = (source_lang or "en").strip().lower()
    tgt = (target_lang or "en").strip().lower()

    if not cleaned:
        return TranslationResult("", True, src, tgt, "none")
    if src == tgt:
        return TranslationResult(cleaned, True, src, tgt, "none")

    cfg = config or {}
    preferred = (cfg.get("TRANSLATION_PROVIDER") or "auto").strip().lower()
    if preferred == "none":
        return TranslationResult(cleaned, False, src, tgt, "unavailable")

    provider_order: list[str]
    if preferred in {"groq", "gemini", "openai", "libretranslate"}:
        provider_order = [preferred]
    else:
        provider_order = ["groq", "gemini", "openai", "libretranslate"]

    handlers = {
        "groq": _translate_with_groq,
        "gemini": _translate_with_gemini,
        "openai": _translate_with_openai,
        "libretranslate": _translate_with_libretranslate,
    }

    for name in provider_order:
        translated = handlers[name](cleaned, src, tgt, cfg)
        if translated:
            return TranslationResult(translated, True, src, tgt, name)

    return TranslationResult(cleaned, False, src, tgt, "unavailable")
