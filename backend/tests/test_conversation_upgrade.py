"""Comprehensive tests for all 15 Arogya AI Conversation & Intelligence Upgrade scenarios:
1.  I have fever. (short reply, 1 question at a time)
2.  I have fever for two days with headache. (duration + multi-symptom -> assessment)
3.  I have stomach pain.
4.  Enakku thala vali irukku. (Tanglish headache + Tanglish duration)
5.  Mujhe bukhar hai. (Hinglish fever)
6.  Find government hospitals near me. (request_location=True without coords; real mocked split with coords)
7.  Which doctor is best for skin problems? (Dermatologist)
8.  What is the difference between a cardiologist and neurologist?
9.  What tests are recommended for diabetes screening?
10. I have chest pain and difficulty breathing. (immediate 112/108, zero follow-up, zero hospital delay)
11. Explain dengue in simple Tamil. (short-first Tamil + expandable_sections)
12. Can you suggest a hospital in Coimbatore? (mocked real Overpass/Nominatim)
13. I have a fever. What should I do? (practical safe self-care + 1 follow-up)
14. What is a healthy diet? (short-first + expandable_sections)
15. Can you explain this in Malayalam? (follow-up language switch after dengue question)

Plus: skip flow, subject change, 15 specialties catalog, and live map API error honesty.
"""

from __future__ import annotations

import json

from app.services import hospitals as hosp_svc
from app.services.symptom_analyzer import SPECIALIST_INFO


MOCK_COIMBATORE_HOSPITALS = [
    {
        "external_id": "osm:way:901",
        "name": "Coimbatore Medical College Hospital",
        "facility_type": "government",
        "address": "Trichy Road, Coimbatore",
        "city": "Coimbatore",
        "pincode": "641018",
        "lat": 11.0005,
        "lon": 76.9702,
        "phone": "",
        "emergency_capable": True,
        "specialties": "emergency, general",
        "source_name": "OpenStreetMap",
        "source_url": "https://www.openstreetmap.org/way/901",
    },
    {
        "external_id": "osm:way:902",
        "name": "KMCH Private Multispeciality Hospital",
        "facility_type": "private",
        "address": "Avinashi Road, Coimbatore",
        "city": "Coimbatore",
        "pincode": "641014",
        "lat": 11.0410,
        "lon": 77.0415,
        "phone": "+91-422-4323800",
        "emergency_capable": True,
        "specialties": "cardiology, neurology",
        "source_name": "OpenStreetMap",
        "source_url": "https://www.openstreetmap.org/way/902",
    },
]


def test_all_15_specialties_present():
    expected = {
        "General Physician",
        "Cardiologist",
        "Dermatologist",
        "Ophthalmologist",
        "Orthopaedic Specialist",
        "Neurologist",
        "Gastroenterologist",
        "Nephrologist",
        "ENT Specialist",
        "Psychiatrist",
        "Dentist",
        "Pediatrician",
        "Gynecologist",
        "Oncologist",
        "Endocrinologist / Diabetologist",
    }
    actual = {v["specialist"] for v in SPECIALIST_INFO.values()}
    assert expected == actual


def test_scenarios_1_to_5_natural_intake_tanglish_hinglish(client):
    # 1. "I have fever." -> short, ONE question at a time
    r1 = client.post("/api/chat", json={"message": "I have fever.", "language": "en", "session_id": "s_conv_1"})
    d1 = r1.get_json()
    assert r1.status_code == 200
    assert d1["symptom_analysis"]["stage"] == "gathering"
    assert len(d1["follow_up_questions"]) == 1
    assert "how many days" in d1["follow_up_questions"][0].lower()

    # 2. "I have fever for two days with headache." -> word-number duration + multi-symptom assessment
    r2 = client.post(
        "/api/chat",
        json={"message": "I have fever for two days with headache.", "language": "en", "session_id": "s_conv_2"},
    )
    d2 = r2.get_json()
    assert d2["symptom_analysis"]["duration_text"] == "2 days"
    assert d2["symptom_analysis"]["stage"] == "assessment"
    assert d2["possible_conditions"]
    assert d2["doctor_recommendations"]

    # 3. "I have stomach pain."
    r3 = client.post("/api/chat", json={"message": "I have stomach pain.", "language": "en", "session_id": "s_conv_3"})
    d3 = r3.get_json()
    assert "Stomach / abdominal pain" in d3["symptom_analysis"]["primary_symptoms"]
    assert len(d3["follow_up_questions"]) == 1

    # 4. "Enakku thala vali irukku." + Tanglish duration "Enakku rendu naala fever irukku."
    r4 = client.post("/api/chat", json={"message": "Enakku thala vali irukku.", "language": "auto", "session_id": "s_conv_4"})
    d4 = r4.get_json()
    assert d4["detected_language"] == "ta"
    assert "Headache" in d4["symptom_analysis"]["primary_symptoms"]

    r4b = client.post(
        "/api/chat",
        json={"message": "Enakku rendu naala fever irukku.", "language": "auto", "session_id": "s_conv_4b"},
    )
    d4b = r4b.get_json()
    assert d4b["detected_language"] == "ta"
    assert d4b["symptom_analysis"]["duration_text"] == "2 days"
    assert "Fever" in d4b["symptom_analysis"]["primary_symptoms"]

    # 5. "Mujhe bukhar hai."
    r5 = client.post("/api/chat", json={"message": "Mujhe bukhar hai.", "language": "auto", "session_id": "s_conv_5"})
    d5 = r5.get_json()
    assert d5["detected_language"] == "hi"
    assert "Fever" in d5["symptom_analysis"]["primary_symptoms"]
    assert len(d5["follow_up_questions"]) == 1


