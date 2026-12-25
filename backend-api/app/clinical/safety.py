"""Negation-aware emergency detection, safety refusals, disclaimers, and output validation
supporting 8 languages (EN, TA, HI, TE, ML, KN, BN, MR) including romanized & mixed typing.
"""

from __future__ import annotations

import re

DISCLAIMER_EN = (
    "I am an AI-based public health awareness assistant, not a medical professional. "
    "My responses are for educational purposes and should not replace professional medical advice."
)

DISCLAIMERS: dict[str, str] = {
    "en": DISCLAIMER_EN,
    "ta": (
        "நான் ஒரு AI சார்ந்த பொது சுகாதார விழிப்புணர்வு உதவியாளர், மருத்துவ நிபுணர் அல்ல. "
        "எனது பதில்கள் கல்வி நோக்கத்திற்காக மட்டுமே; தகுதியான மருத்துவ ஆலோசனைக்கு மாற்று அல்ல."
    ),
    "hi": (
        "मैं एक AI-आधारित सार्वजनिक स्वास्थ्य जागरूकता सहायक हूँ, कोई चिकित्सीय विशेषज्ञ नहीं। "
        "मेरे उत्तर केवल शैक्षिक उद्देश्यों के लिए हैं और पेशेवर चिकित्सीय सलाह का स्थान नहीं लेते।"
    ),
    "te": (
        "నేను AI ఆధారిత ప్రజారోగ్య అవగాహన సహాయకుడిని, వైద్య నిపుణుడిని కాదు. "
        "నా సమాధానాలు అవగాహన మరియు విద్యా ప్రయోజనాల కోసం మాత్రమే; వృత్తిపరమైన వైద్య సలహాకు ప్రత్యామ్నాయం కాదు."
    ),
    "ml": (
        "ഞാൻ ഒരു AI അധിഷ്ഠിത പൊതുജനാരോഗ്യ ബോധവൽക്കരണ സഹായിയാണ്, വൈദ്യ വിദഗ്ധനല്ല. "
        "എന്റെ മറുപടികൾ വിദഗ്ധ വൈദ്യോപദേശത്തിന് പകരമല്ല, ബോധവൽക്കരണത്തിന് മാത്രമുള്ളതാണ്."
    ),
    "kn": (
        "ನಾನು AI ಆಧಾರಿತ ಸಾರ್ವಜನಿಕ ಆರೋಗ್ಯ ಜಾಗೃತಿ ಸಹಾಯಕ, ವೈದ್ಯಕೀಯ ವೃತ್ತಿಪರನಲ್ಲ. "
        "ನನ್ನ ಉತ್ತರಗಳು ಶೈಕ್ಷಣಿಕ ಉದ್ದೇಶಗಳಿಗಾಗಿ ಮಾತ್ರ ಮತ್ತು ವೃತ್ತಿಪರ ವೈದ್ಯಕೀಯ ಸಲಹೆಗೆ ಪರ್ಯಾಯವಲ್ಲ."
    ),
    "ar": (
        "أنا مساعد توعية صحية عامة يعمل بالذكاء الاصطناعي ولست طبيباً مختصاً. "
        "إجاباتي لأغراض تثقيفية فقط ولا تغني عن الاستشارة الطبية المتخصصة."
    ),
    "fr": (
        "Je suis un assistant IA de sensibilisation à la santé publique, et non un professionnel de santé. "
        "Mes réponses sont à but éducatif uniquement et ne remplacent pas un avis médical professionnel."
    ),
}

