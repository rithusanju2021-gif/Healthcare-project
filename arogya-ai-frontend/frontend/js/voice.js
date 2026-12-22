/* ==========================================================================
   voice.js — browser speech recognition (STT) and speech synthesis (TTS)
   supporting pause, resume, stop, and 8 languages (EN/TA/HI/TE/ML/KN/BN/MR).
   ========================================================================== */
const Voice = (() => {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const synth = window.speechSynthesis;
  let rec = null, listening = false, paused = false;

  const canListen = !!SR;
  const canSpeak = !!synth && typeof SpeechSynthesisUtterance !== "undefined";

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
      const msg = {
        "not-allowed": "Microphone access was blocked. Allow it in your browser settings or type instead.",
        "no-speech": "No speech detected. Please tap the mic and try again.",
        "audio-capture": "No microphone was found.",
        "language-not-supported": "This language is not supported for voice input in your browser.",
      }[e.error] || ("Voice input stopped (" + e.error + ").");
      onError && onError(msg);
    };
    rec.onend = () => { listening = false; onEnd && onEnd(); };
    try { rec.start(); listening = true; } catch { listening = false; onEnd && onEnd(); }
  }
  function stop() { if (rec && listening) { try { rec.stop(); } catch { /* already stopped */ } } listening = false; }

  function speak(text, lang, onEnd) {
    if (!canSpeak) return false;
    synth.cancel();
    paused = false;
    const u = new SpeechSynthesisUtterance(String(text || "").replace(/[*_#`]/g, ""));
    u.lang = lang;
    const voices = synth.getVoices();
    const voice = voices.find(v => v.lang === lang) || voices.find(v => v.lang.startsWith(lang.split("-")[0]));
    if (voice) u.voice = voice;
    u.onend = u.onerror = () => { paused = false; onEnd && onEnd(); };
    synth.speak(u);
    return true;
  }
  function pauseSpeaking() {
    if (canSpeak && synth.speaking && !synth.paused) {
      synth.pause();
      paused = true;
      return true;
    }
    return false;
  }
  function resumeSpeaking() {
    if (canSpeak && synth.paused) {
      synth.resume();
      paused = false;
      return true;
    }
    return false;
  }
  function stopSpeaking() {
    if (canSpeak) synth.cancel();
    paused = false;
  }

  return {
    canListen,
    canSpeak,
    start,
    stop,
    speak,
    pauseSpeaking,
    resumeSpeaking,
    stopSpeaking,
    get listening() { return listening; },
    get paused() { return paused; },
    get speaking() { return canSpeak && synth.speaking; },
  };
})();
