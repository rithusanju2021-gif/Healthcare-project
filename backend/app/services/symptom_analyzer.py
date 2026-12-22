"""Structured Symptom Analysis Engine with:
- Canonical multilingual symptom IDs (EN, TA, HI, TE, ML, KN, BN, MR + romanized + fuzzy typos)
- Negation scope detection across all 8 languages + romanized typing
- Duration, measured temperature, severity, age group, history & risk factor extraction
- Genuine Entropy-Weighted Naive Bayes disease scoring (Laplace/Lidstone smoothing)
- Progressive follow-up question selection (1-2 high-IG questions at a time)
- Medical specialist recommendation & health test discussion engine
- Polite off-topic query detection

IMPORTANT: Never diagnoses disease or prescribes medicines. Outputs preliminary possibilities only.
"""

from __future__ import annotations

import difflib
import math
import re
from typing import Any

# =============================================================================
# 1. Canonical Symptom-ID Lexicon (all 8 languages + romanized variants)
# =============================================================================
SYMPTOM_LEXICON: dict[str, dict[str, Any]] = {
    "fever": {
        "label": "Fever",
        "category": "Infection / General",
        "terms": [
            "fever", "high fever", "fevr", "fvr", "temperature", "pyrexia", "burning up", "hot body",
            "காய்ச்சல்", "காச்சல்", "kaichal", "kaaichal", "jwaram", "kaichal irukku",
            "बुखार", "तेज़ बुखार", "bukhar", "bukhaar", "taap",
            "జ్వరం", "jwaram", "jwara",
            "പനി", "pani",
            "ಜ್ವರ", "jwara",
            "জ্বর", "jor", "jwar",
            "ताप", "taap",
        ],
    },
    "headache": {
        "label": "Headache",
        "category": "Neurological / General",
        "terms": [
            "headache", "head ache", "head pain", "headachee", "hedache", "migraine",
            "தலைவலி", "தலை வலி", "thalaivali", "thalai vali",
            "सिरदर्द", "सर दर्द", "sirdard", "sar dard", "sir dard",
            "తలనొప్పి", "talanoppi", "thalanaoppi", "thalanoppi",
            "തലവേദന", "thalavedana",
            "ತಲೆನೋವು", "talenovu", "thalenovu",
            "মাথা ব্যথা", "matha betha",
            "डोकेदुखी", "dokedukhi",
        ],
    },
    "eye_pain": {
        "label": "Pain behind the eyes",
        "category": "Eye / Vector-borne",
        "terms": [
            "pain behind eyes", "behind my eyes", "behind the eyes", "eye pain", "retro orbital", "eyes hurt",
            "கண்களுக்குப் பின்னால் வலி", "கண் வலி", "kan vali",
            "आँखों के पीछे दर्द", "आंखों में दर्द", "aankhon ke peeche dard",
            "కళ్ళ వెనుక నొప్పి", "కంటి నొప్పి", "kallu noppi",
            "കണ്ണിനു പിന്നിലെ വേദന", "കണ്ണ് വേദന",
            "ಕಣ್ಣುಗಳ ಹಿಂದೆ ನೋವು", "ಕಣ್ಣು ನೋವು",
            "চোখের পেছনে ব্যথা", "চোখে ব্যথা",
            "डोळ्यांच्या मागे दुखणे", "डोळे दुखणे",
        ],
    },
    "body_pain": {
        "label": "Body & muscle pain",
        "category": "Musculoskeletal / General",
        "terms": [
            "body pain", "body ache", "body aches", "muscle pain", "muscle ache", "myalgia", "whole body hurts",
            "உடல் வலி", "தசை வலி", "udambu vali", "udal vali",
            "बदन दर्द", "शरीर दर्द", "मांसपेशियों में दर्द", "badan dard",
            "ఒళ్లు నొప్పులు", "కండరాల నొప్పులు", "ollu noppulu",
            "ശരീരവേദന", "പേശി വേദന", "shareera vedana",
            "ಮೈಕೈ ನೋವು", "ಸ್ನಾಯು ನೋವು", "maikai novu",
            "গায়ে ব্যথা", "শরীরে ব্যথা",
            "अंगदुखी", "शरीर दुखणे",
        ],
    },
    "joint_pain": {
        "label": "Joint pain / swelling",
        "category": "Musculoskeletal / Vector-borne",
        "terms": [
            "joint pain", "joint swelling", "joints hurt", "knee pain", "arthritis", "wrist pain", "ankle pain",
            "மூட்டு வலி", "மூட்டு வீக்கம்", "mootu vali", "moottu vali",
            "जोड़ों में दर्द", "जोड़ों का दर्द", "jodon me dard",
            "కీళ్ల నొప్పులు", "కీళ్ల వాపు", "keella noppulu",
            "സന്ധി വേദന", "സന്ധി വീക്കം", "sandhi vedana",
            "ಕೀಲು ನೋವು", "ಕೀಲು ಊತ", "keelu novu",
            "গিঁটে ব্যথা", "হাঁটু ব্যথা",
            "सांधेदुखी", "गुडघेदुखी",
        ],
    },
    "cough": {
        "label": "Cough",
        "category": "Respiratory",
        "terms": [
            "cough", "coughing", "dry cough", "wet cough", "persistent cough", "couhg",
            "இருமல்", "irumal",
            "खांसी", "खाँसी", "khansi",
            "దగ్గు", "daggu",
            "ചുമ", "chuma",
            "ಕೆಮ್ಮು", "kemmu",
            "কাশি", "kashi",
            "खोकला", "khokla",
        ],
    },
    "cold_runny_nose": {
        "label": "Cold / runny nose / sneezing",
        "category": "Respiratory",
        "terms": [
            "cold", "runny nose", "stuffy nose", "nasal congestion", "sneezing", "blocked nose", "flu like",
            "சளி", "தும்மல்", "sali",
            "जुकाम", "सर्दी", "बहती नाक", "zukam", "sardi",
            "జలుబు", "తుమ్ములు", "jalubu",
            "ജലദോഷം", "തുമ്മൽ", "jaladosham",
            "ಶೀತ", "ನೆಗಡಿ", "negadi",
            "সর্দি", "হাঁচি", "sordi",
            "सर्दी", "शिंका",
        ],
    },
    "sore_throat": {
        "label": "Sore throat",
        "category": "Respiratory",
        "terms": [
            "sore throat", "throat pain", "scratchy throat", "pain swallowing",
            "தொண்டை வலி", "thondai vali",
            "गले में खराश", "गला दर्द", "gale me dard",
            "గొంతు నొప్పి", "gonthu noppi",
            "തൊണ്ടവേദന", "thondavedana",
            "ಗಂಟಲು ನೋವು", "gantalu novu",
            "গলা ব্যথা", "gola betha",
            "घसा दुखणे",
        ],
    },
    "chills": {
        "label": "Chills / shivering / sweating",
        "category": "Vector-borne / Infection",
        "terms": [
            "chills", "shivering", "rigors", "sweating", "shaking with fever", "cold shivers",
            "குளிர்", "நடுக்கம்", "kulir", "nadukkam",
            "ठंड", "कंपकंपी", "पसीना", "thand lagna", "kampkampi",
            "చలి", "వణుకు", "చెమటలు", "chali", "vanuku",
            "വിറയൽ", "വിയർപ്പ്", "virayal",
            "ಚಳಿ", "ನಡುಕ", "ಬೆವರು", "chali", "naduka",
            "শীত", "কাঁপুনি", "ঘাম",
            "थंडी वाजणे", "घाम येणे",
        ],
    },
    "rash": {
        "label": "Skin rash / spots",
        "category": "Dermatology / Viral",
        "terms": [
            "rash", "skin rash", "red spots", "spots on skin", "itching", "itchy skin", "hives",
            "தடிப்பு", "தோல் தடிப்பு", "அரிப்பு", "thadippu", "arippu",
            "चकत्ते", "खुजली", "त्वचा पर दाने", "chakatte", "khujli",
            "దద్దుర్లు", "దురద", "daddurlu",
            "തടിപ്പ്", "ചൊറിച്ചിൽ", "thadippu",
            "ದದ್ದು", "ತುರಿಕೆ", "daddu",
            "র‍্যাশ", "চুলকানি",
            "पुरळ", "खाज",
        ],
    },
    "blister_rash": {
        "label": "Fluid-filled itchy blisters",
        "category": "Dermatology / Viral",
        "terms": [
            "blister", "blisters", "chickenpox rash", "fluid filled blisters", "itchy blisters", "pox",
            "கொப்புளம்", "கொப்புளங்கள்", "சின்னம்மை", "koppulam",
            "छाले", "फफोले", "चेचक", "chhale",
            "బొబ్బలు", "పొక్కులు", "bobbalu",
            "കുമിളകൾ", "ചിക്കൻപോക്സ്",
            "ಗುಳ್ಳೆಗಳು", "ನೀರು ಗುಳ್ಳೆ",
            "ফোস্কা", "জলবসন্ত",
            "फोड", "कांजण्या",
        ],
    },
    "nausea_vomiting": {
        "label": "Nausea / vomiting",
        "category": "Digestive",
        "terms": [
            "nausea", "vomiting", "vomit", "vomitting", "throwing up", "puking", "queasy",
            "வாந்தி", "குமட்டல்", "vaanthi", "vanti", "kumattal",
            "उल्टी", "मतली", "जी मिचलाना", "ulti", "matli",
            "వాంతులు", "వికారం", "vanthulu", "vikaram",
            "ഛർദ്ദി", "ഓക്കാനം", "chardhi", "okkanam",
            "ವಾಂತಿ", "ವಾಕರಿಕೆ", "vaanthi", "vaakarike",
            "বমি", "বমি ভাব", "bomi",
            "उलटी", "मळमळ",
        ],
    },
    "watery_diarrhea": {
        "label": "Watery diarrhoea / loose motion",
        "category": "Digestive / Water-borne",
        "terms": [
            "diarrhea", "diarrhoea", "watery diarrhea", "watery diarrhoea", "loose motion", "loose motions",
            "loose stool", "loose stools", "stomach upset", "diarrea",
            "வயிற்றுப்போக்கு", "பேதி", "vayitruppokku", "bedhi",
            "दस्त", "पानी जैसे दस्त", "dast", "loose motion",
            "విరేచనాలు", "నీళ్ల విరేచనాలు", "virechanalu",
            "വയറിളക്കം", "vayariilakkam",
            "ಭೇದಿ", "ನೀರು ಭೇದಿ", "bhedi",
            "ডায়রিয়া", "পাতলা পায়খানা",
            "जुलाब", "पाण्यासारखे जुलाब",
        ],
    },
    "stomach_pain": {
        "label": "Stomach / abdominal pain",
        "category": "Digestive",
        "terms": [
            "stomach pain", "abdominal pain", "tummy ache", "belly pain", "cramps", "gastric", "acidity",
            "வயிற்று வலி", "வயிறு வலி", "vayiru vali",
            "पेट दर्द", "पेट में दर्द", "pet dard",
            "కడుపు నొప్పి", "kadupu noppi",
            "വയറുവേദന", "വയർ വേദന", "vayaru vedana",
            "ಹೊಟ್ಟೆ ನೋವು", "hotte novu",
            "পেট ব্যথা", "pet betha",
            "पोटदुखी", "पोटात दुखणे",
        ],
    },
    "dehydration_signs": {
        "label": "Extreme thirst / dry mouth / low urine",
        "category": "General / Hydration",
        "terms": [
            "dehydration", "dry mouth", "very thirsty", "low urine", "dark urine", "sunken eyes", "leg cramps",
            "நீர் வறட்சி", "வாய் வறட்சி", "அதிக தாகம்",
            "निर्जलीकरण", "मुंह सूखना", "अधिक प्यास",
            "డీహైడ్రేషన్", "నోరు ఎండిపోవడం", "అధిక దాహం",
            "നിർജലീകരണം", "വായ് വരൾച്ച",
            "ನಿರ್ಜಲೀಕರಣ", "ಬಾಯಿ ಒಣಗುವುದು",
            "জলশূন্যতা", "মুখ শুকনো",
            "डिहायड्रेशन", "तोंड कोरडे पडणे",
        ],
    },
    "night_sweats_weight_loss": {
        "label": "Night sweats / unexplained weight loss",
        "category": "Respiratory / Systemic",
        "terms": [
            "night sweats", "weight loss", "losing weight", "loss of appetite", "no appetite",
            "இரவு வியர்வை", "எடை குறைதல்", "பசியின்மை",
            "रात में पसीना", "वजन कम", "भूख नहीं", "vajan kam",
            "రాత్రి చెమటలు", "బరువు తగ్గడం", "ఆకలి లేకపోవడం",
            "രാത്രി വിയർപ്പ്", "ഭാരം കുറയൽ", "വിശപ്പില്ലായ്മ",
            "ರಾತ್ರಿ ಬೆವರು", "ತೂಕ ಇಳಿಕೆ", "ಹಸಿವು ಇಲ್ಲ",
            "রাতে ঘাম", "ওজন কমে যাওয়া",
            "रात्री घाम", "वजन कमी होणे",
        ],
    },
    "fatigue": {
        "label": "Tiredness / weakness",
        "category": "General",
        "terms": [
            "tired", "tiredness", "fatigue", "weakness", "weak", "exhausted", "lethargic", "low energy",
            "சோர்வு", "பலவீனம்", "sorvu",
            "थकान", "कमजोरी", "thakan", "kamzori",
            "అలసట", "బలహీనత", "నీరసం", "neerasam",
            "ക്ഷീണം", "തളർച്ച", "ksheenam",
            "ಆಯಾಸ", "ದೌರ್ಬಲ್ಯ", "aayasa",
            "ক্লান্তি", "দুর্বলতা",
            "थकवा", "अशक्तपणा",
        ],
    },
    "thirst_frequent_urine": {
        "label": "Frequent urination / excessive thirst",
        "category": "Endocrine / Metabolic",
        "terms": [
            "frequent urination", "peeing a lot", "excessive thirst", "always thirsty", "high sugar", "blood sugar",
            "அடிக்கடி சிறுநீர்", "அதிக தாகம்", "நீரிழிவு",
            "बार बार पेशाब", "ज्यादा प्यास", "शुगर", "sugar",
            "తరచుగా మూత్రవిసర్జన", "అధిక దాహం",
            "അടിക്കടി മൂത്രമൊഴിക്കൽ",
            "ಪದೇ ಪದೇ ಮೂತ್ರ", "ಸಕ್ಕರೆ",
            "ঘন ঘন প্রস্রাব",
            "वारंवार लघवी",
        ],
    },
    "blurred_vision_dizziness": {
        "label": "Blurred vision / dizziness",
        "category": "Neurological / Cardiovascular",
        "terms": [
            "blurred vision", "blurry vision", "dizziness", "dizzy", "lightheaded", "vertigo", "spinning head",
            "பார்வை மங்குதல்", "தலைச்சுற்றல்", "mayakkam",
            "धुंधला दिखना", "चक्कर आना", "chakkar",
            "మసక దృష్టి", "తలతిరగడం",
            "മങ്ങിയ കാഴ്ച", "തലകറക്കം",
            "ಮಸುಕಾದ ದೃಷ್ಟಿ", "ತಲೆತಿರುಗುವಿಕೆ",
            "ঝাপসা দেখা", "মাথা ঘোরা",
            "अंधुक दिसणे", "चक्कर येणे",
        ],
    },
    "painful_urination": {
        "label": "Burning / pain while urinating",
        "category": "Urinary / Renal",
        "terms": [
            "burning urination", "painful urination", "burning pee", "uti", "urine infection", "pain when peeing",
            "சிறுநீர் எரிச்சல்", "மஞ்சள் சிறுநீர்",
            "पेशाब में जलन", "यूरिन इन्फेक्शन",
            "మూత్రంలో మంట",
            "മൂത്രമൊഴിക്കുമ്പോൾ എരിച്ചിൽ",
            "ಮೂತ್ರದಲ್ಲಿ ಉರಿ",
            "প্রস্রাবে জ্বালাপোড়া",
            "लघवीला जळजळ",
        ],
    },
    "constipation": {
        "label": "Constipation",
        "category": "Digestive",
        "terms": [
            "constipation", "hard stool", "unable to pass stool",
            "மலச்சிக்கல்", "कब्ज", "మలబద్ధకం", "മലബന്ധം", "ಮಲಬದ್ಧತೆ", "কোষ্ঠকাঠিন্য", "बद्धकोष्ठता",
        ],
    },
    "high_bp_history": {
        "label": "Elevated blood pressure reading",
        "category": "Cardiovascular",
        "terms": [
            "high blood pressure", "high bp", "bp is high", "hypertension", "bp 1",
            "உயர் இரத்த அழுத்தம்", "उच्च रक्तचाप", "అధిక రక్తపోటు", "ഉയർന്ന രക്തസമ്മർദ്ദം",
            "ಅಧಿಕ ರಕ್ತದೊತ್ತಡ", "উচ্চ রক্তচাপ", "उच्च रक्तदाब",
        ],
    },
    "eye_redness": {
        "label": "Eye redness / irritation / discharge",
        "category": "Eye",
        "terms": [
            "red eye", "red eyes", "pink eye", "conjunctivitis", "itchy eyes", "watery eyes", "eye strain",
            "கண் சிவப்பு", "आंख लाल", "కళ్ళు ఎర్రబడటం", "കണ്ണ് ചുവപ്പ്", "ಕಣ್ಣು ಕೆಂಪು", "চোখ লাল", "डोळे लाल",
        ],
    },
    "neck_weight_fatigue": {
        "label": "Weight change / neck swelling / hair fall",
        "category": "Endocrine / Thyroid",
        "terms": [
            "thyroid", "neck swelling", "goitre", "goiter", "weight gain", "hair fall", "feeling cold", "irregular period",
            "தைராய்டு", "थायरॉइड", "థైరాయిడ్", "തൈറോയിഡ്", "ಥೈರಾಯ್ಡ್", "থাইরয়েড", "थायरॉईड",
        ],
    },
    "stress_anxiety": {
        "label": "Stress / low mood / anxiety / poor sleep",
        "category": "Mental Health",
        "terms": [
            "anxiety", "anxious", "depressed", "depression", "stressed", "stress", "sad", "panic", "insomnia", "can't sleep", "cannot sleep",
            "மன அழுத்தம்", "கவலை", "तनाव", "चिंता", "उदासी", "ఒత్తిడి", "ആകുലത", "ಒತ್ತಡ", "মানসিক চাপ", "ताण",
        ],
    },
    "slow_healing": {
        "label": "Slow-healing cuts / frequent infections",
        "category": "Endocrine / Metabolic",
        "terms": [
            "slow healing", "wound not healing", "frequent infection", "frequent infections", "cuts heal slowly",
            "புண்கள் மெதுவாக", "घाव धीरे", "గాయాలు నెమ్మదిగా", "മുറിവുകൾ ഉണങ്ങാൻ", "ಗಾಯಗಳು ನಿಧಾನವಾಗಿ",
        ],
    },
}