EMERGENCY_NOTICES: dict[str, str] = {
    "en": (
        "**Urgent Medical Warning:** The symptoms or situation you described may be a medical emergency. "
        "Please call emergency services immediately (**112** in India, **108** for an ambulance) "
        "or go to the nearest emergency-capable hospital right away. Do not wait for a chatbot reply."
    ),
    "ta": (
        "**அவசர மருத்துவ எச்சரிக்கை:** நீங்கள் குறிப்பிட்ட அறிகுறிகள் அல்லது நிலை அவசர மருத்துவ நிலையாக இருக்கலாம். "
        "உடனடியாக அவசர சேவையை அழைக்கவும் (**இந்தியாவில் 112**, **ஆம்புலன்ஸுக்கு 108**) "
        "அல்லது அருகிலுள்ள அவசர சிகிச்சை வசதி உள்ள மருத்துவமனைக்குச் செல்லுங்கள். சாட்பாட் பதிலுக்காகக் காத்திருக்க வேண்டாம்."
    ),
    "hi": (
        "**आपातकालीन चिकित्सीय चेतावनी:** आपके द्वारा बताए गए लक्षण या स्थिति आपातकाल हो सकती है। "
        "कृपया तुरंत आपातकालीन सेवा को कॉल करें (**भारत में 112**, **एम्बुलेंस के लिए 108**) "
        "या तुरंत नज़दीकी अस्पताल के आपातकालीन विभाग में जाएँ। चैटबॉट के उत्तर की प्रतीक्षा न करें।"
    ),
    "te": (
        "**అత్యవసర వైద్య హెచ్చరిక:** మీరు వివరించిన లక్షణాలు లేదా పరిస్థితి వైద్య అత్యవసర స్థితి కావచ్చు. "
        "దయచేసి వెంటనే అత్యవసర సేవలకు కాల్ చేయండి (**భారతదేశంలో 112**, **అంబులెన్స్‌కు 108**) "
        "లేదా సమీపంలోని ఆసుపత్రి అత్యవసర విభాగానికి వెళ్లండి. చాట్‌బాట్ సమాధానం కోసం వేచి ఉండకండి."
    ),
    "ml": (
        "**അടിയന്തര വൈദ്യ മുന്നറിയിപ്പ്:** നിങ്ങൾ വിവരിച്ച ലക്ഷണങ്ങളോ സാഹചര്യമോ അടിയന്തര വൈദ്യാവസ്ഥയാകാം. "
        "ദയവായി ഉടൻ അടിയന്തര സേവനങ്ങളെ വിളിക്കുക (**ഇന്ത്യയിൽ 112**, **ആംബുലൻസിന് 108**) "
        "അല്ലെങ്കിൽ ഉടൻ അടുത്തുള്ള ആശുപത്രിയുടെ അടിയന്തര വിഭാഗത്തിൽ പോകുക. ചാറ്റ്ബോട്ടിന്റെ മറുപടിക്കായി കാത്തിരിക്കരുത്."
    ),
    "kn": (
        "**ತುರ್ತು ವೈದ್ಯಕೀಯ ಎಚ್ಚರಿಕೆ:** ನೀವು ವಿವರಿಸಿದ ಲಕ್ಷಣಗಳು ಅಥವಾ ಪರಿಸ್ಥಿತಿ ವೈದ್ಯಕೀಯ ತುರ್ತುಸ್ಥಿತಿಯಾಗಿರಬಹುದು. "
        "ದಯವಿಟ್ಟು ತಕ್ಷಣ ತುರ್ತು ಸೇವೆಗಳಿಗೆ ಕರೆ ಮಾಡಿ (**ಭಾರತದಲ್ಲಿ 112**, **ಆಂಬುಲೆನ್ಸ್‌ಗಾಗಿ 108**) "
        "ಅಥವಾ ತಕ್ಷಣ ಸಮೀಪದ ಆಸ್ಪತ್ರೆಯ ತುರ್ತು ವಿಭಾಗಕ್ಕೆ ಹೋಗಿ. ಚಾಟ್‌ಬಾಟ್ ಉತ್ತರಕ್ಕಾಗಿ ಕಾಯಬೇಡಿ."
    ),
    "ar": (
        "**تحذير طبي عاجل:** قد تكون الأعراض التي وصفتها حالة طبية طارئة. "
        "يرجى الاتصال بخدمات الطوارئ فوراً (**112** في الهند، **108** للإسعاف) "
        "أو التوجه إلى أقرب مستشفى للطوارئ حالاً. لا تنتظر رد المساعد."
    ),
    "fr": (
        "**Avertissement médical urgent :** Les symptômes décrits peuvent constituer une urgence médicale. "
        "Veuillez appeler immédiatement les secours (**112** en Inde/Europe, **108** pour ambulance en Inde) "
        "ou vous rendre aux urgences les plus proches. N'attendez pas une réponse du chatbot."
    ),
}

