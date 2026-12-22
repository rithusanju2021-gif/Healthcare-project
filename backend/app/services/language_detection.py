"""Automatic language detection for English and 7 Indian languages
(Tamil, Hindi, Telugu, Malayalam, Kannada, Bengali, Marathi), including
mixed-script and romanized (Tanglish/Hinglish/Tenglish/Kanglish/Manglish/Benglish/Marathlish) input.
"""

from __future__ import annotations

import re

# Unicode script ranges for supported Indian languages
SCRIPT_RANGES: dict[str, tuple[int, int]] = {
    "ta": (0x0B80, 0x0BFF),  # Tamil
    "te": (0x0C00, 0x0C7F),  # Telugu
    "kn": (0x0C80, 0x0CFF),  # Kannada
    "ml": (0x0D00, 0x0D7F),  # Malayalam
    "bn": (0x0980, 0x09FF),  # Bengali
}
DEVANAGARI_RANGE = (0x0900, 0x097F)  # Shared by Hindi & Marathi

# Marathi-specific markers inside Devanagari text (distinguishes mr from hi)
MARATHI_SCRIPT_MARKERS = {
    "आहे", "आहेत", "नाही", "मला", "तुम्हाला", "ताप", "डोकेदुखी", "खोकला",
    "लक्षणे", "कसे", "कसा", "काय", "त्रास", "शरीर", "दुखणे", "छातीत", "श्वास",
    "घेण्यात", "उपाय", "प्रतिबंध", "आत्महत्या", "डॉक्टर", "तातडीने", "मदत",
}

# Romanized hints (both common grammar words AND medical/symptom terms)
ROMANIZED_HINTS: dict[str, set[str]] = {
    "ta": {
        "enna", "epdi", "eppadi", "kudikka", "marundhu", "marunthu", "arigurigal", "ariguri",
        "kaichal", "kaaichal", "thalaivali", "thalai", "vanakkam", "enakku", "enaku",
        "irukku", "illa", "illai", "nenju", "vali", "moochu", "mudiyala", "irumal",
        "vanti", "vaanthi", "soodam", "udambu", "mootu", "pannanum", "saaga", "vazha",
        "pidikkala", "sari", "rombha", "romba", "naala", "vayiru", "thaduppu", "mayakkam",
    },
    "hi": {
        "kya", "kaise", "hai", "hain", "lakshan", "bukhar", "bukhaar", "bachav", "batao",
        "namaste", "ilaaj", "dawa", "dawai", "mujhe", "mera", "meri", "nahi", "nahin",
        "seene", "dard", "saans", "dikkat", "taklif", "khansi", "sir", "sirdard", "ulti",
        "dast", "kamzori", "thakan", "jeena", "aatmahatya", "behosh", "pet", "din", "se",
        "bataiye", "hota", "hoti", "raha", "rahi", "sirf", "bas", "khujli",
    },
    "te": {
        "enti", "ela", "lakshanalu", "lakshanam", "jwaram", "nivarana", "cheppandi",
        "namaskaram", "naaku", "naku", "undi", "ledu", "chathi", "noppi", "oopiri",
        "aadadam", "thagadam", "daggu", "talanoppi", "thalanaoppi", "vanthi", "kadupu",
        "neerasam", "cheyali", "matrame", "rojulu", "kallu", "chala", "raavadam",
    },
    "ml": {
        "entha", "enthu", "engane", "lakshanangal", "pani", "prathirodham", "namaskaram",
        "enikku", "eniku", "undu", "illa", "nenju", "vedana", "shwasam", "muttunnu",
        "chuma", "thalavedana", "chardhi", "vayattil", "ksheenam", "maathram", "aanu",
        "divasam", "thadayaam", "ennu", "parayu", "marunnu",
    },
    "kn": {
        "enu", "hege", "lakshanagalu", "jwara", "nivarane", "namaskara", "heli",
        "nanage", "nange", "ide", "illa", "ede", "novu", "usiraata", "kashta",
        "aagthide", "kemmu", "talenovu", "vaanthi", "hotte", "aayasa", "maatra",
        "dina", "madbeku", "aushadhi", "rakta",
    },
    "bn": {
        "ki", "kivabe", "kemon", "lokkhon", "jor", "jwar", "amar", "ache", "achhe",
        "nei", "buk", "betha", "shwas", "kosto", "kashi", "matha", "bomi", "pet",
        "nomoshkar", "koro", "protirodh", "din", "dhoira", "khabar", "dawa",
    },
    "mr": {
        "kay", "kase", "lakshane", "taap", "tap", "mala", "aahe", "ahe", "nahi",
        "naahi", "chhati", "dukhte", "dokedukhi", "khokla", "ulti", "pot", "konte",
        "upay", "namaskar", "divas", "pasun", "trass", "shwas",
    },
}

