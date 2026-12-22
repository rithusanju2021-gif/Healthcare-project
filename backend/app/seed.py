"""Idempotent database initialization and seeding script for Arogya AI."""

from __future__ import annotations

import json
import os
import secrets

from app.extensions import bcrypt, db
from app.models import (
    Admin,
    Disease,
    DiseaseTranslation,
    FAQ,
    HealthInfo,
    Language,
    Prevention,
    Source,
    Symptom,
    User,
    WarningSign,
)
from app.seed_data_translations import DISEASE_TRANSLATIONS
from app.services.nlp_engine import invalidate_nlp_index

LANGUAGES_SEED = [
    {"code": "en", "name": "English", "native_name": "English", "speech_code": "en-IN", "enabled": True},
    {"code": "ta", "name": "Tamil", "native_name": "தமிழ்", "speech_code": "ta-IN", "enabled": True},
    {"code": "hi", "name": "Hindi", "native_name": "हिन्दी", "speech_code": "hi-IN", "enabled": True},
    {"code": "te", "name": "Telugu", "native_name": "తెలుగు", "speech_code": "te-IN", "enabled": True},
    {"code": "ml", "name": "Malayalam", "native_name": "മലയാളം", "speech_code": "ml-IN", "enabled": True},
    {"code": "kn", "name": "Kannada", "native_name": "ಕನ್ನಡ", "speech_code": "kn-IN", "enabled": True},
    {"code": "bn", "name": "Bengali", "native_name": "বাংলা", "speech_code": "bn-IN", "enabled": True},
    {"code": "mr", "name": "Marathi", "native_name": "मराठी", "speech_code": "mr-IN", "enabled": True},
]

SOURCES_SEED = [
    {
        "key": "who_dengue",
        "name": "WHO — Dengue and Severe Dengue",
        "url": "https://www.who.int/news-room/fact-sheets/detail/dengue-and-severe-dengue",
        "organization": "World Health Organization",
        "description": "Global fact sheet covering dengue transmission, symptoms, warning signs, and prevention.",
    },
    {
        "key": "who_malaria",
        "name": "WHO — Malaria Fact Sheet",
        "url": "https://www.who.int/news-room/fact-sheets/detail/malaria",
        "organization": "World Health Organization",
        "description": "World Health Organization guidance on malaria prevention, symptoms, and early diagnosis.",
    },
    {
        "key": "who_diabetes",
        "name": "WHO — Diabetes Fact Sheet",
        "url": "https://www.who.int/news-room/fact-sheets/detail/diabetes",
        "organization": "World Health Organization",
        "description": "Overview of diabetes symptoms, risk factors, lifestyle prevention, and screening.",
    },
    {
        "key": "who_hypertension",
        "name": "WHO — Hypertension Fact Sheet",
        "url": "https://www.who.int/news-room/fact-sheets/detail/hypertension",
        "organization": "World Health Organization",
        "description": "Public health guidance on high blood pressure, risk reduction, and regular monitoring.",
    },
    {
        "key": "who_tb",
        "name": "WHO — Tuberculosis Fact Sheet",
        "url": "https://www.who.int/news-room/fact-sheets/detail/tuberculosis",
        "organization": "World Health Organization",
        "description": "WHO guidance on pulmonary tuberculosis transmission, symptoms, and prevention.",
    },
    {
        "key": "who_typhoid",
        "name": "WHO — Typhoid Fact Sheet",
        "url": "https://www.who.int/news-room/fact-sheets/detail/typhoid",
        "organization": "World Health Organization",
        "description": "WHO fact sheet on typhoid fever, safe water, sanitation, and vaccination.",
    },
    {
        "key": "who_flu",
        "name": "WHO — Seasonal Influenza",
        "url": "https://www.who.int/news-room/fact-sheets/detail/influenza-(seasonal)",
        "organization": "World Health Organization",
        "description": "Guidance on seasonal influenza symptoms, hygiene precautions, and annual vaccination.",
    },
    {
        "key": "who_cholera",
        "name": "WHO — Cholera Fact Sheet",
        "url": "https://www.who.int/news-room/fact-sheets/detail/cholera",
        "organization": "World Health Organization",
        "description": "WHO guidance on cholera prevention, oral rehydration solution (ORS), and safe water.",
    },
    {
        "key": "who_chikungunya",
        "name": "WHO — Chikungunya Fact Sheet",
        "url": "https://www.who.int/news-room/fact-sheets/detail/chikungunya",
        "organization": "World Health Organization",
        "description": "WHO overview of chikungunya transmission by Aedes mosquitoes, symptoms, and control.",
    },
    {
        "key": "who_varicella",
        "name": "WHO — Varicella (Chickenpox)",
        "url": "https://www.who.int/teams/health-product-policy-and-standards/standards-and-specifications/vaccine-standardization/varicella",
        "organization": "World Health Organization",
        "description": "World Health Organization reference on varicella (chickenpox) prevention and vaccination.",
    },
    {
        "key": "mohfw",
        "name": "Ministry of Health and Family Welfare (MoHFW), India",
        "url": "https://mohfw.gov.in/",
        "organization": "Government of India — MoHFW",
        "description": "Official public health advisories and national health programmes in India.",
    },
    {
        "key": "ncvbdc",
        "name": "NCVBDC — National Center for Vector Borne Diseases Control, India",
        "url": "https://ncvbdc.mohfw.gov.in/",
        "organization": "MoHFW, Government of India",
        "description": "India's national programme for dengue, malaria, and chikungunya prevention and control.",
    },
    {
        "key": "ntep",
        "name": "Central TB Division (NTEP), India",
        "url": "https://tbcindia.mohfw.gov.in/",
        "organization": "MoHFW, Government of India",
        "description": "India's National Tuberculosis Elimination Programme guidance and public awareness.",
    },
]