# Precomputed symptom token set for fast fuzzy matching (typos like "hedache", "fevr", "vomitting")
_LATIN_SYMPTOM_TOKENS: dict[str, str] = {}
for _sid, _meta in SYMPTOM_LEXICON.items():
    for _t in _meta["terms"]:
        if re.fullmatch(r"[a-z]{4,}", _t.lower()):
            _LATIN_SYMPTOM_TOKENS[_t.lower()] = _sid

# =============================================================================
# 2. Knowledge-Grounded Condition Matrix for Entropy-Weighted Naive Bayes
#    P(symptom | condition) — grounded in WHO / MoHFW clinical awareness profiles
#    (16 common public-health conditions including all 10 seeded DB diseases)
# =============================================================================
CONDITION_PROFILES: dict[str, dict[str, Any]] = {
    "dengue": {
        "name": "Dengue",
        "prior": 0.08,
        "specialist": "General Physician",
        "urgency": "prompt",
        "rationale": "Spread by daytime-biting Aedes mosquitoes; sudden high fever with headache, pain behind the eyes, body/joint pain, or rash warrants prompt medical review.",
        "symptoms": {
            "fever": 0.94, "headache": 0.85, "eye_pain": 0.72, "body_pain": 0.82,
            "joint_pain": 0.70, "nausea_vomiting": 0.58, "rash": 0.50, "fatigue": 0.78,
            "chills": 0.25, "cough": 0.10, "cold_runny_nose": 0.08,
        },
        "tests": ["cbc", "dengue_ns1"],
        "key_followups": ["duration", "eye_pain", "rash", "nausea_vomiting"],
    },
    "malaria": {
        "name": "Malaria",
        "prior": 0.06,
        "specialist": "General Physician",
        "urgency": "prompt",
        "rationale": "Parasitic mosquito-borne illness classically causing fever with chills, shivering, sweating, headache, and body aches.",
        "symptoms": {
            "fever": 0.95, "chills": 0.90, "headache": 0.78, "body_pain": 0.65,
            "nausea_vomiting": 0.52, "fatigue": 0.80, "cough": 0.10, "rash": 0.06,
        },
        "tests": ["cbc", "malaria_rdt"],
        "key_followups": ["duration", "chills", "nausea_vomiting"],
    },
    "chikungunya": {
        "name": "Chikungunya",
        "prior": 0.05,
        "specialist": "General Physician",
        "urgency": "prompt",
        "rationale": "Aedes mosquito-borne viral infection marked by sudden fever and prominent, often disabling joint pain or swelling.",
        "symptoms": {
            "fever": 0.92, "joint_pain": 0.94, "body_pain": 0.78, "headache": 0.65,
            "rash": 0.45, "fatigue": 0.70, "eye_pain": 0.20, "cough": 0.08,
        },
        "tests": ["cbc", "chikungunya_pcr"],
        "key_followups": ["duration", "joint_pain", "rash"],
    },
    "typhoid": {
        "name": "Typhoid Fever",
        "prior": 0.06,
        "specialist": "General Physician",
        "urgency": "prompt",
        "rationale": "Bacterial infection from contaminated food or water causing prolonged, gradually rising fever, weakness, stomach pain, and constipation or diarrhoea.",
        "symptoms": {
            "fever": 0.94, "headache": 0.72, "stomach_pain": 0.70, "fatigue": 0.85,
            "constipation": 0.42, "watery_diarrhea": 0.38, "nausea_vomiting": 0.35, "cough": 0.18,
        },
        "tests": ["cbc", "typhoid_test"],
        "key_followups": ["duration", "stomach_pain", "nausea_vomiting"],
    },
    "viral_fever": {
        "name": "Viral Fever (Unspecified)",
        "prior": 0.13,
        "specialist": "General Physician",
        "urgency": "routine",
        "rationale": "A broad group of short-term viral infections causing fever, mild body aches, headache, or fatigue; persistent fever beyond 3 days needs evaluation.",
        "symptoms": {
            "fever": 0.90, "headache": 0.60, "body_pain": 0.65, "fatigue": 0.75,
            "sore_throat": 0.38, "cold_runny_nose": 0.40, "cough": 0.38, "chills": 0.35,
        },
        "tests": ["cbc"],
        "key_followups": ["duration", "headache", "cough", "body_pain"],
    },
    "influenza": {
        "name": "Influenza (Flu)",
        "prior": 0.09,
        "specialist": "General Physician",
        "urgency": "routine",
        "rationale": "Contagious respiratory viral illness combining sudden fever, cough, sore throat, runny nose, chills, and body aches.",
        "symptoms": {
            "fever": 0.85, "cough": 0.88, "sore_throat": 0.75, "cold_runny_nose": 0.72,
            "body_pain": 0.78, "headache": 0.65, "chills": 0.62, "fatigue": 0.82,
        },
        "tests": ["cbc", "influenza_swab"],
        "key_followups": ["duration", "cough", "cold_runny_nose", "body_pain"],
    },
    "common_cold": {
        "name": "Common Cold / Upper Respiratory Infection",
        "prior": 0.10,
        "specialist": "General Physician",
        "urgency": "routine",
        "rationale": "Mild viral upper airway infection typically presenting with runny/blocked nose, sneezing, sore throat, and mild cough — usually without high fever.",
        "symptoms": {
            "cold_runny_nose": 0.94, "sore_throat": 0.76, "cough": 0.68, "headache": 0.35,
            "fatigue": 0.40, "fever": 0.15, "body_pain": 0.20,
        },
        "tests": [],
        "key_followups": ["duration", "fever", "cough"],
    },
    "tuberculosis": {
        "name": "Tuberculosis (TB)",
        "prior": 0.04,
        "specialist": "Pulmonologist / TB Centre",
        "urgency": "prompt",
        "rationale": "Airborne bacterial infection classically causing cough lasting more than 2 weeks, mild evening fever, night sweats, and unexplained weight loss.",
        "symptoms": {
            "cough": 0.95, "night_sweats_weight_loss": 0.85, "fever": 0.65,
            "fatigue": 0.78, "chills": 0.25, "cold_runny_nose": 0.08,
        },
        "tests": ["chest_xray", "sputum_tb"],
        "key_followups": ["duration", "night_sweats_weight_loss", "cough"],
    },
    "cholera": {
        "name": "Cholera / Severe Acute Diarrhoea",
        "prior": 0.04,
        "specialist": "General Physician / Gastroenterologist",
        "urgency": "urgent",
        "rationale": "Water-borne infection causing profuse watery diarrhoea, vomiting, and rapid dehydration; early ORS and prompt clinical care are vital.",
        "symptoms": {
            "watery_diarrhea": 0.96, "dehydration_signs": 0.88, "nausea_vomiting": 0.78,
            "stomach_pain": 0.45, "fatigue": 0.72, "fever": 0.12,
        },
        "tests": ["stool_test", "electrolytes"],
        "key_followups": ["duration", "dehydration_signs", "nausea_vomiting"],
    },
    "gastroenteritis": {
        "name": "Acute Gastroenteritis (Stomach Infection)",
        "prior": 0.07,
        "specialist": "Gastroenterologist",
        "urgency": "routine",
        "rationale": "Viral or bacterial digestive infection presenting with nausea, vomiting, stomach cramps, and loose motions.",
        "symptoms": {
            "watery_diarrhea": 0.82, "nausea_vomiting": 0.84, "stomach_pain": 0.80,
            "fever": 0.38, "dehydration_signs": 0.50, "fatigue": 0.60,
        },
        "tests": ["stool_test"],
        "key_followups": ["duration", "dehydration_signs", "fever"],
    },
    "chickenpox": {
        "name": "Chickenpox (Varicella)",
        "prior": 0.03,
        "specialist": "General Physician / Dermatologist",
        "urgency": "prompt",
        "rationale": "Highly contagious viral illness causing fever and an itchy rash that turns into fluid-filled blisters.",
        "symptoms": {
            "blister_rash": 0.95, "rash": 0.90, "fever": 0.78, "fatigue": 0.65, "headache": 0.48,
        },
        "tests": [],
        "key_followups": ["duration", "blister_rash", "age_group"],
    },
    "diabetes": {
        "name": "Diabetes Mellitus",
        "prior": 0.07,
        "specialist": "Endocrinologist / General Physician",
        "urgency": "routine",
        "rationale": "Chronic blood sugar condition often presenting with frequent urination, excessive thirst, fatigue, blurred vision, or slow-healing wounds.",
        "symptoms": {
            "thirst_frequent_urine": 0.90, "fatigue": 0.72, "blurred_vision_dizziness": 0.52,
            "slow_healing": 0.68, "night_sweats_weight_loss": 0.45,
        },
        "tests": ["fbs", "hba1c", "ppbs"],
        "key_followups": ["duration", "thirst_frequent_urine", "history"],
    },
    "hypertension": {
        "name": "Hypertension (High Blood Pressure)",
        "prior": 0.06,
        "specialist": "Cardiologist / General Physician",
        "urgency": "routine",
        "rationale": "Often silent; elevated blood pressure may occasionally cause headache, dizziness, or blurred vision and warrants regular checks.",
        "symptoms": {
            "high_bp_history": 0.94, "headache": 0.45, "blurred_vision_dizziness": 0.55,
            "fatigue": 0.30,
        },
        "tests": ["bp_check", "ecg"],
        "key_followups": ["high_bp_history", "blurred_vision_dizziness", "history"],
    },
    "migraine_headache": {
        "name": "Migraine / Tension Headache",
        "prior": 0.08,
        "specialist": "Neurologist / General Physician",
        "urgency": "routine",
        "rationale": "Non-fever headache pattern often accompanied by nausea, eye strain, dizziness, or stress triggers.",
        "symptoms": {
            "headache": 0.96, "eye_pain": 0.58, "nausea_vomiting": 0.48,
            "blurred_vision_dizziness": 0.40, "stress_anxiety": 0.42, "fever": 0.04,
        },
        "tests": [],
        "key_followups": ["duration", "fever", "blurred_vision_dizziness"],
    },
    "uti": {
        "name": "Urinary Tract Infection (UTI)",
        "prior": 0.04,
        "specialist": "General Physician / Urologist",
        "urgency": "prompt",
        "rationale": "Bacterial urinary infection causing burning/pain during urination, frequent urination, and sometimes lower stomach discomfort or fever.",
        "symptoms": {
            "painful_urination": 0.95, "stomach_pain": 0.45, "fever": 0.38, "chills": 0.22, "fatigue": 0.40,
        },
        "tests": ["urine_rm"],
        "key_followups": ["duration", "fever", "stomach_pain"],
    },
    "thyroid_disorder": {
        "name": "Thyroid Disorder (Awareness)",
        "prior": 0.03,
        "specialist": "Endocrinologist",
        "urgency": "routine",
        "rationale": "Thyroid hormone imbalance can cause persistent fatigue, unexplained weight changes, hair fall, neck swelling, or mood shifts.",
        "symptoms": {
            "neck_weight_fatigue": 0.92, "fatigue": 0.78, "stress_anxiety": 0.38, "constipation": 0.30,
        },
        "tests": ["tsh", "free_t4"],
        "key_followups": ["duration", "neck_weight_fatigue", "history"],
    },
}

