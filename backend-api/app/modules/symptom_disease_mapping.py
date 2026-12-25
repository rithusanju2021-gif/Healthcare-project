"""Module 3: Symptom-Disease Mapping Module.

Loads the curated structured symptom-disease matrix, specialist directory, and
educational diagnostic-test catalog from app/data/knowledge_repository.json.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

_DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "knowledge_repository.json"


class SymptomDiseaseMappingModule:
    """Provides clean structured access to canonical symptom-disease associations."""

    name = "Symptom-Disease Mapping Module"
    module_number = 3

    def __init__(self, data_path: Path = _DATA_PATH) -> None:
        self._data_path = data_path
        with data_path.open("r", encoding="utf-8") as fh:
            raw = json.load(fh)
        self._schema_version: str = raw.get("schema_version", "1.0")
        self.non_diagnostic_notice: str = raw.get("non_diagnostic_notice", "")
        self.primary_authorities: list[dict[str, str]] = raw.get("primary_authorities", [])
        self.symptom_lexicon: dict[str, dict[str, Any]] = raw.get("symptom_lexicon", {})
        self.condition_profiles: dict[str, dict[str, Any]] = raw.get("condition_profiles", {})
        self.test_catalog: dict[str, dict[str, Any]] = raw.get("test_catalog", {})
        self.specialist_info: dict[str, dict[str, Any]] = raw.get("specialist_info", {})

    def get_all_symptom_ids(self) -> list[str]:
        return list(self.symptom_lexicon.keys())

    def get_symptom_label(self, symptom_id: str) -> str:
        meta = self.symptom_lexicon.get(symptom_id)
        return str(meta["label"]) if meta else symptom_id.replace("_", " ").title()

    def get_symptom_category(self, symptom_id: str) -> str:
        meta = self.symptom_lexicon.get(symptom_id)
        return str(meta.get("category", "General")) if meta else "General"

    def get_all_conditions(self) -> dict[str, dict[str, Any]]:
        return self.condition_profiles

    def get_condition(self, slug: str) -> dict[str, Any] | None:
        return self.condition_profiles.get(slug)

    def get_cooccurrence_probability(self, symptom_id: str, condition_slug: str, default: float = 0.03) -> float:
        prof = self.condition_profiles.get(condition_slug)
        if not prof:
            return default
        return float(prof.get("symptoms", {}).get(symptom_id, default))

    def get_conditions_for_symptom(self, symptom_id: str, min_prob: float = 0.30) -> list[str]:
        matches = []
        for slug, prof in self.condition_profiles.items():
            if float(prof.get("symptoms", {}).get(symptom_id, 0.0)) >= min_prob:
                matches.append(slug)
        return matches

    def get_matrix_summary(self) -> dict[str, Any]:
        return {
            "schema_version": self._schema_version,
            "symptom_count": len(self.symptom_lexicon),
            "condition_count": len(self.condition_profiles),
            "specialist_count": len(self.specialist_info),
            "test_count": len(self.test_catalog),
            "authorities_count": len(self.primary_authorities),
        }

    def metadata(self) -> dict[str, Any]:
        return {
            "module_number": self.module_number,
            "name": self.name,
            "status": "implemented",
            "dataset": "backend/app/data/knowledge_repository.json",
            **self.get_matrix_summary(),
            "capabilities": [
                "Canonical multilingual symptom ID mapping (26 symptoms)",
                "Condition-symptom co-occurrence matrix P(s|d) (16 conditions)",
                "15-specialty routing & 18 educational diagnostic test references",
            ],
        }


symptom_disease_mapping = SymptomDiseaseMappingModule()
