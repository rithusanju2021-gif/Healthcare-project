"""Modular speech-to-text (STT) and text-to-speech (TTS) integration service."""

from __future__ import annotations

import io
import logging
from typing import Any

from app.services.language_detection import LANGUAGE_NAMES, SPEECH_CODES

logger = logging.getLogger(__name__)


class VoiceUnavailableError(RuntimeError):
    """Raised when no configured speech provider is available to process a request."""


def _stt_with_openai(audio_bytes: bytes, filename: str, language: str, config: dict[str, Any]) -> str | None:
    api_key = (config.get("OPENAI_API_KEY") or "").strip()
    if not api_key:
        return None
    try:
        from openai import OpenAI

        timeout = float(config.get("AI_TIMEOUT_SECONDS", 25))
        client = OpenAI(api_key=api_key, timeout=timeout)
        audio_file = io.BytesIO(audio_bytes)
        audio_file.name = filename or "audio.wav"
        kwargs: dict[str, Any] = {"model": "whisper-1", "file": audio_file}
        if language in LANGUAGE_NAMES:
            kwargs["language"] = language
        result = client.audio.transcriptions.create(**kwargs)
        text = (getattr(result, "text", None) or "").strip()
        return text or None
    except Exception as exc:
        logger.warning("OpenAI Whisper STT failed: %s", exc)
        return None


def _stt_with_gemini(
    audio_bytes: bytes,
    mime_type: str,
    language: str,
    config: dict[str, Any],
) -> str | None:
    api_key = (config.get("GEMINI_API_KEY") or "").strip()
    if not api_key:
        return None
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        model = config.get("GEMINI_MODEL", "gemini-2.5-flash")
        lang_name = LANGUAGE_NAMES.get(language, "English")
        prompt = (
            f"Transcribe the spoken audio accurately in {lang_name} (or the spoken language if different). "
            "Return ONLY the transcript text with no extra commentary."
        )
        response = client.models.generate_content(
            model=model,
            contents=[
                prompt,
                types.Part.from_bytes(data=audio_bytes, mime_type=mime_type or "audio/wav"),
            ],
        )
        text = (getattr(response, "text", None) or "").strip()
        return text or None
    except Exception as exc:
        logger.warning("Gemini STT failed: %s", exc)
        return None


def _stt_with_speech_recognition(audio_bytes: bytes, language: str) -> str | None:
    """Use SpeechRecognition library for PCM WAV/AIFF/FLAC audio uploads."""
    try:
        import speech_recognition as sr

        recognizer = sr.Recognizer()
        with sr.AudioFile(io.BytesIO(audio_bytes)) as source:
            audio = recognizer.record(source)
        speech_code = SPEECH_CODES.get(language, "en-IN")
        text = recognizer.recognize_google(audio, language=speech_code)
        return (text or "").strip() or None
    except Exception as exc:
        logger.warning("SpeechRecognition STT failed: %s", exc)
        return None


def transcribe_audio(
    audio_bytes: bytes,
    filename: str = "audio.wav",
    mime_type: str = "audio/wav",
    language: str = "en",
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Transcribe uploaded audio bytes to text using configured STT providers."""
    if not audio_bytes:
        raise ValueError("Audio file is empty.")

    cfg = config or {}
    preferred = (cfg.get("VOICE_STT_PROVIDER") or "auto").strip().lower()
    if preferred == "openai":
        order = ["openai"]
    elif preferred == "gemini":
        order = ["gemini"]
    elif preferred == "google":
        order = ["speech_recognition"]
    else:
        order = ["openai", "gemini", "speech_recognition"]

    for provider in order:
        transcript = None
        if provider == "openai":
            transcript = _stt_with_openai(audio_bytes, filename, language, cfg)
        elif provider == "gemini":
            transcript = _stt_with_gemini(audio_bytes, mime_type, language, cfg)
        elif provider == "speech_recognition":
            transcript = _stt_with_speech_recognition(audio_bytes, language)
        if transcript:
            return {
                "transcript": transcript,
                "language": language,
                "provider": provider,
            }

    raise VoiceUnavailableError(
        "Speech-to-text is currently unavailable. Configure OPENAI_API_KEY or GEMINI_API_KEY, "
        "or upload a clear WAV/FLAC audio file with SpeechRecognition connectivity. "
        "You can also use the browser's built-in microphone input."
    )


def _tts_with_openai(text: str, config: dict[str, Any]) -> bytes | None:
    api_key = (config.get("OPENAI_API_KEY") or "").strip()
    if not api_key:
        return None
    try:
        from openai import OpenAI

        timeout = float(config.get("AI_TIMEOUT_SECONDS", 25))
        client = OpenAI(api_key=api_key, timeout=timeout)
        response = client.audio.speech.create(
            model="tts-1",
            voice="alloy",
            input=text,
            response_format="mp3",
        )
        audio = response.read()
        return audio if audio else None
    except Exception as exc:
        logger.warning("OpenAI TTS failed: %s", exc)
        return None


def _tts_with_gtts(text: str, language: str) -> bytes | None:
    try:
        from gtts import gTTS

        buf = io.BytesIO()
        tts = gTTS(text=text, lang=language if language in LANGUAGE_NAMES else "en")
        tts.write_to_fp(buf)
        data = buf.getvalue()
        return data if data else None
    except Exception as exc:
        logger.warning("gTTS synthesis failed: %s", exc)
        return None


def synthesize_speech(
    text: str,
    language: str = "en",
    config: dict[str, Any] | None = None,
) -> tuple[bytes, str, str]:
    """Convert text to MP3 audio bytes. Returns (audio_bytes, mime_type, provider)."""
    cleaned = (text or "").strip()
    if not cleaned:
        raise ValueError("Text is required for speech synthesis.")

    # Strip simple markdown markers so speech sounds natural
    plain = cleaned.replace("**", "").replace("__", "").replace("`", "")

    cfg = config or {}
    preferred = (cfg.get("VOICE_TTS_PROVIDER") or "auto").strip().lower()
    if preferred == "openai":
        order = ["openai"]
    elif preferred == "gtts":
        order = ["gtts"]
    else:
        order = ["openai", "gtts"]

    for provider in order:
        audio = None
        if provider == "openai":
            audio = _tts_with_openai(plain, cfg)
        elif provider == "gtts":
            audio = _tts_with_gtts(plain, language)
        if audio:
            return audio, "audio/mpeg", provider

    raise VoiceUnavailableError(
        "Text-to-speech is currently unavailable. Configure OPENAI_API_KEY or ensure gTTS "
        "has internet connectivity. Browser read-aloud remains available on the frontend."
    )
