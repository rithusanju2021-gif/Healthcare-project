"""Seven-Module Research Paper Architecture for Arogya AI.

Modules:
1. User Interaction Module (user_interaction.py)
2. Semantic Symptom Interpretation Module (semantic_interpretation.py)
3. Symptom-Disease Mapping Module (symptom_disease_mapping.py)
4. Probabilistic Scoring Module (probabilistic_scoring.py)
5. Curated Public Health Knowledge Repository (knowledge_repository.py)
6. Adaptive Response Generation Module (adaptive_response.py)
7. Safety and Disclaimer Module (safety_disclaimer.py)
"""

from __future__ import annotations

from app.modules.adaptive_response import adaptive_response_module
from app.modules.knowledge_repository import knowledge_repository
from app.modules.probabilistic_scoring import probabilistic_scorer
from app.modules.safety_disclaimer import safety_module
from app.modules.semantic_interpretation import semantic_interpreter
from app.modules.symptom_disease_mapping import symptom_disease_mapping
from app.modules.user_interaction import user_interaction_module

__all__ = [
    "user_interaction_module",
    "semantic_interpreter",
    "symptom_disease_mapping",
    "probabilistic_scorer",
    "knowledge_repository",
    "adaptive_response_module",
    "safety_module",
    "get_architecture_overview",
]


def get_architecture_overview() -> dict:
    """Return structured live metadata for all seven research-paper modules."""
    modules = [
        user_interaction_module.metadata(),
        semantic_interpreter.metadata(),
        symptom_disease_mapping.metadata(),
        probabilistic_scorer.metadata(),
        knowledge_repository.metadata(),
        adaptive_response_module.metadata(),
        safety_module.metadata(),
    ]
    return {
        "success": True,
        "paper_title": "AI-Based Public Health Chatbot for Disease Awareness",
        "module_count": len(modules),
        "modules": modules,
    }
