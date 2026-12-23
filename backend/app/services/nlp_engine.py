"""Local Python NLP engine using tokenization, keyword matching, TF-IDF, and cosine similarity."""

from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.extensions import db
from app.models import Disease, DiseaseTranslation, FAQ, HealthInfo

# Common English stopwords kept intentionally minimal so medical terms stay intact
ENGLISH_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "of", "in", "on", "at", "to", "for", "from", "by", "with", "about",
    "what", "which", "who", "whom", "whose", "where", "when", "why", "how",
    "can", "could", "should", "would", "do", "does", "did", "have", "has",
    "had", "my", "me", "i", "we", "you", "your", "our", "it", "its", "this",
    "that", "these", "those", "tell", "give", "know", "please", "explain",
    "and", "or", "but", "if", "so", "than", "very", "just", "some", "any",
    "are", "get", "gets", "got", "mean", "meaning",
}

INTENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "symptoms": (
        "symptom", "symptoms", "indication", "ariguri", "arigurigal", "lakshan", "lakshanalu",
        "lakshanagalu", "lakshanangal", "lakshane", "lokkhon",
        "அறிகுறி", "அறிகுறிகள்", "लक्षण", "లక్షణం", "లక్షణాలు", "ലക്ഷണം", "ലക്ഷണങ്ങൾ",
        "ಲಕ್ಷಣ", "ಲಕ್ಷಣಗಳು", "লক্ষণ", "लक्षणे",
    ),
    "prevention": (
        "prevent", "prevention", "avoid", "protect", "precaution", "precautions", "vaccine", "vaccination",
        "hygiene", "thaduppu", "nivarana", "nivarane", "bachav", "prathirodham", "protirodh", "upay",
        "தடுப்பு", "தடுக்க", "பாதுகாப்பு", "रोकथाम", "बचाव", "रोकें", "టీకా", "నివారణ", "പ്രതിരോധം",
        "തടയാം", "ನಿವಾರಣೆ", "ತಡೆಗಟ್ಟುವ", "প্রতিরোধ", "प्रतिबंध",
    ),
    "causes": (
        "cause", "causes", "spread", "spreads", "transmit", "transmitted", "transmission", "reason",
        "how do you get", "mosquito",
        "காரணம்", "பரவு", "कारण", "फैलता", "फैलती", "కారణం", "వ్యాప్తి", "കാരണം", "പകരുന്നത്",
        "ಕಾರಣ", "ಹರಡುತ್ತದೆ", "কারণ", "कारण",
    ),
    "warning_signs": (
        "warning", "warning signs", "danger", "dangerous", "emergency", "seek help", "when to see",
        "hospital", "doctor", "serious", "complication",
        "எச்சரிக்கை", "அபாயம்", "மருத்துவமனை", "चेतावनी", "गंभीर", "अस्पताल", "హెచ్చరిక",
        "ప్రమాద", "ആശുപത്രി", "മുന്നറിയിപ്പ്", "ಎಚ್ಚರಿಕೆ", "ಆಸ್ಪತ್ರೆ", "সতর্কতা", "इशारा",
    ),
}

GREETING_RE = re.compile(
    r"^\s*(hi|hello|hey|good morning|good afternoon|good evening|namaste|vanakkam|namaskaram|namaskara|nomoshkar|namaskar|help|"
    r"வணக்கம்|नमस्ते|నమస్కారం|നമസ്കാരം|ನമസ്കാരം|নমস্কার|नमस्कार)[\s!.,?]*$",
    re.IGNORECASE,
)

