export function PreventionPage() {
  return (
    <div className="card stack" style={{ maxWidth: 780, marginInline: "auto" }}>
      <h1 style={{ fontSize: "1.5rem", margin: 0 }}>Disease Prevention Essentials</h1>
      <ul style={{ display: "grid", gap: ".5rem" }}>
        <li>Wash hands regularly with soap and clean water.</li>
        <li>Drink safe, boiled, or filtered water.</li>
        <li>Remove stagnant water around homes weekly to prevent mosquito breeding.</li>
        <li>Keep routine vaccinations and annual BP/blood-sugar screenings up to date.</li>
        <li>Seek medical attention promptly if fever lasts more than 3 days or warning signs appear.</li>
      </ul>
    </div>
  );
}

export function AboutPage() {
  return (
    <div className="card stack" style={{ maxWidth: 780, marginInline: "auto" }}>
      <h1 style={{ fontSize: "1.5rem", margin: 0 }}>About Arogya AI</h1>
      <p>Arogya AI is a multilingual public health awareness and hospital connectivity platform supporting English, Tamil, Hindi, Telugu, Malayalam, Kannada, Bengali, and Marathi.</p>
      <p>It combines NLP symptom understanding, entropy-weighted probabilistic ranking, safety guardrails, verified hospital discovery, and guided appointment booking.</p>
    </div>
  );
}

export function PrivacyPage() {
  return (
    <div className="card stack" style={{ maxWidth: 780, marginInline: "auto" }}>
      <h1 style={{ fontSize: "1.5rem", margin: 0 }}>Privacy Policy</h1>
      <p>Authentication uses secure HttpOnly cookies (never storing sensitive tokens in localStorage). Uploaded medical reports are stored privately with short-lived signed download URLs and owner/authorized-doctor access controls.</p>
      <p>Users can export or soft-delete their account data anytime from Profile.</p>
    </div>
  );
}

export function DisclaimerPage() {
  return (
    <div className="card stack" style={{ maxWidth: 780, marginInline: "auto" }}>
      <h1 style={{ fontSize: "1.5rem", margin: 0 }}>Medical Disclaimer</h1>
      <p>I am an AI-based public health awareness assistant, not a medical professional. Responses are for educational purposes only and do not diagnose illnesses, prescribe medications, or replace licensed medical advice.</p>
      <p><strong>Emergencies (India):</strong> Call <strong>112</strong> or <strong>108</strong> immediately. Mental health crisis: <strong>Tele-MANAS 14416</strong>.</p>
    </div>
  );
}
