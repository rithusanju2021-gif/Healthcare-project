"use client";

import Link from "next/link";
import { useState } from "react";
import { AlertTriangle, MapPin, Mic, Paperclip, Send, Trash2, Volume2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";

interface ChatMsg {
  role: "user" | "assistant";
  content: string;
  emergency?: boolean;
  quickReplies?: string[];
  assessment?: {
    urgency_level?: string;
    why_summary?: string;
    when_to_seek_help?: string;
    possible_conditions?: { name: string }[];
    doctor_recommendations?: { specialist: string }[];
  } | null;
  hospitals?: {
    government_hospitals: { name: string; distance_km: number; phone: string }[];
    private_hospitals: { name: string; distance_km: number; phone: string }[];
  } | null;
  request_location?: boolean;
}

export default function PatientChatPage() {
  const { lang, t, speechCode } = useLanguage();
  const [sessionId, setSessionId] = useState(() => `session_${Date.now().toString(36)}`);
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);

  const sendMessage = async (text: string, coords?: { lat: number; lon: number }) => {
    const clean = text.trim();
    if (!clean || busy) return;
    setBusy(true);
    setMessages((prev) => [...prev, { role: "user", content: clean }]);
    setInput("");
    try {
      const res = await apiFetch<Record<string, unknown>>("/api/chat", {
        method: "POST",
        body: JSON.stringify({
          message: clean,
          language: lang,
          session_id: sessionId,
          ...(coords ? { lat: coords.lat, lon: coords.lon } : {}),
        }),
      });
      const rawReply = String(res.reply || "");
      // Keep patient bubble clean & concise — disclaimer sits cleanly in footer/caption
      const shortBody = rawReply.split("\n\n*")[0].replace(/\*\*/g, "").trim();
      const assess = (res.assessment as ChatMsg["assessment"]) || null;
      const qr = Array.isArray((res.assessment as { quick_replies?: string[] } | null)?.quick_replies)
        ? (res.assessment as { quick_replies: string[] }).quick_replies
        : [];
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: shortBody || rawReply,
          emergency: Boolean(res.emergency),
          quickReplies: qr,
          assessment: assess,
          hospitals: (res.hospitals as ChatMsg["hospitals"]) || null,
          request_location: Boolean(res.request_location),
        },
      ]);
    } catch (ex) {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: ex instanceof Error ? ex.message : "Could not reach the assistant. Please try again." },
      ]);
    } finally {
      setBusy(false);
    }
  };

  const startVoice = () => {
    const w = window as unknown as {
      SpeechRecognition?: new () => { lang: string; onresult: (e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void; start: () => void };
      webkitSpeechRecognition?: new () => { lang: string; onresult: (e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void; start: () => void };
    };
    const SR = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!SR) {
      alert("Voice input is not supported in this browser. Please type your message.");
      return;
    }
    const rec = new SR();
    rec.lang = speechCode;
    rec.onresult = (e) => setInput(e.results?.[0]?.[0]?.transcript || "");
    rec.start();
  };

  const speak = (txt: string) => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(txt);
    u.lang = speechCode;
    window.speechSynthesis.speak(u);
  };

  const shareLocation = () => {
    if (!navigator.geolocation) return;
    navigator.geolocation.getCurrentPosition(
      (pos) => sendMessage("Find hospitals near me", { lat: pos.coords.latitude, lon: pos.coords.longitude }),
      () => alert("Location access denied. Type your city name instead (e.g. hospitals in Coimbatore).")
    );
  };

  const clearChat = () => {
    setMessages([]);
    setSessionId(`session_${Date.now().toString(36)}`);
  };

  return (
    <div className="max-w-3xl mx-auto flex flex-col min-h-[calc(100dvh-11rem)] card !p-0 overflow-hidden">
      {/* Compact Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-slate-200 bg-white">
        <div>
          <h1 className="font-bold text-base text-slate-900">{t("assistant")}</h1>
          <p className="text-xs text-slate-500">{t("disclaimer")}</p>
        </div>
        <button onClick={clearChat} className="btn-secondary !py-1.5 !px-3 text-xs min-h-[40px]" aria-label={t("clearChat")}>
          <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
          <span className="hidden sm:inline">{t("clearChat")}</span>
        </button>
      </div>

      {/* Messages Area */}
      <div className="flex-1 overflow-y-auto px-4 py-5 space-y-4 bg-slate-50/60" aria-live="polite">
        {messages.length === 0 && (
          <div className="text-center py-8 space-y-4">
            <h2 className="text-lg font-semibold text-slate-900">How can I help today?</h2>
            <div className="flex flex-wrap justify-center gap-2">
              {["I have fever", "Find hospitals near me", "Which doctor should I see?", "What tests for diabetes?"].map((q) => (
                <button key={q} onClick={() => sendMessage(q)} className="btn-secondary !rounded-full !py-2 !px-4 text-xs min-h-[42px]">
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m, idx) => (
          <div key={idx} className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}>
            <div className={`max-w-[88%] rounded-2xl px-4 py-3 text-[15px] leading-relaxed shadow-sm ${
              m.role === "user"
                ? "bg-sky-700 text-white rounded-br-sm"
                : m.emergency
                ? "bg-red-50 border border-red-300 text-red-900 rounded-bl-sm"
                : "bg-white border border-slate-200 text-slate-900 rounded-bl-sm"
            }`}>
              {m.emergency && (
                <div className="flex items-center gap-1.5 font-bold text-red-700 text-sm mb-1.5">
                  <AlertTriangle className="w-4 h-4" aria-hidden="true" /> Call 112 or 108 immediately
                </div>
              )}
              <p className="whitespace-pre-wrap">{m.content}</p>

              {/* Quick reply chips (Yes / No / Not sure) */}
              {m.role === "assistant" && m.quickReplies && m.quickReplies.length > 0 && idx === messages.length - 1 && (
                <div className="flex flex-wrap gap-2 mt-3">
                  {m.quickReplies.map((qr) => (
                    <button key={qr} onClick={() => sendMessage(qr)} className="rounded-full border border-sky-300 bg-sky-50 hover:bg-sky-700 hover:text-white text-sky-800 font-semibold text-xs px-4 py-2 min-h-[40px] transition">
                      {qr}
                    </button>
                  ))}
                </div>
              )}

              {/* Compact Progressive Assessment Card (NO NLP scores or weights!) */}
              {m.assessment && !m.emergency && (m.assessment.possible_conditions?.length || m.assessment.doctor_recommendations?.length) ? (
                <div className="mt-3 pt-3 border-t border-slate-100 space-y-2 text-xs">
                  <div className="font-semibold text-slate-800">Assessment summary</div>
                  <div className="text-slate-600">
                    Possible causes requiring medical evaluation
                    {m.assessment.possible_conditions?.length
                      ? `: ${m.assessment.possible_conditions.slice(0, 3).map((c) => c.name).join(", ")}.`
                      : "."}
                  </div>
                  <div className="space-y-1.5">
                    {m.assessment.why_summary && (
                      <details className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2">
                        <summary className="cursor-pointer font-semibold text-sky-800">{t("whyAssessment")}</summary>
                        <p className="mt-1 text-slate-600">{m.assessment.why_summary}</p>
                      </details>
                    )}
                    {m.assessment.when_to_seek_help && (
                      <details className="bg-slate-50 border border-slate-200 rounded-xl px-3 py-2">
                        <summary className="cursor-pointer font-semibold text-sky-800">{t("whenHelp")}</summary>
                        <p className="mt-1 text-slate-600">{m.assessment.when_to_seek_help}</p>
                      </details>
                    )}
                  </div>
                  <div className="flex flex-wrap gap-2 pt-1">
                    <Link href="/hospitals" className="btn-secondary !py-1.5 !px-3 text-xs min-h-[36px]">
                      <MapPin className="w-3.5 h-3.5" aria-hidden="true" /> {t("findHospitals")}
                    </Link>
                    {m.assessment.doctor_recommendations?.length ? (
                      <Link href="/appointments" className="btn-primary !py-1.5 !px-3 text-xs min-h-[36px]">
                        {t("bookAppt")}
                      </Link>
                    ) : null}
                  </div>
                </div>
              ) : null}

              {m.request_location && (
                <button onClick={shareLocation} className="btn-primary !py-2 !px-3 text-xs mt-3 min-h-[40px]">
                  <MapPin className="w-3.5 h-3.5" aria-hidden="true" /> Share My Location
                </button>
              )}

              {m.hospitals && (
                <div className="mt-3 grid sm:grid-cols-2 gap-2 text-xs">
                  <div className="bg-slate-50 border border-slate-200 rounded-xl p-2.5">
                    <div className="font-bold text-emerald-800 mb-1">Government ({m.hospitals.government_hospitals.length})</div>
                    {m.hospitals.government_hospitals.slice(0, 3).map((h) => (
                      <div key={h.name} className="py-1 border-t border-slate-200 first:border-0">
                        <div className="font-semibold">{h.name}</div>
                        <div className="text-slate-500">{h.distance_km} km · {h.phone || "Phone unavailable"}</div>
                      </div>
                    ))}
                  </div>
                  <div className="bg-slate-50 border border-slate-200 rounded-xl p-2.5">
                    <div className="font-bold text-sky-800 mb-1">Private ({m.hospitals.private_hospitals.length})</div>
                    {m.hospitals.private_hospitals.slice(0, 3).map((h) => (
                      <div key={h.name} className="py-1 border-t border-slate-200 first:border-0">
                        <div className="font-semibold">{h.name}</div>
                        <div className="text-slate-500">{h.distance_km} km · {h.phone || "Phone unavailable"}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {m.role === "assistant" && (
                <button onClick={() => speak(m.content)} className="mt-2 inline-flex items-center gap-1 text-xs text-slate-500 hover:text-sky-700" aria-label="Read message aloud">
                  <Volume2 className="w-3.5 h-3.5" aria-hidden="true" /> Listen
                </button>
              )}
            </div>
          </div>
        ))}

        {busy && (
          <div className="flex items-start" role="status" aria-label="Assistant is typing">
            <div className="bg-white border border-slate-200 rounded-2xl px-4 py-3 flex gap-1.5">
              <span className="w-2 h-2 rounded-full bg-sky-500 animate-bounce" />
              <span className="w-2 h-2 rounded-full bg-sky-500 animate-bounce [animation-delay:120ms]" />
              <span className="w-2 h-2 rounded-full bg-sky-500 animate-bounce [animation-delay:240ms]" />
            </div>
          </div>
        )}
      </div>

      {/* Persistent Simple Composer */}
      <form onSubmit={(e) => { e.preventDefault(); sendMessage(input); }} className="p-3 bg-white border-t border-slate-200 flex items-center gap-2">
        <Link href="/reports" className="btn-secondary !px-3 min-h-[44px]" aria-label="Upload medical report">
          <Paperclip className="w-4 h-4" aria-hidden="true" />
        </Link>
        <button type="button" onClick={startVoice} className="btn-secondary !px-3 min-h-[44px]" aria-label="Voice input">
          <Mic className="w-4 h-4" aria-hidden="true" />
        </button>
        <input
          className="input-field flex-1 min-h-[44px] text-[15px]"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={t("chatPlaceholder")}
          aria-label={t("chatPlaceholder")}
        />
        <button type="submit" disabled={busy || !input.trim()} className="btn-primary !px-4 min-h-[44px]" aria-label="Send message">
          <Send className="w-4 h-4" aria-hidden="true" />
        </button>
      </form>
    </div>
  );
}