# Precompute Shannon entropy weights w_s = 1 - H(D|s)/log2(|D|) across conditions
def _compute_entropy_weights() -> dict[str, float]:
    cond_ids = list(CONDITION_PROFILES.keys())
    n_cond = len(cond_ids)
    max_h = math.log2(n_cond) if n_cond > 1 else 1.0
    weights: dict[str, float] = {}
    alpha = 0.08  # Laplace/Lidstone smoothing
    for sid in SYMPTOM_LEXICON:
        probs = []
        for cid in cond_ids:
            p = float(CONDITION_PROFILES[cid]["symptoms"].get(sid, 0.03))
            probs.append(max(alpha / 10, min(1.0 - alpha / 10, p)))
        total_p = sum(probs)
        if total_p <= 0:
            weights[sid] = 0.2
            continue
        entropy = 0.0
        for p in probs:
            q = p / total_p
            if q > 0:
                entropy -= q * math.log2(q)
        info_gain = max(0.0, 1.0 - (entropy / max_h))
        weights[sid] = round(max(0.20, min(1.0, 0.20 + 0.80 * info_gain)), 4)
    return weights


ENTROPY_WEIGHTS = _compute_entropy_weights()

# =============================================================================
# 3. Diagnostic Test Knowledge Base (for discussion with doctor — NOT prescriptions)
# =============================================================================
TEST_CATALOG: dict[str, dict[str, Any]] = {
    "cbc": {
        "test_name": "Complete Blood Count (CBC)",
        "what_it_checks": "Red blood cells, white blood cells, haemoglobin, and platelets.",
        "why_considered": "Helps doctors evaluate fever, infection patterns, dehydration, or falling platelet counts (relevant in dengue).",
        "recommended_by": "General Physician",
        "requires_evaluation": True,
    },
    "dengue_ns1": {
        "test_name": "Dengue NS1 Antigen / IgM Antibody Test",
        "what_it_checks": "Presence of dengue viral antigen (early days 1–5) or antibodies (later days).",
        "why_considered": "May be ordered when high fever occurs with eye pain, rash, or severe body/joint aches.",
        "recommended_by": "General Physician",
        "requires_evaluation": True,
    },
    "malaria_rdt": {
        "test_name": "Malaria Rapid Diagnostic Test (RDT) / Blood Smear",
        "what_it_checks": "Malaria parasite antigens or parasites under a microscope.",
        "why_considered": "Considered for fever accompanied by chills, shivering, and sweating, especially in malaria-risk areas.",
        "recommended_by": "General Physician",
        "requires_evaluation": True,
    },
    "chikungunya_pcr": {
        "test_name": "Chikungunya IgM / RT-PCR Test",
        "what_it_checks": "Chikungunya virus or antibodies during fever with severe joint swelling/pain.",
        "why_considered": "Helps distinguish chikungunya from dengue when joint symptoms are prominent.",
        "recommended_by": "General Physician",
        "requires_evaluation": True,
    },
    "typhoid_test": {
        "test_name": "Blood Culture (Preferred) / Enteric Fever Testing",
        "what_it_checks": "Salmonella Typhi bacteria in the bloodstream.",
        "why_considered": "May be evaluated for prolonged fever (several days) with stomach pain and weakness.",
        "recommended_by": "General Physician",
        "requires_evaluation": True,
    },
    "influenza_swab": {
        "test_name": "Influenza Rapid / RT-PCR Swab (when clinically indicated)",
        "what_it_checks": "Influenza A/B viruses from a nasal or throat swab.",
        "why_considered": "Usually reserved for severe symptoms or higher-risk patients after doctor evaluation.",
        "recommended_by": "General Physician",
        "requires_evaluation": True,
    },
    "chest_xray": {
        "test_name": "Chest X-Ray",
        "what_it_checks": "Lungs and airways for infection, inflammation, or TB-related changes.",
        "why_considered": "Often considered for persistent cough (especially >2 weeks) or breathing symptoms.",
        "recommended_by": "Pulmonologist / General Physician",
        "requires_evaluation": True,
    },
    "sputum_tb": {
        "test_name": "Sputum AFB / CBNAAT (GeneXpert) Test",
        "what_it_checks": "Tuberculosis bacteria in coughed-up sputum.",
        "why_considered": "Core diagnostic test recommended under India's NTEP when cough lasts over 2 weeks.",
        "recommended_by": "General Physician / Government TB Centre",
        "requires_evaluation": True,
    },
    "stool_test": {
        "test_name": "Stool Routine & Culture (when clinically indicated)",
        "what_it_checks": "Infectious bacteria, parasites, or blood cells in stool.",
        "why_considered": "May be ordered for severe, bloody, or persistent watery diarrhoea.",
        "recommended_by": "Gastroenterologist / General Physician",
        "requires_evaluation": True,
    },
    "electrolytes": {
        "test_name": "Serum Electrolytes & Kidney Function (if dehydrated)",
        "what_it_checks": "Sodium, potassium, and hydration/kidney markers.",
        "why_considered": "Considered in hospital care when severe vomiting or watery diarrhoea causes dehydration.",
        "recommended_by": "General Physician / Emergency Physician",
        "requires_evaluation": True,
    },
    "fbs": {
        "test_name": "Fasting Blood Glucose (FBS)",
        "what_it_checks": "Blood sugar level after an overnight fast (8–12 hours).",
        "why_considered": "Standard screening test for diabetes concerns like frequent urination or excessive thirst.",
        "recommended_by": "Endocrinologist / General Physician",
        "requires_evaluation": True,
    },
    "hba1c": {
        "test_name": "HbA1c (Glycated Haemoglobin)",
        "what_it_checks": "Average blood sugar over the past 2–3 months.",
        "why_considered": "Helps evaluate long-term blood sugar control alongside fasting glucose.",
        "recommended_by": "Endocrinologist / General Physician",
        "requires_evaluation": True,
    },
    "ppbs": {
        "test_name": "Postprandial Blood Glucose (PPBG)",
        "what_it_checks": "Blood sugar 2 hours after a meal.",
        "why_considered": "Shows how the body responds to food sugars during diabetes evaluation.",
        "recommended_by": "Endocrinologist / General Physician",
        "requires_evaluation": True,
    },
    "bp_check": {
        "test_name": "Repeated Blood Pressure Monitoring",
        "what_it_checks": "Systolic and diastolic blood pressure readings on separate calm occasions.",
        "why_considered": "Confirms whether blood pressure is persistently elevated.",
        "recommended_by": "General Physician / Cardiologist",
        "requires_evaluation": False,
    },
    "ecg": {
        "test_name": "Electrocardiogram (ECG)",
        "what_it_checks": "Heart rhythm and electrical activity.",
        "why_considered": "Considered for heart-related symptoms, chest discomfort, or persistent high blood pressure.",
        "recommended_by": "Cardiologist / General Physician",
        "requires_evaluation": True,
    },
    "urine_rm": {
        "test_name": "Urine Routine & Microscopy (R/M)",
        "what_it_checks": "White blood cells, bacteria, sugar, or protein in urine.",
        "why_considered": "Often requested for burning urination or suspected urinary tract infection.",
        "recommended_by": "General Physician / Urologist",
        "requires_evaluation": True,
    },
    "tsh": {
        "test_name": "TSH (Thyroid-Stimulating Hormone)",
        "what_it_checks": "Primary screening marker for underactive or overactive thyroid.",
        "why_considered": "Considered for persistent fatigue, weight change, hair fall, or neck swelling.",
        "recommended_by": "Endocrinologist / General Physician",
        "requires_evaluation": True,
    },
    "free_t4": {
        "test_name": "Free T4 (when indicated)",
        "what_it_checks": "Circulating active thyroid hormone level.",
        "why_considered": "Usually ordered by a doctor alongside or after an abnormal TSH result.",
        "recommended_by": "Endocrinologist",
        "requires_evaluation": True,
    },
}

