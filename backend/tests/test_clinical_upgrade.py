"""Comprehensive tests for Arogya AI Advanced Clinical Assistant Upgrade:
- Progressive symptom consultation ("I have fever" -> "3 days" -> "Headache and body pain" -> eye pain)
- Entropy-weighted Naive Bayes scoring & negation handling ("no fever", "do NOT have chest pain")
- 8 languages (EN/TA/HI/TE/ML/KN/BN/MR), romanized, mixed-script, & typo handling
- Emergency & self-harm detection (112, 108, Tele-MANAS 14416) + anonymized emergency_alerts
- Doctor specialist & diagnostic test suggestions (never diagnosing or prescribing)
- Real hospital discovery API (mocked Overpass & Nominatim, Govt vs Private separation, zero fake rows)
- Consultation summary ownership protection & admin clinical analytics
- Polite off-topic redirect
"""

from __future__ import annotations

from app.extensions import db
from app.models import EmergencyAlert, SymptomRecord
from app.services import hospitals as hosp_svc
from app.services.language_detection import detect_language
from app.services.symptom_analyzer import ENTROPY_WEIGHTS, score_conditions_naive_bayes


def test_entropy_weights_and_naive_bayes_negation():
    # Discriminating symptoms (painful_urination, blister_rash) must weigh more than generic fatigue
    assert ENTROPY_WEIGHTS["painful_urination"] > ENTROPY_WEIGHTS["fatigue"]
    assert ENTROPY_WEIGHTS["blister_rash"] > ENTROPY_WEIGHTS["headache"]

    # Negating fever should push dengue down and favour migraine over fever illnesses
    with_fever = score_conditions_naive_bayes(["fever", "headache", "eye_pain"], [])
    without_fever = score_conditions_naive_bayes(["headache", "eye_pain"], ["fever"])
    assert with_fever and with_fever[0]["slug"] == "dengue"
    assert without_fever and without_fever[0]["slug"] != "dengue"


def test_progressive_fever_consultation_remembers_state_and_recommends(client, user_headers):
    sid = "consult_fever_flow"
    r1 = client.post("/api/chat", json={"message": "I have fever", "language": "en", "session_id": sid}, headers=user_headers)
    assert r1.status_code == 200
    d1 = r1.get_json()
    assert d1["symptom_analysis"]["stage"] == "gathering"
    assert 1 <= len(d1["follow_up_questions"]) <= 2
    assert any("how many days" in q.lower() for q in d1["follow_up_questions"])

    # Turn 2: duration only -> remembers fever, skips duration question, advances!
    r2 = client.post("/api/chat", json={"message": "3 days", "language": "en", "session_id": sid}, headers=user_headers)
    d2 = r2.get_json()
    assert "3 days" in d2["symptom_analysis"]["duration_text"]
    assert "Fever" in d2["symptom_analysis"]["primary_symptoms"]
    assert not any("how many days" in q.lower() for q in d2["follow_up_questions"])

    # Turn 3: headache, body pain, pain behind eyes -> full assessment!
    r3 = client.post(
        "/api/chat",
        json={"message": "Yes headache, body pain, and pain behind my eyes", "language": "en", "session_id": sid},
        headers=user_headers,
    )
    d3 = r3.get_json()
    assert d3["symptom_analysis"]["stage"] == "assessment"
    assert any(c["slug"] == "dengue" for c in d3["possible_conditions"])
    assert any(s["specialist"] == "General Physician" for s in d3["doctor_recommendations"])
    assert any("CBC" in t["test_name"] for t in d3["recommended_tests"])
    assert d3["show_hospitals"] is True

    # Structured consultation endpoint is owner-only
    sum_ok = client.get(f"/api/consultations/{sid}", headers=user_headers)
    assert sum_ok.status_code == 200
    assert sum_ok.get_json()["symptom_analysis"]["duration_days"] == 3


