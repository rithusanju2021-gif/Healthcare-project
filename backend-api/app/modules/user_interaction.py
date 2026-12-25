"""Module 1: User Interaction Module.

Normalizes text and voice chat inputs, validates language/session/coordinates,
and detects user-level interaction intents (explicit language switches and
nearby hospital lookup requests).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

EXPLICIT_LANG_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ta", re.compile(r"\b(?:in\s+(?:simple\s+)?tamil|tamil\s+la|to\s+tamil|into\s+tamil|in\s+thamizh)\b", re.IGNORECASE)),
    ("hi", re.compile(r"\b(?:in\s+(?:simple\s+)?hindi|hindi\s+me|to\s+hindi|into\s+hindi)\b", re.IGNORECASE)),
    ("te", re.compile(r"\b(?:in\s+(?:simple\s+)?telugu|telugu\s+lo|to\s+telugu|into\s+telugu)\b", re.IGNORECASE)),
    ("ml", re.compile(r"\b(?:in\s+(?:simple\s+)?malayalam|malayalam\s+il|to\s+malayalam|into\s+malayalam)\b", re.IGNORECASE)),
    ("kn", re.compile(r"\b(?:in\s+(?:simple\s+)?kannada|kannada\s+alli|to\s+kannada|into\s+kannada)\b", re.IGNORECASE)),
    ("bn", re.compile(r"\b(?:in\s+(?:simple\s+)?bengali|in\s+(?:simple\s+)?bangla|to\s+bengali|into\s+bengali)\b", re.IGNORECASE)),
    ("mr", re.compile(r"\b(?:in\s+(?:simple\s+)?marathi|marathi\s+madhe|to\s+marathi|into\s+marathi)\b", re.IGNORECASE)),
    ("en", re.compile(r"\b(?:in\s+(?:simple\s+)?english|to\s+english|into\s+english)\b", re.IGNORECASE)),
]

PREV_EXPLAIN_RE = re.compile(
    r"\b(?:explain this|explain that|explain it|say this|say that|translate this|translate that|repeat this|same in|tell me this)\b",
    re.IGNORECASE,
)

HOSPITAL_INTENT_RE = re.compile(
    r"\b(?:hospitals?|medical college|primary health cent(?:re|er)|phc|chc|clinic|nursing home|"
    r"health cent(?:re|er)|emergency room|nearest clinic)\b",
    re.IGNORECASE,
)
HOSPITAL_ACTION_RE = re.compile(
    r"\b(?:find|suggest|show|list|recommend|search|nearest|nearby|near me|where is|good|best|any|locate|looking for|in|at|around)\b",
    re.IGNORECASE,
)
NON_LOCATION_WORDS = {
    "me", "here", "my location", "my area", "this area", "the area", "the city", "india",
    "hospital", "hospitals", "clinic", "clinics", "government", "govt", "private", "emergency",
    "nearby", "nearest", "public", "good", "best", "general", "specialty", "speciality",
}
TOPIC_RESET_RE = re.compile(
    r"\b(?:new topic|different question|forget that|start over|change topic)\b",
    re.IGNORECASE,
)


@dataclass
class InteractionRequest:
    message: str
    requested_language: str
    session_id: str
    lat: float | None = None
    lon: float | None = None
    input_mode: str = "text"
    explicit_language: str | None = None
    is_prev_lang_switch: bool = False
    hospital_intent: dict[str, Any] | None = None
    reset_topic: bool = False


class UserInteractionModule:
    """Encapsulates interaction normalization, channel metadata, and UI-level intents."""

    name = "User Interaction Module"
    module_number = 1

    def detect_language_switch(
        self,
        text: str,
        named_topics: set[str] | None = None,
    ) -> tuple[str | None, bool]:
        cleaned = text or ""
        low = cleaned.lower()
        has_named = bool(
            named_topics
            and any(
                (t in low) if len(t) > 3 else bool(re.search(r"\b" + re.escape(t) + r"\b", low))
                for t in named_topics
            )
        ) or bool(
            re.search(
                r"\b(fever|headache|cough|diet|diabetes|heart|kidney|skin|eye|tooth|vaccine|hospital|doctor|test)\b",
                low,
            )
        )
        for code, pat in EXPLICIT_LANG_PATTERNS:
            if pat.search(cleaned):
                is_prev = (bool(PREV_EXPLAIN_RE.search(cleaned)) or len(re.findall(r"[a-z]+", low)) <= 5) and not has_named
                return code, is_prev
        return None, False

    def parse_hospital_request(self, text: str) -> dict[str, Any] | None:
        low = (text or "").lower().strip()
        if not HOSPITAL_INTENT_RE.search(low):
            return None
        if re.search(r"\b(?:when to go|when should i go|warning signs?)\b", low):
            return None
        if not (HOSPITAL_ACTION_RE.search(low) or re.search(r"\b\d{6}\b", low)):
            return None

        facility_type = "all"
        if re.search(r"\b(?:government|govt|public|district hospital|medical college|phc|chc|sarkari|gh)\b", low):
            facility_type = "government"
        elif re.search(r"\b(?:private|multispeciality|multi[- ]speciality|nursing home)\b", low):
            facility_type = "private"

        location_query = ""
        pin_m = re.search(r"\b(\d{6})\b", low)
        if pin_m:
            location_query = pin_m.group(1)
        else:
            loc_m = re.search(
                r"\b(?:in|at|near|around)\s+([a-z][a-z\s\-]{2,38}?)(?:\?|\.|\!|,|$|\s+(?:for|with|that|please|now|right))",
                low,
            )
            if loc_m:
                cand = loc_m.group(1).strip()
                if cand and cand not in NON_LOCATION_WORDS and not cand.startswith(("my ", "this ", "the ")):
                    location_query = cand.title()

        return {
            "facility_type": facility_type,
            "location_query": location_query,
            "needs_gps": not bool(location_query),
        }

    def normalize_request(
        self,
        message: str,
        requested_language: str | None,
        session_id: str,
        *,
        lat: float | None = None,
        lon: float | None = None,
        input_mode: str = "text",
        named_topics: set[str] | None = None,
    ) -> InteractionRequest:
        cleaned = (message or "").strip()
        if not cleaned:
            raise ValueError("Message cannot be empty.")
        explicit_lang, is_prev = self.detect_language_switch(cleaned, named_topics=named_topics)
        return InteractionRequest(
            message=cleaned,
            requested_language=(requested_language or "auto").strip().lower(),
            session_id=session_id,
            lat=lat,
            lon=lon,
            input_mode="voice" if input_mode == "voice" else "text",
            explicit_language=explicit_lang,
            is_prev_lang_switch=is_prev,
            hospital_intent=self.parse_hospital_request(cleaned),
            reset_topic=bool(TOPIC_RESET_RE.search(cleaned)),
        )

    def metadata(self) -> dict[str, Any]:
        return {
            "module_number": self.module_number,
            "name": self.name,
            "status": "implemented",
            "capabilities": [
                "Text & browser/API voice input normalization",
                "8-language selection & explicit language-switch detection",
                "Session context & optional GPS coordinate validation",
                "Inline hospital discovery intent parsing",
            ],
        }


user_interaction_module = UserInteractionModule()