# Section labels in all 6 languages so local NLP answers are truly multilingual
SECTION_LABELS: dict[str, dict[str, str]] = {
    "en": {
        "about": "About {name}",
        "causes": "Causes & How It Spreads",
        "symptoms": "Common Symptoms of {name}",
        "prevention": "How to Prevent {name}",
        "warning": "Warning Signs — When to Seek Medical Help",
        "greeting": (
            "Hello! I am Arogya AI, your public health awareness assistant. "
            "You can ask me about diseases such as **Dengue, Malaria, Diabetes, Hypertension, "
            "Tuberculosis, Typhoid, Influenza, Cholera, Chickenpox, and Chikungunya** — "
            "including symptoms, prevention, causes, and warning signs."
        ),
        "unknown": (
            "I could not find a verified match for that specific question in my public health database. "
            "I currently have verified awareness information on **Dengue, Malaria, Diabetes, Hypertension, "
            "Tuberculosis, Typhoid, Influenza, Cholera, Chickenpox, and Chikungunya**, as well as general "
            "prevention topics like hand hygiene, safe drinking water, vaccination, and mosquito control.\n\n"
            "Please try rephrasing your question or consult a qualified healthcare professional."
        ),
        "not_translated_note": "Note: Live translation is not currently configured, so this verified response is shown in English.",
    },
    "ta": {
        "about": "{name} பற்றி",
        "causes": "காரணங்கள் மற்றும் பரவும் விதம்",
        "symptoms": "{name} — பொதுவான அறிகுறிகள்",
        "prevention": "{name} — தடுப்பு முறைகள்",
        "warning": "எச்சரிக்கை அறிகுறிகள் — எப்போது மருத்துவ உதவியை நாட வேண்டும்",
        "greeting": (
            "வணக்கம்! நான் ஆரோக்கிய AI, உங்கள் பொது சுகாதார விழிப்புணர்வு உதவியாளர். "
            "**டெங்கு, மலேரியா, நீரிழிவு, உயர் இரத்த அழுத்தம், காசநோய், டைபாய்டு, இன்ஃப்ளூயன்ஸா, "
            "காலரா, சின்னம்மை மற்றும் சிக்குன்குனியா** ஆகிய நோய்களின் அறிகுறிகள் மற்றும் தடுப்பு முறைகள் குறித்து என்னிடம் கேட்கலாம்."
        ),
        "unknown": (
            "உங்கள் கேள்விக்கு என் சுகாதாரத் தரவுத்தளத்தில் நம்பகமான பதில் கிடைக்கவில்லை. "
            "தற்போது **டெங்கு, மலேரியா, நீரிழிவு, உயர் இரத்த அழுத்தம், காசநோய், டைபாய்டு, இன்ஃப்ளூயன்ஸா, "
            "காலரா, சின்னம்மை, சிக்குன்குனியா** பற்றிய சரிபார்க்கப்பட்ட தகவல்கள் என்னிடம் உள்ளன. "
            "தயவுசெய்து கேள்வியை மாற்றி கேட்டுப்பாருங்கள் அல்லது தகுதியான மருத்துவரை அணுகவும்."
        ),
    },
    "hi": {
        "about": "{name} के बारे में",
        "causes": "कारण और यह कैसे फैलता है",
        "symptoms": "{name} के सामान्य लक्षण",
        "prevention": "{name} से बचाव के तरीके",
        "warning": "चेतावनी के संकेत — कब चिकित्सीय सहायता लें",
        "greeting": (
            "नमस्ते! मैं आरोग्य AI हूँ, आपका सार्वजनिक स्वास्थ्य जागरूकता सहायक। "
            "आप मुझसे **डेंगू, मलेरिया, मधुमेह, उच्च रक्तचाप, तपेदिक (टीबी), टाइफाइड, इन्फ्लूएंजा, "
            "हैजा, चिकनपॉक्स और चिकनगुनिया** के लक्षण, रोकथाम और कारणों के बारे में पूछ सकते हैं।"
        ),
        "unknown": (
            "मुझे इस विशेष प्रश्न के लिए अपने स्वास्थ्य डेटाबेस में सत्यापित जानकारी नहीं मिली। "
            "मेरे पास अभी **डेंगू, मलेरिया, मधुमेह, उच्च रक्तचाप, टीबी, टाइफाइड, इन्फ्लूएंजा, हैजा, चिकनपॉक्स और चिकनगुनिया** "
            "की सत्यापित जानकारी उपलब्ध है। कृपया अपना प्रश्न थोड़ा अलग ढंग से पूछें या योग्य डॉक्टर से परामर्श करें।"
        ),
    },
    "te": {
        "about": "{name} గురించి",
        "causes": "కారణాలు మరియు వ్యాప్తి విధానం",
        "symptoms": "{name} సాధారణ లక్షణాలు",
        "prevention": "{name} నివారణ పద్ధతులు",
        "warning": "హెచ్చరిక సంకేతాలు — ఎప్పుడు వైద్య సహాయం తీసుకోవాలి",
        "greeting": (
            "నమస్కారం! నేను ఆరోగ్య AI, మీ ప్రజారోగ్య అవగాహన సహాయకుడిని. "
            "**డెంగ్యూ, మలేరియా, మధుమేహం, అధిక రక్తపోటు, క్షయవ్యాధి (TB), టైఫాయిడ్, ఇన్‌ఫ్లుయెంజా, "
            "కలరా, చికెన్‌పాక్స్ మరియు చికున్‌గున్యా** లక్షణాలు మరియు నివారణ గురించి నన్ను అడగవచ్చు."
        ),
        "unknown": (
            "ఈ ప్రశ్నకు నా ఆరోగ్య డేటాబేస్‌లో ధృవీకరించబడిన సమాచారం కనుగొనబడలేదు. "
            "ప్రస్తుతం **డెంగ్యూ, మలేరియా, మధుమేహం, అధిక రక్తపోటు, క్షయవ్యాధి, టైఫాయిడ్, ఇన్‌ఫ్లుయెంజా, కలరా, చికెన్‌పాక్స్, చికున్‌గున్యా** "
            "గురించిన సమాచారం అందుబాటులో ఉంది. దయచేసి మీ ప్రశ్నను మరోలా అడగండి లేదా అర్హత కలిగిన వైద్యుడిని సంప్రదించండి."
        ),
    },
    "ml": {
        "about": "{name} — വിവരങ്ങൾ",
        "causes": "കാരണങ്ങളും പകരുന്ന വിധവും",
        "symptoms": "{name} — സാധാരണ ലക്ഷണങ്ങൾ",
        "prevention": "{name} — പ്രതിരോധ മാർഗങ്ങൾ",
        "warning": "മുന്നറിയിപ്പ് ലക്ഷണങ്ങൾ — എപ്പോൾ വൈദ്യസഹായം തേടണം",
        "greeting": (
            "നമസ്കാരം! ഞാൻ ആരോഗ്യ AI, നിങ്ങളുടെ പൊതുജനാരോഗ്യ ബോധവൽക്കരണ സഹായിയാണ്. "
            "**ഡെങ്കിപ്പനി, മലേറിയ, പ്രമേഹം, ഉയർന്ന രക്തസമ്മർദ്ദം, ക്ഷയരോഗം (TB), ടൈഫോയിഡ്, ഇൻഫ്ലുവൻസ, "
            "കോളറ, ചിക്കൻപോക്സ്, ചിക്കുൻഗുനിയ** എന്നിവയുടെ ലക്ഷണങ്ങളും പ്രതിരോധവും സംബന്ധിച്ച് ചോദിക്കാം."
        ),
        "unknown": (
            "ഈ ചോദ്യത്തിന് എന്റെ ആരോഗ്യ ഡാറ്റാബേസിൽ സ്ഥിരീകരിച്ച വിവരം കണ്ടെത്താനായില്ല. "
            "ഇപ്പോൾ **ഡെങ്കിപ്പനി, മലേറിയ, പ്രമേഹം, രക്തസമ്മർദ്ദം, ക്ഷയരോഗം, ടൈഫോയിഡ്, ഇൻഫ്ലുവൻസ, കോളറ, ചിക്കൻപോക്സ്, ചിക്കുൻഗുനിയ** "
            "എന്നിവയെക്കുറിച്ചുള്ള വിവരങ്ങൾ ലഭ്യമാണ്. ദയവായി ചോദ്യം മാറ്റി ചോദിക്കുക അല്ലെങ്കിൽ യോഗ്യതയുള്ള ഡോക്ടറെ സമീപിക്കുക."
        ),
    },
    "kn": {
        "about": "{name} ಬಗ್ಗೆ",
        "causes": "ಕಾರಣಗಳು ಮತ್ತು ಹರಡುವ ವಿಧಾನ",
        "symptoms": "{name} ಸಾಮಾನ್ಯ ಲಕ್ಷಣಗಳು",
        "prevention": "{name} ತಡೆಗಟ್ಟುವ ವಿಧಾನಗಳು",
        "warning": "ಎಚ್ಚರಿಕೆ ಚಿಹ್ನೆಗಳು — ಯಾವಾಗ ವೈದ್ಯಕೀಯ ಸಹಾಯ ಪಡೆಯಬೇಕು",
        "greeting": (
            "ನಮಸ್ಕಾರ! ನಾನು ಆರೋಗ್ಯ AI, ನಿಮ್ಮ ಸಾರ್ವಜನಿಕ ಆರೋಗ್ಯ ಜಾಗೃತಿ ಸಹಾಯಕ. "
            "**ಡೆಂಗ್ಯೂ, ಮಲೇರಿಯಾ, ಮಧುಮೇಹ, ಅಧಿಕ ರಕ್ತದೊತ್ತಡ, ಕ್ಷಯರೋಗ (TB), ಟೈಫಾಯಿಡ್, ಇನ್ಫ್ಲುಯೆನ್ಸ, "
            "ಕಾಲರಾ, ಚಿಕನ್‌ಪಾಕ್ಸ್ ಮತ್ತು ಚಿಕುನ್‌ಗುನ್ಯಾ** ಲಕ್ಷಣಗಳು ಮತ್ತು ತಡೆಗಟ್ಟುವಿಕೆ ಬಗ್ಗೆ ನೀವು ಕೇಳಬಹುದು."
        ),
        "unknown": (
            "ಈ ಪ್ರಶ್ನೆಗೆ ನನ್ನ ಆರೋಗ್ಯ ಡೇటాಬೇಸ್‌ನಲ್ಲಿ ದೃಢೀಕರಿಸಿದ ಮಾಹಿತಿ ಲಭ್ಯವಾಗಲಿಲ್ಲ. "
            "ಪ್ರಸ್ತುತ **ಡೆಂಗ್ಯೂ, ಮಲೇರಿಯಾ, ಮಧುಮೇಹ, ಅಧಿಕ ರಕ್ತದೊತ್ತಡ, ಕ್ಷಯರೋಗ, ಟೈಫಾಯಿಡ್, ಇನ್ಫ್ಲುಯೆನ್ಸ, ಕಾಲರಾ, ಚಿಕನ್‌ಪಾಕ್ಸ್, ಚಿಕುನ್‌ಗುನ್ಯಾ** "
            "ಬಗ್ಗೆ ಮಾಹಿತಿ ಲಭ್ಯವಿದೆ. ದಯವಿಟ್ಟು ಪ್ರಶ್ನೆಯನ್ನು ಮರುರಚಿಸಿ ಅಥವಾ ಅರ್ಹ ವೈದ್ಯರನ್ನು ಸಂಪರ್ಕಿಸಿ."
        ),
    },
}