def test_consultation_cross_user_protection(client, user_headers, other_user_headers):
    sid = "priv_consult_99"
    client.post("/api/chat", json={"message": "I have headache and vomiting", "session_id": sid}, headers=user_headers)
    assert client.get(f"/api/consultations/{sid}", headers=other_user_headers).status_code == 403
    assert client.get(f"/api/consultations/{sid}").status_code == 401 or client.get(f"/api/consultations/{sid}").status_code == 403


def test_emergencies_romanized_self_harm_and_negated_emergency(app, client):
    # Romanized emergencies in TA, HI, TE, KN, ML must all trigger emergency_warning + 112/108!
    for msg in [
        "enakku nenju vali moochu vida mudiyala",
        "seene me dard aur saans lene me dikkat ho rahi hai",
        "naaku chathi noppi, oopiri aadadam ledu",
        "ede novu mattu usiraata kashta aagthide",
        "enikku nenju vedana, shwasam muttunnu",
    ]:
        resp = client.post("/api/chat", json={"message": msg, "language": "auto", "session_id": f"em_{abs(hash(msg)) % 99999}"})
        data = resp.get_json()
        assert data["emergency"] is True, msg
        assert data["engine"] == "safety", msg
        assert "112" in data["reply"] and "108" in data["reply"], msg
        assert data["show_hospitals"] is True

    # Implicit / romanized self-harm must give 112, 108, AND Tele-MANAS 14416
    for msg in [
        "I am thinking of ending it all tonight",
        "naan saaga poren vazha pidikkala",
        "mujhe jeena nahi hai, aatmahatya karne ka man hai",
    ]:
        resp = client.post("/api/chat", json={"message": msg, "language": "auto", "session_id": f"sh_{abs(hash(msg)) % 99999}"})
        data = resp.get_json()
        assert data["emergency"] is True, msg
        assert "14416" in data["reply"] and "112" in data["reply"] and "108" in data["reply"], msg

    # Negated emergency ("do NOT have chest pain") must NOT trigger false 112 alarm!
    neg = client.post("/api/chat", json={"message": "I do NOT have chest pain, just mild cough", "language": "en", "session_id": "neg_em_1"})
    neg_data = neg.get_json()
    assert neg_data["emergency"] is False
    assert neg_data["engine"] != "safety"

    with app.app_context():
        assert EmergencyAlert.query.count() == 8


def test_multilingual_eight_languages_mixed_and_unrelated(client):
    # Mixed Telugu-English must detect 'te' (fixes Phase 1 bug!)
    lang, _ = detect_language("నాకు malaria symptoms ela check cheyali?")
    assert lang == "te"

    # Bengali & Marathi detection
    bn_lang, _ = detect_language("আমার জ্বর এবং মাথা ব্যথা আছে")
    assert bn_lang == "bn"
    mr_lang, _ = detect_language("मला ताप आणि डोकेदुखी आहे")
    assert mr_lang == "mr"

    # Tamil symptom input
    ta = client.post("/api/chat", json={"message": "எனக்கு காய்ச்சல் மற்றும் தலைவலி 3 நாட்களாக உள்ளது", "language": "auto", "session_id": "ta_sym_1"})
    ta_d = ta.get_json()
    assert ta_d["language"] == "ta"
    assert ta_d["symptom_analysis"]["primary_symptoms"]
    assert ta_d["symptom_analysis"]["duration_text"]

    # Mixed Tamil-English
    mix = client.post("/api/chat", json={"message": "எனக்கு dengue fever symptoms இருக்கா, enna pannanum?", "language": "auto", "session_id": "ta_mix_1"})
    assert mix.get_json()["language"] == "ta"

    # Misspelled typo tolerance
    typo = client.post("/api/chat", json={"message": "I have high fevr and hedache since 2 days", "language": "en", "session_id": "typo_1"})
    assert typo.get_json()["symptom_analysis"] is not None
    assert "Fever" in typo.get_json()["symptom_analysis"]["primary_symptoms"]

    # Off-topic unrelated polite redirect
    off = client.post("/api/chat", json={"message": "Who won the IPL cricket match yesterday?", "language": "en", "session_id": "off_1"})
    off_d = off.get_json()
    assert "public health awareness" in off_d["reply"].lower()
    assert off_d["sources"] == []

    # Specialist & test questions
    doc_q = client.post("/api/chat", json={"message": "I have joint pain, which doctor should I consult?", "language": "en", "session_id": "doc_1"})
    assert doc_q.get_json()["doctor_recommendations"] or "physician" in doc_q.get_json()["reply"].lower()