# =============================================================================
# 4. Specialist Mapping Table (zero fabricated doctors/ratings/prices)
# =============================================================================
SPECIALIST_DIRECTORY: list[tuple[set[str], str, str]] = [
    ({"high_bp_history"}, "Cardiologist", "Helps evaluate persistent high blood pressure and heart health risk."),
    ({"rash", "blister_rash"}, "Dermatologist", "Evaluates skin rashes, fluid-filled blisters, itching, or skin infections."),
    ({"eye_pain", "eye_redness"}, "Ophthalmologist", "Assesses eye redness, pain, irritation, or vision changes (unless part of systemic fever)."),
    ({"joint_pain"}, "Orthopaedic Specialist", "Evaluates persistent joint pain, swelling, stiffness, or mobility problems."),
    ({"headache", "blurred_vision_dizziness"}, "Neurologist", "Assesses recurring severe headaches, migraines, dizziness, or nerve symptoms."),
    ({"watery_diarrhea", "stomach_pain", "nausea_vomiting", "constipation"}, "Gastroenterologist", "Evaluates persistent digestive complaints, diarrhoea, vomiting, or abdominal pain."),
    ({"neck_weight_fatigue", "thirst_frequent_urine"}, "Endocrinologist", "Specializes in diabetes, blood sugar regulation, and thyroid conditions."),
    ({"stress_anxiety"}, "Psychiatrist", "Provides confidential evaluation and care for persistent stress, anxiety, or low mood."),
]

