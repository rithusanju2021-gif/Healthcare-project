"""Complete 8-language metadata, medical terminology glossary & localized safety/error strings.

Exact 8 languages:
en (English), ta (Tamil), hi (Hindi), te (Telugu), kn (Kannada), ml (Malayalam), ar (Arabic), fr (French).
"""

from __future__ import annotations

LANGUAGES: list[dict[str, str]] = [
    {"code": "en", "name": "English", "native_name": "English", "speech_code": "en-IN"},
    {"code": "ta", "name": "Tamil", "native_name": "தமிழ்", "speech_code": "ta-IN"},
    {"code": "hi", "name": "Hindi", "native_name": "हिन्दी", "speech_code": "hi-IN"},
    {"code": "te", "name": "Telugu", "native_name": "తెలుగు", "speech_code": "te-IN"},
    {"code": "kn", "name": "Kannada", "native_name": "ಕನ್ನಡ", "speech_code": "kn-IN"},
    {"code": "ml", "name": "Malayalam", "native_name": "മലയാളം", "speech_code": "ml-IN"},
    {"code": "ar", "name": "Arabic", "native_name": "العربية", "speech_code": "ar-SA"},
    {"code": "fr", "name": "French", "native_name": "Français", "speech_code": "fr-FR"},
]

LANGUAGE_CODES = {l["code"] for l in LANGUAGES}

MEDICAL_GLOSSARY: dict[str, dict[str, str]] = {
    "en": {"fever": "Fever", "headache": "Headache", "emergency": "Emergency", "hospital": "Hospital", "appointment": "Appointment", "doctor": "Doctor", "report": "Medical Report"},
    "ta": {"fever": "காய்ச்சல்", "headache": "தலைவலி", "emergency": "அவசர சிகிச்சை", "hospital": "மருத்துவமனை", "appointment": "முன்பதிவு", "doctor": "மருத்துவர்", "report": "மருத்துவ அறிக்கை"},
    "hi": {"fever": "बुखार", "headache": "सिरदर्द", "emergency": "आपातकाल", "hospital": "अस्पताल", "appointment": "अपॉइंटमेंट", "doctor": "डॉक्टर", "report": "मेडिकल रिपोर्ट"},
    "te": {"fever": "జ్వరం", "headache": "తలనొప్పి", "emergency": "అత్యవసరం", "hospital": "ఆసుపత్రి", "appointment": "అపాయింట్‌మెంట్", "doctor": "వైద్యుడు", "report": "వైద్య నివేదిక"},
    "kn": {"fever": "ಜ್ವರ", "headache": "ತಲೆನೋವು", "emergency": "ತುರ್ತು", "hospital": "ಆಸ್ಪತ್ರೆ", "appointment": "ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್", "doctor": "ವೈದ್ಯರು", "report": "ವೈದ್ಯಕೀಯ ವರದಿ"},
    "ml": {"fever": "പനി", "headache": "തലവേദന", "emergency": "അടിയന്തരാവസ്ഥ", "hospital": "ആശുപത്രി", "appointment": "അപ്പോയിന്റ്മെന്റ്", "doctor": "ഡോക്ടർ", "report": "മെഡിക്കൽ റിപ്പോർട്ട്"},
    "ar": {"fever": "حمى", "headache": "صداع", "emergency": "طوارئ", "hospital": "مستشفى", "appointment": "موعد", "doctor": "طبيب", "report": "تقرير طبي"},
    "fr": {"fever": "Fièvre", "headache": "Maux de tête", "emergency": "Urgence", "hospital": "Hôpital", "appointment": "Rendez-vous", "doctor": "Médecin", "report": "Rapport médical"},
}

