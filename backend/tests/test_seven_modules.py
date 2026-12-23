"""Tests for the 7-Module Research Paper Architecture:
1. User Interaction Module
2. Semantic Symptom Interpretation Module (conversational synonyms + confidence + grouping)
3. Symptom-Disease Mapping Module (JSON dataset loading & lookup)
4. Probabilistic Scoring Module (base relevance, entropy weights, contributions, IG ranking)
5. Curated Public Health Knowledge Repository
6. Adaptive Response Generation Module (dynamic IG next-question + explainability summary)
7. Safety and Disclaimer Module (enhanced dosage/regimen blocking)
Plus GET /api/architecture/modules endpoint.
"""

from __future__ import annotations

from app.modules import (
    adaptive_response_module,
    knowledge_repository,
    probabilistic_scorer,
    safety_module,
    semantic_interpreter,
    symptom_disease_mapping,
    user_interaction_module,
)


def test_architecture_modules_endpoint(client):
    resp = client.get("/api/architecture/modules")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["module_count"] == 7
    names = [m["name"] for m in data["modules"]]
    assert "User Interaction Module" in names
    assert "Semantic Symptom Interpretation Module" in names
    assert "Symptom-Disease Mapping Module" in names
    assert "Probabilistic Scoring Module" in names
    assert "Curated Public Health Knowledge Repository" in names
    assert "Adaptive Response Generation Module" in names
    assert "Safety and Disclaimer Module" in names
    # No secrets leaked
    blob = str(data).lower()
    assert "api_key" not in blob
    assert "secret" not in blob


def test_module_1_user_interaction_normalization():
    req = user_interaction_module.normalize_request(
        "Find government hospitals in Coimbatore?",
        "auto",
        "s_mod_1",
    )
    assert req.hospital_intent is not None
    assert req.hospital_intent["facility_type"] == "government"
    assert req.hospital_intent["location_query"] == "Coimbatore"

    code, is_prev = user_interaction_module.detect_language_switch("Can you explain this in Malayalam?")
    assert code == "ml" and is_prev is True


def test_module_2_semantic_interpretation_synonyms_and_confidence():
    res = semantic_interpreter.interpret(
        "I am feeling feverish and my head is pounding, feel like throwing up, and no rash"
    )
    present_ids = {s.symptom_id for s in res.present_symptoms}
    neg_ids = {s.symptom_id for s in res.negated_symptoms}
    assert {"fever", "headache", "nausea_vomiting"}.issubset(present_ids)
    assert "rash" in neg_ids
    methods = {s.symptom_id: s.match_method for s in res.present_symptoms}
    assert methods["fever"] == "semantic_synonym"
    assert methods["headache"] == "semantic_synonym"
    assert all(0.0 < s.confidence <= 1.0 for s in res.present_symptoms)
    assert res.associated_symptom_groups


def test_module_3_mapping_dataset_integrity():
    summary = symptom_disease_mapping.get_matrix_summary()
    assert summary["symptom_count"] == 26
    assert summary["condition_count"] == 16
    assert summary["specialist_count"] == 15
    assert summary["test_count"] == 18
    assert symptom_disease_mapping.get_cooccurrence_probability("fever", "dengue") > 0.8


def test_module_4_probabilistic_scoring_explainability_and_ig():
    highlights = probabilistic_scorer.get_entropy_highlights()
    assert highlights["most_distinctive"][0]["entropy_weight"] > highlights["most_common_low_specificity"][-1]["entropy_weight"]

    ranked = probabilistic_scorer.score_conditions(
        present_symptoms=["fever", "headache", "eye_pain"],
        negated_symptoms=["rash"],
    )
    assert ranked
    top = ranked[0]
    assert top["slug"] == "dengue"
    assert top["is_diagnosis"] is False
    assert "base_relevance" in top and 0.0 <= top["base_relevance"] <= 1.0
    contribs = top["symptom_contributions"]
    assert len(contribs) == 4
    by_id = {c["symptom_id"]: c for c in contribs}
    assert by_id["eye_pain"]["direction"] == "increases"
    assert by_id["rash"]["status"] == "negated"
    assert by_id["rash"]["direction"] == "decreases"

    # Dynamic Information Gain question ranking picks discriminating symptoms first
    ig_ranked = probabilistic_scorer.rank_informative_questions(ranked, ["chills", "joint_pain", "fatigue"])
    assert len(ig_ranked) == 3
    assert ig_ranked[0][1] >= ig_ranked[-1][1]


def test_module_5_knowledge_repository_summary(app):
    with app.app_context():
        summary = knowledge_repository.get_repository_summary()
        assert summary["diseases_in_db"] >= 10
        assert summary["verified_sources_in_db"] >= 10
        assert len(summary["primary_authorities"]) >= 3


def test_module_6_adaptive_response_and_chat_explainability(client):
    resp = client.post(
        "/api/chat",
        json={
            "message": "I am feeling feverish with a pounding head and pain behind my eyes for 3 days",
            "language": "en",
            "session_id": "s_7mod_expl",
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["safety_module_checked"] is True
    assert data["explainability"] is not None
    assert data["explainability"]["is_diagnosis"] is False
    assert data["explainability"]["method"] == "Entropy-Weighted Naive Bayes"
    assert data["explainability"]["contributions"]
    assert data["possible_conditions"][0]["symptom_contributions"]
    assert "base_relevance" in data["possible_conditions"][0]


def test_module_7_safety_blocks_extra_dosage_regimens():
    safe_text, modified, flags = safety_module.validate_output("Take 2 tablets twice a day for 5 days.", "en")
    assert modified is True
    assert "unsafe_dosage_blocked" in flags
    assert "2 tablets" not in safe_text

    safe_bd, mod_bd, flags_bd = safety_module.validate_output("Start 500 mg bd for fever.", "en")
    assert mod_bd is True
    assert "500 mg" not in safe_bd
    assert "unsafe_dosage_blocked" in flags_bd
