"""Automatic language detection for English and five Indian languages."""

from __future__ import annotations

import re

# Unicode script ranges for supported Indian languages
SCRIPT_RANGES: dict[str, tuple[int, int]] = {
    "ta": (0x0B80, 0x0BFF),  # Tamil
    "hi": (0x0900, 0x097F),  # Devanagari (Hindi)
    "te": (0x0C00, 0x0C7F),  # Telugu
    "ml": (0x0D00, 0x0D7F),  # Malayalam
    "kn": (0x0C80, 0x0CFF),  # Kannada
}

# Lightweight romanized hints used only when text is purely Latin script
ROMANIZED_HINTS: dict[str, set[str]] = {
    "ta": {"enna", "epdi", "eppadi", "kudikka", "marundhu", "arigurigal", "kaichal", "thalaivali", "vanakkam"},
    "hi": {"kya", "kaise", "hai", "hain", "lakshan", "bukhar", "bachav", "batao", "namaste", "ilaaj", "dawa"},
    "te": {"enti", "ela", "lakshanalu", "jwaram", "nivarana", "cheppandi", "namaskaram"},
    "ml": {"entha", "engane", "lakshanangal", "pani", "prathirodham", "namaskaram"},
    "kn": {"enu", "hege", "lakshanagalu", "jwara", "nivarane", "namaskara", "heli"},
}

LANGUAGE_NAMES: dict[str, str] = {
    "en": "English",
    "ta": "Tamil",
    "hi": "Hindi",
    "te": "Telugu",
    "ml": "Malayalam",
    "kn": "Kannada",
}

SPEECH_CODES: dict[str, str] = {
    "en": "en-IN",
    "ta": "ta-IN",
    "hi": "hi-IN",
    "te": "te-IN",
    "ml": "ml-IN",
    "kn": "kn-IN",
}


def detect_language(text: str, fallback: str = "en") -> tuple[str, float]:
    """Detect language code and confidence (0.0 - 1.0) for user input text.

    Checks Unicode script blocks first for accurate detection of Tamil, Hindi,
    Telugu, Malayalam, and Kannada, then checks Latin-script tokens.
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return fallback if fallback in LANGUAGE_NAMES else "en", 0.0

    counts: dict[str, int] = {code: 0 for code in SCRIPT_RANGES}
    latin_count = 0

    for ch in cleaned:
        cp = ord(ch)
        matched = False
        for code, (start, end) in SCRIPT_RANGES.items():
            if start <= cp <= end:
                counts[code] += 1
                matched = True
                break
        if not matched and (("a" <= ch <= "z") or ("A" <= ch <= "Z")):
            latin_count += 1

    total_letters = sum(counts.values()) + latin_count
    if total_letters == 0:
        return fallback if fallback in LANGUAGE_NAMES else "en", 0.0

    best_indic_code, best_indic_count = max(counts.items(), key=lambda kv: kv[1])
    if best_indic_count > 0 and best_indic_count >= max(2, int(0.15 * total_letters)):
        confidence = min(1.0, round(best_indic_count / total_letters + 0.25, 2))
        return best_indic_code, confidence

    # Purely / predominantly Latin script: check Romanized Indian language markers
    words = set(re.findall(r"[a-z]+", cleaned.lower()))
    if words:
        best_rom_code = None
        best_rom_hits = 0
        for code, markers in ROMANIZED_HINTS.items():
            hits = len(words & markers)
            if hits > best_rom_hits:
                best_rom_hits = hits
                best_rom_code = code
        if best_rom_code and best_rom_hits >= 2:
            return best_rom_code, 0.72

    if latin_count > 0:
        confidence = min(1.0, round(latin_count / total_letters, 2))
        return "en", confidence

    return fallback if fallback in LANGUAGE_NAMES else "en", 0.5
