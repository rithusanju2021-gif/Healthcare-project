import { useState } from "react";

export function useVoice(speechCode) {
  const [listening, setListening] = useState(false);

  const startListening = (onResult) => {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) {
      alert("Voice input is not supported in this browser. Please type your message.");
      return;
    }
    const rec = new SR();
    rec.lang = speechCode || "en-IN";
    rec.onstart = () => setListening(true);
    rec.onend = () => setListening(false);
    rec.onerror = () => setListening(false);
    rec.onresult = (e) => {
      const text = e.results?.[0]?.[0]?.transcript || "";
      if (text) onResult(text);
    };
    rec.start();
  };

  const speak = (text) => {
    if (!("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(String(text || "").replace(/[*_#]/g, ""));
    u.lang = speechCode || "en-IN";
    window.speechSynthesis.speak(u);
  };

  return { listening, startListening, speak };
}