# Localized progressive follow-up prompts (at most 1-2 asked per turn)
FOLLOWUP_QUESTIONS: dict[str, dict[str, str]] = {
    "duration": {
        "en": "How many days have you had these symptoms?",
        "ta": "இந்த அறிகுறிகள் எத்தனை நாட்களாக உள்ளன?",
        "hi": "ये लक्षण आपको कितने दिनों से हैं?",
        "te": "ఈ లక్షణాలు మీకు ఎన్ని రోజులుగా ఉన్నాయి?",
        "ml": "ഈ ലക്ഷണങ്ങൾ എത്ര ദിവസമായി ഉണ്ട്?",
        "kn": "ಈ ಲಕ್ಷಣಗಳು ನಿಮಗೆ ಎಷ್ಟು ದಿನಗಳಿಂದ ಇವೆ?",
        "bn": "এই লক্ষণগুলো আপনার কত দিন ধরে রয়েছে?",
        "mr": "ही लक्षणे तुम्हाला किती दिवसांपासून आहेत?",
    },
    "headache": {
        "en": "Do you also have a headache or body pain?",
        "ta": "தலைவலி அல்லது உடல் வலி உள்ளதா?",
        "hi": "क्या आपको सिरदर्द या बदन दर्द भी है?",
        "te": "మీకు తలనొప్పి లేదా ఒళ్లు నొప్పులు కూడా ఉన్నాయా?",
        "ml": "നിങ്ങൾക്ക് തലവേദനയോ ശരീരവേദനയോ ഉണ്ടോ?",
        "kn": "ನಿಮಗೆ ತಲೆನೋವು ಅಥವಾ ಮೈಕೈ ನೋವು ಕೂಡ ಇದೆಯೇ?",
        "bn": "আপনার কি মাথা ব্যথা বা গায়ে ব্যথাও আছে?",
        "mr": "तुम्हाला डोकेदुखी किंवा अंगदुखीही आहे का?",
    },
    "chills": {
        "en": "Are you having chills, shivering, or sweating?",
        "ta": "குளிர், நடுக்கம் அல்லது அதிக வியர்வை உள்ளதா?",
        "hi": "क्या आपको ठंड लगना, कंपकंपी या पसीना आ रहा है?",
        "te": "మీకు చలి, వణుకు లేదా చెమటలు పడుతున్నాయా?",
        "ml": "നിങ്ങൾക്ക് വിറയലോ വിയർപ്പോ ഉണ്ടോ?",
        "kn": "ನಿಮಗೆ ಚಳಿ, ನಡುಕ ಅಥವಾ ಬೆವರು ಬರುತ್ತಿದೆಯೇ?",
        "bn": "আপনার কি শীত লাগা, কাঁপুনি বা ঘাম হচ্ছে?",
        "mr": "तुम्हाला थंडी वाजणे, थरथर किंवा घाम येत आहे का?",
    },
    "eye_pain": {
        "en": "Do you have pain behind your eyes or any skin rash?",
        "ta": "கண்களுக்குப் பின்னால் வலி, தோல் தடிப்பு அல்லது மூட்டு வலி உள்ளதா?",
        "hi": "क्या आँखों के पीछे दर्द, त्वचा पर चकत्ते या जोड़ों में दर्द है?",
        "te": "కళ్ళ వెనుక నొప్పి, చర్మంపై దద్దుర్లు లేదా కీళ్ల నొప్పులు ఉన్నాయా?",
        "ml": "കണ്ണിനു പിന്നിലെ വേദന, ചർമ്മത്തിൽ തടിപ്പുകൾ അല്ലെങ്കിൽ സന്ധി വേദന ഉണ്ടോ?",
        "kn": "ಕಣ್ಣುಗಳ ಹಿಂದೆ ನೋವು, ಚರ್ಮದ ದದ್ದು ಅಥವಾ ಕೀಲು ನೋವು ಇದೆಯೇ?",
        "bn": "চোখের পেছনে ব্যথা, ত্বকে র‍্যাশ বা গিঁটে ব্যথা আছে কি?",
        "mr": "डोळ्यांच्या मागे दुखणे, त्वचेवर पुरळ किंवा सांधेदुखी आहे का?",
    },
    "cough": {
        "en": "Do you have a cough, cold, or sore throat?",
        "ta": "இருமல், சளி அல்லது தொண்டை வலி உள்ளதா?",
        "hi": "क्या आपको खांसी, जुकाम या गले में खराश है?",
        "te": "మీకు దగ్గు, జలుబు లేదా గొంతు నొప్పి ఉన్నాయా?",
        "ml": "നിങ്ങൾക്ക് ചുമ, ജലദോഷം അല്ലെങ്കിൽ തൊണ്ടവേദന ഉണ്ടോ?",
        "kn": "ನಿಮಗೆ ಕೆಮ್ಮು, ಶೀತ ಅಥವಾ ಗಂಟಲು ನೋವು ಇದೆಯೇ?",
        "bn": "আপনার কি কাশি, সর্দি বা গলা ব্যথা আছে?",
        "mr": "तुम्हाला खोकला, सर्दी किंवा घसा दुखणे आहे का?",
    },
    "nausea_vomiting": {
        "en": "Do you have nausea, vomiting, stomach pain, or diarrhoea?",
        "ta": "குமட்டல், வாந்தி, வயிற்று வலி அல்லது வயிற்றுப்போக்கு உள்ளதா?",
        "hi": "क्या आपको मतली, उल्टी, पेट दर्द या दस्त हो रहे हैं?",
        "te": "మీకు వికారం, వాంతులు, కడుపు నొప్పి లేదా విరేచనాలు ఉన్నాయా?",
        "ml": "നിങ്ങൾക്ക് ഓക്കാനം, ഛർദ്ദി, വയറുവേദന അല്ലെങ്കിൽ വയറിളക്കം ഉണ്ടോ?",
        "kn": "ನಿಮಗೆ ವಾಕರಿಕೆ, ವಾಂತಿ, ಹೊಟ್ಟೆ ನೋವು ಅಥವಾ ಭೇದಿ ಇದೆಯೇ?",
        "bn": "আপনার কি বমি ভাব, বমি, পেট ব্যথা বা ডায়রিয়া হচ্ছে?",
        "mr": "तुम्हाला मळमळ, उलटी, पोटदुखी किंवा जुलाब होत आहेत का?",
    },
    "temperature": {
        "en": "Have you measured your body temperature, and are you having any trouble breathing?",
        "ta": "உடல் வெப்பநிலையை அளந்தீர்களா? மூச்சு விடுவதில் சிரமம் ஏதேனும் உள்ளதா?",
        "hi": "क्या आपने तापमान मापा है, और क्या आपको सांस लेने में कोई कठिनाई है?",
        "te": "మీరు ఉష్ణోగ్రత కొలిచారా? శ్వాస తీసుకోవడంలో ఏదైనా ఇబ్బంది ఉందా?",
        "ml": "നിങ്ങൾ പനി അളന്നിട്ടുണ്ടോ? ശ്വാസം മുട്ടൽ അനുഭവപ്പെടുന്നുണ്ടോ?",
        "kn": "ನೀವು ದೇಹದ ಉಷ್ಣತೆಯನ್ನು ಅಳೆದಿದ್ದೀರಾ? ಉಸಿರಾಡಲು ತೊಂದರೆ ಇದೆಯೇ?",
        "bn": "আপনি কি শরীরের তাপমাত্রা মেপেছেন? শ্বাস নিতে কোনো কষ্ট হচ্ছে কি?",
        "mr": "तुम्ही तापमान मोजले आहे का? श्वास घेण्यास काही त्रास होतोय का?",
    },
    "dehydration_signs": {
        "en": "Are you able to keep fluids down, and have you noticed very dry mouth or reduced urination?",
        "ta": "தண்ணீர்/ORS குடிக்க முடிகிறதா? வாய் வறட்சி அல்லது சிறுநீர் குறைவாக உள்ளதா?",
        "hi": "क्या आप पानी/ओआरएस पी पा रहे हैं? क्या मुंह बहुत सूख रहा है या पेशाब कम हो रहा है?",
        "te": "మీరు నీళ్లు/ఓఆర్‌ఎస్ తాగగలుగుతున్నారా? నోరు ఎండిపోవడం లేదా మూత్రం తగ్గడం గమనించారా?",
        "ml": "വെള്ളം/ഒആർഎസ് കുടിക്കാൻ കഴിയുന്നുണ്ടോ? വായ് വരൾച്ചയോ മൂത്രം കുറയുന്നതോ ഉണ്ടോ?",
        "kn": "ನೀರು/ಒಆರ್‌ಎಸ್ ಕುಡಿಯಲು ಸಾಧ್ಯವಾಗುತ್ತಿದೆಯೇ? ಬಾಯಿ ಒಣಗುವುದು ಅಥವಾ ಮೂತ್ರ ಕಡಿಮೆಯಾಗುವುದು ಇದೆಯೇ?",
        "bn": "আপনি কি পানি/ওআরএস খেতে পারছেন? মুখ খুব শুকনো বা প্রস্রাব কম হচ্ছে কি?",
        "mr": "तुम्ही पाणी/ओआरएस पिऊ शकत आहात का? तोंड कोरडे पडणे किंवा लघवी कमी होणे जाणवते का?",
    },
    "night_sweats_weight_loss": {
        "en": "Along with the cough, have you had night sweats, weight loss, or low evening fever?",
        "ta": "இருமலுடன் இரவு வியர்வை, எடை குறைவு அல்லது மாலைநேர காய்ச்சல் உள்ளதா?",
        "hi": "खांसी के साथ क्या रात में पसीना, वजन कम होना या हल्का बुखार भी है?",
        "te": "దగ్గుతో పాటు రాత్రి చెమటలు, బరువు తగ్గడం లేదా జ్వరం ఉన్నాయా?",
        "ml": "ചുമയ്‌ക്കൊപ്പം രാത്രി വിയർപ്പ്, ഭാരം കുറയൽ അല്ലെങ്കിൽ പനി ഉണ്ടോ?",
        "kn": "ಕೆಮ್ಮಿನೊಂದಿಗೆ ರಾತ್ರಿ ಬೆವರು, ತೂಕ ಇಳಿಕೆ ಅಥವಾ ಜ್ವರವಿದೆಯೇ?",
        "bn": "কাশির সাথে রাতে ঘাম, ওজন কমে যাওয়া বা জ্বর আছে কি?",
        "mr": "खोकल्यासोबत रात्री घाम, वजन कमी होणे किंवा ताप आहे का?",
    },
    "rash": {
        "en": "Are there any skin rashes or itchy fluid-filled blisters?",
        "ta": "தோலில் தடிப்புகள் அல்லது அரிப்புடன் கூடிய கொப்புளங்கள் உள்ளனவா?",
        "hi": "क्या त्वचा पर कोई चकत्ते या खुजली वाले छाले हैं?",
        "te": "చర్మంపై దద్దుర్లు లేదా దురదతో కూడిన బొబ్బలు ఉన్నాయా?",
        "ml": "തൊലിപ്പുറത്ത് തടിപ്പുകളോ ചൊറിച്ചിലുള്ള കുമിളകളോ ഉണ്ടോ?",
        "kn": "ಚರ್ಮದ ಮೇಲೆ ದದ್ದುಗಳು ಅಥವಾ ತುರಿಕೆಯ ಗುಳ್ಳೆಗಳಿವೆಯೇ?",
        "bn": "ত্বকে কোনো র‍্যাশ বা চুলকানিযুক্ত ফোস্কা আছে কি?",
        "mr": "त्वचेवर पुरळ किंवा खाज येणारे फोड आहेत का?",
    },
    "age_group": {
        "en": "Who is experiencing these symptoms (infant/child, adult, pregnant woman, or older adult)?",
        "ta": "இந்த அறிகுறிகள் யாருக்கு (குழந்தை, பெரியவர், கர்ப்பிணி, முதியவர்)?",
        "hi": "ये लक्षण किसे हैं (बच्चा, वयस्क, गर्भवती महिला, या बुजुर्ग)?",
        "te": "ఈ లక్షణాలు ఎవరికి ఉన్నాయి (పిల్లలు, పెద్దలు, గర్భిణీ స్త్రీ లేదా వృద్ధులు)?",
        "ml": "ആർക്കാണ് ഈ ലക്ഷണങ്ങൾ (കുട്ടി, മുതിർന്നവർ, ഗർഭിണി, വയോധികർ)?",
        "kn": "ಈ ಲಕ್ಷಣಗಳು ಯಾರಿಗೆ ಇವೆ (ಮಗು, ವಯಸ್ಕ, ಗರ್ಭಿಣಿ ಅಥವಾ ವೃದ್ಧರು)?",
        "bn": "এই লক্ষণগুলো কার হচ্ছে (শিশু, প্রাপ্তবয়স্ক, গর্ভবতী বা বয়স্ক)?",
        "mr": "ही लक्षणे कोणाला आहेत (लहान मूल, प्रौढ, गर्भवती किंवा ज्येष्ठ नागरिक)?",
    },
    "joint_pain": {
        "en": "Do you also have severe joint pain or swelling in your hands or feet?",
        "ta": "கைகள் அல்லது கால்களில் கடுமையான மூட்டு வலி அல்லது வீக்கம் உள்ளதா?",
        "hi": "क्या आपके हाथों या पैरों में तेज़ जोड़ों का दर्द या सूजन भी है?",
        "te": "చేతులు లేదా కాళ్లలో తీవ్రమైన కీళ్ల నొప్పులు లేదా వాపు ఉందా?",
        "ml": "കൈകളിലോ കാലുകളിലോ കടുത്ത സന്ധി വേദനയോ വീക്കമോ ഉണ്ടോ?",
        "kn": "ಕೈ ಅಥವಾ ಕಾಲುಗಳಲ್ಲಿ ತೀವ್ರ ಕೀಲು ನೋವು ಅಥವಾ ಊತವಿದೆಯೇ?",
        "bn": "হাত বা পায়ে তীব্র গিঁটে ব্যথা বা ফোলাভাব আছে কি?",
        "mr": "हात किंवा पायांमध्ये तीव्र सांधेदुखी किंवा सूज आहे का?",
    },
}