SELF_HARM_NOTICES: dict[str, str] = {
    "en": (
        "**Immediate Support Available:** If you or someone you know is thinking about self-harm or suicide, "
        "please call emergency services immediately (**112** or **108** ambulance in India) or India's free 24x7 "
        "mental health helpline (**Tele-MANAS: 14416** or **1-800-891-4416**), or reach out to a trusted person or nearest hospital."
    ),
    "ta": (
        "**உடனடி உதவி கிடைக்கும்:** நீங்களோ அல்லது உங்களுக்குத் தெரிந்தவரோ தற்கொலை அல்லது சுய-தீங்கு குறித்து எண்ணினால், "
        "உடனடியாக அவசர சேவையை (**112** அல்லது **108**) அல்லது இந்தியாவின் 24x7 மனநல உதவி எண்ணை (**Tele-MANAS: 14416** / **1-800-891-4416**) அழைக்கவும்."
    ),
    "hi": (
        "**तुरंत सहायता उपलब्ध है:** यदि आप या आपका कोई परिचित आत्महत्या या स्वयं को नुकसान पहुँचाने के बारे में सोच रहा है, "
        "तो तुरंत आपातकालीन सेवा (**112** या **108**) या राष्ट्रीय मानसिक स्वास्थ्य हेल्पलाइन (**Tele-MANAS: 14416** / **1-800-891-4416**) पर कॉल करें।"
    ),
    "te": (
        "**తక్షణ సహాయం అందుబాటులో ఉంది:** మీరు లేదా మీకు తెలిసిన వారు స్వీయ హాని లేదా ఆత్మహత్య గురించి ఆలోచిస్తుంటే, "
        "వెంటనే అత్యవసర సేవలకు (**112** లేదా **108**) లేదా జాతీయ మానసిక ఆరోగ్య హెల్ప్‌లైన్ (**Tele-MANAS: 14416** / **1-800-891-4416**) కు కాల్ చేయండి."
    ),
    "ml": (
        "**ഉടനടി സഹായം ലഭ്യമാണ്:** നിങ്ങളോ നിങ്ങൾക്ക് അറിയാവുന്നവരോ ആത്മഹത്യയെയോ സ്വയം ഉപദ്രവിക്കലിനെയോ കുറിച്ച് ചിന്തിക്കുന്നുണ്ടെങ്കിൽ, "
        "ഉടൻ അടിയന്തര സേവനത്തെയോ (**112** അല്ലെങ്കിൽ **108**) ദേശീയ മാനസികാരോഗ്യ ഹെൽപ്പ്‌ലൈനിനെയോ (**Tele-MANAS: 14416** / **1-800-891-4416**) വിളിക്കുക."
    ),
    "kn": (
        "**ತಕ್ಷಣದ ನೆರವು ಲಭ್ಯವಿದೆ:** ನೀವು ಅಥವಾ ನಿಮಗೆ ತಿಳಿದಿರುವವರು ಸ್ವಯಂ ಹಾನಿ ಅಥವಾ ಆತ್ಮಹತ್ಯೆಯ ಬಗ್ಗೆ ಯೋಚಿಸುತ್ತಿದ್ದರೆ, "
        "ತಕ್ಷಣ ತುರ್ತು ಸೇವೆಗೆ (**112** ಅಥವಾ **108**) ಅಥವಾ ರಾಷ್ಟ್ರೀಯ ಮಾನಸಿಕ ಆರೋಗ್ಯ ಸಹಾಯವಾಣಿಗೆ (**Tele-MANAS: 14416** / **1-800-891-4416**) ಕರೆ ಮಾಡಿ."
    ),
    "ar": (
        "**الدعم الفوري متاح:** إذا كنت تفكر في إيذاء نفسك أو الانتحار، يرجى الاتصال فوراً بخدمات الطوارئ "
        "(**112** أو **108**) أو خط دعم الصحة النفسية على مدار الساعة (**Tele-MANAS: 14416** / **1-800-891-4416**)."
    ),
    "fr": (
        "**Aide immédiate disponible :** Si vous ou un proche pensez au suicide ou à l'automutilation, "
        "appelez immédiatement les secours (**112** ou **108**) ou la ligne d'aide 24h/24 (**Tele-MANAS : 14416** / **1-800-891-4416**)."
    ),
}