DISEASES_SEED = [
    {
        "slug": "dengue",
        "name": "Dengue",
        "category": "Mosquito-borne",
        "description": "A viral infection spread by Aedes mosquitoes that bite mostly during the day.",
        "overview": (
            "Dengue is a mosquito-borne viral illness common in tropical and subtropical climates, including India. "
            "While many cases are mild, some can develop into severe dengue requiring urgent hospital care."
        ),
        "causes": (
            "Caused by dengue viruses (DENV-1 to DENV-4) transmitted through the bite of infected female "
            "Aedes aegypti and Aedes albopictus mosquitoes, which breed in clean stagnant water around homes."
        ),
        "symptoms": [
            "Sudden high fever",
            "Severe headache and pain behind the eyes",
            "Muscle, bone, and joint pain",
            "Nausea and vomiting",
            "Skin rash appearing a few days after fever onset",
            "Extreme tiredness",
        ],
        "prevention": [
            "Empty, scrub, and cover containers holding stagnant water at least once a week",
            "Use mosquito repellent and wear long-sleeved light-coloured clothing during the day",
            "Install window and door screens and use bed nets for daytime naps",
            "Clear water from flowerpots, coolers, tyres, and roof gutters regularly",
        ],
        "warning_signs": [
            "Severe abdominal pain or tenderness",
            "Persistent vomiting",
            "Bleeding from gums, nose, or blood in vomit or stool",
            "Extreme drowsiness, restlessness, or faintness",
            "Difficulty breathing or cold, clammy skin",
        ],
        "sources": ["who_dengue", "ncvbdc", "mohfw"],
    },
    {
        "slug": "malaria",
        "name": "Malaria",
        "category": "Mosquito-borne",
        "description": "A parasitic infection passed on by the bite of infected Anopheles mosquitoes.",
        "overview": (
            "Malaria is a preventable and treatable disease caused by Plasmodium parasites. Early testing "
            "and prompt medical care are critical to prevent severe complications."
        ),
        "causes": (
            "Transmitted by the bite of infected female Anopheles mosquitoes, which bite mainly between dusk and dawn."
        ),
        "symptoms": [
            "Fever with chills, shivering, and sweating",
            "Headache",
            "Nausea and vomiting",
            "Tiredness and body aches",
        ],
        "prevention": [
            "Sleep under insecticide-treated mosquito nets",
            "Drain standing water near homes and keep surroundings clean",
            "Use mosquito repellent and protective clothing in the evening and at night",
            "Get tested promptly for any fever in a malaria-risk area",
        ],
        "warning_signs": [
            "Confusion, extreme drowsiness, or unconsciousness",
            "Seizures or convulsions",
            "Difficulty breathing",
            "Yellowing of eyes or skin (jaundice) or very dark urine",
            "Persistent vomiting preventing fluid intake",
        ],
        "sources": ["who_malaria", "ncvbdc", "mohfw"],
    },
    {
        "slug": "diabetes",
        "name": "Diabetes",
        "category": "Non-communicable",
        "description": "A long-term condition in which blood sugar stays too high.",
        "overview": (
            "Diabetes occurs when the pancreas does not produce enough insulin or when the body cannot "
            "effectively use the insulin it produces. Regular screening and healthy habits help prevent or manage it."
        ),
        "causes": (
            "Involves a combination of genetic predisposition, aging, physical inactivity, overweight or obesity, "
            "and unhealthy dietary patterns (especially high intake of refined sugars and ultra-processed foods)."
        ),
        "symptoms": [
            "Increased thirst and frequent urination",
            "Unexplained weight loss",
            "Persistent tiredness and weakness",
            "Blurred vision",
            "Slow-healing cuts or frequent infections",
        ],
        "prevention": [
            "Maintain a healthy body weight",
            "Be physically active on most days of the week (at least 150 minutes/week of moderate activity)",
            "Choose whole foods, vegetables, and fibre while limiting sugary drinks",
            "Avoid tobacco and attend regular blood sugar screening, especially with a family history",
        ],
        "warning_signs": [
            "Severe drowsiness, confusion, or loss of consciousness",
            "Persistent vomiting and abdominal pain",
            "Rapid, deep breathing or fruity-smelling breath",
            "Sudden vision changes or signs of severe foot infection",
        ],
        "sources": ["who_diabetes", "mohfw"],
    },
    {
        "slug": "hypertension",
        "name": "Hypertension",
        "category": "Non-communicable",
        "description": "High blood pressure, often called a silent condition because it may cause no symptoms.",
        "overview": (
            "Hypertension means the force of blood pushing against artery walls is consistently too high. "
            "Without regular checks, it increases the risk of heart disease, stroke, and kidney damage."
        ),
        "causes": (
            "Common risk factors include excess salt intake, physical inactivity, overweight, tobacco use, "
            "harmful alcohol consumption, chronic stress, kidney conditions, and family history."
        ),
        "symptoms": [
            "Often causes no noticeable symptoms",
            "Headaches or dizziness in some people",
            "Nosebleeds or blurred vision when blood pressure is very high",
            "Chest discomfort or shortness of breath in severe elevations",
        ],
        "prevention": [
            "Reduce salt in cooking and limit packaged salty foods",
            "Stay physically active and maintain a healthy weight",
            "Avoid tobacco and limit or avoid alcohol",
            "Have blood pressure checked regularly at a clinic or health centre",
        ],
        "warning_signs": [
            "Chest pain, pressure, or tightness",
            "Shortness of breath",
            "Sudden severe headache, confusion, or vision loss",
            "Face drooping, arm weakness, or slurred speech (possible stroke signs)",
        ],
        "sources": ["who_hypertension", "mohfw"],
    },
    {
        "slug": "tuberculosis",
        "name": "Tuberculosis",
        "category": "Respiratory",
        "description": "A bacterial infection that mainly affects the lungs and spreads through the air.",
        "overview": (
            "Tuberculosis (TB) is caused by Mycobacterium tuberculosis. It is preventable and curable "
            "with early diagnosis and completion of the full supervised medical treatment course."
        ),
        "causes": (
            "Spreads through the air when a person with active pulmonary TB coughs, sneezes, or speaks, "
            "releasing bacteria-containing droplets."
        ),
        "symptoms": [
            "Persistent cough lasting more than two weeks",
            "Fever, especially mild evening fever",
            "Night sweats",
            "Unexplained weight loss and loss of appetite",
            "Blood in sputum (in some cases)",
        ],
        "prevention": [
            "Get tested promptly if a cough lasts longer than two weeks",
            "Always complete the full prescribed course of TB treatment under medical guidance",
            "Cover coughs and sneezes and keep living spaces well ventilated",
            "Ensure BCG vaccination for infants as per the national immunization schedule",
        ],
        "warning_signs": [
            "Coughing up blood",
            "Difficulty breathing or shortness of breath",
            "Severe chest pain",
            "Extreme weakness, high persistent fever, or rapid weight loss",
        ],
        "sources": ["who_tb", "ntep", "mohfw"],
    },
    {
        "slug": "typhoid",
        "name": "Typhoid",
        "category": "Water and food-borne",
        "description": "A bacterial infection caused by Salmonella Typhi, spread through contaminated food and water.",
        "overview": (
            "Typhoid fever is a systemic bacterial illness associated with unsafe water, inadequate sanitation, "
            "and poor food hygiene. Early medical care helps prevent serious intestinal complications."
        ),
        "causes": (
            "Caused by Salmonella enterica serovar Typhi, transmitted by ingesting food or water contaminated "
            "with the faeces of an infected person or carrier."
        ),
        "symptoms": [
            "Prolonged fever that gradually rises over several days",
            "Weakness and severe tiredness",
            "Headache",
            "Stomach pain",
            "Constipation or diarrhoea",
            "Loss of appetite",
        ],
        "prevention": [
            "Drink boiled, filtered, or safely treated water",
            "Wash hands thoroughly with soap before eating and after using the toilet",
            "Eat freshly cooked food served hot and avoid unwashed raw produce",
            "Consider typhoid vaccination, especially in higher-risk areas",
        ],
        "warning_signs": [
            "Persistent very high fever",
            "Severe abdominal pain or swelling",
            "Confusion, delirium, or extreme lethargy",
            "Blood in stool or black tarry stools",
        ],
        "sources": ["who_typhoid", "mohfw"],
    },
    {
        "slug": "influenza",
        "name": "Influenza",
        "category": "Respiratory",
        "description": "A contagious viral infection of the nose, throat and lungs, also called the flu.",
        "overview": (
            "Seasonal influenza spreads easily from person to person through respiratory droplets. "
            "Most healthy people recover within a week or two, though older adults, young children, "
            "pregnant women, and people with chronic conditions face higher risk of complications."
        ),
        "causes": (
            "Caused by influenza A and B viruses spreading through coughs, sneezes, close contact, "
            "or touching contaminated surfaces and then the face."
        ),
        "symptoms": [
            "Sudden fever and chills",
            "Cough and sore throat",
            "Body aches and muscle pain",
            "Tiredness and headache",
            "Runny or stuffy nose",
        ],
        "prevention": [
            "Receive annual seasonal influenza vaccination",
            "Wash hands frequently with soap and water or alcohol-based sanitizer",
            "Cover coughs and sneezes with a tissue or elbow",
            "Stay home when unwell to avoid spreading infection to others",
        ],
        "warning_signs": [
            "Difficulty breathing or rapid breathing",
            "Chest pain or persistent pressure",
            "Severe dizziness, confusion, or difficulty waking up",
            "Symptoms that improve and then suddenly return worse with high fever",
        ],
        "sources": ["who_flu", "mohfw"],
    },
    {
        "slug": "cholera",
        "name": "Cholera",
        "category": "Water and food-borne",
        "description": "An intestinal infection that causes severe watery diarrhoea and can lead to dehydration.",
        "overview": (
            "Cholera is an acute diarrhoeal disease caused by Vibrio cholerae. Prompt fluid replacement "
            "with oral rehydration solution (ORS) and rapid medical attention make it highly treatable."
        ),
        "causes": (
            "Acquired by eating food or drinking water contaminated with the bacterium Vibrio cholerae, "
            "especially in areas lacking safe drinking water and proper sanitation."
        ),
        "symptoms": [
            "Profuse watery diarrhoea",
            "Vomiting",
            "Leg cramps",
            "Signs of dehydration such as extreme thirst, dry mouth, and low urine output",
        ],
        "prevention": [
            "Use safe, boiled, or properly treated drinking water and improved sanitation",
            "Wash hands with soap before handling food and after using the toilet",
            "Cook food thoroughly and avoid raw seafood from unsafe sources",
            "Begin oral rehydration solution (ORS) early for watery diarrhoea and seek medical care promptly",
        ],
        "warning_signs": [
            "Very little or no urination",
            "Sunken eyes and dry, inelastic skin",
            "Rapid pulse, extreme weakness, or fainting",
            "Persistent vomiting that prevents keeping fluids down",
        ],
        "sources": ["who_cholera", "mohfw"],
    },
    {
        "slug": "chickenpox",
        "name": "Chickenpox",
        "category": "Vaccine-preventable",
        "description": "A highly contagious viral illness that causes an itchy blister-like rash.",
        "overview": (
            "Chickenpox (varicella) is common in childhood and usually mild, though it can be more serious "
            "in adults, newborns, pregnant women, and people with weakened immunity."
        ),
        "causes": (
            "Caused by the varicella-zoster virus, transmitted through respiratory droplets from coughing/sneezing "
            "or direct contact with fluid from skin blisters."
        ),
        "symptoms": [
            "Itchy rash that progresses to fluid-filled blisters and crusts",
            "Fever",
            "Tiredness and loss of appetite",
            "Headache",
        ],
        "prevention": [
            "Varicella vaccination provides strong protection",
            "Keep the infected person at home until all blisters have dried and crusted over",
            "Avoid contact with pregnant women, newborns, and immunocompromised people",
            "Avoid scratching blisters to reduce the risk of skin infection",
        ],
        "warning_signs": [
            "Difficulty breathing or persistent cough",
            "Blisters becoming very red, swollen, warm, or filled with pus",
            "Fever lasting more than four days or returning after subsiding",
            "Stiff neck, severe headache, confusion, or difficulty walking",
        ],
        "sources": ["who_varicella", "mohfw"],
    },
    {
        "slug": "chikungunya",
        "name": "Chikungunya",
        "category": "Mosquito-borne",
        "description": "A viral disease spread by Aedes mosquitoes, known for severe joint pain.",
        "overview": (
            "Chikungunya causes sudden fever and often debilitating joint pain that may last days to weeks "
            "or occasionally longer. Supportive medical care and mosquito control are essential."
        ),
        "causes": (
            "Caused by the chikungunya virus transmitted by infected Aedes aegypti and Aedes albopictus "
            "mosquitoes, which bite mainly during the daytime."
        ),
        "symptoms": [
            "Sudden onset of fever",
            "Severe joint pain and joint swelling (often hands and feet)",
            "Headache and muscle pain",
            "Skin rash and tiredness",
        ],
        "prevention": [
            "Eliminate stagnant water in and around homes every week",
            "Use mosquito repellent and wear protective long-sleeved clothing",
            "Use window screens, door meshes, and bed nets especially during the day",
            "Cover water storage tanks and containers tightly",
        ],
        "warning_signs": [
            "Severe joint swelling that prevents movement",
            "Chest pain or difficulty breathing",
            "Persistent vomiting or inability to stay hydrated",
            "Confusion, extreme drowsiness, or signs of bleeding",
        ],
        "sources": ["who_chikungunya", "ncvbdc", "mohfw"],
    },
]