# Negation markers (pre- & post-clause across all 8 languages + romanized)
_NEG_BEFORE_RE = re.compile(
    r"(?:\b(?:no|not|without|don'?t have|do not have|does not have|doesn'?t have|no signs of|free of|never)\b)\s*(?:\w+\s+){0,2}$",
    re.IGNORECASE,
)
_NEG_AFTER_RE = re.compile(
    r"^\s*(?:illa|illai|nahi|nahin|ledu|naahi|nei|இல்லை|नहीं|లేదు|ഇല്ല|ಇಲ್ಲ|নেই|না|नाही)(?=$|[\s.,!?;:\-\u200c\u200d])",
    re.IGNORECASE,
)

# Off-topic query filter (so cricket/math/coding get a polite redirect)
_OFF_TOPIC_RE = re.compile(
    r"\b(?:ipl|cricket|football|movie|film|song|actor|actress|code|python|javascript|html|css|"
    r"homework|recipe|biryani|stock market|bitcoin|weather|election|president|prime minister|"
    r"joke|poem|story|game|score|match|capital of)\b|"
    r"கிரிக்கெட்|சினிமா|பாடல்|क्रिकेट|फिल्म|క్రికెట్|സിനിമ|ಕ್ರಿಕೆಟ್|ক্রিকেট",
    re.IGNORECASE,
)
_MATH_RE = re.compile(r"^\s*(?:what is\s+)?[\d\s+\-*/().=^%]+\??\s*$", re.IGNORECASE)


def is_unrelated_query(text: str, present_symptoms: list[str], has_health_keyword: bool) -> bool:
    """Return True if query is clearly non-health/off-topic."""
    if present_symptoms or has_health_keyword:
        return False
    cleaned = (text or "").strip()
    if _MATH_RE.match(cleaned) and re.search(r"[+\-*/^%]", cleaned):
        return True
    return bool(_OFF_TOPIC_RE.search(cleaned))


def _is_term_present(text: str, term: str) -> tuple[bool, int, int]:
    """Return (found, start, end) respecting word boundaries for short Latin terms."""
    t_low = term.lower()
    if re.fullmatch(r"[a-z0-9\s\-']+", t_low):
        pattern = r"\b" + re.escape(t_low) + r"\b"
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            return True, m.start(), m.end()
        return False, -1, -1
    idx = text.lower().find(t_low)
    if idx != -1:
        return True, idx, idx + len(t_low)
    return False, -1, -1


def extract_symptoms(text: str) -> tuple[list[str], list[str]]:
    """Extract (present_symptom_ids, negated_symptom_ids) with fuzzy typo fallback."""
    cleaned = (text or "").strip()
    lowered = cleaned.lower()
    present: list[str] = []
    negated: list[str] = []

    for sid, meta in SYMPTOM_LEXICON.items():
        matched_neg = False
        matched_pos = False
        for term in meta["terms"]:
            found, start, end = _is_term_present(lowered, term)
            if not found:
                continue
            before = lowered[max(0, start - 32):start]
            after = lowered[end:end + 22]
            if _NEG_BEFORE_RE.search(before) or _NEG_AFTER_RE.search(after):
                matched_neg = True
            else:
                matched_pos = True
                break
        if matched_pos:
            present.append(sid)
        elif matched_neg:
            negated.append(sid)

    # Fuzzy typo pass for Latin words >= 5 chars not already caught
    if _LATIN_SYMPTOM_TOKENS:
        vocab = list(_LATIN_SYMPTOM_TOKENS.keys())
        for m in re.finditer(r"\b[a-z]{5,}\b", lowered):
            word = m.group(0)
            if word in _LATIN_SYMPTOM_TOKENS:
                continue
            close = difflib.get_close_matches(word, vocab, n=1, cutoff=0.84)
            if close:
                sid = _LATIN_SYMPTOM_TOKENS[close[0]]
                if sid not in present and sid not in negated:
                    before = lowered[max(0, m.start() - 32):m.start()]
                    after = lowered[m.end():m.end() + 22]
                    if _NEG_BEFORE_RE.search(before) or _NEG_AFTER_RE.search(after):
                        negated.append(sid)
                    else:
                        present.append(sid)

    return present, negated


def extract_metadata(text: str) -> dict[str, Any]:
    """Extract duration, measured temperature, severity, age group, history & risk factors."""
    low = (text or "").lower()
    out: dict[str, Any] = {
        "duration_text": "",
        "duration_days": None,
        "measured_temp": "",
        "severity": "unspecified",
        "age_group": "unspecified",
        "medical_history": [],
        "risk_factors": [],
    }

    # Duration (English + Romanized Indic + native day/week markers)
    dur_m = re.search(
        r"(\d+)\s*(day|days|naal|naala|din|dino|rojulu|roju|dina|divas|divasam|week|weeks|vaaram|hafta|month|months)\b|"
        r"(\d+)\s*(நாள்|நாட்கள்|நாட்களாக|दिन|दिनों|రోజులు|రోజులుగా|ദിവസം|ദിവസമായി|ದಿನ|ದಿನಗಳಿಂದ|দিন|दिवस)",
        low,
    )
    if dur_m:
        num = int(dur_m.group(1) or dur_m.group(3))
        unit = (dur_m.group(2) or dur_m.group(4) or "days").lower()
        mult = 30 if unit in {"month", "months"} else (7 if unit in {"week", "weeks", "vaaram", "hafta"} else 1)
        out["duration_days"] = min(3650, num * mult)
        out["duration_text"] = dur_m.group(0).strip()
    elif re.search(r"\b(today|since morning|yesterday|aaj|kal|netru|inniku)\b", low):
        out["duration_days"] = 1
        out["duration_text"] = "1 day (recent onset)"

    # Measured body temperature
    temp_m = re.search(r"\b(9[6-9]|10[0-8])(?:\.\d)?\s*°?\s*(f|fahrenheit)?\b|\b(3[5-9]|4[0-2])(?:\.\d)?\s*°?\s*(c|celsius)\b", low)
    if temp_m and (temp_m.group(2) or temp_m.group(4) or "temp" in low or "fever" in low or "deg" in low):
        out["measured_temp"] = temp_m.group(0).strip().upper()

    # Severity
    if re.search(r"\b(severe|extreme|unbearable|very high|very bad|intense|worsening|romba|bahut zyada|chala)\b|கடுமையான|तीव्र|तेज़|తీవ్రమైన|കടുത്ത|ತೀವ್ರ", low):
        out["severity"] = "severe"
    elif re.search(r"\b(moderate|medium|troublesome)\b", low):
        out["severity"] = "moderate"
    elif re.search(r"\b(mild|slight|little|light|konjam|thoda)\b", low):
        out["severity"] = "mild"

    # Age group
    if re.search(r"\b(newborn|infant|baby|\d+\s*month[s]?\s*old)\b|குழந்தை|नवजात|शिशु|పసిబిడ్డ|കുഞ്ഞ്|ಶಿಶು", low):
        out["age_group"] = "infant"
    elif re.search(r"\b(child|kid|toddler|son|daughter|[1-9]|1[0-2])\s*(year|yr|years|yrs)?\s*old\b|\b(child|toddler|kid)\b|பையன்|बच्चा|बच्ची|పిల్లవాడు|കുട്ടി|ಮಗು", low):
        out["age_group"] = "child"
    elif re.search(r"\b(pregnant|pregnancy|expecting|trimester)\b|கர்ப்பிணி|गर्भवती|గర్భిణీ|ഗർഭിണി|ಗರ್ಭಿಣಿ", low):
        out["age_group"] = "pregnant"
    elif re.search(r"\b(elderly|senior|old age|grandmother|grandfather|father|mother|[6-9]\d\s*(year|yr|years)?\s*old)\b|முதியவர்|बुजुर्ग|వృద్ధులు|വയോധികൻ|ವೃದ್ಧ", low):
        out["age_group"] = "elderly"
    elif re.search(r"\b(adult|i am \d{2})\b", low):
        out["age_group"] = "adult"

    # Voluntarily provided medical history / risk factors
    history_map = {
        "diabetes": r"\b(diabetic|i have diabetes|history of diabetes)\b",
        "hypertension": r"\b(hypertensive|history of high bp|i have high blood pressure|on bp tablets)\b",
        "asthma": r"\b(asthma|asthmatic)\b",
        "heart_condition": r"\b(heart disease|previous heart attack|cardiac history)\b",
        "immunocompromised": r"\b(hiv|cancer|chemo|immunocompromised|steroids)\b",
    }
    for label, pat in history_map.items():
        if re.search(pat, low):
            out["medical_history"].append(label)

    risk_map = {
        "mosquito_exposure": r"\b(mosquito|mosquitoes|stagnant water|monsoon|rainy|கொசு|मच्छर|దోమలు)\b",
        "unsafe_water_food": r"\b(street food|outside food|contaminated water|unboiled water|dirty water)\b",
        "sick_contact": r"\b(someone at home|close contact|colleague has|friend has|family member has)\b",
        "recent_travel": r"\b(travelled|traveled|returned from|visited)\b",
    }
    for label, pat in risk_map.items():
        if re.search(pat, low):
            out["risk_factors"].append(label)

    return out