# Fix typo check in Kannada string above handled below (clean pure Kannada script)
SECTION_LABELS["kn"]["unknown"] = (
    "ಈ ಪ್ರಶ್ನೆಗೆ ನನ್ನ ಆರೋಗ್ಯ ಡೇಟಾಬೇಸ್‌ನಲ್ಲಿ ದೃಢೀಕರಿಸಿದ ಮಾಹಿತಿ ಲಭ್ಯವಾಗಲಿಲ್ಲ. "
    "ಪ್ರಸ್ತುತ **ಡೆಂಗ್ಯೂ, ಮಲೇರಿಯಾ, ಮಧುಮೇಹ, ಅಧಿಕ ರಕ್ತದೊತ್ತಡ, ಕ್ಷಯರೋಗ, ಟೈಫಾಯಿಡ್, ಇನ್ಫ್ಲುಯೆನ್ಸ, ಕಾಲರಾ, ಚಿಕನ್‌ಪಾಕ್ಸ್, ಚಿಕುನ್‌ಗುನ್ಯಾ** "
    "ಬಗ್ಗೆ ಮಾಹಿತಿ ಲಭ್ಯವಿದೆ. ದಯವಿಟ್ಟು ಪ್ರಶ್ನೆಯನ್ನು ಬೇರೆ ರೀತಿಯಲ್ಲಿ ಕೇಳಿ ಅಥವಾ ಅರ್ಹ ವೈದ್ಯರನ್ನು ಸಂಪರ್ಕಿಸಿ."
)

SECTION_LABELS["bn"] = {
    "about": "{name} সম্পর্কে",
    "causes": "কারণ ও কীভাবে ছড়ায়",
    "symptoms": "{name} — সাধারণ লক্ষণ",
    "prevention": "{name} — প্রতিরোধের উপায়",
    "warning": "সতর্কতামূলক লক্ষণ — কখন চিকিৎসা নেবেন",
    "greeting": (
        "নমস্কার! আমি আরোগ্য AI, আপনার জনস্বাস্থ্য সচেতনতা সহায়ক। "
        "আপনি আমাকে রোগের লক্ষণ, প্রতিরোধ, পুষ্টি, টিকাদান এবং কাছাকাছি হাসপাতাল সম্পর্কে জিজ্ঞাসা করতে পারেন।"
    ),
    "unknown": (
        "এই নির্দিষ্ট প্রশ্নের জন্য আমার স্বাস্থ্য ডেটাবেসে যাচাইকৃত তথ্য পাওয়া যায়নি। "
        "অনুগ্রহ করে আপনার লক্ষণগুলো বিস্তারিত লিখুন অথবা একজন যোগ্য চিকিৎসকের সাথে পরামর্শ করুন।"
    ),
}
SECTION_LABELS["mr"] = {
    "about": "{name} बद्दल माहिती",
    "causes": "कारणे आणि प्रसार",
    "symptoms": "{name} — सामान्य लक्षणे",
    "prevention": "{name} — प्रतिबंधाचे उपाय",
    "warning": "इशारा लक्षणे — डॉक्टरांकडे कधी जावे",
    "greeting": (
        "नमस्कार! मी आरोग्य AI, तुमचा सार्वजनिक आरोग्य जागरूकता सहाय्यक आहे. "
        "तुम्ही मला आजारांची लक्षणे, प्रतिबंध, पोषण, लसीकरण आणि जवळची रुग्णालये याबद्दल विचारू शकता."
    ),
    "unknown": (
        "या विशिष्ट प्रश्नासाठी माझ्या आरोग्य डेटाबेसमध्ये प्रमाणित माहिती सापडली नाही. "
        "कृपया तुमची लक्षणे अधिक स्पष्ट लिहा किंवा पात्र डॉक्टरांचा सल्ला घ्या."
    ),
}