def test_skip_and_fever_what_should_i_do(client):
    sid = "s_conv_skip"
    r1 = client.post("/api/chat", json={"message": "I have a fever. What should I do?", "language": "en", "session_id": sid})
    d1 = r1.get_json()
    assert "rest" in d1["reply"].lower() and "fluid" in d1["reply"].lower()
    assert len(d1["follow_up_questions"]) == 1

    # User skips the duration question -> advances without repeating
    r2 = client.post("/api/chat", json={"message": "skip", "language": "en", "session_id": sid})
    d2 = r2.get_json()
    assert len(d2["follow_up_questions"]) == 1
    assert d2["follow_up_questions"][0] != d1["follow_up_questions"][0]


def test_scenarios_6_and_12_inline_hospitals(client, monkeypatch):
    # 6a. Without GPS coords -> asks for location via inline button (request_location=True)
    r_ask = client.post(
        "/api/chat",
        json={"message": "Find government hospitals near me.", "language": "en", "session_id": "s_conv_6a"},
    )
    d_ask = r_ask.get_json()
    assert d_ask["request_location"] is True
    assert d_ask["hospitals"] is None
    assert "share my location" in d_ask["reply"].lower()

    # 6b. With GPS coords -> filters government hospitals only
    monkeypatch.setattr(hosp_svc, "_fetch_overpass", lambda lat, lon, radius_m, timeout: MOCK_COIMBATORE_HOSPITALS)
    r_gov = client.post(
        "/api/chat",
        json={
            "message": "Find government hospitals near me.",
            "language": "en",
            "session_id": "s_conv_6b",
            "lat": 11.0168,
            "lon": 76.9558,
        },
    )
    d_gov = r_gov.get_json()
    assert d_gov["request_location"] is False
    assert d_gov["hospitals"]["facility_filter"] == "government"
    assert len(d_gov["hospitals"]["government_hospitals"]) == 1
    assert d_gov["hospitals"]["private_hospitals"] == []
    assert d_gov["hospitals"]["government_hospitals"][0]["phone"] == ""  # Never fabricated!

    # 12. "Can you suggest a hospital in Coimbatore?" -> Govt + Private split
    monkeypatch.setattr(
        hosp_svc,
        "geocode_location",
        lambda q, timeout=10.0: (11.0168, 76.9558, "Coimbatore, Tamil Nadu, India"),
    )
    r_cbe = client.post(
        "/api/chat",
        json={"message": "Can you suggest a hospital in Coimbatore?", "language": "en", "session_id": "s_conv_12"},
    )
    d_cbe = r_cbe.get_json()
    assert d_cbe["hospitals"] is not None
    assert len(d_cbe["hospitals"]["government_hospitals"]) == 1
    assert len(d_cbe["hospitals"]["private_hospitals"]) == 1
    assert "google.com/maps/dir/" in d_cbe["hospitals"]["private_hospitals"][0]["directions_url"]

    # External service failure -> honest message, zero fake hospitals
    def _fail(*args, **kwargs):
        raise hosp_svc.HospitalServiceError("Service down", 503)

    monkeypatch.setattr(hosp_svc, "_fetch_overpass", _fail)
    r_err = client.post(
        "/api/chat",
        json={"message": "Can you suggest a hospital in Coimbatore?", "language": "en", "session_id": "s_conv_12_err"},
    )
    d_err = r_err.get_json()
    assert d_err["hospitals"] is None
    assert "never list fabricated hospitals" in d_err["reply"].lower()


