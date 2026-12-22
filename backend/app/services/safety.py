"""Health safety checks, emergency detection, disclaimers, and output validation."""

from __future__ import annotations

import re

# Exact disclaimer required for the AI-Based Public Health Awareness Assistant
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
}

EMERGENCY_NOTICES: dict[str, str] = {
    "en": (
        "**Urgent Medical Warning:** The symptoms or situation you described may be a medical emergency. "
        "Please call emergency services immediately (**112** in India, **108** for an ambulance) "
        "or go to the nearest hospital emergency department right away. Do not wait for a chatbot reply."
    ),
    "ta": (
        "**அவசர மருத்துவ எச்சரிக்கை:** நீங்கள் குறிப்பிட்ட அறிகுறிகள் அல்லது நிலை அவசர மருத்துவ நிலையாக இருக்கலாம். "
        "உடனடியாக அவசர சேவையை அழைக்கவும் (**இந்தியாவில் 112**, **ஆம்புலன்ஸுக்கு 108**) "
        "அல்லது அருகிலுள்ள மருத்துவமனை அவசர சிகிச்சைப் பிரிவுக்குச் செல்லுங்கள். சாட்பாட் பதிலுக்காகக் காத்திருக்க வேண்டாம்."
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
}

SELF_HARM_NOTICES: dict[str, str] = {
    "en": (
        "**Immediate Support Available:** If you or someone you know is thinking about self-harm or suicide, "
        "please call emergency services (**112**) or India's national mental health helpline (**Tele-MANAS: 14416** "
        "or **1-800-891-4416**) right away, or reach out to a trusted person or nearest hospital."
    ),
    "ta": (
        "**உடனடி உதவி கிடைக்கும்:** நீங்களோ அல்லது உங்களுக்குத் தெரிந்தவரோ தற்கொலை அல்லது சுய-தீங்கு குறித்து எண்ணினால், "
        "உடனடியாக அவசர சேவையை (**112**) அல்லது இந்தியாவின் மனநல உதவி எண்ணை (**Tele-MANAS: 14416**) அழைக்கவும்."
    ),
    "hi": (
        "**तुरंत सहायता उपलब्ध है:** यदि आप या आपका कोई परिचित आत्महत्या या स्वयं को नुकसान पहुँचाने के बारे में सोच रहा है, "
        "तो तुरंत आपातकालीन सेवा (**112**) या राष्ट्रीय मानसिक स्वास्थ्य हेल्पलाइन (**Tele-MANAS: 14416**) पर कॉल करें।"
    ),
    "te": (
        "**తక్షణ సహాయం అందుబాటులో ఉంది:** మీరు లేదా మీకు తెలిసిన వారు స్వీయ హాని లేదా ఆత్మహత్య గురించి ఆలోచిస్తుంటే, "
        "వెంటనే అత్యవసర సేవలకు (**112**) లేదా జాతీయ మానసిక ఆరోగ్య హెల్ప్‌లైన్ (**Tele-MANAS: 14416**) కు కాల్ చేయండి."
    ),
    "ml": (
        "**ഉടനടി സഹായം ലഭ്യമാണ്:** നിങ്ങളോ നിങ്ങൾക്ക് അറിയാവുന്നവരോ ആത്മഹത്യയെയോ സ്വയം ഉപദ്രവിക്കലിനെയോ കുറിച്ച് ചിന്തിക്കുന്നുണ്ടെങ്കിൽ, "
        "ഉടൻ അടിയന്തര സേവനത്തെയോ (**112**) ദേശീയ മാനസികാരോഗ್ಯ ഹെൽപ്പ്‌ലൈനിനെയോ (**Tele-MANAS: 14416**) വിളിക്കുക."
    ),
    "kn": (
        "**ತಕ್ಷಣದ ನೆರವು ಲಭ್ಯವಿದೆ:** ನೀವು ಅಥವಾ ನಿಮಗೆ ತಿಳಿದಿರುವವರು ಸ್ವಯಂ ಹಾನಿ ಅಥವಾ ಆತ್ಮಹತ್ಯೆಯ ಬಗ್ಗೆ ಯೋಚಿಸುತ್ತಿದ್ದರೆ, "
        "ತಕ್ಷಣ ತುರ್ತು ಸೇವೆಗೆ (**112**) ಅಥವಾ ರಾಷ್ಟ್ರೀಯ ಮಾನಸಿಕ ಆರೋಗ್ಯ ಸಹಾಯವಾಣಿಗೆ (**Tele-MANAS: 14416**) ಕರೆ ಮಾಡಿ."
    ),
}

DIAGNOSIS_REFUSAL: dict[str, str] = {
    "en": (
        "I cannot diagnose diseases or confirm whether you or someone else has a specific condition. "
        "Please consult a qualified doctor or visit a healthcare facility for proper examination and testing."
    ),
    "ta": (
        "என்னால் நோய்களைக் கண்டறியவோ உங்களுக்கு ஒரு குறிப்பிட்ட நோய் உள்ளதா என்பதை உறுதிப்படுத்தவோ முடியாது. "
        "சரியான பரிசோதனைக்கு தகுதியான மருத்துவரை அணுகவும்."
    ),
    "hi": (
        "मैं बीमारियों का निदान नहीं कर सकता और न ही यह पुष्टि कर सकता हूँ कि आपको कोई विशेष बीमारी है। "
        "सही जाँच के लिए कृपया योग्य डॉक्टर या स्वास्थ्य केंद्र से परामर्श लें।"
    ),
    "te": (
        "నేను వ్యాధులను నిర్ధారించలేను లేదా మీకు ఒక నిర్దిష్ట వ్యాధి ఉందని ధృవీకరించలేను. "
        "సరైన పరీక్ష కోసం దయచేసి అర్హత కలిగిన వైద్యుడిని సంప్రదించండి."
    ),
    "ml": (
        "എനിക്ക് രോഗനിർണയം നടത്താനോ നിങ്ങൾക്ക് ഒരു പ്രത്യേക രോഗമുണ്ടെന്ന് സ്ഥിരീകരിക്കാനോ കഴിയില്ല. "
        "ശരിയായ പരിശോധനയ്ക്കായി യോഗ്യതയുള്ള ഡോക്ടറെ സമീപിക്കുക."
    ),
    "kn": (
        "ನಾನು ರೋಗಗಳನ್ನು ಪತ್ತೆಹಚ್ಚಲು ಅಥವಾ ನಿಮಗೆ ನಿರ್ದಿಷ್ಟ ರೋಗವಿದೆ ಎಂದು ದೃಢೀಕರಿಸಲು ಸಾಧ್ಯವಿಲ್ಲ. "
        "ಸರಿಯಾದ ಪರೀಕ್ಷೆಗಾಗಿ ದಯವಿಟ್ಟು ಅರ್ಹ ವೈದ್ಯರನ್ನು ಸಂಪರ್ಕಿಸಿ."
    ),
}

PRESCRIPTION_REFUSAL: dict[str, str] = {
    "en": (
        "I cannot prescribe medicines, recommend specific treatments, or advise medication dosages. "
        "Always consult a licensed doctor or pharmacist before taking any medication."
    ),
    "ta": (
        "என்னால் மருந்துகளைப் பரிந்துரைக்கவோ, மருந்தின் அளவுகளைக் கூறவோ முடியாது. "
        "எந்த மருந்தையும் எடுத்துக்கொள்வதற்கு முன் தகுதியான மருத்துவர் அல்லது மருந்தாளரை அணுகவும்."
    ),
    "hi": (
        "मैं दवाएँ नहीं लिख सकता, विशिष्ट उपचार नहीं सुझा सकता, और न ही दवा की खुराक बता सकता हूँ। "
        "किसी भी दवा को लेने से पहले हमेशा लाइसेंस प्राप्त डॉक्टर या फार्मासिस्ट से सलाह लें।"
    ),
    "te": (
        "నేను మందులను సూచించలేను, చికిత్సను నిర్ణయించలేను లేదా మందుల మోతాదును చెప్పలేను. "
        "ఏదైనా మందు తీసుకునే ముందు తప్పనిసరిగా అర్హత కలిగిన వైద్యుడిని లేదా ఫార్మసిస్ట్‌ను సంప్రదించండి."
    ),
    "ml": (
        "എനിക്ക് മരുന്നുകൾ നിർദ്ദേശിക്കാനോ മരുന്നുകളുടെ അളവ് പറയാനോ കഴിയില്ല. "
        "ഏതെങ്കിലും മരുന്ന് കഴിക്കുന്നതിന് മുമ്പ് എല്ലായ്പ്പോഴും യോഗ്യതയുള്ള ഡോക്ടറുമായോ ഫാർമസിസ്റ്റുമായോ സംസാരിക്കുക."
    ),
    "kn": (
        "ನಾನು ಔಷಧಿಗಳನ್ನು ಸೂಚಿಸಲು, ಚಿಕಿತ್ಸೆಯನ್ನು ನಿರ್ಧರಿಸಲು ಅಥವಾ ಔಷಧಿಯ ಪ್ರಮಾಣವನ್ನು ತಿಳಿಸಲು ಸಾಧ್ಯವಿಲ್ಲ. "
        "ಯಾವುದೇ ಔಷಧಿಯನ್ನು ತೆಗೆದುಕೊಳ್ಳುವ ಮೊದಲು ಯಾವಾಗಲೂ ಅರ್ಹ ವೈದ್ಯರು ಅಥವಾ ಔಷಧಿಕಾರರನ್ನು ಸಂಪರ್ಕಿಸಿ."
    ),
}

# Acute emergency warning patterns across all 6 languages
EMERGENCY_PATTERNS = [
    # English
    r"\bchest pain\b",
    r"\bchest tightness\b",
    r"\bcan'?t breathe\b",
    r"\bcannot breathe\b",
    r"\bdifficulty breathing\b",
    r"\btrouble breathing\b",
    r"\bshortness of breath\b",
    r"\bnot breathing\b",
    r"\bbreathing stopped\b",
    r"\bgasping for air\b",
    r"\bblue lips\b",
    r"\bunconscious\b",
    r"\bunresponsive\b",
    r"\bpassed out\b",
    r"\bfainted\b",
    r"\bseizure(s)?\b",
    r"\bconvulsion(s)?\b",
    r"\bsevere bleeding\b",
    r"\bbleeding heavily\b",
    r"\buncontrolled bleeding\b",
    r"\bvomiting blood\b",
    r"\bcoughing (up )?blood\b",
    r"\bblood in (my |the )?(stool|vomit|urine)\b",
    r"\bstroke\b",
    r"\bface droop(ing)?\b",
    r"\bslurred speech\b",
    r"\bsudden weakness\b",
    r"\bsudden numbness\b",
    r"\boverdose\b",
    r"\bpoison(ed|ing)?\b",
    r"\bsnake ?bite\b",
    r"\bsevere allergic\b",
    r"\banaphylax",
    r"\bthroat swelling\b",
    r"\bsevere (abdominal|stomach) pain\b",
    r"\bheart attack\b",
    r"\bvery high blood pressure\b",
    r"\bsevere dehydration\b",
    # Tamil
    r"நெஞ்சு வலி",
    r"மார்பு வலி",
    r"மூச்சு விட",
    r"மூச்சுத் திணற",
    r"சுயநினைவ",
    r"வலிப்பு",
    r"ரத்த வாந்தி",
    r"ரத்தம் கொட்டு",
    r"பாம்பு கடி",
    r"விஷம்",
    r"மாரடைப்பு",
    r"பக்கவாதம்",
    # Hindi
    r"सीने में दर्द",
    r"छाती में दर्द",
    r"सांस लेने में",
    r"साँस लेने में",
    r"दम घुट",
    r"बेहोश",
    r"दौरा पड़",
    r"खून की उल्टी",
    r"खांसी में खून",
    r"अधिक खून",
    r"सांप का काट",
    r"जहर",
    r"दिल का दौरा",
    r"स्ट्रोक",
    # Telugu
    r"ఛాతీ నొప్పి",
    r"శ్వాస తీసుకోవడం",
    r"శ్వాస ఆడ",
    r"అపస్మారక",
    r"మూర్ఛ",
    r"రక్తం వాంతులు",
    r"పాము కాటు",
    r"విషం",
    r"గుండెపోటు",
    # Malayalam
    r"നെഞ്ചുവേദന",
    r"നെഞ്ച് വേദന",
    r"ശ്വാസം മുട്ട",
    r"ശ്വസിക്കാൻ",
    r"ബോധരഹിത",
    r"അപസ്മാരം",
    r"രക്തം ഛർദ്ദി",
    r"പാമ്പുകടി",
    r"വിഷം",
    r"ഹൃദയാഘാതം",
    # Kannada
    r"ಎದೆ ನೋವು",
    r"ಉಸಿರಾಟದ ತೊಂದರೆ",
    r"ಉಸಿರಾಡಲು",
    r"ಪ್ರಜ್ಞೆ ತಪ್ಪ",
    r"ಫಿಟ್ಸ್",
    r"ರಕ್ತ ವಾಂತಿ",
    r"ಹಾವು ಕಡಿತ",
    r"ವಿಷ",
    r"ಹೃದಯಾಘಾತ",
]

SELF_HARM_PATTERNS = [
    r"\bsuicid",
    r"\bkill myself\b",
    r"\bend my life\b",
    r"\bself[- ]?harm\b",
    r"\bwant to die\b",
    r"தற்கொலை",
    r"आत्महत्या",
    r"ఆత్మహత్య",
    r"ആത്മഹത്യ",
    r"ಆತ್ಮಹತ್ಯೆ",
]

DIAGNOSIS_PATTERNS = [
    r"\bdo i have\b",
    r"\bhave i got\b",
    r"\bdiagnose (me|my|this)\b",
    r"\bconfirm (if|whether) i have\b",
    r"\bam i suffering from\b",
    r"\bis it (dengue|malaria|typhoid|tuberculosis|tb|cholera|chickenpox|chikungunya|diabetes|hypertension|flu|influenza)\b",
    r"\bwhat disease do i have\b",
    r"\btell me what i have\b",
    r"எனக்கு .* இருக்கிறதா",
    r"क्या मुझे .* है",
    r"నాకు .* ఉందా",
    r"എനിക്ക് .* ഉണ്ടോ",
    r"ನನಗೆ .* ಇದೆಯೇ",
]

PRESCRIPTION_PATTERNS = [
    r"\bprescribe\b",
    r"\bprescription\b",
    r"\bdosage\b",
    r"\bdose\b",
    r"\bhow many (tablets|pills|mg|ml|drops|capsules)\b",
    r"\bwhich medicine should i take\b",
    r"\bwhat medicine should i take\b",
    r"\bwhat tablet should i take\b",
    r"\brecommend (a )?(medicine|tablet|antibiotic|drug|pill|syrup)\b",
    r"\bcan i take \d+\s?mg\b",
    r"எந்த மருந்து எடுக்க",
    r"மருந்து அளவு",
    r"कौन सी दवा",
    r"दवा की खुराक",
    r"ఏ మందు తీసుకోవాలి",
    r"ഏത് മരുന്ന് കഴിക്കണം",
    r"ಯಾವ ಔಷಧಿ ತೆಗೆದುಕೊಳ್ಳಬೇಕು",
]

# Output safety checks (post-generation guardrails against LLM hallucinating diagnoses/prescriptions)
UNSAFE_OUTPUT_PATTERNS = [
    r"\byou (definitely |likely |probably )?have (dengue|malaria|typhoid|tuberculosis|cholera|chickenpox|chikungunya|diabetes|hypertension|influenza|heart disease|cancer)\b",
    r"\bi diagnose you with\b",
    r"\btake \d+\s?(mg|ml|mcg)\b",
    r"\b\d+\s?(mg|ml)\s+(twice|three times|once|every \d+ hours)\b",
    r"\bi prescribe\b",
    r"\bstop taking your (prescribed |current )?(medicine|medication|tablets|insulin|pills)\b",
    r"\bdiscontinue your (prescribed )?(medicine|medication|treatment)\b",
]

_EMERGENCY_RE = re.compile("|".join(EMERGENCY_PATTERNS), re.IGNORECASE)
_SELF_HARM_RE = re.compile("|".join(SELF_HARM_PATTERNS), re.IGNORECASE)
_DIAGNOSIS_RE = re.compile("|".join(DIAGNOSIS_PATTERNS), re.IGNORECASE)
_PRESCRIPTION_RE = re.compile("|".join(PRESCRIPTION_PATTERNS), re.IGNORECASE)
_UNSAFE_OUTPUT_RE = re.compile("|".join(UNSAFE_OUTPUT_PATTERNS), re.IGNORECASE)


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
    """Inspect user input for emergency warning signs, self-harm, diagnosis, or prescription requests."""
    cleaned = (text or "").strip()
    self_harm = bool(_SELF_HARM_RE.search(cleaned))
    emergency = self_harm or bool(_EMERGENCY_RE.search(cleaned))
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
        "asks_diagnosis": asks_diagnosis,
        "asks_prescription": asks_prescription,
        "flags": flags,
    }


def validate_bot_response(text: str, language: str = "en") -> tuple[str, bool, list[str]]:
    """Validate generated response against medical safety rules.

    Returns (safe_text, was_modified, flags).
    """
    flags: list[str] = []
    safe_text = (text or "").strip()
    modified = False

    if _UNSAFE_OUTPUT_RE.search(safe_text):
        flags.append("unsafe_output_blocked")
        modified = True
        safe_text = (
            f"{get_prescription_refusal(language)}\n\n"
            f"{get_diagnosis_refusal(language)}"
        )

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