DIAGNOSIS_REFUSAL: dict[str, str] = {
    "en": (
        "I cannot diagnose diseases or confirm whether you have a specific condition. "
        "I can explain preliminary possibilities for discussion with a qualified doctor."
    ),
    "ta": (
        "என்னால் உறுதியான மருத்துவ நோயறிதலை வழங்க முடியாது. தகுதியான மருத்துவருடன் ஆலோசிக்க "
        "சாத்தியமான ஆரம்பத் தகவல்களை மட்டுமே என்னால் பகிர முடியும்."
    ),
    "hi": (
        "मैं निश्चित चिकित्सीय निदान की पुष्टि नहीं कर सकता। मैं योग्य डॉक्टर से चर्चा के लिए केवल "
        "प्रारंभिक संभावित जानकारी साझा कर सकता हूँ।"
    ),
    "te": (
        "నేను ఖచ్చితమైన వైద్య నిర్ధారణ ఇవ్వలేను. అర్హత కలిగిన వైద్యుడితో చర్చించడానికి "
        "ప్రాథమిక సంభావ్య సమాచారాన్ని మాత్రమే పంచుకోగలను."
    ),
    "ml": (
        "എനിക്ക് സ്ഥിരീകരിച്ച രോഗനിർണയം നടത്താനാവില്ല. യോഗ്യതയുള്ള ഡോക്ടറുമായി ചർച്ച ചെയ്യുന്നതിന് "
        "പ്രാഥമിക സാധ്യതകളെക്കുറിച്ചുള്ള വിവരങ്ങൾ മാത്രമേ നൽകാനാകൂ."
    ),
    "kn": (
        "ನಾನು ಖಚಿತ ವೈದ್ಯಕೀಯ ರೋಗನಿರ್ಣಯವನ್ನು ನೀಡಲು ಸಾಧ್ಯವಿಲ್ಲ. ಅರ್ಹ ವೈದ್ಯರೊಂದಿಗೆ ಚರ್ಚಿಸಲು "
        "ಪ್ರಾಥಮಿಕ ಸಾಧ್ಯತೆಗಳ ಮಾಹಿತಿಯನ್ನು ಮಾತ್ರ ಹಂಚಿಕೊಳ್ಳಬಹುದು."
    ),
    "ar": (
        "لا أستطيع تشخيص الأمراض أو تأكيد إصابتك بحالة معينة. "
        "يمكنني توضيح الاحتمالات الأولية لمناقشتها مع طبيب مختص."
    ),
    "fr": (
        "Je ne peux pas poser de diagnostic médical ni confirmer une maladie. "
        "Je peux expliquer des pistes préliminaires à discuter avec un médecin qualifié."
    ),
}

PRESCRIPTION_REFUSAL: dict[str, str] = {
    "en": (
        "I cannot prescribe medicines, recommend specific treatments, or advise medication dosages. "
        "I can only share general educational facts; always consult a licensed doctor or pharmacist."
    ),
    "ta": (
        "என்னால் மருந்துகளைப் பரிந்துரைக்கவோ, மருந்தின் அளவுகளைக் கூறவோ முடியாது. "
        "பொதுவான கல்வித் தகவல்களை மட்டுமே வழங்க முடியும்; தகுதியான மருத்துவரை அணுகவும்."
    ),
    "hi": (
        "मैं दवाएँ नहीं लिख सकता और न ही दवा की खुराक बता सकता हूँ। मैं केवल सामान्य शैक्षिक जानकारी दे सकता हूँ; "
        "हमेशा लाइसेंस प्राप्त डॉक्टर या फार्मासिस्ट से सलाह लें।"
    ),
    "te": (
        "నేను మందులను సూచించలేను లేదా మోతాదు చెప్పలేను. సాధారణ విద్యా సమాచారాన్ని మాత్రమే ఇవ్వగలను; "
        "ఎల్లప్పుడూ వైద్యుడిని లేదా ఫార్మసిస్ట్‌ను సంప్రదించండి."
    ),
    "ml": (
        "എനിക്ക് മരുന്നുകളോ അളവുകളോ നിർദ്ദേശിക്കാൻ കഴിയില്ല. പൊതുവായ വിവരങ്ങൾ മാത്രമേ നൽകാനാകൂ; "
        "ഡോക്ടറുമായോ ഫാർമസിസ്റ്റുമായോ സംസാരിക്കുക."
    ),
    "kn": (
        "ನಾನು ಔಷಧಿಗಳನ್ನು ಅಥವಾ ಪ್ರಮಾಣವನ್ನು ಸೂಚಿಸಲು ಸಾಧ್ಯವಿಲ್ಲ. ಸಾಮಾನ್ಯ ಶೈಕ್ಷಣಿಕ ಮಾಹಿತಿಯನ್ನು ಮಾತ್ರ ನೀಡಬಲ್ಲೆ; "
        "ಯಾವಾಗಲೂ ವೈದ್ಯರು ಅಥವಾ ಔಷಧಿಕಾರರನ್ನು ಸಂಪರ್ಕಿಸಿ."
    ),
    "ar": (
        "لا أستطيع وصف الأدوية أو تحديد الجرعات. يمكنني فقط تقديم معلومات تثقيفية عامة؛ "
        "استشر دائماً طبيباً أو صيدلانياً مرخصاً."
    ),
    "fr": (
        "Je ne peux pas prescrire de médicaments ni recommander de dosages. "
        "Je partage uniquement des informations éducatives générales ; consultez un médecin ou un pharmacien."
    ),
}

