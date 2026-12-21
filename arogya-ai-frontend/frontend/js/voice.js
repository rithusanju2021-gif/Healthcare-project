/* ==========================================================================
   voice.js — browser speech recognition (input) and speech synthesis (output).
   Uses the Web Speech API; falls back gracefully where it is unsupported.
   ========================================================================== */
const Voice = (() => {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const synth = window.speechSynthesis;
  let rec = null, listening = false;

  const canListen = !!SR;
  const canSpeak = !!synth && typeof SpeechSynthesisUtterance !== "undefined";

  /* Start recording. Callbacks: onText(text, isFinal), onEnd(), onError(message) */
  function start(lang, { onText, onEnd, onError }) {
    if (!SR) { onError && onError("Voice input is not supported in this browser. Please type your question."); return; }
    stop();
    rec = new SR();
    rec.lang = lang; rec.interimResults = true; rec.continuous = false; rec.maxAlternatives = 1;
    rec.onresult = e => {
      let text = "", final = false;
      for (let i = 0; i < e.results.length; i++) { text += e.results[i][0].transcript; final = e.results[i].isFinal; }
      onText && onText(text.trim(), final);
    };
    rec.onerror = e => {
      const msg = { "not-allowed": "Microphone access was blocked. Allow it in your browser settings or type instead.",
                    "no-speech": "No speech detected. Try again.", "audio-capture": "No microphone was found.",
                    "language-not-supported": "This language is not supported for voice input in your browser." }[e.error]
                  || "Voice input stopped (" + e.error + ").";
      onError && onError(msg);
    };
    rec.onend = () => { listening = false; onEnd && onEnd(); };
    try { rec.start(); listening = true; } catch { listening = false; onEnd && onEnd(); }
  }
  function stop() { if (rec && listening) { try { rec.stop(); } catch { /* already stopped */ } } listening = false; }

  /* Read text aloud; onEnd fires when finished or cancelled. */
  function speak(text, lang, onEnd) {
    if (!canSpeak) return false;
    synth.cancel();
    const u = new SpeechSynthesisUtterance(text.replace(/[*_#`]/g, ""));
    u.lang = lang;
    const voice = synth.getVoices().find(v => v.lang === lang) || synth.getVoices().find(v => v.lang.startsWith(lang.split("-")[0]));
    if (voice) u.voice = voice;
    u.onend = u.onerror = () => onEnd && onEnd();
    synth.speak(u);
    return true;
  }
  function stopSpeaking() { if (canSpeak) synth.cancel(); }

  return { canListen, canSpeak, start, stop, speak, stopSpeaking, get listening() { return listening; } };
})();