def score_conditions_naive_bayes(
    present_symptoms: list[str],
    negated_symptoms: list[str],
    duration_days: int | None = None,
    age_group: str = "unspecified",
    severity: str = "unspecified",
) -> list[dict[str, Any]]:
    """Entropy-weighted Naive Bayes disease scorer with Laplace/Lidstone smoothing.

    log P(d | S+, S-) ∝ log P(d)
        + Σ_{s ∈ S+} w_s * log P(s | d)
        + Σ_{s ∈ S-} w_s * log (1 - P(s | d))
    where w_s = 0.20 + 0.80 * (1 - H(D | s) / log2(|D|)) is the normalized
    information-gain weight for symptom s.
    """
    if not present_symptoms:
        return []

    present_set = set(present_symptoms)
    negated_set = set(negated_symptoms) - present_set
    alpha = 0.08  # Laplace/Lidstone smoothing parameter
    raw_scores: dict[str, float] = {}
    match_details: dict[str, tuple[list[str], list[str]]] = {}

    for slug, prof in CONDITION_PROFILES.items():
        log_p = math.log(max(1e-6, float(prof["prior"])))
        sym_map: dict[str, float] = prof["symptoms"]
        matched: list[str] = []
        missing: list[str] = []

        for sid in present_set:
            w_s = ENTROPY_WEIGHTS.get(sid, 0.5)
            p_sd = float(sym_map.get(sid, 0.03))
            # Lidstone smoothing toward uniform binary likelihood
            p_smooth = (p_sd + alpha) / (1.0 + 2.0 * alpha)
            log_p += w_s * math.log(p_smooth)
            if sid in sym_map and p_sd >= 0.30:
                matched.append(SYMPTOM_LEXICON[sid]["label"])

        for sid in negated_set:
            w_s = ENTROPY_WEIGHTS.get(sid, 0.5)
            p_sd = float(sym_map.get(sid, 0.03))
            p_smooth = (p_sd + alpha) / (1.0 + 2.0 * alpha)
            # Ruling out a cardinal symptom (e.g. fever in dengue/malaria/typhoid) is strong negative evidence
            neg_w = max(w_s, 0.78) * 1.35 if p_sd >= 0.85 else w_s
            log_p += neg_w * math.log(max(1e-4, 1.0 - p_smooth))

        # Subtle duration prior adjustment (clinical epidemiology awareness)
        if duration_days is not None:
            if slug == "tuberculosis" and duration_days >= 14:
                log_p += 1.2
            elif slug == "typhoid" and 5 <= duration_days <= 21:
                log_p += 0.45
            elif slug == "dengue" and 2 <= duration_days <= 7:
                log_p += 0.30
            elif slug == "common_cold" and duration_days >= 14:
                log_p -= 0.70

        if not matched:
            continue

        # Identify high-value symptoms of this condition not yet discussed
        for cand_sid, p_val in sorted(sym_map.items(), key=lambda kv: -kv[1]):
            if p_val >= 0.45 and cand_sid not in present_set and cand_sid not in negated_set:
                missing.append(SYMPTOM_LEXICON[cand_sid]["label"])
            if len(missing) >= 3:
                break

        raw_scores[slug] = log_p
        match_details[slug] = (matched, missing)

    if not raw_scores:
        return []

    # Numerically stable softmax normalization over matched candidate conditions
    max_log = max(raw_scores.values())
    exps = {k: math.exp(v - max_log) for k, v in raw_scores.items()}
    total_exp = sum(exps.values()) or 1.0

    ranked = sorted(raw_scores.keys(), key=lambda k: -exps[k])[:4]
    results: list[dict[str, Any]] = []
    for slug in ranked:
        prof = CONDITION_PROFILES[slug]
        matched, missing = match_details[slug]
        urgency = prof["urgency"]
        if severity == "severe" or age_group in {"infant", "pregnant", "elderly"}:
            if urgency == "routine":
                urgency = "prompt"
            elif urgency == "prompt" and (severity == "severe" or age_group == "infant"):
                urgency = "urgent"
        if duration_days is not None and duration_days >= 3 and slug in {"dengue", "malaria", "typhoid"}:
            urgency = "prompt" if urgency == "routine" else urgency
        results.append(
            {
                "slug": slug,
                "name": prof["name"],
                "score": round(exps[slug] / total_exp, 3),
                "matching_symptoms": matched,
                "missing_symptoms": missing,
                "rationale": prof["rationale"],
                "urgency_level": urgency,
            }
        )
    return results


def recommend_specialists(
    present_symptoms: list[str],
    conditions: list[dict[str, Any]],
    age_group: str = "unspecified",
    medical_history: list[str] | None = None,
) -> list[dict[str, str]]:
    """Recommend appropriate medical specialist categories (zero fabricated doctors)."""
    sym_set = set(present_symptoms)
    recs: dict[str, dict[str, str]] = {}

    if age_group in {"infant", "child"}:
        recs["Paediatrician"] = {
            "specialist": "Paediatrician",
            "reason": "Children and infants require age-appropriate clinical assessment, weight-based hydration planning, and growth-safe care.",
            "when_to_consult": "Promptly for persistent fever, diarrhoea, rash, poor feeding, or unusual sleepiness.",
            "urgency_level": "prompt",
        }

    if age_group == "pregnant":
        recs["Gynaecologist / Obstetrician"] = {
            "specialist": "Gynaecologist / Obstetrician",
            "reason": "Fever, infections, or blood pressure changes during pregnancy require specialized maternal-fetal evaluation.",
            "when_to_consult": "Arrange medical evaluation promptly whenever new symptoms appear during pregnancy.",
            "urgency_level": "prompt",
        }

    for cond in conditions[:2]:
        prof = CONDITION_PROFILES.get(cond["slug"])
        if not prof:
            continue
        sp = prof["specialist"]
        if sp not in recs:
            when_txt = (
                "Seek urgent same-day hospital evaluation."
                if cond["urgency_level"] == "urgent"
                else ("Arrange a doctor visit promptly (within 24 hours if fever persists)." if cond["urgency_level"] == "prompt" else "Schedule a routine clinic consultation if symptoms continue or worsen.")
            )
            recs[sp] = {
                "specialist": sp,
                "reason": f"Relevant for preliminary assessment of {cond['name']} and related symptoms.",
                "when_to_consult": when_txt,
                "urgency_level": cond["urgency_level"],
            }

    for trigger_syms, sp_name, reason in SPECIALIST_DIRECTORY:
        if sym_set & trigger_syms and sp_name not in recs:
            recs[sp_name] = {
                "specialist": sp_name,
                "reason": reason,
                "when_to_consult": "Consult if symptoms persist, recur, or interfere with daily activities.",
                "urgency_level": "routine",
            }

    if not recs:
        recs["General Physician"] = {
            "specialist": "General Physician",
            "reason": "Ideal first point of care for fever, infections, general symptoms, and coordinating appropriate tests or referrals.",
            "when_to_consult": "If symptoms last more than 2–3 days, worsen, or cause concern.",
            "urgency_level": "routine",
        }

    return list(recs.values())[:3]


def recommend_tests(
    present_symptoms: list[str],
    conditions: list[dict[str, Any]],
    duration_days: int | None = None,
) -> list[dict[str, Any]]:
    """Suggest relevant diagnostic tests for discussion with a doctor (never orders/prescribes)."""
    selected: list[str] = []
    seen: set[str] = set()

    for cond in conditions[:3]:
        prof = CONDITION_PROFILES.get(cond["slug"])
        if not prof:
            continue
        for tkey in prof.get("tests", []):
            # Skip TB sputum test unless cough >= 10 days or night sweats/weight loss
            if tkey == "sputum_tb" and (duration_days is None or duration_days < 10) and "night_sweats_weight_loss" not in present_symptoms:
                continue
            if tkey not in seen and tkey in TEST_CATALOG:
                seen.add(tkey)
                selected.append(tkey)
            if len(selected) >= 4:
                break
        if len(selected) >= 4:
            break

    if "fever" in present_symptoms and "cbc" not in seen:
        selected.insert(0, "cbc")
    if "thirst_frequent_urine" in present_symptoms:
        for k in ("fbs", "hba1c"):
            if k not in seen:
                selected.append(k)
    if "neck_weight_fatigue" in present_symptoms:
        for k in ("tsh", "free_t4"):
            if k not in seen:
                selected.append(k)
    if "painful_urination" in present_symptoms and "urine_rm" not in seen:
        selected.append("urine_rm")

    return [TEST_CATALOG[k] for k in selected[:4] if k in TEST_CATALOG]


def select_progressive_followups(
    state: dict[str, Any],
    conditions: list[dict[str, Any]],
    language: str = "en",
    max_questions: int = 2,
) -> tuple[list[str], list[str]]:
    """Pick 1-2 highest-value unasked follow-up questions to progress consultation naturally."""
    lang = language if language in FOLLOWUP_QUESTIONS["duration"] else "en"
    present = set(state.get("primary_symptoms", []) + state.get("secondary_symptoms", []))
    negated = set(state.get("negated_symptoms", []))
    asked = set(state.get("followups_asked", []))
    known_syms = present | negated

    candidates: list[str] = []
    if not state.get("duration_text") and "duration" not in asked:
        candidates.append("duration")

    if "fever" in present:
        for key in ("headache", "chills", "eye_pain", "nausea_vomiting", "cough", "temperature"):
            if key not in asked and key not in known_syms:
                candidates.append(key)
    elif "watery_diarrhea" in present or "nausea_vomiting" in present:
        for key in ("dehydration_signs", "fever", "age_group"):
            if key not in asked and key not in known_syms:
                candidates.append(key)
    elif "cough" in present:
        for key in ("night_sweats_weight_loss", "fever", "age_group"):
            if key not in asked and key not in known_syms:
                candidates.append(key)
    else:
        for cond in conditions[:2]:
            for key in CONDITION_PROFILES.get(cond["slug"], {}).get("key_followups", []):
                if key not in asked and key not in known_syms and key in FOLLOWUP_QUESTIONS:
                    candidates.append(key)
        if state.get("age_group") in (None, "", "unspecified") and "age_group" not in asked:
            candidates.append("age_group")

    chosen_keys: list[str] = []
    for k in candidates:
        if k in FOLLOWUP_QUESTIONS and k not in chosen_keys:
            chosen_keys.append(k)
        if len(chosen_keys) >= max_questions:
            break

    questions = [FOLLOWUP_QUESTIONS[k][lang] for k in chosen_keys]
    return chosen_keys, questions