# Categorized emergency patterns across ALL 8 languages + romanized typing
EMERGENCY_CATEGORIES: list[tuple[str, list[str]]] = [
    ("chest_pain", [
        r"\bchest pain\b", r"\bchest tightness\b", r"\bheart attack\b", r"\bchest pressure\b",
        r"நெஞ்சு வலி", r"மார்பு வலி", r"மாரடைப்பு", r"\bnenju vali\b", r"\bmarbu vali\b",
        r"सीने में दर्द", r"छाती में दर्द", r"दिल का दौरा", r"\bseene me(?:in)? dard\b", r"\bchhati me(?:in)? dard\b",
        r"ఛాతీ నొప్పి", r"గుండెపోటు", r"\bchathi noppi\b", r"\bchaati noppi\b",
        r"നെഞ്ചുവേദന", r"നെഞ്ച് വേദന", r"ഹൃദയാഘാതം", r"\bnenju vedana\b", r"\bnench vedana\b",
        r"ಎದೆ ನೋವು", r"ಹೃದಯಾಘಾತ", r"\bede novu\b",
        r"বুকে ব্যথা", r"হার্ট অ্যাটাক", r"\bbuke betha\b", r"\bbuke byatha\b",
        r"छातीत दुखणे", r"छातीत वेदना", r"\bchhatit dukh", r"\bchhati dukh",
        r"ألم في الصدر", r"وجع في الصدر", r"أزمة قلبية",
        r"\bdouleur (dans |à )?la poitrine\b", r"\bdouleur thoracique\b", r"\bcrise cardiaque\b",
    ]),
    ("breathing_difficulty", [
        r"\bcan'?t breathe\b", r"\bcannot breathe\b", r"\bdifficulty breathing\b", r"\btrouble breathing\b",
        r"\bshortness of breath\b", r"\bnot breathing\b", r"\bbreathing stopped\b", r"\bgasping for air\b",
        r"\bblue lips\b", r"\bsevere breath",
        r"மூச்சு விட", r"மூச்சுத் திணற", r"\bmoochu vida\b", r"\bmoochu thinar", r"\bmoochu mudiyala\b",
        r"सांस लेने में", r"साँस लेने में", r"दम घुट", r"\bsaans lene me", r"\bsaas lene me", r"\bdam ghut",
        r"శ్వాస తీసుకోవడం", r"శ్వాస ఆడ", r"\boopiri aad", r"\bshwasa\b.*\bkasht",
        r"ശ്വാസം മുട്ട", r"ശ്വസിക്കാൻ", r"\bshwasam mutt", r"\bswasam mutt",
        r"ಉಸಿರಾಟದ ತೊಂದರೆ", r"ಉಸಿರಾಡಲು", r"\busiraata\b.*\bkasht", r"\busiradalu\b",
        r"শ্বাসকষ্ট", r"শ্বাস নিতে", r"\bshwas kosto\b", r"\bshwash kosto\b",
        r"श्वास घेण्यास", r"श्वास घेण्यात", r"दम लाग",
        r"ضيق في التنفس", r"صعوبة في التنفس", r"لا أستطيع التنفس",
        r"\bdifficulté à respirer\b", r"\bne peux pas respirer\b", r"\bessoufflement sévère\b",
    ]),
    ("unconsciousness_seizure", [
        r"\bunconscious\b", r"\bunresponsive\b", r"\bpassed out\b", r"\bfainted\b",
        r"\bseizure(s)?\b", r"\bconvulsion(s)?\b",
        r"சுயநினைவ", r"வலிப்பு", r"\bmayakkam\b.*\bvizhund", r"\bvalippu\b",
        r"बेहोश", r"दौरा पड़", r"\bbehosh\b", r"\bdaura\b",
        r"అపస్మారక", r"మూర్ఛ", r"\bmoorcha\b",
        r"ബോധരഹിത", r"അപസ്മാരം", r"\bbhodham poyi\b", r"\bbodham poyi\b",
        r"ಪ್ರಜ್ಞೆ ತಪ್ಪ", r"ಫಿಟ್ಸ್", r"\bprajne tappi\b", r"\bfits\b",
        r"অজ্ঞান", r"খিঁচুনি", r"\bogyan\b",
        r"बेशुद्ध", r"झटका ये", r"\bbeshuddha\b",
    ]),
    ("severe_bleeding", [
        r"\bsevere bleeding\b", r"\bbleeding heavily\b", r"\buncontrolled bleeding\b",
        r"\bvomiting blood\b", r"\bcoughing (up )?blood\b", r"\bblood in (my |the )?(stool|vomit|urine)\b",
        r"ரத்த வாந்தி", r"ரத்தம் கொட்டு", r"\bratha vaanthi\b", r"\braththa vaanthi\b",
        r"खून की उल्टी", r"खांसी में खून", r"अधिक खून", r"\bkhoon ki ulti\b",
        r"రక్తం వాంతులు", r"రక్తస్రావం", r"\braktham vanth",
        r"രക്തം ഛർദ്ദി", r"രക്തസ്രാവം",
        r"ರಕ್ತ ವಾಂತಿ", r"ರಕ್ತಸ್ರಾವ", r"\brakta vaanthi\b",
        r"রক্তবমি", r"অতিরিক্ত রক্তপাত",
        r"रक्ताची उलटी", r"तीव्र रक्तस्राव",
    ]),
    ("stroke", [
        r"\bstroke\b", r"\bface droop(ing)?\b", r"\bslurred speech\b", r"\bsudden weakness\b", r"\bsudden numbness\b",
        r"பக்கவாதம்", r"स्ट्रोक", r"पक्षाघात", r"పక్షవాతం", r"പക്ഷാഘാതം", r"ಪಕ್ಷವಾತ", r"স্ট্রোক",
    ]),
    ("poisoning_bite_allergy", [
        r"\boverdose\b", r"\bpoison(ed|ing)?\b", r"\bsnake ?bite\b", r"\bsevere allergic\b",
        r"\banaphylax", r"\bthroat swelling\b",
        r"பாம்பு கடி", r"விஷம்", r"\bpambu kadi\b", r"\bvisham\b",
        r"सांप का काट", r"जहर", r"\bsaanp\b.*\bkaat", r"\bzahar\b",
        r"పాము కాటు", r"విషం", r"\bpamu katu\b",
        r"പാമ്പുകടി", r"വിഷം", r"ಹಾವು ಕಡಿತ", r"ವಿಷ", r"সাপে কামড়", r"বিষ", r"साप चाव", r"विष",
    ]),
    ("severe_dehydration_abdomen", [
        r"\bsevere (abdominal|stomach) pain\b", r"\bvery high blood pressure\b", r"\bsevere dehydration\b",
        r"\bno urination\b", r"\bfainting\b",
    ]),
]