FAQS_SEED = [
    {
        "disease_slug": "dengue",
        "language": "en",
        "question": "How can I prevent mosquito breeding at home?",
        "answer": (
            "To prevent mosquito breeding around your home:\n"
            "- Empty and scrub water-holding containers (buckets, flowerpots, pet bowls, cooler trays) at least once a week.\n"
            "- Keep overhead tanks, drums, and stored water containers tightly covered.\n"
            "- Dispose of unused tyres, cans, broken pots, and bottles that collect rainwater.\n"
            "- Keep roof gutters clean and drains flowing freely.\n"
            "- Use window/door screens and daytime mosquito repellents to prevent bites."
        ),
        "keywords": "mosquito breeding stagnant water Aedes dengue malaria chikungunya prevent",
        "source_key": "ncvbdc",
    },
    {
        "disease_slug": "cholera",
        "language": "en",
        "question": "What are the warning signs of dehydration?",
        "answer": (
            "Common warning signs of dehydration include:\n"
            "- Extreme thirst and a dry mouth or tongue\n"
            "- Dark-coloured urine or urinating much less than usual\n"
            "- Tiredness, dizziness, or light-headedness\n"
            "- Sunken eyes and dry skin\n\n"
            "**Seek urgent medical care** if a person cannot keep fluids down, has persistent watery diarrhoea or vomiting, "
            "passes little or no urine, or becomes confused, very sleepy, or faint. Oral rehydration solution (ORS) "
            "helps prevent mild dehydration while seeking medical advice."
        ),
        "keywords": "dehydration warning signs ors watery diarrhoea thirst urine",
        "source_key": "who_cholera",
    },
    {
        "disease_slug": "dengue",
        "language": "en",
        "question": "What is the difference between dengue and chikungunya?",
        "answer": (
            "Both dengue and chikungunya are spread by Aedes mosquitoes and share fever, headache, and rash. "
            "Chikungunya typically causes more pronounced and longer-lasting joint pain and swelling, while dengue "
            "is more likely to cause pain behind the eyes and carries a higher risk of bleeding warning signs. "
            "Only a doctor and laboratory test can confirm which infection is present."
        ),
        "keywords": "difference dengue chikungunya joint pain aedes comparison",
        "source_key": "who_dengue",
    },
    {
        "disease_slug": "tuberculosis",
        "language": "en",
        "question": "When should someone get tested for tuberculosis?",
        "answer": (
            "Anyone with a **cough lasting more than two weeks**, especially if accompanied by fever, night sweats, "
            "unexplained weight loss, loss of appetite, or blood in sputum, should visit a doctor or government TB "
            "centre promptly for testing. Early testing protects both the individual and their family."
        ),
        "keywords": "tb tuberculosis testing cough two weeks sputum",
        "source_key": "ntep",
    },
    {
        "disease_slug": "dengue",
        "language": "ta",
        "question": "கொசுக்கள் இனப்பெருக்கம் செய்வதை வீட்டில் எப்படி தடுக்கலாம்?",
        "answer": (
            "- வாரத்திற்கு ஒருமுறை தொட்டிகள், பூந்தொட்டிகள், கூலர் மற்றும் பாத்திரங்களில் தேங்கிய நீரை அகற்றி சுத்தம் செய்யவும்.\n"
            "- தண்ணீர் சேமிக்கும் பாத்திரங்களை இறுக்கமாக மூடி வைக்கவும்.\n"
            "- மழைநீர் சேரும் பழைய டயர்கள், பாட்டில்கள், உடைந்த பாத்திரங்களை அகற்றவும்.\n"
            "- ஜன்னல்களில் கொசு வலை பொருத்தி கொசு விரட்டி பயன்படுத்தவும்."
        ),
        "keywords": "கொசு டெங்கு மலேரியா தடுப்பு தண்ணீர் தேங்கும்",
        "source_key": "ncvbdc",
    },
    {
        "disease_slug": "dengue",
        "language": "hi",
        "question": "घर के आसपास मच्छरों को पनपने से कैसे रोकें?",
        "answer": (
            "- हफ़्ते में कम से कम एक बार कूलर, गमलों और बाल्टियों में रुका हुआ पानी खाली कर साफ़ करें।\n"
            "- पीने व उपयोग के पानी की टंकियों और बर्तनों को ढँक कर रखें।\n"
            "- पुराने टायर, टूटे बर्तन और बोतलें जिनमें बारिश का पानी जमा हो, उन्हें हटा दें।\n"
            "- खिड़की व दरवाज़ों पर जाली लगाएँ और मच्छर निवारक का उपयोग करें।"
        ),
        "keywords": "मच्छर डेंगू मलेरिया रोकथाम रुका पानी",
        "source_key": "ncvbdc",
    },
    {
        "disease_slug": "dengue",
        "language": "te",
        "question": "ఇంటి చుట్టూ దోమల పెరుగుదలను ఎలా నివారించాలి?",
        "answer": (
            "- వారానికొకసారి నీరు నిల్వ ఉండే కుండీలు, బకెట్లు మరియు కూలర్ ట్రేలను ఖాళీ చేసి శుభ్రం చేయండి.\n"
            "- నీటి ట్యాంకులు మరియు పాత్రలను గట్టిగా మూసి ఉంచండి.\n"
            "- వర్షపు నీరు చేరే పాత టైర్లు, సీసాలు మరియు విరిగిన పాత్రలను తొలగించండి.\n"
            "- కిటికీలకు దోమల తెరలు అమర్చి నివారణ చర్యలు పాటించండి."
        ),
        "keywords": "దోమలు డెంగ్యూ మలేరియా నివారణ నిల్వ నీరు",
        "source_key": "ncvbdc",
    },
    {
        "disease_slug": "dengue",
        "language": "ml",
        "question": "വീട്ടിൽ കൊതുകുകൾ പെരുകുന്നത് എങ്ങനെ തടയാം?",
        "answer": (
            "- ആഴ്ചയിലൊരിക്കൽ പൂച്ചട്ടികൾ, ബക്കറ്റുകൾ, കൂളർ ട്രേകൾ എന്നിവയിൽ കെട്ടിക്കിടക്കുന്ന വെള്ളം നീക്കം ചെയ്ത് വൃത്തിയാക്കുക.\n"
            "- വെള്ളം സൂക്ഷിക്കുന്ന പാത്രങ്ങളും ടാങ്കുകളും നന്നായി അടച്ചുവെയ്ക്കുക.\n"
            "- മഴവെള്ളം കെട്ടിനിൽക്കുന്ന പഴയ ടയറുകളും പാത്രങ്ങളും നീക്കം ചെയ്യുക.\n"
            "- ജനലുകളിലും വാതിലുകളിലും കൊതുക് വല ഉപയോഗിക്കുക."
        ),
        "keywords": "കൊതുക് ഡെങ്കി മലേറിയ പ്രതിരോധം വെള്ളം",
        "source_key": "ncvbdc",
    },
    {
        "disease_slug": "dengue",
        "language": "kn",
        "question": "ಮನೆಯಲ್ಲಿ ಸೊಳ್ಳೆಗಳ ಸಂತಾನೋತ್ಪತ್ತಿಯನ್ನು ಹೇಗೆ ತಡೆಯಬಹುದು?",
        "answer": (
            "- ವಾರಕ್ಕೊಮ್ಮೆ ಹೂವಿನ ಕುಂಡಗಳು, ಬಕೆಟ್‌ಗಳು ಮತ್ತು ಕೂಲರ್ ಟ್ರೇಗಳಲ್ಲಿ ನಿಂತ ನೀರನ್ನು ಖಾಲಿ ಮಾಡಿ ಸ್ವಚ್ಛಗೊಳಿಸಿ.\n"
            "- ನೀರಿನ ಟ್ಯಾಂಕ್ ಮತ್ತು ಪಾತ್ರೆಗಳನ್ನು ಗಟ್ಟಿಯಾಗಿ ಮುಚ್ಚಿ ಇಡಿ.\n"
            "- ಮಳೆ ನೀರು ಸಂಗ್ರಹವಾಗುವ ಹಳೆಯ ಟೈರ್‌ಗಳು, ಬಾಟಲಿಗಳು ಮತ್ತು ಮುರಿದ ಪಾತ್ರೆಗಳನ್ನು ತೆಗೆದುಹಾಕಿ.\n"
            "- ಕಿಟಕಿ ಮತ್ತು ಬಾಗಿಲುಗಳಿಗೆ ಸೊಳ್ಳೆ ಪರದೆಗಳನ್ನು ಅಳವಡಿಸಿ."
        ),
        "keywords": "ಸೊಳ್ಳೆ ಡೆಂಗ್ಯೂ ಮಲೇರಿಯಾ ತಡೆಗಟ್ಟುವಿಕೆ ನಿಂತ ನೀರು",
        "source_key": "ncvbdc",
    },
]

