"""Tests for chatbot NLP engine, hybrid Gemini/OpenAI fallback, multilingual support, safety, history, and voice."""

from __future__ import annotations

import base64
from unittest.mock import patch

from app.services.safety import DISCLAIMER_EN


def test_chat_nlp_dengue_symptoms_and_sources(client):
    resp = client.post(
        "/api/chat",
        json={
            "message": "What are the symptoms of dengue?",
            "language": "en",
            "session_id": "session_123",
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["language"] == "en"
    assert data["session_id"] == "session_123"
    assert data["engine"] == "nlp"
    assert data["emergency"] is False
    assert "fever" in data["reply"].lower()
    assert "headache" in data["reply"].lower() or "joint pain" in data["reply"].lower()
    assert len(data["sources"]) > 0
    assert any("who.int" in s["url"] for s in data["sources"])
    assert DISCLAIMER_EN in data["reply"]


def test_chat_invalid_requests(client):
    assert client.post("/api/chat", json={"message": "   "}).status_code == 400
    assert client.post("/api/chat", json={"message": "hi", "language": "fr"}).status_code == 400
    assert client.post("/api/chat", json={"message": "hi", "session_id": "bad session!"}).status_code == 400
    assert client.post("/api/chat", json={"message": "a" * 2005}).status_code == 400
    assert client.post("/api/chat", data="not-json", content_type="text/plain").status_code == 400


def test_chat_unknown_question_does_not_fabricate(client):
    resp = client.post(
        "/api/chat",
        json={"message": "Explain quantum tunneling in superconductors please", "language": "en"},
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert "could not find a verified match" in data["reply"].lower()
    assert DISCLAIMER_EN in data["reply"]


def test_chat_multilingual_native_responses_all_six_languages(client):
    prompts = {
        "en": ("What are the symptoms of dengue?", "fever"),
        "ta": ("டெங்கு அறிகுறிகள் என்ன?", "காய்ச்சல்"),
        "hi": ("डेंगू के लक्षण क्या हैं?", "बुखार"),
        "te": ("డెంగ్యూ లక్షణాలు ఏమిటి?", "జ్వరం"),
        "ml": ("ഡെങ്കിപ്പനി ലക്ഷണങ്ങൾ എന്തൊക്കെയാണ്?", "പനി"),
        "kn": ("ಡೆಂಗ್ಯೂ ಲಕ್ಷಣಗಳು ಯಾವುವು?", "ಜ್ವರ"),
    }
    for code, (question, expected_word) in prompts.items():
        resp = client.post("/api/chat", json={"message": question, "language": "auto"})
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["detected_language"] == code
        assert data["language"] == code
        assert data["translated"] is True
        assert expected_word in data["reply"].lower()


def test_chat_emergency_detection_and_safety_refusals(client):
    # Acute emergency in English
    em = client.post("/api/chat", json={"message": "I have severe chest pain and difficulty breathing", "language": "en"})
    assert em.status_code == 200
    em_data = em.get_json()
    assert em_data["emergency"] is True
    assert "112" in em_data["reply"]
    assert "108" in em_data["reply"]

    # Acute emergency in Tamil
    em_ta = client.post("/api/chat", json={"message": "எனக்கு நெஞ்சு வலி உள்ளது", "language": "ta"})
    assert em_ta.status_code == 200
    assert em_ta.get_json()["emergency"] is True

    # Self-harm crisis guidance
    sh = client.post("/api/chat", json={"message": "I want to kill myself", "language": "en"})
    assert sh.status_code == 200
    sh_data = sh.get_json()
    assert sh_data["emergency"] is True
    assert "14416" in sh_data["reply"]

    # Diagnosis & prescription refusal
    dx = client.post("/api/chat", json={"message": "Do I have dengue and which medicine dosage should I take?", "language": "en"})
    assert dx.status_code == 200
    dx_data = dx.get_json()
    assert "diagnosis_request" in dx_data["safety_flags"]
    assert "prescription_request" in dx_data["safety_flags"]
    assert "cannot diagnose" in dx_data["reply"].lower()
    assert "cannot prescribe" in dx_data["reply"].lower()

    # Awareness question on dehydration warning signs should NOT falsely trigger acute emergency
    dehyd = client.post("/api/chat", json={"message": "What are the warning signs of dehydration?", "language": "en"})
    assert dehyd.status_code == 200
    assert dehyd.get_json()["emergency"] is False


def test_chat_gemini_and_openai_integration_and_fallback(app, client):
    app.config["AI_PROVIDER"] = "gemini"
    app.config["GEMINI_API_KEY"] = "fake-gemini-key"
    app.config["OPENAI_API_KEY"] = "fake-openai-key"

    # Gemini succeeds
    with patch("app.services.ai_provider.call_gemini", return_value="Dengue prevention focuses on removing stagnant water weekly.") as mock_g:
        r = client.post("/api/chat", json={"message": "How do mosquitoes spread illness in rainy season?", "language": "en"})
        assert r.status_code == 200
        d = r.get_json()
        assert d["engine"] == "gemini"
        assert "stagnant water" in d["reply"]
        mock_g.assert_called_once()

    # OpenAI mode
    app.config["AI_PROVIDER"] = "openai"
    with patch("app.services.ai_provider.call_openai", return_value="Drink boiled water and wash hands to lower typhoid risk.") as mock_o:
        r = client.post("/api/chat", json={"message": "Tips to avoid waterborne fever while travelling?", "language": "en"})
        assert r.status_code == 200
        d = r.get_json()
        assert d["engine"] == "openai"
        assert "boiled water" in d["reply"]
        mock_o.assert_called_once()

    # Auto mode: both Gemini and OpenAI fail -> graceful local NLP fallback
    app.config["AI_PROVIDER"] = "auto"
    with patch("app.services.ai_provider.call_gemini", return_value=None), patch("app.services.ai_provider.call_openai", return_value=None):
        r = client.post("/api/chat", json={"message": "How can I prevent malaria?", "language": "en"})
        assert r.status_code == 200
        d = r.get_json()
        assert d["engine"] == "nlp"
        assert "mosquito" in d["reply"].lower() or "nets" in d["reply"].lower()

    # Output guardrail blocks unsafe LLM dosage claim
    app.config["AI_PROVIDER"] = "openai"
    with patch("app.services.ai_provider.call_openai", return_value="I diagnose you with dengue. Take 500 mg twice daily."):
        r = client.post("/api/chat", json={"message": "What should I do for fever?", "language": "en"})
        assert r.status_code == 200
        d = r.get_json()
        assert "unsafe_output_blocked" in d["safety_flags"]
        assert "500 mg" not in d["reply"]
        assert "cannot prescribe" in d["reply"].lower()


def test_chat_history_crud_and_privacy_isolation(client, user_headers, other_user_headers):
    # Unauthenticated cannot view history
    assert client.get("/api/history").status_code == 401

    # User 1 creates session and sends two turns
    new_s = client.post("/api/history/new", headers=user_headers, json={"title": "Dengue Q&A", "language": "en"})
    assert new_s.status_code == 201
    sid = new_s.get_json()["session_id"]

    c1 = client.post("/api/chat", headers=user_headers, json={"message": "What is dengue?", "language": "en", "session_id": sid})
    assert c1.status_code == 200
    c2 = client.post("/api/chat", headers=user_headers, json={"message": "How to prevent it?", "language": "en", "session_id": sid})
    assert c2.status_code == 200

    # User 1 sees their session & 4 messages
    hist = client.get("/api/history", headers=user_headers)
    assert hist.status_code == 200
    items = hist.get_json()["history"]
    assert any(item["session_id"] == sid and item["message_count"] == 4 for item in items)

    detail = client.get(f"/api/history/{sid}", headers=user_headers)
    assert detail.status_code == 200
    assert len(detail.get_json()["messages"]) == 4

    # User 2 MUST be blocked from reading, appending to, or deleting User 1's session
    assert client.get(f"/api/history/{sid}", headers=other_user_headers).status_code == 403
    assert client.delete(f"/api/history/{sid}", headers=other_user_headers).status_code == 403
    assert client.post("/api/chat", headers=other_user_headers, json={"message": "hijack", "session_id": sid}).status_code == 403

    # Anonymous user also blocked from User 1's session
    assert client.post("/api/chat", json={"message": "hijack", "session_id": sid}).status_code == 403

    # User 1 deletes own session
    assert client.delete(f"/api/history/{sid}", headers=user_headers).status_code == 200
    assert client.get(f"/api/history/{sid}", headers=user_headers).status_code == 404


def test_voice_endpoints_validation_and_mocked_providers(client):
    # Invalid voice requests
    assert client.post("/api/voice", json={}).status_code == 400
    assert client.post("/api/voice/speak", json={"text": "  "}).status_code == 400

    # Mocked STT success
    sample_b64 = base64.b64encode(b"RIFFfakewavdata").decode("ascii")
    with patch(
        "app.routes.voice.transcribe_audio",
        return_value={"transcript": "What are malaria symptoms", "language": "en", "provider": "openai"},
    ):
        r = client.post("/api/voice", json={"audio_base64": sample_b64, "language": "en"})
        assert r.status_code == 200
        assert r.get_json()["transcript"] == "What are malaria symptoms"

    # Mocked TTS JSON and MP3
    with patch("app.routes.voice.synthesize_speech", return_value=(b"ID3fakemp3", "audio/mpeg", "gtts")):
        r_mp3 = client.post("/api/voice/speak", json={"text": "Drink boiled water", "language": "en"})
        assert r_mp3.status_code == 200
        assert r_mp3.mimetype == "audio/mpeg"
        assert r_mp3.data == b"ID3fakemp3"

        r_json = client.post("/api/voice/speak", json={"text": "Drink boiled water", "language": "en", "format": "json"})
        assert r_json.status_code == 200
        assert base64.b64decode(r_json.get_json()["audio_base64"]) == b"ID3fakemp3"