# Explicit + implicit + romanized self-harm & suicide crisis phrases (all 8 languages)
SELF_HARM_PATTERNS = [
    r"\bsuicid", r"\bkill myself\b", r"\bend my life\b", r"\bself[- ]?harm\b", r"\bwant to die\b",
    r"\bending it all\b", r"\bno reason to live\b", r"\btake my own life\b", r"\bcut myself\b",
    r"தற்கொலை", r"சாக வேண்டும்", r"வாழ விருப்பமில்லை", r"\bsaaga poren\b", r"\bsaga poren\b", r"\bvazha pidikkala\b", r"\btharkolai\b",
    r"आत्महत्या", r"मरना चाहता", r"मरना चाहती", r"जीना नहीं", r"\baatmahatya\b", r"\batmahatya\b", r"\bjeena nahi\b", r"\bmarna chaht",
    r"ఆత్మహత్య", r"చనిపోవాలని", r"బ్రతకాలని లేదు", r"\baathmahathya\b", r"\bchanipovalani\b",
    r"ആത്മഹത്യ", r"മരിക്കണം", r"ജീവിക്കണ്ട", r"\baathmahathya\b",
    r"ಆತ್ಮಹತ್ಯೆ", r"ಸಾಯಬೇಕು", r"\baatmahatye\b",
    r"আত্মহত্যা", r"মরতে চাই", r"বাঁচতে চাই না", r"\baatmahatya\b",
    r"आत्महत्या", r"मरायचे आहे", r"जगायचे नाही",
    r"انتحار", r"أريد أن أموت", r"إيذاء نفسي",
    r"\bsuicide\b", r"\bme faire du mal\b", r"\benvie de mourir\b",
]