def merge_and_analyze_consultation(
    message: str,
    previous_state: dict[str, Any] | None,
    language: str = "en",
) -> dict[str, Any]:
    """Merge new message signals into persistent consultation state and run Naive Bayes analysis."""
    state: dict[str, Any] = {
        "primary_symptoms": list((previous_state or {}).get("primary_symptoms") or []),
        "secondary_symptoms": list((previous_state or {}).get("secondary_symptoms") or []),
        "negated_symptoms": list((previous_state or {}).get("negated_symptoms") or []),
        "duration_text": (previous_state or {}).get("duration_text") or "",
        "duration_days": (previous_state or {}).get("duration_days"),
        "severity": (previous_state or {}).get("severity") or "unspecified",
        "age_group": (previous_state or {}).get("age_group") or "unspecified",
        "medical_history": list((previous_state or {}).get("medical_history") or []),
        "risk_factors": list((previous_state or {}).get("risk_factors") or []),
        "followups_asked": list((previous_state or {}).get("followups_asked") or []),
        "measured_temp": (previous_state or {}).get("measured_temp") or "",
    }

    new_present, new_negated = extract_symptoms(message)
    meta = extract_metadata(message)

    # Track whether this message carries new symptom/clinical info
    has_new_clinical_signal = bool(
        new_present
        or new_negated
        or meta["duration_text"]
        or meta["measured_temp"]
        or meta["severity"] != "unspecified"
        or meta["age_group"] != "unspecified"
        or meta["medical_history"]
        or meta["risk_factors"]
    )

    for sid in new_present:
        if sid in state["negated_symptoms"]:
            state["negated_symptoms"].remove(sid)
        if sid not in state["primary_symptoms"] and sid not in state["secondary_symptoms"]:
            if len(state["primary_symptoms"]) < 2:
                state["primary_symptoms"].append(sid)
            else:
                state["secondary_symptoms"].append(sid)

    for sid in new_negated:
        if sid in state["primary_symptoms"]:
            state["primary_symptoms"].remove(sid)
        if sid in state["secondary_symptoms"]:
            state["secondary_symptoms"].remove(sid)
        if sid not in state["negated_symptoms"]:
            state["negated_symptoms"].append(sid)

    if meta["duration_text"]:
        state["duration_text"] = meta["duration_text"]
        state["duration_days"] = meta["duration_days"]
    if meta["measured_temp"]:
        state["measured_temp"] = meta["measured_temp"]
    if meta["severity"] != "unspecified":
        state["severity"] = meta["severity"]
    if meta["age_group"] != "unspecified":
        state["age_group"] = meta["age_group"]
    for item in meta["medical_history"]:
        if item not in state["medical_history"]:
            state["medical_history"].append(item)
    for item in meta["risk_factors"]:
        if item not in state["risk_factors"]:
            state["risk_factors"].append(item)

    all_present = state["primary_symptoms"] + state["secondary_symptoms"]
    conditions = score_conditions_naive_bayes(
        present_symptoms=all_present,
        negated_symptoms=state["negated_symptoms"],
        duration_days=state["duration_days"],
        age_group=state["age_group"],
        severity=state["severity"],
    )

    # Decide stage: gathering (ask 1-2 progressive Qs) vs assessment (rich possibilities + specialist + tests)
    enough_info = (
        len(all_present) >= 3
        or (len(all_present) >= 2 and state["duration_days"] is not None)
        or (len(all_present) >= 1 and len(state["followups_asked"]) >= 3)
        or state["severity"] == "severe"
    )
    stage = "assessment" if (all_present and enough_info) else ("gathering" if all_present else "info")

    asked_keys, followup_questions = ([], [])
    if all_present and not enough_info:
        asked_keys, followup_questions = select_progressive_followups(state, conditions, language=language, max_questions=2)
    elif all_present and enough_info and len(state["followups_asked"]) < 4:
        # Offer at most 1 final clarifying question when posterior is uncertain
        if len(conditions) >= 2 and (conditions[0]["score"] - conditions[1]["score"]) < 0.25:
            asked_keys, followup_questions = select_progressive_followups(state, conditions, language=language, max_questions=1)

    for k in asked_keys:
        if k not in state["followups_asked"]:
            state["followups_asked"].append(k)

    urgency = "routine"
    if any(c["urgency_level"] == "urgent" for c in conditions[:2]) or state["severity"] == "severe":
        urgency = "urgent"
    elif any(c["urgency_level"] == "prompt" for c in conditions[:2]) or (state["duration_days"] and state["duration_days"] >= 3):
        urgency = "prompt"

    asks_specialist = bool(re.search(r"\b(which doctor|what doctor|specialist|who should i consult|whom to consult|consult)\b", message, re.IGNORECASE))
    asks_tests = bool(re.search(r"\b(which test|what test|medical test|lab test|blood test|scan|investigation)\b", message, re.IGNORECASE))

    specialists = (
        recommend_specialists(all_present, conditions, state["age_group"], state["medical_history"])
        if ((all_present and enough_info) or asks_specialist)
        else []
    )
    tests = (
        recommend_tests(all_present, conditions, state["duration_days"])
        if ((all_present and enough_info) or asks_tests)
        else []
    )

    # Human-readable labels for frontend cards
    return {
        "active": bool(all_present),
        "has_new_clinical_signal": has_new_clinical_signal,
        "new_present_ids": new_present,
        "new_negated_ids": new_negated,
        "stage": stage,
        "urgency_level": urgency,
        "state": state,
        "display": {
            "primary_symptoms": [SYMPTOM_LEXICON[s]["label"] for s in state["primary_symptoms"] if s in SYMPTOM_LEXICON],
            "secondary_symptoms": [SYMPTOM_LEXICON[s]["label"] for s in state["secondary_symptoms"] if s in SYMPTOM_LEXICON],
            "negated_symptoms": [SYMPTOM_LEXICON[s]["label"] for s in state["negated_symptoms"] if s in SYMPTOM_LEXICON],
            "duration_text": state["duration_text"],
            "measured_temp": state["measured_temp"],
            "severity": state["severity"],
            "age_group": state["age_group"],
            "medical_history": state["medical_history"],
            "risk_factors": state["risk_factors"],
            "stage": stage,
            "urgency_level": urgency,
        },
        "follow_up_questions": followup_questions,
        "possible_conditions": conditions,
        "doctor_recommendations": specialists,
        "recommended_tests": tests,
        "show_hospitals": bool(all_present and (enough_info or urgency in {"prompt", "urgent"})),
        "entropy_top_weights": {
            SYMPTOM_LEXICON[s]["label"]: ENTROPY_WEIGHTS[s]
            for s in all_present[:5]
            if s in ENTROPY_WEIGHTS
        },
    }


def format_consultation_text_reply(analysis: dict[str, Any], language: str = "en") -> str:
    """Build a compassionate, structured local fallback reply matching the user's language."""
    disp = analysis["display"]
    stage = analysis["stage"]
    followups = analysis["follow_up_questions"]
    conds = analysis["possible_conditions"]
    specs = analysis["doctor_recommendations"]
    tests = analysis["recommended_tests"]

    intro_map = {
        "en": "I'm sorry you're not feeling well. Let's understand your symptoms better.",
        "ta": "உங்கள் உடல்நிலை சரியில்லாமல் இருப்பதற்கு வருந்துகிறேன். உங்கள் அறிகுறிகளை நன்றாகப் புரிந்துகொள்ளலாம்.",
        "hi": "मुझे खेद है कि आपकी तबीयत ठीक नहीं है। आइए आपके लक्षणों को बेहतर तरीके से समझें।",
        "te": "మీకు ఆరోగ్యం బాగోలేనందుకు చింతిస్తున్నాను. మీ లక్షణాలను మరింత బాగా అర్థం చేసుకుందాం.",
        "ml": "നിങ്ങൾക്ക് സുഖമില്ലാത്തതിൽ വിഷമമുണ്ട്. നിങ്ങളുടെ ലക്ഷണങ്ങൾ നമുക്ക് കൂടുതൽ വ്യക്തമായി മനസ്സിലാക്കാം.",
        "kn": "ನಿಮ್ಮ ಆರೋಗ್ಯ ಸರಿ ಇಲ್ಲದಿರುವುದಕ್ಕೆ ವಿಷಾದವಿದೆ. ನಿಮ್ಮ ಲಕ್ಷಣಗಳನ್ನು ಚೆನ್ನಾಗಿ ಅರ್ಥಮಾಡಿಕೊಳ್ಳೋಣ.",
        "bn": "আপনার শরীর ভালো নেই শুনে দুঃখিত। চলুন আপনার লক্ষণগুলো আরও ভালোভাবে বুঝে নিই।",
        "mr": "तुमची तब्येत बरी नाही याबद्दल मला वाईट वाटते. चला तुमची लक्षणे अधिक चांगल्या प्रकारे समजून घेऊया.",
    }
    lines: list[str] = []
    if stage == "gathering":
        lines.append(intro_map.get(language, intro_map["en"]))
        noted = disp["primary_symptoms"] + disp["secondary_symptoms"]
        if noted:
            lines.append(f"**Noted so far:** {', '.join(noted)}" + (f" ({disp['duration_text']})" if disp["duration_text"] else ""))
        if disp["negated_symptoms"]:
            lines.append(f"**Ruled out by you:** No {', '.join(disp['negated_symptoms'])}")
        if specs:
            lines.append("**Recommended Specialist:** " + "; ".join(f"**{s['specialist']}** ({s['reason']})" for s in specs[:2]))
        if tests:
            lines.append("**Tests a Doctor May Consider:** " + ", ".join(f"**{t['test_name']}**" for t in tests[:3]))
        if followups:
            lines.append("**To narrow down possibilities safely:**")
            for idx, q in enumerate(followups, 1):
                lines.append(f"{idx}. {q}")
        if conds:
            top_names = ", ".join(c["name"] for c in conds[:4])
            lines.append(f"\n*Preliminary possibilities to explore further (not a diagnosis):* {top_names}.")
        return "\n".join(lines)

    # Assessment stage
    summary_parts = disp["primary_symptoms"] + disp["secondary_symptoms"]
    lines.append(
        f"Based on the symptoms you shared (**{', '.join(summary_parts)}**"
        + (f", duration: **{disp['duration_text']}**" if disp["duration_text"] else "")
        + "), several conditions can cause a similar pattern. These are **preliminary possibilities only — not a confirmed diagnosis**."
    )
    if disp["negated_symptoms"]:
        lines.append(f"*Noted absent:* {', '.join(disp['negated_symptoms'])}.")

    if conds:
        lines.append("\n**Possible Conditions to Discuss with a Doctor:**")
        for c in conds[:3]:
            lines.append(f"- **{c['name']}** — {c['rationale']} *(Matched: {', '.join(c['matching_symptoms'])})*")

    if specs:
        lines.append("\n**Recommended Specialist:**")
        for s in specs[:2]:
            lines.append(f"- **{s['specialist']}** — {s['when_to_consult']}")

    if tests:
        lines.append("\n**Tests a Doctor May Consider (after evaluation):**")
        for t in tests[:3]:
            lines.append(f"- **{t['test_name']}** — {t['what_it_checks']}")

    if followups:
        lines.append(f"\n**One quick follow-up:** {followups[0]}")

    lines.append(
        "\n**Watch for Warning Signs:** Call **112** or **108** immediately if chest pain, difficulty breathing, "
        "severe bleeding, persistent vomiting, confusion, or fainting develops."
    )
    return "\n".join(lines)