# Uniquely strong single-word romanized markers (prevent collision with English)
STRONG_SINGLE_MARKERS: dict[str, set[str]] = {
    "ta": {"enakku", "kaichal", "thalaivali", "arigurigal", "vanakkam", "nenju", "moochu"},
    "hi": {"bukhar", "bukhaar", "lakshan", "seene", "aatmahatya", "sirdard", "mujhe"},
    "te": {"naaku", "jwaram", "lakshanalu", "cheppandi", "chathi", "oopiri", "talanoppi"},
    "ml": {"enikku", "lakshanangal", "prathirodham", "shwasam", "muttunnu", "thalavedana"},
    "kn": {"nanage", "lakshanagalu", "usiraata", "aagthide", "talenovu", "madbeku"},
    "bn": {"lokkhon", "kivabe", "nomoshkar", "shwas"},
    "mr": {"lakshane", "dokedukhi", "khokla", "aahe"},
}

LANGUAGE_NAMES: dict[str, str] = {
    "en": "English",
    "ta": "Tamil",
    "hi": "Hindi",
    "te": "Telugu",
    "ml": "Malayalam",
    "kn": "Kannada",
    "bn": "Bengali",
    "mr": "Marathi",
}

SPEECH_CODES: dict[str, str] = {
    "en": "en-IN",
    "ta": "ta-IN",
    "hi": "hi-IN",
    "te": "te-IN",
    "ml": "ml-IN",
    "kn": "kn-IN",
    "bn": "bn-IN",
    "mr": "mr-IN",
}


def detect_language(text: str, fallback: str = "en") -> tuple[str, float]:
    """Detect language code and confidence (0.0 - 1.0) across 8 languages.

    Handles native scripts, mixed Indic+English queries (even when Indic script
    is short, e.g. 'నాకు malaria symptoms ela check cheyali?'), and romanized text.
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return fallback if fallback in LANGUAGE_NAMES else "en", 0.0

    counts: dict[str, int] = {code: 0 for code in SCRIPT_RANGES}
    devanagari_count = 0
    latin_count = 0

    for ch in cleaned:
        cp = ord(ch)
        if DEVANAGARI_RANGE[0] <= cp <= DEVANAGARI_RANGE[1]:
            devanagari_count += 1
            continue
        matched = False
        for code, (start, end) in SCRIPT_RANGES.items():
            if start <= cp <= end:
                counts[code] += 1
                matched = True
                break
        if not matched and (("a" <= ch <= "z") or ("A" <= ch <= "Z")):
            latin_count += 1

    if devanagari_count > 0:
        # Distinguish Marathi vs Hindi inside Devanagari
        mr_hits = sum(1 for tok in re.findall(r"[\u0900-\u097F]+", cleaned) if tok in MARATHI_SCRIPT_MARKERS)
        if "ळ" in cleaned or mr_hits >= 1 and "है" not in cleaned and "हैं" not in cleaned and "मुझे" not in cleaned:
            counts["mr"] = devanagari_count
        else:
            counts["hi"] = devanagari_count
    else:
        counts["hi"] = 0
        counts["mr"] = 0

    total_letters = sum(counts.values()) + latin_count
    if total_letters == 0:
        return fallback if fallback in LANGUAGE_NAMES else "en", 0.0

    # Mixed-language friendly: even 2+ Indic code points identify the user's Indic language
    best_indic_code, best_indic_count = max(counts.items(), key=lambda kv: kv[1])
    if best_indic_count >= 2:
        ratio = best_indic_count / total_letters
        confidence = min(1.0, round(max(0.62, ratio + 0.35), 2))
        return best_indic_code, confidence

    # Purely / predominantly Latin script: check Romanized Indian language markers
    words = re.findall(r"[a-z]+", cleaned.lower())
    word_set = set(words)
    if word_set:
        scores: dict[str, float] = {}
        for code, markers in ROMANIZED_HINTS.items():
            hits = len(word_set & markers)
            strong_hits = len(word_set & STRONG_SINGLE_MARKERS.get(code, set()))
            if hits > 0:
                scores[code] = hits + (0.6 * strong_hits)
        if scores:
            best_rom_code, best_score = max(scores.items(), key=lambda kv: kv[1])
            strong_match = bool(word_set & STRONG_SINGLE_MARKERS.get(best_rom_code, set()))
            if best_score >= 2.0 or (strong_match and best_score >= 1.5):
                return best_rom_code, round(min(0.9, 0.62 + 0.07 * best_score), 2)

    if latin_count > 0:
        confidence = min(1.0, round(latin_count / total_letters, 2))
        return "en", confidence

    return fallback if fallback in LANGUAGE_NAMES else "en", 0.5
