"""Tests for disease listing, multilingual detail lookup, search, and admin-only mutations."""

from __future__ import annotations


def test_list_all_ten_diseases(client):
    resp = client.get("/api/diseases")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["count"] == 10
    slugs = {d["slug"] for d in data["diseases"]}
    expected = {
        "dengue", "malaria", "diabetes", "hypertension", "tuberculosis",
        "typhoid", "influenza", "cholera", "chickenpox", "chikungunya",
    }
    assert expected == slugs


def test_get_disease_by_slug_and_id_and_multilingual(client):
    r_slug = client.get("/api/disease/dengue?lang=ta")
    assert r_slug.status_code == 200
    d_ta = r_slug.get_json()["disease"]
    assert d_ta["translated"] is True
    assert d_ta["name"] == "டெங்கு"
    assert len(d_ta["symptoms"]) > 0
    assert len(d_ta["prevention"]) > 0
    assert len(d_ta["sources"]) > 0

    r_id = client.get(f"/api/disease/{d_ta['id']}?lang=hi")
    assert r_id.status_code == 200
    d_hi = r_id.get_json()["disease"]
    assert d_hi["name"] == "डेंगू"

    assert client.get("/api/disease/nonexistent-disease").status_code == 404


def test_search_diseases(client):
    r = client.get("/api/diseases/search?q=dengue")
    assert r.status_code == 200
    data = r.get_json()
    assert data["count"] >= 1
    assert any(d["slug"] == "dengue" for d in data["diseases"])

    r_ta = client.get("/api/diseases/search?q=டெங்கு&lang=ta")
    assert r_ta.status_code == 200
    assert any(d["slug"] == "dengue" for d in r_ta.get_json()["diseases"])

    assert client.get("/api/diseases/search").status_code == 400


def test_disease_mutations_require_admin(client, user_headers, admin_headers):
    payload = {
        "name": "Leptospirosis",
        "category": "Water and food-borne",
        "description": "A bacterial infection spread through water contaminated with animal urine.",
        "symptoms": ["High fever", "Headache", "Muscle pain"],
        "prevention": ["Avoid wading in floodwater", "Wear protective boots"],
        "warning_signs": ["Yellow eyes", "Low urine output"],
    }
    assert client.post("/api/diseases", json=payload).status_code == 401
    assert client.post("/api/diseases", headers=user_headers, json=payload).status_code == 403

    created = client.post("/api/diseases", headers=admin_headers, json=payload)
    assert created.status_code == 201
    did = created.get_json()["disease"]["id"]

    # Chatbot immediately sees newly created disease after NLP index invalidation
    chat = client.post("/api/chat", json={"message": "What are the symptoms of leptospirosis?", "language": "en"})
    assert chat.status_code == 200
    assert "fever" in chat.get_json()["reply"].lower()

    updated = client.put(f"/api/diseases/{did}", headers=admin_headers, json={"description": "Updated description."})
    assert updated.status_code == 200
    assert updated.get_json()["disease"]["description"] == "Updated description."

    assert client.delete(f"/api/diseases/{did}", headers=user_headers).status_code == 403
    assert client.delete(f"/api/diseases/{did}", headers=admin_headers).status_code == 200
    assert client.get(f"/api/disease/{did}").status_code == 404