OFF_TOPIC_REDIRECTS: dict[str, str] = {
    "en": "I'm focused on public health awareness, symptoms, prevention, nutrition, vaccination, and finding verified hospitals. Feel free to ask me any health-related question!",
    "ta": "நான் பொது சுகாதார விழிப்புணர்வு, அறிகுறிகள், தடுப்பு முறைகள், ஊட்டச்சத்து மற்றும் மருத்துவமனை தகவல்களுக்காக மட்டுமே உருவாக்கப்பட்டுள்ளேன். உங்கள் உடல்நலம் தொடர்பான கேள்விகளைக் கேளுங்கள்!",
    "hi": "मैं केवल सार्वजनिक स्वास्थ्य जागरूकता, लक्षण, रोकथाम, पोषण, टीकाकरण और अस्पताल जानकारी में मदद करता हूँ। कृपया स्वास्थ्य से जुड़ा कोई भी प्रश्न पूछें!",
    "te": "నేను ప్రజారోగ్య అవగాహన, లక్షణాలు, నివారణ, పోషకాహారం మరియు ఆసుపత్రుల సమాచారం కోసం మాత్రమే సహాయం చేస్తాను. దయచేసి ఆరోగ్యానికి సంబంధించిన ప్రశ్న అడగండి!",
    "ml": "ഞാൻ പൊതുജനാരോഗ്യ ബോധവൽക്കരണം, ലക്ഷണങ്ങൾ, പ്രതിരോധം, പോഷകാഹാരം, ആശുപത്രി വിവരങ്ങൾ എന്നിവയ്ക്കാണ് സഹായിക്കുന്നത്. ആരോഗ്യസംബന്ധമായ ഏത് ചോദ്യവും ചോദിക്കാം!",
    "kn": "ನಾನು ಸಾರ್ವಜನಿಕ ಆರೋಗ್ಯ ಜಾಗೃತಿ, ಲಕ್ಷಣಗಳು, ತಡೆಗಟ್ಟುವಿಕೆ, ಪೋಷಣೆ ಮತ್ತು ಆಸ್ಪತ್ರೆ ಮಾಹಿತಿಗಾಗಿ ಮಾತ್ರ ಸಹಾಯ ಮಾಡುತ್ತೇನೆ. ಆರೋಗ್ಯಕ್ಕೆ ಸಂಬಂಧಿಸಿದ ಯಾವುದೇ ಪ್ರಶ್ನೆ ಕೇಳಿ!",
    "bn": "আমি জনস্বাস্থ্য সচেতনতা, লক্ষণ, প্রতিরোধ, পুষ্টি ও হাসপাতাল সম্পর্কিত তথ্যে সহায়তা করি। অনুগ্রহ করে স্বাস্থ্যবিষয়ক যেকোনো প্রশ্ন করুন!",
    "mr": "मी केवळ सार्वजनिक आरोग्य जागरूकता, लक्षणे, प्रतिबंध, पोषण आणि रुग्णालय माहितीसाठी मदत करतो. कृपया आरोग्याशी संबंधित कोणताही प्रश्न विचारा!",
}

# Extra aliases so queries like "tb", "flu", "high bp", "sugar disease" match reliably
DISEASE_ALIASES: dict[str, tuple[str, ...]] = {
    "dengue": ("dengue", "breakbone", "aedes"),
    "malaria": ("malaria", "anopheles", "plasmodium"),
    "diabetes": ("diabetes", "diabetic", "blood sugar", "sugar disease", "glucose", "insulin"),
    "hypertension": ("hypertension", "high blood pressure", "high bp", "bp", "blood pressure"),
    "tuberculosis": ("tuberculosis", "tb", "pulmonary tb", "bcg", "sputum"),
    "typhoid": ("typhoid", "enteric fever", "salmonella"),
    "influenza": ("influenza", "flu", "seasonal flu", "h1n1"),
    "cholera": ("cholera", "watery diarrhoea", "watery diarrhea", "vibrio", "ors", "dehydration"),
    "chickenpox": ("chickenpox", "chicken pox", "varicella", "blisters"),
    "chikungunya": ("chikungunya", "joint pain fever"),
}