REPORT_DISCLAIMER = {
    "en": "AI report interpretation is for educational understanding only and does not replace review by a qualified doctor.",
    "ta": "AI அறிக்கை விளக்கம் கல்விப் புரிதலுக்காக மட்டுமே; தகுதியான மருத்துவரின் ஆலோசனைக்கு மாற்று அல்ல.",
    "hi": "AI रिपोर्ट व्याख्या केवल शैक्षिक समझ के लिए है और योग्य डॉक्टर की समीक्षा का स्थान नहीं लेती।",
    "te": "AI నివేదిక వివరణ అవగాహన కోసం మాత్రమే; అర్హత కలిగిన వైద్యుడి పరిశీలనకు ప్రత్యామ్నాయం కాదు.",
    "kn": "AI ವರದಿ ವಿವರಣೆ ಶೈಕ್ಷಣಿಕ ತಿಳುವಳಿಕೆಗಾಗಿ ಮಾತ್ರ; ಅರ್ಹ ವೈದ್ಯರ ಪರಿಶೀಲನೆಗೆ ಪರ್ಯಾಯವಲ್ಲ.",
    "ml": "AI റിപ്പോർട്ട് വിശദീകരണം ബോധവൽക്കരണത്തിന് മാത്രമുള്ളതാണ്; യോഗ്യനായ ഡോക്ടറുടെ പരിശോധനയ്ക്ക് പകരമല്ല.",
    "ar": "تفسير التقرير بالذكاء الاصطناعي هو للفهم التثقيفي فقط ولا يغني عن مراجعة طبيب مؤهل.",
    "fr": "L'interprétation IA du rapport est à titre éducatif uniquement et ne remplace pas l'avis d'un médecin qualifié.",
}

VALIDATION_ERRORS = {
    "en": {"empty_msg": "Please enter a health question.", "invalid_lang": "Unsupported language code.", "slot_taken": "This appointment slot has already been booked."},
    "ta": {"empty_msg": "தயவுசெய்து உங்கள் சுகாதாரக் கேள்வியை எழுதுங்கள்.", "invalid_lang": "ஆதரிக்கப்படாத மொழி குறியீடு.", "slot_taken": "இந்த நேரம் ஏற்கனவே முன்பதிவு செய்யப்பட்டுள்ளது."},
    "hi": {"empty_msg": "कृपया अपना स्वास्थ्य प्रश्न लिखें।", "invalid_lang": "असमर्थित भाषा कोड।", "slot_taken": "यह अपॉइंटमेंट स्लॉट पहले ही बुक हो चुका है।"},
    "te": {"empty_msg": "దయచేసి మీ ఆరోగ్య ప్రశ్నను నమోదు చేయండి.", "invalid_lang": "మద్దతు లేని భాష కోడ్.", "slot_taken": "ఈ అపాయింట్‌మెంట్ స్లాట్ ఇప్పటికే బుక్ చేయబడింది."},
    "kn": {"empty_msg": "ದಯವಿಟ್ಟು ನಿಮ್ಮ ಆರೋಗ್ಯ ಪ್ರಶ್ನೆಯನ್ನು ನಮೂದಿಸಿ.", "invalid_lang": "ಬೆಂಬಲಿಸದ ಭಾಷಾ ಕೋಡ್.", "slot_taken": "ಈ ಸ್ಲಾಟ್ ಈಗಾಗಲೇ ಬುಕ್ ಆಗಿದೆ."},
    "ml": {"empty_msg": "ദയവായി നിങ്ങളുടെ ആരോഗ്യ ചോദ്യം നൽകുക.", "invalid_lang": "പിന്തുണയ്ക്കാത്ത ഭാഷാ കോഡ്.", "slot_taken": "ഈ സമയം ഇതിനകം ബുക്ക് ചെയ്തിരിക്കുന്നു."},
    "ar": {"empty_msg": "يرجى إدخال سؤالك الصحي.", "invalid_lang": "رمز اللغة غير مدعوم.", "slot_taken": "تم حجز هذا الموعد بالفعل."},
    "fr": {"empty_msg": "Veuillez saisir votre question de santé.", "invalid_lang": "Code de langue non pris en charge.", "slot_taken": "Ce créneau de rendez-vous est déjà réservé."},
}
