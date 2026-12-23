"""Module 6: Adaptive Response Generation Module.

Combines semantic state (Module 2), mappings (Module 3), entropy-weighted scoring
and dynamic Information Gain next-question ranking (Module 4), verified knowledge
retrieval (Module 5), and LLM/local formatting to generate:
- Short, natural, human-like 1–3 sentence initial responses
- One context-aware follow-up question at a time (dynamically ranked by IG)
- Expandable detail sections & explainable symptom contributions
"""

from __future__ import annotations

from typing import Any

from app.modules.probabilistic_scoring import probabilistic_scorer
from app.modules.symptom_disease_mapping import symptom_disease_mapping


class AdaptiveResponseModule:
    """Selects dynamic follow-ups via Information Gain & composes short-first replies."""

    name = "Adaptive Response Generation Module"
    module_number = 6

    def select_best_followup(
        self,
        state: dict[str, Any],
        conditions: list[dict[str, Any]],
        followup_bank: dict[str, dict[str, str]],
        language: str = "en",
        max_questions: int = 1,
    ) -> tuple[list[str], list[str]]:
        lang = language if language in followup_bank.get("duration", {}) else "en"
        present = set(state.get("primary_symptoms", []) + state.get("secondary_symptoms", []))
        negated = set(state.get("negated_symptoms", []))
        asked = set(state.get("followups_asked", []))
        known = present | negated

        # Clinically, symptom duration is always the single highest-priority first question
        if not state.get("duration_text") and "duration" not in asked and "duration" in followup_bank:
            chosen = ["duration"]
            if max_questions == 1:
                return chosen, [followup_bank["duration"][lang]]
        else:
            chosen = []

        # Collect unasked symptom-based candidate questions backed by followup_bank
        candidates = [
            key
            for key in followup_bank
            if key not in {"duration", "temperature", "age_group"}
            and key not in asked
            and key not in known
            and key in symptom_disease_mapping.symptom_lexicon
        ]

        # Dynamically rank candidates by expected Shannon entropy reduction (IG)!
        if candidates and conditions:
            ig_ranked = probabilistic_scorer.rank_informative_questions(conditions, candidates)
            ordered_keys = [k for k, _ in ig_ranked]
        else:
            ordered_keys = candidates

        # Ensure fever/cough/diarrhoea core checks remain sensible when IG ties at 0
        if "temperature" not in asked and "fever" in present and "temperature" in followup_bank:
            ordered_keys.append("temperature")
        if state.get("age_group") in (None, "", "unspecified") and "age_group" not in asked and "age_group" in followup_bank:
            ordered_keys.append("age_group")

        for k in ordered_keys:
            if k not in chosen and k in followup_bank:
                chosen.append(k)
            if len(chosen) >= max_questions:
                break

        return chosen, [followup_bank[k][lang] for k in chosen]

    @staticmethod
    def build_explainability_summary(conditions: list[dict[str, Any]]) -> dict[str, Any] | None:
        if not conditions:
            return None
        top = conditions[0]
        return {
            "method": "Entropy-Weighted Naive Bayes",
            "is_diagnosis": False,
            "top_condition": top["name"],
            "relative_match": top["score"],
            "base_cooccurrence_relevance": top.get("base_relevance"),
            "contributions": top.get("symptom_contributions", [])[:5],
            "note": "Distinctive symptoms receive higher entropy weights than common symptoms. Scores show preliminary overlap only — not a medical diagnosis.",
        }

    def metadata(self) -> dict[str, Any]:
        return {
            "module_number": self.module_number,
            "name": self.name,
            "status": "implemented",
            "capabilities": [
                "Dynamic next-question selection using expected Information Gain (entropy reduction)",
                "Short-answer-first response strategy (1–3 sentences + collapsible details)",
                "Hybrid Groq/Gemini/OpenAI generation grounded in Module 5 with local fallback",
                "Explainable symptom-contribution metadata attached to consultations",
            ],
        }


adaptive_response_module = AdaptiveResponseModule()