def _first_sentences(text: str, count: int = 2) -> str:
    """Return the first 1-2 sentences for a concise short-answer-first opening."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return ""
    parts = re.split(r"(?<=[.!?।])\s+", cleaned)
    short = " ".join(parts[:count]).strip()
    return short if len(short) <= 280 else short[:277].rsplit(" ", 1)[0] + "..."


GENERAL_HEALTH_ANSWERS: list[tuple[re.Pattern[str], str, list[dict[str, Any]], list[str]]] = [
    (
        re.compile(r"\b(healthy diet|balanced diet|what should i eat|nutrition tips?|diet tips?|healthy food|healthy eating)\b", re.IGNORECASE),
        "A **healthy, balanced diet** combines vegetables, fruits, whole grains, lean protein, healthy fats, and plenty of water every day — while limiting excess sugar, salt, and ultra-processed foods.",
        [
            {"title": "Simple daily plate guide (ICMR / WHO)", "items": [
                "Fill about half your plate with seasonal vegetables and whole fruits.",
                "Choose whole grains (millets, brown rice, oats, whole wheat) over refined flour.",
                "Include daily protein: dal/lentils, beans, eggs, fish, curd, tofu, or nuts.",
                "Limit added sugar, deep-fried snacks, sugary drinks, and keep salt under 5 g/day.",
            ]},
            {"title": "Hydration & habits", "items": [
                "Drink clean, safe water regularly throughout the day.",
                "Eat at regular meal times and avoid skipping breakfast.",
                "Adjust portions if you have diabetes, kidney disease, or high blood pressure — confirm with a doctor or dietitian.",
            ]},
        ],
        ["Would you like diet tips for a specific goal like diabetes, heart health, or weight management?"],
    ),
    (
        re.compile(r"\b(health tips?|healthy lifestyle|stay healthy|how to be healthy|wellness tips?)\b", re.IGNORECASE),
        "Staying healthy starts with **five daily habits**: balanced meals, 30 minutes of movement, 7–8 hours of sleep, clean drinking water/hand hygiene, and stress care.",
        [
            {"title": "Simple preventive habits", "items": [
                "Move your body: brisk walking, cycling, yoga, or home exercises at least 150 minutes/week.",
                "Wash hands with soap before eating and after using the toilet.",
                "Avoid tobacco and limit alcohol.",
                "Keep routine check-ups (blood pressure, blood sugar, vaccinations) up to date.",
            ]},
            {"title": "When to check with a doctor", "items": [
                "Schedule preventive screening yearly if you are over 30 or have family history of diabetes/high BP.",
            ]},
        ],
        ["Would you like tips focused on diet, sleep, exercise, or preventing a specific illness?"],
    ),
    (
        re.compile(r"\b(explain my symptoms?|check my symptoms?|analyze my symptoms?|symptom checker)\b", re.IGNORECASE),
        "I can help you organize your symptoms and understand preliminary possibilities (not a confirmed diagnosis). What is the **main symptom** bothering you right now?",
        [],
        ["Tell me your main symptom (for example, fever, headache, cough, or stomach pain)."],
    ),
    (
        re.compile(r"\b(first aid|minor cut|minor burn|nosebleed)\b", re.IGNORECASE),
        "For **minor first aid**, stay calm, clean wounds gently with clean running water, cool minor burns under cool (not ice) running water for 10–20 minutes, and seek medical care for deep cuts, severe burns, or uncontrolled bleeding.",
        [
            {"title": "Important safety reminders", "items": [
                "Do NOT apply toothpaste, butter, oil, or turmeric directly on burns.",
                "For severe bleeding, burns covering a large area, choking, poisoning, or snake bite — call 112 or 108 immediately.",
            ]},
        ],
        ["Is this for a minor injury, or are you asking about an urgent situation right now?"],
    ),
]


def _format_general_health_answer(query: str, target_lang: str) -> dict[str, Any] | None:
    if target_lang != "en":
        return None
    for pat, reply, expandables, followups in GENERAL_HEALTH_ANSWERS:
        if pat.search(query or ""):
            return {
                "reply": reply,
                "expandable_sections": expandables,
                "follow_up_questions": followups,
                "confidence": 0.85,
                "intent": "general_health",
                "matched_type": "health_info",
                "sources": [],
                "context_text": reply,
                "reply_language": "en",
                "translated": True,
                "needs_llm": False,
            }
    return None


def preprocess_text(text: str) -> str:
    """Normalize text while preserving Unicode Indic script characters."""
    lowered = (text or "").strip().lower()
    # Keep word characters across all Unicode scripts (Python regex misses Indic vowel marks with \w!)
    cleaned = re.sub(r"[^\w\s\u0900-\u0D7F]", " ", lowered)
    tokens = [tok for tok in cleaned.split() if tok not in ENGLISH_STOPWORDS]
    return " ".join(tokens)


def tokenize(text: str) -> list[str]:
    """Tokenize preprocessed text."""
    return preprocess_text(text).split()


def detect_intents(text: str) -> list[str]:
    """Identify which facet(s) of disease information the user is asking about (word-boundary safe)."""
    lowered = (text or "").lower()
    matched: list[str] = []
    for intent, words in INTENT_KEYWORDS.items():
        hit = False
        for word in words:
            if re.fullmatch(r"[a-z0-9\s\-]+", word):
                if re.search(r"\b" + re.escape(word) + r"\b", lowered):
                    hit = True
                    break
            elif word in lowered:
                hit = True
                break
        if hit:
            matched.append(intent)
    return matched


@dataclass
class IndexedDocument:
    doc_type: str  # "disease" | "faq" | "health_info"
    doc_id: int
    language: str
    text: str
    keywords: str = ""
    disease_id: int | None = None
    disease_slug: str = ""
    meta: dict[str, Any] = field(default_factory=dict)


class PublicHealthNLPEngine:
    """TF-IDF + cosine similarity + keyword retriever over the SQLite health database."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._docs: list[IndexedDocument] = []
        self._word_vectorizer: TfidfVectorizer | None = None
        self._word_matrix = None
        self._char_vectorizer: TfidfVectorizer | None = None
        self._char_matrix = None
        self._disease_keywords: dict[int, set[str]] = {}
        self._dirty = True

    def invalidate(self) -> None:
        """Mark index dirty so the next query rebuilds it from the database."""
        with self._lock:
            self._dirty = True

    def _build_index_locked(self) -> None:
        docs: list[IndexedDocument] = []
        disease_kw: dict[int, set[str]] = {}

        diseases = Disease.query.all()
        for disease in diseases:
            kw_set: set[str] = {disease.name.lower(), disease.slug.lower(), disease.category.lower()}
            for alias in DISEASE_ALIASES.get(disease.slug.lower(), ()):
                kw_set.add(alias.lower())

            symptom_text = " ".join(s.description for s in disease.symptoms)
            prevention_text = " ".join(p.description for p in disease.prevention_methods)
            warning_text = " ".join(w.description for w in disease.warning_signs)

            # Index English disease document
            en_blob = " ".join([
                disease.name,
                disease.name,
                " ".join(DISEASE_ALIASES.get(disease.slug.lower(), ())),
                disease.category,
                disease.description,
                disease.overview or "",
                disease.causes or "",
                symptom_text,
                prevention_text,
                warning_text,
            ])
            docs.append(
                IndexedDocument(
                    doc_type="disease",
                    doc_id=disease.id,
                    language="en",
                    text=preprocess_text(en_blob),
                    keywords=" ".join(kw_set),
                    disease_id=disease.id,
                    disease_slug=disease.slug,
                )
            )

            # Index every stored translation so native Indic queries match directly
            for tr in disease.translations:
                if tr.name:
                    kw_set.add(tr.name.strip().lower())
                tr_symptoms = " ".join(json.loads(tr.symptoms_json or "[]"))
                tr_prevention = " ".join(json.loads(tr.prevention_json or "[]"))
                tr_warnings = " ".join(json.loads(tr.warning_signs_json or "[]"))
                tr_blob = " ".join([
                    tr.name,
                    tr.name,
                    tr.category or "",
                    tr.description or "",
                    tr.overview or "",
                    tr.causes or "",
                    tr_symptoms,
                    tr_prevention,
                    tr_warnings,
                    disease.slug,
                ])
                docs.append(
                    IndexedDocument(
                        doc_type="disease",
                        doc_id=disease.id,
                        language=tr.language_code,
                        text=preprocess_text(tr_blob),
                        keywords=f"{disease.slug} {tr.name.lower()}",
                        disease_id=disease.id,
                        disease_slug=disease.slug,
                    )
                )

            disease_kw[disease.id] = kw_set

        # Index FAQs
        for faq in FAQ.query.all():
            blob = f"{faq.question} {faq.question} {faq.keywords or ''} {faq.answer}"
            docs.append(
                IndexedDocument(
                    doc_type="faq",
                    doc_id=faq.id,
                    language=(faq.language or "en").lower(),
                    text=preprocess_text(blob),
                    keywords=(faq.keywords or "").lower(),
                    disease_id=faq.disease_id,
                )
            )

        # Index general health information entries
        for info in HealthInfo.query.all():
            blob = f"{info.title} {info.title} {info.category or ''} {info.content}"
            docs.append(
                IndexedDocument(
                    doc_type="health_info",
                    doc_id=info.id,
                    language=(info.language or "en").lower(),
                    text=preprocess_text(blob),
                    keywords=(info.category or "").lower(),
                )
            )

        self._docs = docs
        self._disease_keywords = disease_kw

        corpus = [d.text if d.text else " " for d in docs]
        if corpus:
            self._word_vectorizer = TfidfVectorizer(
                ngram_range=(1, 2),
                sublinear_tf=True,
                token_pattern=r"(?u)[\w\u0900-\u0D7F]{2,}",
            )
            self._word_matrix = self._word_vectorizer.fit_transform(corpus)

            self._char_vectorizer = TfidfVectorizer(
                analyzer="char_wb",
                ngram_range=(3, 5),
                sublinear_tf=True,
            )
            self._char_matrix = self._char_vectorizer.fit_transform(corpus)
        else:
            self._word_vectorizer = None
            self._word_matrix = None
            self._char_vectorizer = None
            self._char_matrix = None

        self._dirty = False

    def _ensure_index(self) -> None:
        with self._lock:
            if self._dirty:
                self._build_index_locked()

    def _match_disease_by_keyword(self, raw_query: str) -> int | None:
        lowered = (raw_query or "").lower()
        padded = f" {re.sub(r'[^\w\u0900-\u0D7F]+', ' ', lowered)} "
        best_id: int | None = None
        best_len = 0
        for disease_id, keywords in self._disease_keywords.items():
            for kw in keywords:
                if not kw:
                    continue
                if len(kw) <= 3:
                    hit = f" {kw} " in padded
                else:
                    hit = kw in lowered
                if hit and len(kw) > best_len:
                    best_len = len(kw)
                    best_id = disease_id
        return best_id

    def _score_documents(self, query: str) -> np.ndarray:
        prep = preprocess_text(query)
        if not prep or not self._docs or self._word_vectorizer is None:
            return np.zeros(len(self._docs))

        w_vec = self._word_vectorizer.transform([prep])
        w_sim = cosine_similarity(w_vec, self._word_matrix).ravel()

        c_vec = self._char_vectorizer.transform([prep])
        c_sim = cosine_similarity(c_vec, self._char_matrix).ravel()

        return 0.65 * w_sim + 0.35 * c_sim

    def _format_disease_reply(
        self,
        disease: Disease,
        intents: list[str],
        target_lang: str,
    ) -> tuple[str, list[dict[str, str]], str, bool, list[dict[str, Any]]]:
        data = disease.to_dict(lang=target_lang, include_details=True)
        resolved_lang = data["language"]
        is_translated = data["translated"]
        labels = SECTION_LABELS.get(resolved_lang, SECTION_LABELS["en"])

        name = data["name"]
        sections: list[str] = []
        expandables: list[dict[str, Any]] = []

        if not intents:
            # SHORT ANSWER FIRST: concise 1-2 sentence definition naming the disease, details inside expandable sections!
            short_desc = _first_sentences(data.get("description") or data.get("overview") or "", count=2)
            opening = short_desc or data["description"]
            if name and name.lower() not in opening.lower():
                opening = f"**{name}:** {opening}"
            sections.append(opening)
            if data.get("causes"):
                expandables.append({"title": labels["causes"], "content": data["causes"]})
            if data.get("symptoms"):
                expandables.append({"title": labels["symptoms"].format(name=name), "items": data["symptoms"][:6]})
            if data.get("prevention"):
                expandables.append({"title": labels["prevention"].format(name=name), "items": data["prevention"][:6]})
            if data.get("warning_signs"):
                expandables.append({"title": labels["warning"], "items": data["warning_signs"][:5]})
            when_map = {
                "en": "Visit a doctor if symptoms persist past 2–3 days, worsen, or if any warning sign appears.",
                "ta": "அறிகுறிகள் 2–3 நாட்களுக்கு மேல் தொடர்ந்தாலோ, அதிகரித்தாலோ, எச்சரிக்கை அறிகுறிகள் தோன்றினாலோ மருத்துவரை அணுகவும்.",
                "hi": "यदि लक्षण 2–3 दिनों से अधिक रहें, बढ़ें, या कोई चेतावनी संकेत दिखे, तो डॉक्टर से मिलें।",
                "te": "లక్షణాలు 2–3 రోజులకు మించి కొనసాగినా, తీవ్రమైనా లేదా హెచ్చరిక సంకేతాలు కనిపించినా వైద్యుడిని సంప్రదించండి.",
                "ml": "ലക്ഷണങ്ങൾ 2–3 ദിവസത്തിലധികം തുടർന്നാലോ, വർദ്ധിച്ചാലോ, മുന്നറിയിപ്പ് ലക്ഷണങ്ങൾ കണ്ടാലോ ഡോക്ടറെ കാണുക.",
                "kn": "ಲಕ್ಷಣಗಳು 2–3 ದಿನಗಳಿಗಿಂತ ಹೆಚ್ಚು ಮುಂದುವರಿದರೆ, ಹೆಚ್ಚಾದರೆ ಅಥವಾ ಎಚ್ಚರಿಕೆ ಚಿಹ್ನೆಗಳು ಕಂಡರೆ ವೈದ್ಯರನ್ನು ಸಂಪರ್ಕಿಸಿ.",
            }
            expandables.append({"title": "When to visit a doctor", "content": when_map.get(resolved_lang, when_map["en"])})
        else:
            if "causes" in intents:
                causes = data.get("causes") or data["description"]
                sections.append(f"**{labels['causes']}**\n{causes}")
            if "symptoms" in intents and data.get("symptoms"):
                items = "\n".join(f"- {item}" for item in data["symptoms"])
                sections.append(f"**{labels['symptoms'].format(name=name)}**\n{items}")
            if "prevention" in intents and data.get("prevention"):
                items = "\n".join(f"- {item}" for item in data["prevention"])
                sections.append(f"**{labels['prevention'].format(name=name)}**\n{items}")
            if "warning_signs" in intents and data.get("warning_signs"):
                items = "\n".join(f"- {item}" for item in data["warning_signs"])
                sections.append(f"**{labels['warning']}**\n{items}")
            if not sections:
                sections.append(_first_sentences(data.get("overview") or data["description"], count=2))
            # Offer non-requested facets as collapsed expandable cards
            if "symptoms" not in intents and data.get("symptoms"):
                expandables.append({"title": labels["symptoms"].format(name=name), "items": data["symptoms"][:5]})
            if "prevention" not in intents and data.get("prevention"):
                expandables.append({"title": labels["prevention"].format(name=name), "items": data["prevention"][:5]})
            if "warning_signs" not in intents and data.get("warning_signs"):
                expandables.append({"title": labels["warning"], "items": data["warning_signs"][:4]})

        sources = [
            {"title": s.name, "name": s.name, "url": s.url}
            for s in disease.sources
        ]
        return "\n\n".join(sections), sources, resolved_lang, is_translated, expandables

    def _build_context_text(self, ranked_items: list[tuple[float, IndexedDocument]], target_lang: str) -> tuple[str, list[dict[str, str]]]:
        chunks: list[str] = []
        sources_map: dict[str, dict[str, str]] = {}
        seen_diseases: set[int] = set()
        seen_faqs: set[int] = set()
        seen_info: set[int] = set()

        for score, doc in ranked_items[:4]:
            if doc.doc_type == "disease" and doc.disease_id and doc.disease_id not in seen_diseases:
                seen_diseases.add(doc.disease_id)
                disease = db.session.get(Disease, doc.disease_id)
                if not disease:
                    continue
                d = disease.to_dict(lang=target_lang, include_details=True)
                block = (
                    f"[Disease: {d['english_name']} / {d['name']} | Category: {d['category']}]\n"
                    f"Description: {d['overview'] or d['description']}\n"
                    f"Causes: {d['causes']}\n"
                    f"Symptoms: {'; '.join(d['symptoms'])}\n"
                    f"Prevention: {'; '.join(d['prevention'])}\n"
                    f"Warning signs: {'; '.join(d['warning_signs'])}"
                )
                chunks.append(block)
                for src in disease.sources:
                    sources_map[src.url] = {"title": src.name, "name": src.name, "url": src.url}

            elif doc.doc_type == "faq" and doc.doc_id not in seen_faqs:
                seen_faqs.add(doc.doc_id)
                faq = db.session.get(FAQ, doc.doc_id)
                if not faq:
                    continue
                chunks.append(f"[FAQ ({faq.language})]\nQ: {faq.question}\nA: {faq.answer}")
                if faq.source:
                    sources_map[faq.source.url] = {
                        "title": faq.source.name,
                        "name": faq.source.name,
                        "url": faq.source.url,
                    }

            elif doc.doc_type == "health_info" and doc.doc_id not in seen_info:
                seen_info.add(doc.doc_id)
                info = db.session.get(HealthInfo, doc.doc_id)
                if not info:
                    continue
                chunks.append(f"[Health Information: {info.title}]\n{info.content}")
                if info.source:
                    sources_map[info.source.url] = {
                        "title": info.source.name,
                        "name": info.source.name,
                        "url": info.source.url,
                    }

        return "\n\n".join(chunks), list(sources_map.values())

    def search_and_respond(
        self,
        query: str,
        target_lang: str = "en",
        english_query: str | None = None,
        min_context_score: float = 0.14,
    ) -> dict[str, Any]:
        """Search verified health database and draft a structured local NLP response."""
        self._ensure_index()
        lang = (target_lang or "en").lower()
        labels = SECTION_LABELS.get(lang, SECTION_LABELS["en"])

        if GREETING_RE.match((query or "").strip()):
            return {
                "reply": labels["greeting"],
                "confidence": 1.0,
                "intent": "greeting",
                "matched_type": "greeting",
                "sources": [],
                "context_text": "",
                "reply_language": lang,
                "translated": True,
                "needs_llm": False,
            }

        combined_query = query if not english_query or english_query == query else f"{query} {english_query}"
        intents = detect_intents(combined_query)
        scores = self._score_documents(query)
        if english_query and english_query != query:
            en_scores = self._score_documents(english_query)
            scores = np.maximum(scores, en_scores)

        # Boost exact language matches slightly
        for idx, doc in enumerate(self._docs):
            if doc.language == lang:
                scores[idx] *= 1.12

        kw_disease_id = self._match_disease_by_keyword(combined_query)
        if kw_disease_id is not None:
            for idx, doc in enumerate(self._docs):
                if doc.doc_type == "disease" and doc.disease_id == kw_disease_id:
                    scores[idx] = max(scores[idx], 0.72 if doc.language == lang else 0.65)
                elif doc.doc_type == "faq" and doc.disease_id == kw_disease_id and scores[idx] > 0.25:
                    scores[idx] += 0.12

        ranked_indices = np.argsort(scores)[::-1]
        ranked_items = [
            (float(scores[i]), self._docs[i])
            for i in ranked_indices[:6]
            if float(scores[i]) >= min_context_score
        ]
        context_text, ctx_sources = self._build_context_text(ranked_items, lang)

        if not ranked_items:
            gen_ans = _format_general_health_answer(query, lang)
            if gen_ans is not None:
                return gen_ans
            return {
                "reply": labels["unknown"],
                "confidence": float(scores[ranked_indices[0]]) if len(ranked_indices) else 0.0,
                "intent": "unknown",
                "matched_type": "none",
                "sources": [],
                "context_text": "",
                "reply_language": lang,
                "translated": True,
                "needs_llm": True,
                "expandable_sections": [],
            }

        top_score, top_doc = ranked_items[0]

        # Direct keyword-matched disease with clear intent -> high confidence local answer
        if kw_disease_id is not None and (top_doc.doc_type == "disease" or top_score < 0.78):
            disease = db.session.get(Disease, kw_disease_id)
            if disease:
                reply, sources, reply_lang, translated, expandables = self._format_disease_reply(disease, intents, lang)
                # Ensure confidence reflects a direct, clear match when keyword matched
                confidence = min(1.0, max(top_score, 0.72 if intents else 0.64))
                return {
                    "reply": reply,
                    "confidence": round(confidence, 3),
                    "intent": ",".join(intents) if intents else "overview",
                    "matched_type": "disease",
                    "matched_id": disease.id,
                    "sources": sources or ctx_sources,
                    "context_text": context_text,
                    "reply_language": reply_lang,
                    "translated": translated,
                    "needs_llm": False,
                    "expandable_sections": expandables,
                }

        # Check curated concise general health answers before low-score FAQ/info fallback
        if top_score < 0.50:
            gen_ans = _format_general_health_answer(query, lang)
            if gen_ans is not None:
                return gen_ans

        if top_doc.doc_type == "faq" and top_score >= 0.34:
            faq = db.session.get(FAQ, top_doc.doc_id)
            if faq:
                sources = (
                    [{"title": faq.source.name, "name": faq.source.name, "url": faq.source.url}]
                    if faq.source
                    else ctx_sources
                )
                return {
                    "reply": faq.answer,
                    "confidence": round(min(1.0, top_score), 3),
                    "intent": "faq",
                    "matched_type": "faq",
                    "matched_id": faq.id,
                    "sources": sources,
                    "context_text": context_text,
                    "reply_language": faq.language,
                    "translated": faq.language == lang,
                    "needs_llm": top_score < 0.58,
                    "expandable_sections": [],
                }

        if top_doc.doc_type == "disease":
            disease = db.session.get(Disease, top_doc.disease_id)
            if disease:
                reply, sources, reply_lang, translated, expandables = self._format_disease_reply(disease, intents, lang)
                return {
                    "reply": reply,
                    "confidence": round(min(1.0, top_score), 3),
                    "intent": ",".join(intents) if intents else "overview",
                    "matched_type": "disease",
                    "matched_id": disease.id,
                    "sources": sources or ctx_sources,
                    "context_text": context_text,
                    "reply_language": reply_lang,
                    "translated": translated,
                    "needs_llm": top_score < 0.58,
                    "expandable_sections": expandables,
                }

        if top_doc.doc_type == "health_info":
            info = db.session.get(HealthInfo, top_doc.doc_id)
            if info:
                sources = (
                    [{"title": info.source.name, "name": info.source.name, "url": info.source.url}]
                    if info.source
                    else ctx_sources
                )
                return {
                    "reply": f"**{info.title}**\n\n{info.content}",
                    "confidence": round(min(1.0, top_score), 3),
                    "intent": "health_info",
                    "matched_type": "health_info",
                    "matched_id": info.id,
                    "sources": sources,
                    "context_text": context_text,
                    "reply_language": info.language,
                    "translated": info.language == lang,
                    "needs_llm": top_score < 0.58,
                }

        return {
            "reply": labels["unknown"],
            "confidence": round(top_score, 3),
            "intent": "unknown",
            "matched_type": "none",
            "sources": [],
            "context_text": context_text,
            "reply_language": lang,
            "translated": True,
            "needs_llm": True,
        }


nlp_engine = PublicHealthNLPEngine()


def invalidate_nlp_index() -> None:
    """Invalidate the cached TF-IDF index after database mutations."""
    nlp_engine.invalidate()
