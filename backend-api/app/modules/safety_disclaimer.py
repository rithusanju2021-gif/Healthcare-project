"""Module 7: Safety and Disclaimer Module.

Provides pre-generation and post-generation medical safety gates across 8 languages:
- Negation-aware emergency warning detection (India 112 / 108)
- Self-harm crisis support (Tele-MANAS 14416 + 112 / 108)
- Diagnosis refusal & prescription / dosage validation (hardened for units & frequencies)
- Mandatory localized medical disclaimer attachment
"""

from __future__ import annotations

import re
from typing import Any

from app.clinical.safety import (
    DISCLAIMER_EN,
    check_user_message,
    ensure_disclaimer,
    get_diagnosis_refusal,
    get_disclaimer,
    get_emergency_notice,
    get_prescription_refusal,
    validate_bot_response,
)

# Extra dosage/regimen guardrails beyond core safety.py
_EXTRA_DOSAGE_RE = re.compile(
    r"\b(?:take|consume|have|use|give)\s+\d+(?:\.\d+)?\s*(?:mg|ml|mcg|g|tablets?|capsules?|pills?|drops?|tsp|tbsp)\b|"
    r"\b(?:twice|thrice|three times|four times)\s+(?:a\s+)?day\s+for\s+\d+\s+days\b|"
    r"\b\d+\s*(?:mg|ml)\s*(?:bd|tid|tds|qid|od|qds)\b",
    re.IGNORECASE,
)


class SafetyDisclaimerModule:
    """Independent safety verification and medical disclaimer module."""

    name = "Safety and Disclaimer Module"
    module_number = 7

    def check_input(self, text: str) -> dict[str, Any]:
        return check_user_message(text)

    def emergency_notice(self, language: str = "en", self_harm: bool = False) -> str:
        return ensure_disclaimer(get_emergency_notice(language, self_harm=self_harm), language)

    def diagnosis_refusal(self, language: str = "en") -> str:
        return get_diagnosis_refusal(language)

    def prescription_refusal(self, language: str = "en") -> str:
        return get_prescription_refusal(language)

    def disclaimer(self, language: str = "en") -> str:
        return get_disclaimer(language)

    def validate_output(self, text: str, language: str = "en") -> tuple[str, bool, list[str]]:
        safe_text, modified, flags = validate_bot_response(text, language)
        if not modified and _EXTRA_DOSAGE_RE.search(safe_text):
            flags.append("unsafe_dosage_blocked")
            modified = True
            safe_text = f"{get_prescription_refusal(language)}\n\n{get_diagnosis_refusal(language)}"
        return safe_text, modified, flags

    def attach_disclaimer(self, text: str, language: str = "en") -> str:
        return ensure_disclaimer(text, language)

    def metadata(self) -> dict[str, Any]:
        return {
            "module_number": self.module_number,
            "name": self.name,
            "status": "implemented",
            "default_disclaimer": DISCLAIMER_EN,
            "emergency_helplines": {
                "india_emergency": "112",
                "india_ambulance": "108",
                "tele_manas_mental_health": "14416",
            },
            "capabilities": [
                "Negation-aware emergency & self-harm short-circuiting across 8 languages",
                "Pre- & post-generation diagnosis/prescription/dosage refusal checks",
                "Mandatory localized non-diagnostic medical disclaimer",
            ],
        }


safety_module = SafetyDisclaimerModule()