HEALTH_INFO_SEED = [
    {
        "title": "Hand Hygiene Essentials",
        "category": "Prevention",
        "language": "en",
        "content": (
            "Wash hands thoroughly with soap and clean running water for at least 20 seconds before preparing or eating food, "
            "after using the toilet, after coughing or sneezing, after caring for someone who is ill, and after returning from "
            "crowded places. Proper handwashing helps prevent typhoid, cholera, influenza, and many other infections."
        ),
        "source_key": "mohfw",
    },
    {
        "title": "Safe Drinking Water Practices",
        "category": "Prevention",
        "language": "en",
        "content": (
            "Safe water protects against water-borne diseases such as typhoid and cholera. Bring water to a rolling boil "
            "when water safety is uncertain, store treated drinking water in clean covered containers, and use a clean ladle "
            "instead of dipping hands into stored water."
        ),
        "source_key": "who_cholera",
    },
    {
        "title": "Emergency Helpline Numbers in India",
        "category": "Emergency",
        "language": "en",
        "content": (
            "For urgent medical emergencies in India:\n"
            "- **112** — National Emergency Number (police, fire, ambulance)\n"
            "- **108** — Emergency Ambulance Service (available across most states)\n"
            "- **14416** or **1-800-891-4416** — Tele-MANAS National Mental Health Helpline\n"
            "Always go to the nearest hospital immediately for severe warning signs."
        ),
        "source_key": "mohfw",
    },
    {
        "title": "Balanced Nutrition & Healthy Lifestyle",
        "category": "Lifestyle & Nutrition",
        "language": "en",
        "content": (
            "Eating a balanced diet rich in vegetables, fruits, pulses, whole grains, and nuts while limiting salt, "
            "free sugars, and ultra-processed foods lowers the risk of diabetes, hypertension, and heart disease. "
            "Adults should aim for at least 150 minutes of moderate physical activity per week (such as brisk walking), "
            "7–9 hours of regular sleep, and avoiding tobacco and harmful alcohol use."
        ),
        "source_key": "who_diabetes",
    },
    {
        "title": "Immunization & Vaccination Awareness",
        "category": "Vaccination",
        "language": "en",
        "content": (
            "Vaccines train the immune system to protect against serious diseases before exposure. "
            "Follow India's Universal Immunization Programme schedule for infants and children (including BCG for TB "
            "prevention, polio, measles, and hepatitis vaccines), keep your immunization card safe, and ask your "
            "doctor about adult vaccinations such as seasonal influenza, typhoid, or hepatitis boosters."
        ),
        "source_key": "mohfw",
    },
    {
        "title": "Preventing Mosquito Breeding at Home",
        "category": "Vector Control",
        "language": "en",
        "content": (
            "Dengue, malaria, and chikungunya spread through mosquito bites. Every week, empty and scrub water-holding "
            "containers (coolers, flowerpots, buckets, pet bowls), keep overhead tanks tightly covered, clear roof gutters, "
            "and dispose of unused tyres or bottles. Use screens, repellents, and insecticide-treated bed nets for protection."
        ),
        "source_key": "ncvbdc",
    },
    {
        "title": "Regular Health Screening & Early Detection",
        "category": "Screening",
        "language": "en",
        "content": (
            "Conditions like hypertension and type 2 diabetes often have few or no early symptoms. Regular blood pressure "
            "and blood sugar screening at a clinic or Ayushman Arogya Mandir helps catch changes early when lifestyle steps "
            "and medical care are most effective. Also seek prompt testing for any cough lasting over two weeks."
        ),
        "source_key": "who_hypertension",
    },
    {
        "title": "Mental Well-Being & When to Seek Support",
        "category": "Mental Health",
        "language": "en",
        "content": (
            "Caring for mental health is just as important as physical health. Regular sleep, physical activity, "
            "staying connected with trusted family or friends, and managing stress constructively help build resilience. "
            "If you or someone close is feeling overwhelmed, persistently sad, or thinking about self-harm, reach out "
            "to India's free 24x7 Tele-MANAS helpline at **14416** or **1-800-891-4416**, or speak with a healthcare professional."
        ),
        "source_key": "mohfw",
    },
]


