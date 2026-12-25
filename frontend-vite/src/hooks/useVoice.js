import { useCallback, useEffect, useRef, useState } from "react";

function splitIntoChunks(raw, maxLen = 180) {
  const clean = String(raw || "")
    .replace(/\*\*/g, "")
    .replace(/[*_#`]/g, "")
    .replace(/\s+/g, " ")
    .trim();
  if (!clean) return [];
  const sentences = clean.match(/[^.!?\u061f\u0964]+[.!?\u061f\u0964]*/g) || [clean];
  const chunks = [];
  let buf = "";
  for (const s of sentences) {
    const part = s.trim();
    if (!part) continue;
    if ((buf + " " + part).trim().length <= maxLen) {
      buf = (buf + " " + part).trim();
    } else {
      if (buf) chunks.push(buf);
      if (part.length <= maxLen) {
        buf = part;
      } else {
        // Hard wrap overly long clauses
        const words = part.split(" ");
        buf = "";
        for (const w of words) {
          if ((buf + " " + w).trim().length <= maxLen) buf = (buf + " " + w).trim();
          else {
            if (buf) chunks.push(buf);
            buf = w;
          }
        }
      }
    }
  }
  if (buf) chunks.push(buf);
  return chunks;
}

function pickVoice(locale) {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return { voice: null, exact: false };
  const voices = window.speechSynthesis.getVoices() || [];
  const low = (locale || "en-IN").toLowerCase();
  const base = low.split("-")[0];
  const exact = voices.find((v) => (v.lang || "").toLowerCase() === low);
  if (exact) return { voice: exact, exact: true };
  const prefix = voices.find((v) => (v.lang || "").toLowerCase().startsWith(base));
  if (prefix) return { voice: prefix, exact: true };
  return { voice: null, exact: false };
}

export function useVoice(speechCode = "en-IN") {
  const [listening, setListening] = useState(false);
  const [sttError, setSttError] = useState("");
  const [speakingId, setSpeakingId] = useState(null);
  const [isPaused, setIsPaused] = useState(false);
  const [voiceNotice, setVoiceNotice] = useState("");

  const queueRef = useRef([]);
  const idxRef = useRef(0);
  const activeIdRef = useRef(null);
  const lastTextRef = useRef("");
  const cancelledRef = useRef(false);
  const recRef = useRef(null);

  const stop = useCallback(() => {
    cancelledRef.current = true;
    queueRef.current = [];
    idxRef.current = 0;
    activeIdRef.current = null;
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setSpeakingId(null);
    setIsPaused(false);
  }, []);

  useEffect(() => () => stop(), [stop]);

  const speakChunk = useCallback(
    (id, locale) => {
      if (cancelledRef.current || activeIdRef.current !== id) return;
      const chunks = queueRef.current;
      if (idxRef.current >= chunks.length) {
        setSpeakingId(null);
        setIsPaused(false);
        activeIdRef.current = null;
        return;
      }
      const u = new SpeechSynthesisUtterance(chunks[idxRef.current]);
      const { voice, exact } = pickVoice(locale);
      if (voice) u.voice = voice;
      u.lang = voice?.lang || locale;
      u.rate = 0.96;
      u.pitch = 1.0;
      if (!exact && idxRef.current === 0) {
        setVoiceNotice(`No dedicated ${locale} voice installed in this browser; using default system voice.`);
      }
      u.onend = () => {
        if (cancelledRef.current || activeIdRef.current !== id) return;
        idxRef.current += 1;
        speakChunk(id, locale);
      };
      u.onerror = (ev) => {
        if (ev.error === "canceled" || ev.error === "interrupted") return;
        setVoiceNotice("Speech playback encountered a browser error. Try again or check audio output.");
        setSpeakingId(null);
        setIsPaused(false);
        activeIdRef.current = null;
      };
      window.speechSynthesis.speak(u);
    },
    []
  );

  const speak = useCallback(
    (text, id = "default") => {
      if (typeof window === "undefined" || !("speechSynthesis" in window)) {
        setVoiceNotice("Text-to-speech is not supported in this browser.");
        return;
      }
      stop();
      setVoiceNotice("");
      const chunks = splitIntoChunks(text);
      if (!chunks.length) return;
      cancelledRef.current = false;
      queueRef.current = chunks;
      idxRef.current = 0;
      activeIdRef.current = id;
      lastTextRef.current = text;
      setSpeakingId(id);
      setIsPaused(false);
      // Small tick ensures Chrome flushes cancel() before speaking next item
      setTimeout(() => speakChunk(id, speechCode || "en-IN"), 40);
    },
    [speechCode, speakChunk, stop]
  );

  const pause = useCallback(() => {
    if (typeof window !== "undefined" && "speechSynthesis" in window && window.speechSynthesis.speaking) {
      window.speechSynthesis.pause();
      setIsPaused(true);
    }
  }, []);

  const resume = useCallback(() => {
    if (typeof window !== "undefined" && "speechSynthesis" in window && window.speechSynthesis.paused) {
      window.speechSynthesis.resume();
      setIsPaused(false);
    }
  }, []);

  const replay = useCallback(
    (text, id = "default") => {
      speak(text || lastTextRef.current, id);
    },
    [speak]
  );

  const startListening = useCallback(
    (onResult) => {
      setSttError("");
      const SR = typeof window !== "undefined" && (window.SpeechRecognition || window.webkitSpeechRecognition);
      if (!SR) {
        setSttError("Voice input is not supported in this browser. Please type your question.");
        return;
      }
      if (listening && recRef.current) {
        recRef.current.stop();
        return;
      }
      stop(); // Never listen while speaking
      try {
        const rec = new SR();
        recRef.current = rec;
        rec.lang = speechCode || "en-IN";
        rec.interimResults = false;
        rec.maxAlternatives = 1;
        rec.onstart = () => setListening(true);
        rec.onend = () => setListening(false);
        rec.onerror = (ev) => {
          setListening(false);
          if (ev.error === "not-allowed" || ev.error === "service-not-allowed") {
            setSttError("Microphone permission denied. Allow microphone access in browser settings or type instead.");
          } else if (ev.error === "no-speech") {
            setSttError("No speech detected. Tap the microphone and speak clearly.");
          } else {
            setSttError("Voice recognition unavailable right now. Please type your message.");
          }
        };
        rec.onresult = (e) => {
          const text = e.results?.[0]?.[0]?.transcript || "";
          if (text) onResult(text);
        };
        rec.start();
      } catch {
        setListening(false);
        setSttError("Unable to start microphone input.");
      }
    },
    [listening, speechCode, stop]
  );

  return {
    listening,
    sttError,
    setSttError,
    speakingId,
    isSpeaking: speakingId !== null,
    isPaused,
    voiceNotice,
    startListening,
    speak,
    pause,
    resume,
    stop,
    replay,
  };
}