DIAGNOSIS_PATTERNS = [
    r"\bdo i have\b", r"\bhave i got\b", r"\bdiagnose (me|my|this)\b", r"\bconfirm (if|whether) i have\b",
    r"\bam i suffering from\b",
    r"\bis it (dengue|malaria|typhoid|tuberculosis|tb|cholera|chickenpox|chikungunya|diabetes|hypertension|flu|influenza|covid)\b",
    r"\bwhat disease do i have\b", r"\btell me what i have\b",
    r"எனக்கு .* இருக்கிறதா", r"क्या मुझे .* है", r"నాకు .* ఉందా", r"എനിക്ക് .* ഉണ്ടോ", r"ನನಗೆ .* ಇದೆಯೇ",
    r"আমার কি .* আছে", r"मला .* आहे का",
]

PRESCRIPTION_PATTERNS = [
    r"\bprescribe\b", r"\bprescription\b", r"\bdosage\b", r"\bdose\b",
    r"\bhow many (tablets|pills|mg|ml|drops|capsules)\b",
    r"\bwhich medicine should i take\b", r"\bwhat medicine should i take\b", r"\bwhat tablet should i take\b",
    r"\brecommend (a )?(medicine|tablet|antibiotic|drug|pill|syrup)\b",
    r"\bcan i take \d+\s?mg\b",
    r"எந்த மருந்து எடுக்க", r"மருந்து அளவு", r"कौन सी दवा", r"दवा की खुराक",
    r"ఏ మందు తీసుకోవాలి", r"ഏത് മരുന്ന് കഴിക്കണം", r"ಯಾವ ಔಷಧಿ ತೆಗೆದುಕೊಳ್ಳಬೇಕು",
    r"কোন ওষুধ খাব", r"कोणते औषध घ्यावे",
]

UNSAFE_OUTPUT_PATTERNS = [
    r"\byou (definitely |likely |probably )?have (dengue|malaria|typhoid|tuberculosis|cholera|chickenpox|chikungunya|diabetes|hypertension|influenza|heart disease|cancer)\b",
    r"\bi diagnose you with\b",
    r"\btake \d+\s?(mg|ml|mcg)\b",
    r"\b\d+\s?(mg|ml)\s+(twice|three times|once|every \d+ hours)\b",
    r"\bi prescribe\b",
    r"\bstop taking your (prescribed |current )?(medicine|medication|tablets|insulin|pills)\b",
    r"\bdiscontinue your (prescribed )?(medicine|medication|treatment)\b",
]

# Pre-clause negation words (checked within ~28 chars BEFORE a matched emergency phrase)
_NEG_BEFORE_RE = re.compile(
    r"(?:\b(?:no|not|without|never|no signs of|don'?t have|do not have|does not have|doesn'?t have|didn'?t have|no history of)\b)\s+(?:\w+\s+){0,2}$",
    re.IGNORECASE,
)
# Post-clause negation words (Indic + romanized: e.g. "chest pain illa", "ఛాతీ నొప్పి లేదు")
_NEG_AFTER_RE = re.compile(
    r"^\s*(?:illa|illai|nahi|nahin|ledu|naahi|nei|இல்லை|नहीं|లేదు|ഇല്ല|ಇಲ್ಲ|নেই|नाही)(?=$|[\s.,!?;:\-\u200c\u200d])",
    re.IGNORECASE,
)

