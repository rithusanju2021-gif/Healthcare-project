"""Voice processing endpoints for speech-to-text and text-to-speech."""

from __future__ import annotations

import base64
import io

from flask import Blueprint, current_app, jsonify, request, send_file

from app.auth_utils import get_json_body, json_error, validate_language
from app.extensions import limiter
from app.services.voice import VoiceUnavailableError, synthesize_speech, transcribe_audio

voice_bp = Blueprint("voice", __name__)

ALLOWED_AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".ogg", ".webm", ".flac", ".aiff"}


def _voice_limit() -> str:
    return current_app.config.get("RATELIMIT_VOICE", "15 per minute")


@voice_bp.post("/api/voice")
@limiter.limit(_voice_limit)
def speech_to_text():
    """Transcribe an uploaded audio file or base64-encoded audio payload to text."""
    audio_bytes = b""
    filename = "audio.wav"
    mime_type = "audio/wav"
    raw_lang = "en"

    if request.files and "audio" in request.files:
        upload = request.files["audio"]
        if not upload or not upload.filename:
            return json_error("An audio file must be provided in the 'audio' field.", 400)
        filename = upload.filename
        lower_name = filename.lower()
        if not any(lower_name.endswith(ext) for ext in ALLOWED_AUDIO_EXTENSIONS):
            return json_error(
                f"Unsupported audio format. Allowed: {', '.join(sorted(ALLOWED_AUDIO_EXTENSIONS))}.",
                400,
            )
        mime_type = upload.mimetype or "audio/wav"
        audio_bytes = upload.read()
        raw_lang = request.form.get("language", "en")
    else:
        data = get_json_body()
        if data is None or not data.get("audio_base64"):
            return json_error(
                "Upload an audio file via multipart/form-data ('audio') or pass JSON {'audio_base64': '...'}.",
                400,
            )
        raw_b64 = str(data["audio_base64"]).strip()
        if "," in raw_b64 and raw_b64.lower().startswith("data:"):
            raw_b64 = raw_b64.split(",", 1)[1]
        try:
            audio_bytes = base64.b64decode(raw_b64, validate=True)
        except Exception:
            return json_error("Invalid base64 audio payload.", 400)
        filename = str(data.get("filename") or "audio.wav")
        mime_type = str(data.get("mime_type") or "audio/wav")
        raw_lang = data.get("language", "en")

    ok_lang, lang_or_err = validate_language(raw_lang, default="en")
    if not ok_lang:
        return json_error(lang_or_err, 400)

    try:
        result = transcribe_audio(
            audio_bytes=audio_bytes,
            filename=filename,
            mime_type=mime_type,
            language=lang_or_err,
            config=current_app.config,
        )
        return jsonify({"success": True, **result})
    except ValueError as exc:
        return json_error(str(exc), 400)
    except VoiceUnavailableError as exc:
        return json_error(str(exc), 503)


@voice_bp.post("/api/voice/speak")
@limiter.limit(_voice_limit)
def text_to_speech():
    """Synthesize speech audio (MP3) for a public health message."""
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)

    text = data.get("text")
    if not isinstance(text, str) or not text.strip():
        return json_error("Field 'text' is required and must be a non-empty string.", 400)
    if len(text) > 2000:
        return json_error("Text for speech synthesis must be 2000 characters or fewer.", 400)

    ok_lang, lang_or_err = validate_language(data.get("language"), default="en")
    if not ok_lang:
        return json_error(lang_or_err, 400)

    response_format = (data.get("format") or "mp3").strip().lower()

    try:
        audio_bytes, mime_type, provider = synthesize_speech(
            text=text.strip(),
            language=lang_or_err,
            config=current_app.config,
        )
    except ValueError as exc:
        return json_error(str(exc), 400)
    except VoiceUnavailableError as exc:
        return json_error(str(exc), 503)

    if response_format == "json":
        return jsonify(
            {
                "success": True,
                "language": lang_or_err,
                "provider": provider,
                "mime_type": mime_type,
                "audio_base64": base64.b64encode(audio_bytes).decode("ascii"),
            }
        )

    resp = send_file(
        io.BytesIO(audio_bytes),
        mimetype=mime_type,
        as_attachment=False,
        download_name="response.mp3",
    )
    resp.headers["X-TTS-Provider"] = provider
    return resp