def seed_database(
    admin_password: str | None = None,
    admin_email: str | None = None,
    admin_name: str | None = None,
    print_credentials: bool = False,
) -> dict[str, int]:
    """Populate the database idempotently with languages, sources, 10 diseases,
    native translations, FAQs, health info, and an administrator account.
    """
    counts = {"languages": 0, "sources": 0, "diseases": 0, "translations": 0, "faqs": 0, "health_info": 0, "admins": 0}

    # 1. Supported languages
    for lang_data in LANGUAGES_SEED:
        if not Language.query.filter_by(code=lang_data["code"]).first():
            db.session.add(Language(**lang_data))
            counts["languages"] += 1
    db.session.flush()

    # 2. Trusted public health sources
    source_map: dict[str, Source] = {}
    for src in SOURCES_SEED:
        existing = Source.query.filter_by(name=src["name"]).first()
        if not existing:
            existing = Source(
                name=src["name"],
                url=src["url"],
                organization=src["organization"],
                description=src["description"],
                verified=True,
            )
            db.session.add(existing)
            db.session.flush()
            counts["sources"] += 1
        source_map[src["key"]] = existing

    # 3. Diseases, symptoms, prevention, warning signs, and sources
    disease_map: dict[str, Disease] = {}
    for d in DISEASES_SEED:
        existing = Disease.query.filter_by(slug=d["slug"]).first()
        if not existing:
            existing = Disease(
                slug=d["slug"],
                name=d["name"],
                category=d["category"],
                description=d["description"],
                overview=d["overview"],
                causes=d["causes"],
            )
            db.session.add(existing)
            db.session.flush()
            for idx, sym in enumerate(d["symptoms"]):
                db.session.add(Symptom(disease_id=existing.id, description=sym, display_order=idx))
            for idx, prev in enumerate(d["prevention"]):
                db.session.add(Prevention(disease_id=existing.id, description=prev, display_order=idx))
            for idx, warn in enumerate(d["warning_signs"]):
                db.session.add(WarningSign(disease_id=existing.id, description=warn, is_emergency=True, display_order=idx))
            for src_key in d["sources"]:
                if src_key in source_map:
                    existing.sources.append(source_map[src_key])
            counts["diseases"] += 1
        disease_map[d["slug"]] = existing
    db.session.flush()

    # 4. Multilingual translations for all 10 diseases across 5 Indian languages
    for slug, lang_dict in DISEASE_TRANSLATIONS.items():
        disease = disease_map.get(slug)
        if not disease:
            continue
        for lang_code, payload in lang_dict.items():
            existing_tr = DiseaseTranslation.query.filter_by(
                disease_id=disease.id,
                language_code=lang_code,
            ).first()
            if not existing_tr:
                db.session.add(
                    DiseaseTranslation(
                        disease_id=disease.id,
                        language_code=lang_code,
                        name=payload["name"],
                        category=payload.get("category", ""),
                        description=payload.get("description", ""),
                        overview=payload.get("overview", payload.get("description", "")),
                        causes=payload.get("causes", ""),
                        symptoms_json=json.dumps(payload.get("symptoms", []), ensure_ascii=False),
                        prevention_json=json.dumps(payload.get("prevention", []), ensure_ascii=False),
                        warning_signs_json=json.dumps(payload.get("warning_signs", []), ensure_ascii=False),
                    )
                )
                counts["translations"] += 1
    db.session.flush()

    # 5. Multilingual FAQs
    for item in FAQS_SEED:
        exists = FAQ.query.filter_by(question=item["question"], language=item["language"]).first()
        if not exists:
            disease = disease_map.get(item.get("disease_slug", ""))
            source = source_map.get(item.get("source_key", ""))
            db.session.add(
                FAQ(
                    disease_id=disease.id if disease else None,
                    question=item["question"],
                    answer=item["answer"],
                    language=item["language"],
                    keywords=item.get("keywords", ""),
                    source_id=source.id if source else None,
                )
            )
            counts["faqs"] += 1

    # 6. General health info items
    for item in HEALTH_INFO_SEED:
        exists = HealthInfo.query.filter_by(title=item["title"], language=item["language"]).first()
        if not exists:
            source = source_map.get(item.get("source_key", ""))
            db.session.add(
                HealthInfo(
                    title=item["title"],
                    category=item["category"],
                    content=item["content"],
                    language=item["language"],
                    source_id=source.id if source else None,
                )
            )
            counts["health_info"] += 1

    # 7. Initial administrator account (never uses a weak hardcoded secret)
    target_email = (admin_email or os.getenv("SEED_ADMIN_EMAIL") or "admin@arogya.local").strip().lower()
    target_name = (admin_name or os.getenv("SEED_ADMIN_NAME") or "Public Health Admin").strip()
    existing_admin = User.query.filter_by(email=target_email).first()
    if not existing_admin:
        raw_password = (admin_password or os.getenv("SEED_ADMIN_PASSWORD") or "").strip()
        generated = False
        if not raw_password:
            raw_password = secrets.token_urlsafe(12) + "9A"
            generated = True
        pw_hash = bcrypt.generate_password_hash(raw_password).decode("utf-8")
        admin_user = User(
            name=target_name,
            email=target_email,
            password_hash=pw_hash,
            role="admin",
            preferred_language="en",
            is_active=True,
        )
        db.session.add(admin_user)
        db.session.flush()
        db.session.add(
            Admin(
                user_id=admin_user.id,
                title="Public Health Knowledge Base Administrator",
                permissions="all",
            )
        )
        counts["admins"] += 1
        if print_credentials and generated:
            print(f"[SEED] Created initial admin account: {target_email}")
            print(f"[SEED] Generated one-time password (save now or override SEED_ADMIN_PASSWORD): {raw_password}")
        elif print_credentials:
            print(f"[SEED] Created initial admin account: {target_email} (password from configuration)")

    db.session.commit()
    invalidate_nlp_index()
    return counts


if __name__ == "__main__":
    from app import create_app

    app = create_app()
    with app.app_context():
        db.create_all()
        result = seed_database(print_credentials=True)
        print(f"[SEED] Complete: {result}")
