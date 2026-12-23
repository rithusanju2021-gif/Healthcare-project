"""Module 2: Semantic Symptom Interpretation Module.

Interprets natural-language symptom descriptions across English, Tamil, Hindi,
Telugu, Malayalam, Kannada, Bengali, and Marathi (including romanized & mixed
typing) into structured symptom records with:
- Conversational synonym/expression expansion (beyond exact keyword matching)
- Fuzzy typo tolerance
- Negation scope detection across all 8 languages
- Duration, measured temperature, severity, age group, history, allergies & meds
- Per-symptom confidence & match method ('exact_term', 'semantic_synonym', 'fuzzy_typo')
- Associated symptom grouping by clinical category
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from typing import Any

from app.modules.symptom_disease_mapping import symptom_disease_mapping
from app.services.language_detection import detect_language

# Conversational / semantic paraphrases mapped to canonical symptom IDs
SEMANTIC_SYNONYMS: dict[str, tuple[str, ...]] = {
    "fever": (
        "feeling feverish", "feverish", "running a temperature", "running a fever",
        "temp is high", "high temp", "body is very hot", "body feels hot",
        "burning fever", "came down with a fever", "got a fever",
    ),
    "headache": (
        "head is pounding", "throbbing head", "head hurts", "head is hurting",
        "splitting headache", "heavy head", "aching head", "pain in my head",
    ),
    "eye_pain": (
        "eyes hurt", "eyes are aching", "sore eyes", "ache behind eyes",
        "pressure behind eyes", "hurts behind my eyes",
    ),
    "body_pain": (
        "body feels broken", "aches all over", "hurting all over", "whole body aches",
        "sore muscles", "aching muscles", "body is paining", "body pains",
    ),
    "joint_pain": (
        "joints are aching", "joints ache", "stiff joints", "pain in my knees",
        "pain in joints", "swollen joints", "ankles hurt", "wrists hurt",
    ),
    "cough": (
        "cannot stop coughing", "can't stop coughing", "hacking cough",
        "been coughing", "cough won't go", "keeps coughing",
    ),
    "cold_runny_nose": (
        "nose is running", "nose is blocked", "can't breathe through nose",
        "nasal block", "keep sneezing", "catching a cold", "stuffy head",
    ),
    "sore_throat": (
        "throat hurts", "hurts to swallow", "difficulty swallowing",
        "itchy throat", "burning throat", "raw throat",
    ),
    "chills": (
        "feeling very cold", "shivering a lot", "shaking with cold",
        "hot and cold", "cold sweats", "teeth chattering",
    ),
    "rash": (
        "red bumps", "itchy patches", "skin breaking out", "red marks on skin",
        "skin irritation", "tiny red dots",
    ),
    "blister_rash": (
        "watery blisters", "small water bumps", "pox marks", "blisters all over",
    ),
    "nausea_vomiting": (
        "feel like throwing up", "feel like puking", "sick to my stomach",
        "kept vomiting", "cannot keep food down", "can't keep food down", "retching",
    ),
    "watery_diarrhea": (
        "loose tummy", "upset tummy", "running to the bathroom", "watery stools",
        "frequent loose stools", "bad stomach", "running stomach",
    ),
    "stomach_pain": (
        "tummy hurts", "stomach hurts", "stomach cramps", "belly hurts",
        "pain in abdomen", "pain in stomach", "burning stomach", "gas pain",
    ),
    "dehydration_signs": (
        "parched mouth", "unable to pee", "not passing much urine",
        "hardly peeing", "very dry lips", "feel dehydrated",
    ),
    "night_sweats_weight_loss": (
        "sweating at night", "drenched in sweat at night", "dropped weight",
        "losing weight without trying", "not feeling hungry", "lost my appetite",
    ),
    "fatigue": (
        "feel exhausted", "drained of energy", "no energy", "feeling very weak",
        "worn out", "feeling sluggish", "body feels weak",
    ),
    "thirst_frequent_urine": (
        "going to pee a lot", "urinating very often", "cannot quench thirst",
        "always feeling thirsty", "drinking lots of water", "sugars are high",
    ),
    "blurred_vision_dizziness": (
        "room is spinning", "head is spinning", "feeling light headed",
        "feel woozy", "eyesight is blurry", "trouble seeing clearly", "feeling dizzy",
    ),
    "painful_urination": (
        "painful pee", "burning when i pee", "hurts to urinate", "stings when peeing",
        "urination hurts", "burning sensation passing urine",
    ),
    "constipation": (
        "can't pass motion", "hard to poop", "difficulty passing stool", "no bowel movement",
    ),
    "high_bp_history": (
        "blood pressure is up", "elevated bp", "bp reading high", "hypertensive",
    ),
    "stress_anxiety": (
        "trouble sleeping", "can't sleep at night", "feeling overwhelmed",
        "constant worry", "panic feeling", "feeling hopeless", "feeling down",
    ),
}

_NEG_BEFORE_RE = re.compile(
    r"(?:\b(?:no|not|without|don'?t have|do not have|does not have|doesn'?t have|no signs of|free of|never)\b)\s*(?:\w+\s+){0,2}$",
    re.IGNORECASE,
)
_NEG_AFTER_RE = re.compile(
    r"^\s*(?:illa|illai|nahi|nahin|ledu|naahi|nei|இல்லை|नहीं|లేదు|ഇല്ല|ಇಲ್ಲ|নেই|না|नाही)(?=$|[\s.,!?;:\-\u200c\u200d])",
    re.IGNORECASE,
)


@dataclass
class ExtractedSymptom:
    symptom_id: str
    label: str
    category: str
    status: str  # "present" | "negated"
    match_method: str  # "exact_term" | "semantic_synonym" | "fuzzy_typo"
    confidence: float


@dataclass
class InterpretationResult:
    detected_language: str
    language_confidence: float
    present_symptoms: list[ExtractedSymptom] = field(default_factory=list)
    negated_symptoms: list[ExtractedSymptom] = field(default_factory=list)
    duration_text: str = ""
    duration_days: int | None = None
    measured_temp: str = ""
    severity: str = "unspecified"
    age_group: str = "unspecified"
    medical_history: list[str] = field(default_factory=list)
    risk_factors: list[str] = field(default_factory=list)
    associated_symptom_groups: dict[str, list[str]] = field(default_factory=dict)
    skipped: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "detected_language": self.detected_language,
            "language_confidence": self.language_confidence,
            "present_symptoms": [s.__dict__ for s in self.present_symptoms],
            "negated_symptoms": [s.__dict__ for s in self.negated_symptoms],
            "duration_text": self.duration_text,
            "duration_days": self.duration_days,
            "measured_temp": self.measured_temp,
            "severity": self.severity,
            "age_group": self.age_group,
            "medical_history": list(self.medical_history),
            "risk_factors": list(self.risk_factors),
            "associated_symptom_groups": dict(self.associated_symptom_groups),
            "skipped": self.skipped,
        }


class SemanticSymptomInterpreter:
    """Natural-language symptom interpreter decoupled from scoring & responses."""

    name = "Semantic Symptom Interpretation Module"
    module_number = 2

    def __init__(self) -> None:
        self._latin_vocab: dict[str, str] = {}
        for sid, meta in symptom_disease_mapping.symptom_lexicon.items():
            for term in meta.get("terms", []):
                if re.fullmatch(r"[a-z]{4,}", term.lower()):
                    self._latin_vocab[term.lower()] = sid

    @staticmethod
    def _find_term(text: str, term: str) -> tuple[bool, int, int]:
        t_low = term.lower()
        if re.fullmatch(r"[a-z0-9\s\-']+", t_low):
            m = re.search(r"\b" + re.escape(t_low) + r"\b", text, re.IGNORECASE)
            return (True, m.start(), m.end()) if m else (False, -1, -1)
        idx = text.lower().find(t_low)
        return (True, idx, idx + len(t_low)) if idx != -1 else (False, -1, -1)

    def _is_negated(self, lowered: str, start: int, end: int) -> bool:
        before = lowered[max(0, start - 32):start]
        after = lowered[end:end + 22]
        return bool(_NEG_BEFORE_RE.search(before) or _NEG_AFTER_RE.search(after))

    def interpret(self, text: str, fallback_lang: str = "en") -> InterpretationResult:
        from app.services.symptom_analyzer import extract_metadata, is_skip_message

        cleaned = (text or "").strip()
        lowered = cleaned.lower()
        det_lang, det_conf = detect_language(cleaned, fallback=fallback_lang)
        meta = extract_metadata(cleaned)
        skipped = is_skip_message(cleaned)

        present_map: dict[str, ExtractedSymptom] = {}
        negated_map: dict[str, ExtractedSymptom] = {}

        for sid, s_meta in symptom_disease_mapping.symptom_lexicon.items():
            label = s_meta["label"]
            category = s_meta.get("category", "General")

            # Pass 1: exact lexicon terms (all 8 languages + romanized)
            found_exact = False
            neg_hit = False
            for term in s_meta.get("terms", []):
                found, start, end = self._find_term(lowered, term)
                if not found:
                    continue
                if self._is_negated(lowered, start, end):
                    neg_hit = True
                else:
                    present_map[sid] = ExtractedSymptom(sid, label, category, "present", "exact_term", 0.96)
                    found_exact = True
                    break

            # Pass 2: conversational semantic paraphrases
            if not found_exact:
                for phrase in SEMANTIC_SYNONYMS.get(sid, ()):
                    found, start, end = self._find_term(lowered, phrase)
                    if not found:
                        continue
                    if self._is_negated(lowered, start, end):
                        neg_hit = True
                    else:
                        present_map[sid] = ExtractedSymptom(sid, label, category, "present", "semantic_synonym", 0.90)
                        found_exact = True
                        break

            if not found_exact and neg_hit:
                negated_map[sid] = ExtractedSymptom(sid, label, category, "negated", "exact_term", 0.92)

        # Pass 3: fuzzy typo fallback for Latin words >= 5 chars
        vocab = list(self._latin_vocab.keys())
        if vocab:
            for m in re.finditer(r"\b[a-z]{5,}\b", lowered):
                word = m.group(0)
                if word in self._latin_vocab:
                    continue
                close = difflib.get_close_matches(word, vocab, n=1, cutoff=0.84)
                if not close:
                    continue
                sid = self._latin_vocab[close[0]]
                if sid in present_map or sid in negated_map:
                    continue
                label = symptom_disease_mapping.get_symptom_label(sid)
                category = symptom_disease_mapping.get_symptom_category(sid)
                if self._is_negated(lowered, m.start(), m.end()):
                    negated_map[sid] = ExtractedSymptom(sid, label, category, "negated", "fuzzy_typo", 0.78)
                else:
                    present_map[sid] = ExtractedSymptom(sid, label, category, "present", "fuzzy_typo", 0.78)

        groups: dict[str, list[str]] = {}
        for s in present_map.values():
            groups.setdefault(s.category, []).append(s.label)

        return InterpretationResult(
            detected_language=det_lang,
            language_confidence=det_conf,
            present_symptoms=list(present_map.values()),
            negated_symptoms=list(negated_map.values()),
            duration_text=meta["duration_text"],
            duration_days=meta["duration_days"],
            measured_temp=meta["measured_temp"],
            severity=meta["severity"],
            age_group=meta["age_group"],
            medical_history=list(meta["medical_history"]),
            risk_factors=list(meta["risk_factors"]),
            associated_symptom_groups=groups,
            skipped=skipped,
        )

    def metadata(self) -> dict[str, Any]:
        return {
            "module_number": self.module_number,
            "name": self.name,
            "status": "implemented",
            "capabilities": [
                "8-language + Tanglish/Hinglish/mixed-script language detection",
                "Conversational synonym & paraphrase expansion",
                "Fuzzy typo matching & negation scope detection",
                "Duration, severity, temperature, age group, history, allergies & meds extraction",
                "Per-symptom match confidence & clinical category grouping",
            ],
        }


semantic_interpreter = SemanticSymptomInterpreter()