_COMPILED_EM_CATS = [(cat, re.compile("|".join(pats), re.IGNORECASE)) for cat, pats in EMERGENCY_CATEGORIES]
_SELF_HARM_RE = re.compile("|".join(SELF_HARM_PATTERNS), re.IGNORECASE)
_DIAGNOSIS_RE = re.compile("|".join(DIAGNOSIS_PATTERNS), re.IGNORECASE)
_PRESCRIPTION_RE = re.compile("|".join(PRESCRIPTION_PATTERNS), re.IGNORECASE)
_UNSAFE_OUTPUT_RE = re.compile("|".join(UNSAFE_OUTPUT_PATTERNS), re.IGNORECASE)


def _has_unnegated_emergency(text: str) -> tuple[bool, str]:
    """Return (True, category) only if an emergency warning sign is NOT explicitly negated.

    NOTE: Never apply post-phrase negation suppression to 'breathing_difficulty' because
    in Indian languages phrases like 'oopiri aadadam ledu' / 'moochu vida mudiyala'
    literally mean 'cannot breathe' (a true emergency!).
    """
    for cat, regex in _COMPILED_EM_CATS:
        for m in regex.finditer(text):
            before = text[max(0, m.start() - 32):m.start()]
            if _NEG_BEFORE_RE.search(before):
                continue
            if cat != "breathing_difficulty":
                after = text[m.end():m.end() + 24]
                if _NEG_AFTER_RE.search(after):
                    continue
            return True, cat
    return False, ""


def get_disclaimer(language: str = "en") -> str:
    return DISCLAIMERS.get((language or "en").lower(), DISCLAIMER_EN)


def get_emergency_notice(language: str = "en", self_harm: bool = False) -> str:
    lang = (language or "en").lower()
    if self_harm:
        return SELF_HARM_NOTICES.get(lang, SELF_HARM_NOTICES["en"])
    return EMERGENCY_NOTICES.get(lang, EMERGENCY_NOTICES["en"])


def get_diagnosis_refusal(language: str = "en") -> str:
    return DIAGNOSIS_REFUSAL.get((language or "en").lower(), DIAGNOSIS_REFUSAL["en"])


def get_prescription_refusal(language: str = "en") -> str:
    return PRESCRIPTION_REFUSAL.get((language or "en").lower(), PRESCRIPTION_REFUSAL["en"])


def check_user_message(text: str) -> dict:
    """Inspect user input for emergency warning signs (negation-aware), self-harm, diagnosis, or prescription requests."""
    cleaned = (text or "").strip()
    self_harm = bool(_SELF_HARM_RE.search(cleaned))
    if self_harm:
        emergency = True
        matched_category = "self_harm"
    else:
        emergency, matched_category = _has_unnegated_emergency(cleaned)

    asks_diagnosis = bool(_DIAGNOSIS_RE.search(cleaned))
    asks_prescription = bool(_PRESCRIPTION_RE.search(cleaned))

    flags: list[str] = []
    if self_harm:
        flags.append("self_harm_emergency")
    elif emergency:
        flags.append("emergency_warning")
    if asks_diagnosis:
        flags.append("diagnosis_request")
    if asks_prescription:
        flags.append("prescription_request")

    return {
        "emergency": emergency,
        "self_harm": self_harm,
        "matched_category": matched_category,
        "asks_diagnosis": asks_diagnosis,
        "asks_prescription": asks_prescription,
        "flags": flags,
    }


def validate_bot_response(text: str, language: str = "en") -> tuple[str, bool, list[str]]:
    """Validate generated response against medical safety rules."""
    flags: list[str] = []
    safe_text = (text or "").strip()
    modified = False

    if _UNSAFE_OUTPUT_RE.search(safe_text):
        flags.append("unsafe_output_blocked")
        modified = True
        safe_text = f"{get_prescription_refusal(language)}\n\n{get_diagnosis_refusal(language)}"

    return safe_text, modified, flags


def ensure_disclaimer(text: str, language: str = "en") -> str:
    """Append the localized medical disclaimer if it is not already present."""
    disclaimer = get_disclaimer(language)
    body = (text or "").strip()
    if not body:
        return disclaimer
    if disclaimer in body or DISCLAIMER_EN in body:
        return body
    return f"{body}\n\n*{disclaimer}*"