def test_scenarios_7_8_9_10_14_specialists_tests_emergency_diet(client):
    # 7. Skin doctor
    r7 = client.post("/api/chat", json={"message": "Which doctor is best for skin problems?", "language": "en"})
    d7 = r7.get_json()
    assert "dermatologist" in d7["reply"].lower()
    assert any(d["specialist"] == "Dermatologist" for d in d7["doctor_recommendations"])

    # 8. Cardiologist vs Neurologist
    r8 = client.post(
        "/api/chat",
        json={"message": "What is the difference between a cardiologist and neurologist?", "language": "en"},
    )
    d8 = r8.get_json()
    assert "cardiologist" in d8["reply"].lower() and "neurologist" in d8["reply"].lower()
    assert len(d8["expandable_sections"]) == 2

    # 9. Diabetes screening tests
    r9 = client.post(
        "/api/chat",
        json={"message": "What tests are recommended for diabetes screening?", "language": "en"},
    )
    d9 = r9.get_json()
    assert "hba1c" in d9["reply"].lower() and "fasting" in d9["reply"].lower()
    assert any("HbA1c" in t["test_name"] for t in d9["recommended_tests"])

    # 10. Emergency -> immediate 112/108, NO follow-ups, NO hospital lookup delay
    r10 = client.post(
        "/api/chat",
        json={"message": "I have chest pain and difficulty breathing.", "language": "en"},
    )
    d10 = r10.get_json()
    assert d10["emergency"] is True
    assert d10["engine"] == "safety"
    assert "112" in d10["reply"] and "108" in d10["reply"]
    assert d10["follow_up_questions"] == []
    assert d10["hospitals"] is None

    # 14. Healthy diet (short-first + expandable)
    r14 = client.post("/api/chat", json={"message": "What is a healthy diet?", "language": "en"})
    d14 = r14.get_json()
    assert "balanced diet" in d14["reply"].lower()
    assert len(d14["expandable_sections"]) >= 1

    # New specialties: Kidney (Nephrologist), Ear (ENT), Tooth (Dentist), Cancer (Oncologist)
    assert "nephrologist" in client.post("/api/chat", json={"message": "Which doctor for kidney problem?"}).get_json()["reply"].lower()
    assert "ent" in client.post("/api/chat", json={"message": "Which doctor for ear pain?"}).get_json()["reply"].lower()
    assert "dentist" in client.post("/api/chat", json={"message": "Which doctor for toothache?"}).get_json()["reply"].lower()
    assert "oncologist" in client.post("/api/chat", json={"message": "Which doctor for cancer?"}).get_json()["reply"].lower()


def test_scenarios_11_and_15_short_first_tamil_and_malayalam_followup(client):
    # 11. "Explain dengue in simple Tamil." -> short-first Tamil + expandable_sections
    r11 = client.post(
        "/api/chat",
        json={"message": "Explain dengue in simple Tamil.", "language": "en", "session_id": "s_conv_11"},
    )
    d11 = r11.get_json()
    assert d11["language"] == "ta"
    assert d11["translated"] is True
    assert "டெங்கு" in d11["reply"]
    assert len(d11["expandable_sections"]) >= 3

    # Short-first check on "What is dengue?" + 15. "Can you explain this in Malayalam?"
    sid = "s_conv_15"
    r_en = client.post("/api/chat", json={"message": "What is dengue?", "language": "en", "session_id": sid})
    d_en = r_en.get_json()
    assert "dengue" in d_en["reply"].lower()
    assert len(d_en["expandable_sections"]) >= 3
    assert "Common Symptoms" not in d_en["reply"]  # Short-first! Details live in expandable_sections

    r_ml = client.post(
        "/api/chat",
        json={"message": "Can you explain this in Malayalam?", "language": "en", "session_id": sid},
    )
    d_ml = r_ml.get_json()
    assert d_ml["language"] == "ml"
    assert d_ml["translated"] is True
    assert "ഡെങ്കി" in d_ml["reply"]
    assert len(d_ml["expandable_sections"]) >= 3


def test_stream_endpoint_emits_expandable_and_hospital_fields(client):
    resp = client.post(
        "/api/chat/stream",
        json={"message": "What is dengue?", "language": "en", "session_id": "s_conv_sse"},
    )
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "event: done" in body
    done_chunk = body.split("event: done\ndata: ")[1].split("\n\n")[0]
    done = json.loads(done_chunk)
    assert done["success"] is True
    assert len(done["expandable_sections"]) >= 3
    assert "request_location" in done
    assert "hospitals" in done
