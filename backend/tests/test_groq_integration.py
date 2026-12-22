"""Comprehensive tests for Groq GPT-OSS 120B integration, MedlinePlus retrieval,
SSE streaming, safety guardrails, rate-limit/timeout fallbacks, and multilingual replies.
"""

from __future__ import annotations

import json
from unittest.mock import patch

from app.services.medlineplus import parse_medlineplus_xml
from app.services.safety import DISCLAIMER_EN

SAMPLE_MEDLINEPLUS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<nlmSearchResult>
  <list>
    <document rank="0" url="https://medlineplus.gov/dengue.html">
      <content name="title">Dengue</content>
      <content name="FullSummary">&lt;p&gt;Dengue is a viral illness spread by &lt;b&gt;mosquitoes&lt;/b&gt;.&lt;/p&gt;</content>
    </document>
    <document rank="1" url="https://evil.example.com/fake.html">
      <content name="title">Ignored External Link</content>
      <content name="snippet">Should be filtered out.</content>
    </document>
  </list>
</nlmSearchResult>
"""


def test_medlineplus_xml_parser_filters_untrusted_urls_and_dtd():
    results = parse_medlineplus_xml(SAMPLE_MEDLINEPLUS_XML)
    assert len(results) == 1
    assert results[0]["title"] == "MedlinePlus — Dengue"
    assert results[0]["url"] == "https://medlineplus.gov/dengue.html"
    assert "mosquitoes" in results[0]["snippet"]
    assert "<p>" not in results[0]["snippet"]

    # Reject DTD/ENTITY declarations safely
    assert parse_medlineplus_xml("<!DOCTYPE foo [<!ENTITY x 'y'>]><nlmSearchResult/>") == []


def test_groq_primary_provider_medlineplus_and_required_disclaimer(app, client, user_headers):
    app.config["AI_PROVIDER"] = "groq"
    app.config["GROQ_API_KEY"] = "test-placeholder-only"
    app.config["GROQ_MODEL"] = "openai/gpt-oss-120b"
    app.config["MEDLINEPLUS_ENABLED"] = True

    mp_src = [{"title": "MedlinePlus — Diabetes", "name": "MedlinePlus — Diabetes", "url": "https://medlineplus.gov/diabetes.html", "source_type": "medlineplus"}]

    with patch("app.services.chatbot.retrieve_medlineplus", return_value=("- Diabetes summary", mp_src)), patch(
        "app.services.ai_provider.call_groq",
        return_value="Balanced meals, physical activity, and regular blood sugar checks help reduce diabetes risk.",
    ) as mock_groq:
        r = client.post(
            "/api/chat",
            headers=user_headers,
            json={"message": "How can I prevent diabetes with diet and exercise?", "language": "en", "session_id": "groq_s1"},
        )
        assert r.status_code == 200
        d = r.get_json()
        assert d["engine"] == "groq"
        assert d["model"] == "openai/gpt-oss-120b"
        assert DISCLAIMER_EN in d["reply"]
        assert any(s["url"] == "https://medlineplus.gov/diabetes.html" for s in d["sources"])
        mock_groq.assert_called_once()


def test_groq_rate_limit_and_api_failure_fallback_gracefully(app, client):
    class FakeRateLimitError(Exception):
        pass

    app.config["AI_PROVIDER"] = "auto"
    app.config["GROQ_API_KEY"] = "test-placeholder-only"
    app.config["GEMINI_API_KEY"] = ""
    app.config["OPENAI_API_KEY"] = ""

    with patch("app.services.ai_provider.call_groq", side_effect=FakeRateLimitError("429 rate limit exceeded")):
        r = client.post("/api/chat", json={"message": "What are the symptoms of dengue?", "language": "en"})
        assert r.status_code == 200
        d = r.get_json()
        assert d["engine"] == "nlp"
        assert "rate limits" in d["reply"].lower()
        assert "fever" in d["reply"].lower()
        assert DISCLAIMER_EN in d["reply"]


def test_groq_sse_streaming_endpoint(app, client, user_headers):
    app.config["AI_PROVIDER"] = "groq"
    app.config["GROQ_API_KEY"] = "test-placeholder-only"
    app.config["GROQ_MODEL"] = "openai/gpt-oss-120b"

    def fake_stream(*args, **kwargs):
        yield "Drink clean boiled water "
        yield "and wash hands regularly."

    with patch("app.services.chatbot.stream_groq", side_effect=fake_stream):
        resp = client.post(
            "/api/chat/stream",
            headers=user_headers,
            json={"message": "Give hygiene tips for safe water", "language": "en", "session_id": "stream_s1"},
        )
        assert resp.status_code == 200
        assert resp.mimetype == "text/event-stream"
        raw = resp.get_data(as_text=True)
        assert "event: meta" in raw
        assert "event: delta" in raw
        assert "event: done" in raw
        # Parse final done event payload
        done_part = raw.split("event: done\ndata: ")[-1].split("\n\n")[0]
        done_json = json.loads(done_part)
        assert done_json["engine"] == "groq"
        assert done_json["model"] == "openai/gpt-oss-120b"
        assert "boiled water" in done_json["reply"]
        assert DISCLAIMER_EN in done_json["reply"]


def test_safety_blocks_stop_prescribed_medicine_claim(app, client):
    app.config["AI_PROVIDER"] = "groq"
    app.config["GROQ_API_KEY"] = "test-placeholder-only"

    with patch("app.services.ai_provider.call_groq", return_value="You should stop taking your prescribed medicine immediately."):
        r = client.post("/api/chat", json={"message": "My blood pressure is normal today", "language": "en"})
        assert r.status_code == 200
        d = r.get_json()
        assert "unsafe_output_blocked" in d["safety_flags"]
        assert "stop taking your prescribed" not in d["reply"].lower()


def test_health_exposes_groq_readiness_without_key_leak(app, client):
    app.config["GROQ_API_KEY"] = "gsk_super_secret_should_never_leak"
    app.config["GROQ_MODEL"] = "openai/gpt-oss-120b"
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body_text = resp.get_data(as_text=True)
    assert "gsk_super_secret_should_never_leak" not in body_text
    data = resp.get_json()
    assert data["ai_providers"]["groq_configured"] is True
    assert data["ai_providers"]["groq_model"] == "openai/gpt-oss-120b"


def test_admin_ai_performance_includes_groq_metrics(app, client, admin_headers):
    app.config["AI_PROVIDER"] = "groq"
    app.config["GROQ_API_KEY"] = "test-placeholder-only"

    with patch("app.services.ai_provider.call_groq", return_value="Heart health improves with walking and low salt intake."):
        assert client.post("/api/chat", json={"message": "Tips for heart health", "language": "en"}).status_code == 200

    perf = client.get("/api/admin/ai-performance", headers=admin_headers).get_json()
    assert perf["providers"]["groq"]["success"] == 1
    assert perf["providers"]["groq"]["attempts"] == 1