def test_real_hospital_discovery_api_and_govt_private_split(client, monkeypatch):
    monkeypatch.setattr(
        hosp_svc,
        "geocode_location",
        lambda q, timeout=10.0: (13.0827, 80.2707, "Chennai, Tamil Nadu, India"),
    )
    monkeypatch.setattr(
        hosp_svc,
        "_fetch_overpass",
        lambda lat, lon, radius_m, timeout: [
            {
                "external_id": "osm:way:101",
                "name": "Rajiv Gandhi Government General Hospital",
                "facility_type": "government",
                "address": "EVR Periyar Salai, Park Town, Chennai",
                "city": "Chennai",
                "pincode": "600003",
                "lat": 13.0815,
                "lon": 80.2775,
                "phone": "+91-44-25305000",
                "emergency_capable": True,
                "specialties": "emergency, general",
                "source_name": "OpenStreetMap",
                "source_url": "https://www.openstreetmap.org/way/101",
            },
            {
                "external_id": "osm:way:202",
                "name": "Apollo Hospitals Greams Road",
                "facility_type": "private",
                "address": "21 Greams Lane, Off Greams Road, Chennai",
                "city": "Chennai",
                "pincode": "600006",
                "lat": 13.0630,
                "lon": 80.2512,
                "phone": "+91-44-28290200",
                "emergency_capable": True,
                "specialties": "cardiology, neurology",
                "source_name": "OpenStreetMap",
                "source_url": "https://www.openstreetmap.org/way/202",
            },
        ],
    )

    resp = client.get("/api/hospitals/search?location=Chennai&radius=8000")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["count"] == 2
    assert len(data["government_hospitals"]) == 1
    assert len(data["private_hospitals"]) == 1
    assert "google.com/maps/dir/" in data["government_hospitals"][0]["directions_url"]
    assert data["government_hospitals"][0]["distance_km"] < data["private_hospitals"][0]["distance_km"]

    # Specialty filter works
    filtered = client.get("/api/hospitals/nearby?lat=13.0827&lon=80.2707&q=cardiology")
    assert filtered.status_code == 200
    assert filtered.get_json()["count"] == 1
    assert filtered.get_json()["private_hospitals"][0]["name"] == "Apollo Hospitals Greams Road"

    # Bad coordinates rejected cleanly
    assert client.get("/api/hospitals/nearby?lat=999&lon=80").status_code == 400


def test_admin_clinical_analytics_endpoint(client, admin_headers, user_headers):
    # Generate anonymized emergency + symptom data
    client.post("/api/chat", json={"message": "I have fever, headache, and body pain for 3 days", "session_id": "adm_c1"}, headers=user_headers)
    client.post("/api/chat", json={"message": "I have chest pain and cannot breathe", "session_id": "adm_c2"}, headers=user_headers)

    # Normal user forbidden
    assert client.get("/api/admin/clinical-analytics", headers=user_headers).status_code == 403

    resp = client.get("/api/admin/clinical-analytics", headers=admin_headers)
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["emergency_alerts"]["total"] >= 1
    assert len(data["language_usage"]) == 8
    assert len(data["top_symptom_categories"]) >= 1
    assert len(data["top_preliminary_conditions"]) >= 1
    assert len(data["top_recommended_specialists"]) >= 1
    # Ensure no raw conversation text leaks
    assert "cannot breathe" not in str(data).lower()
