import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  BookOpen,
  Check,
  Copy,
  HeartPulse,
  HelpCircle,
  Loader2,
  MapPin,
  Menu,
  Mic,
  Paperclip,
  Pause,
  Pill,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  Search,
  Send,
  Sparkles,
  Square,
  Stethoscope,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  User,
  Volume2,
  X,
} from "lucide-react";
import { LanguageSelector } from "../components/LanguageSelector";
import { useAuth } from "../context/AuthContext";
import { useChat } from "../context/ChatContext";
import { useLanguage } from "../context/LanguageContext";
import { useGeolocation } from "../hooks/useGeolocation";
import { useVoice } from "../hooks/useVoice";
import { apiRequest } from "../services/api";
import { newSessionId } from "../utils/format";

// Safe, lightweight Markdown renderer (bold, bullets, numbered lines — zero dangerouslySetInnerHTML!)
function FormattedText({ text }) {
  const lines = String(text || "").split("\n");
  return (
    <div style={{ display: "grid", gap: "0.35rem" }}>
      {lines.map((line, i) => {
        const trimmed = line.trim();
        if (!trimmed) return null;
        const isBullet = /^([•\-*])\s+/.test(trimmed);
        const content = isBullet ? trimmed.replace(/^([•\-*])\s+/, "") : line;
        const parts = content.split(/(\*\*[^*]+\*\*)/g);
        const rendered = parts.map((p, idx) =>
          p.startsWith("**") && p.endsWith("**") ? <strong key={idx}>{p.slice(2, -2)}</strong> : <span key={idx}>{p}</span>
        );
        if (isBullet) {
          return (
            <div key={i} style={{ display: "flex", gap: "0.45rem", paddingInlineStart: "0.25rem" }}>
              <span aria-hidden="true">•</span>
              <span>{rendered}</span>
            </div>
          );
        }
        return <p key={i} style={{ margin: 0 }}>{rendered}</p>;
      })}
    </div>
  );
}

function fmtTime(iso) {
  if (!iso) return "";
  try {
    return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  } catch {
    return "";
  }
}

export function ChatbotPage() {
  const { user, guestStatus, setGuestStatus, transferGuestChat, dismissGuestChat } = useAuth();
  const { lang, t, dir, speechCode } = useLanguage();
  const { sessionId, setSessionId, messages, setMessages, addMessage, clearChat } = useChat();
  const {
    listening,
    sttError,
    setSttError,
    speakingId,
    isPaused,
    voiceNotice,
    startListening,
    speak,
    pause,
    resume,
    stop,
    replay,
  } = useVoice(speechCode);
  const { getPosition } = useGeolocation();

  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [copiedIdx, setCopiedIdx] = useState(null);
  const [feedbackMap, setFeedbackMap] = useState({});
  const [transferMsg, setTransferMsg] = useState("");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sessions, setSessions] = useState([]);
  const [sessionQuery, setSessionQuery] = useState("");

  const scrollEndRef = useRef(null);
  const textareaRef = useRef(null);

  const loadSessions = useCallback(async (q = "") => {
    if (!user) return;
    try {
      const qs = q.trim() ? `?q=${encodeURIComponent(q.trim())}` : "";
      const res = await apiRequest(`/api/chat/sessions${qs}`);
      setSessions(res.sessions || []);
    } catch {
      /* ignore */
    }
  }, [user]);

  useEffect(() => { loadSessions(sessionQuery); }, [loadSessions, sessionQuery]);

  useEffect(() => {
    scrollEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length, busy]);

  const resizeTextarea = (el) => {
    if (!el) return;
    el.style.height = "44px";
    el.style.height = `${Math.min(140, el.scrollHeight)}px`;
  };

  const sendMessage = async (raw, coords = null, retryIdx = null) => {
    const clean = (raw || "").trim();
    if (!clean || busy) return;
    setBusy(true);
    stop();

    if (retryIdx !== null) {
      setMessages((prev) => prev.filter((_, i) => i !== retryIdx));
    } else {
      addMessage({ role: "user", content: clean, time: new Date().toISOString() });
      setInput("");
      if (textareaRef.current) textareaRef.current.style.height = "44px";
    }

    try {
      const res = await apiRequest("/api/chat", {
        method: "POST",
        body: JSON.stringify({
          message: clean,
          language: lang,
          session_id: sessionId,
          ...(coords ? { lat: coords.lat, lon: coords.lon } : {}),
        }),
      });
      if (res.session_id) setSessionId(res.session_id);
      if (res.guest) setGuestStatus(res.guest);

      const rawReply = String(res.reply || "");
      const shortBody = rawReply.split("\n\n*")[0].trim() || rawReply;

      addMessage({
        role: "ai",
        content: shortBody,
        time: new Date().toISOString(),
        sourcePrompt: clean,
        sourceCoords: coords,
        emergency: Boolean(res.emergency),
        quickReplies: res.assessment?.quick_replies || [],
        assessment: res.assessment || null,
        hospitals: res.hospitals || null,
        expandableSections: res.expandable_sections || [],
        requestLocation: Boolean(res.request_location),
      });
      if (user) loadSessions(sessionQuery);
    } catch (ex) {
      if (ex.status === 429) {
        addMessage({
          role: "ai",
          time: new Date().toISOString(),
          content:
            ex.message ||
            "You've reached the free guest chat limit. Create a free account to continue your healthcare conversations and save your history.",
          limitCard: true,
        });
      } else {
        addMessage({
          role: "ai",
          time: new Date().toISOString(),
          content: ex.message || "Unable to reach the healthcare assistant right now. Please try again.",
          failed: true,
          sourcePrompt: clean,
          sourceCoords: coords,
        });
      }
    } finally {
      setBusy(false);
    }
  };

  const handleFeedback = async (idx, rating) => {
    setFeedbackMap((prev) => ({ ...prev, [idx]: rating }));
    try {
      await apiRequest("/api/chat/feedback", {
        method: "POST",
        body: JSON.stringify({ session_id: sessionId, rating, language: lang }),
      });
    } catch {
      /* keep non-blocking */
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage(input);
    }
  };

  const handleShareLocation = async () => {
    try {
      const pos = await getPosition();
      await sendMessage("Find hospitals near me", pos);
    } catch (ex) {
      addMessage({
        role: "ai",
        time: new Date().toISOString(),
        content: ex.message || "Location access denied. Enter a city or PIN code on the Find Hospitals page.",
        requestLocation: false,
      });
    }
  };

  const handleCopy = async (text, idx) => {
    try {
      await navigator.clipboard.writeText(String(text || ""));
      setCopiedIdx(idx);
      setTimeout(() => setCopiedIdx(null), 1800);
    } catch {
      /* ignore */
    }
  };

  const handleNewChat = () => {
    stop();
    setMessages([]);
    setFeedbackMap({});
    setSessionId(newSessionId());
    setSidebarOpen(false);
  };

  const openSavedSession = async (sid) => {
    stop();
    try {
      const res = await apiRequest(`/api/chat/sessions/${encodeURIComponent(sid)}`);
      setSessionId(res.session_id);
      setMessages(
        (res.messages || []).map((m) => ({
          role: m.role === "assistant" ? "ai" : m.role,
          content: String(m.content || "").split("\n\n*")[0].trim(),
          time: m.time || "",
          emergency: Boolean(m.emergency),
        }))
      );
      setSidebarOpen(false);
    } catch {
      /* ignore */
    }
  };

  const deleteSavedSession = async (e, sid) => {
    e.stopPropagation();
    try {
      await apiRequest(`/api/chat/sessions/${encodeURIComponent(sid)}`, { method: "DELETE" });
      if (sid === sessionId) handleNewChat();
      loadSessions(sessionQuery);
    } catch {
      /* ignore */
    }
  };

  const handleTransfer = async () => {
    try {
      const res = await transferGuestChat(true);
      setSessionId(res.session_id);
      setTransferMsg("Your previous guest conversation was saved to your account.");
      loadSessions(sessionQuery);
    } catch (ex) {
      setTransferMsg(ex.message);
    }
  };

  const quickActions = [
    { label: t("qaHospitals"), icon: MapPin, color: "green", action: () => handleShareLocation() },
    { label: t("qaDoctors"), icon: Stethoscope, color: "blue", action: () => sendMessage("Which doctor should I see?") },
    { label: t("qaDiseases"), icon: BookOpen, color: "cyan", action: () => sendMessage("Tell me about common disease information") },
    { label: t("qaSymptoms"), icon: Activity, color: "amber", action: () => sendMessage("I have fever") },
    { label: t("qaTips"), icon: HeartPulse, color: "green", action: () => sendMessage("Share daily health tips and prevention advice") },
    { label: t("qaMedicine"), icon: Pill, color: "cyan", action: () => sendMessage("Safe medicine information and guidance") },
    { label: t("qaEmergency"), icon: AlertTriangle, color: "red", action: () => sendMessage("What are emergency warning signs?") },
    {
      label: t("qaGeneral"),
      icon: HelpCircle,
      color: "blue",
      action: () => {
        textareaRef.current?.focus();
        setInput("How can I prevent infections at home?");
      },
    },
  ];

  return (
    <div className="chat-shell" dir={dir}>
      {sidebarOpen && <div className="chat-sidebar-backdrop" onClick={() => setSidebarOpen(false)} aria-hidden="true" />}

      <aside className={`chat-sidebar${sidebarOpen ? " open" : ""}`} aria-label="Conversation history">
        <div style={{ padding: ".8rem .85rem", borderBottom: "1px solid var(--border)", display: "grid", gap: ".55rem" }}>
          <div className="between">
            <strong style={{ fontSize: ".9rem" }}>{user ? t("history") : "Guest Session"}</strong>
            <button type="button" className="chat-side-btn btn btn-secondary btn-sm" style={{ minHeight: 30, padding: "0 6px" }} onClick={() => setSidebarOpen(false)} aria-label="Close sidebar">
              <X size={15} aria-hidden="true" />
            </button>
          </div>
          <button type="button" className="btn btn-primary btn-sm" style={{ width: "100%" }} onClick={handleNewChat}>
            <Plus size={15} aria-hidden="true" /> {t("newChat")}
          </button>
          {user && (
            <div style={{ position: "relative" }}>
              <Search size={14} style={{ position: "absolute", left: 10, top: "50%", transform: "translateY(-50%)", color: "var(--muted)" }} aria-hidden="true" />
              <input className="input" style={{ minHeight: 36, paddingLeft: 32, fontSize: ".8rem" }} placeholder="Search chats…" value={sessionQuery} onChange={(e) => setSessionQuery(e.target.value)} />
            </div>
          )}
        </div>

        <div className="chat-session-list">
          {user ? (
            sessions.length === 0 ? (
              <p style={{ margin: ".75rem .4rem", fontSize: ".8rem", color: "var(--muted)" }}>No saved conversations yet. Start chatting!</p>
            ) : (
              sessions.map((s) => (
                <button key={s.session_id} type="button" onClick={() => openSavedSession(s.session_id)} className={`chat-session-item${s.session_id === sessionId ? " active" : ""}`}>
                  <div style={{ minWidth: 0, flex: 1 }}>
                    <div style={{ fontSize: ".82rem", fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{s.title}</div>
                    <div style={{ fontSize: ".7rem", color: "var(--muted)" }}>{s.language.toUpperCase()} · {s.message_count} msgs</div>
                  </div>
                  <Trash2 size={13} color="#94A3B8" aria-label={`Delete ${s.title}`} onClick={(e) => deleteSavedSession(e, s.session_id)} />
                </button>
              ))
            )
          ) : (
            <div className="card stack" style={{ margin: ".35rem", padding: ".8rem", gap: ".55rem", boxShadow: "none" }}>
              <div style={{ fontSize: ".82rem", color: "var(--text-soft)" }}>
                Temporary guest chat persists across navigation &amp; refreshes via a secure HttpOnly cookie.
              </div>
              {guestStatus && (
                <span className={`badge ${guestStatus.limit_reached ? "badge-amber" : "badge-blue"}`} style={{ width: "fit-content" }}>
                  {guestStatus.remaining_messages} / {guestStatus.max_messages} free messages left
                </span>
              )}
              <Link className="btn btn-primary btn-sm" to="/register">Create Free Account</Link>
              <Link className="btn btn-secondary btn-sm" to="/login">{t("login")}</Link>
            </div>
          )}
        </div>
      </aside>

      <div className="chat-main">
        <header className="chat-header-modern">
          <div className="row" style={{ flexWrap: "nowrap", gap: ".6rem", minWidth: 0 }}>
            <button type="button" className="chat-side-btn btn btn-secondary btn-sm" style={{ minHeight: 36, padding: "0 8px" }} onClick={() => setSidebarOpen(true)} aria-label="Open chat history">
              <Menu size={16} aria-hidden="true" />
            </button>
            <div className="ai-avatar"><Sparkles size={18} aria-hidden="true" /></div>
            <div style={{ minWidth: 0 }}>
              <div className="row" style={{ gap: ".4rem", flexWrap: "nowrap" }}>
                <h1 style={{ fontSize: ".98rem", margin: 0, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{t("assistant")}</h1>
                <span className="status-dot" title="Online" aria-label="Online" />
              </div>
              <div style={{ fontSize: ".72rem", color: "var(--muted)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{t("disclaimer")}</div>
            </div>
          </div>

          <div className="row" style={{ gap: ".4rem", flexWrap: "nowrap" }}>
            <LanguageSelector compact />
            <button type="button" className="btn btn-secondary btn-sm" onClick={handleNewChat} title={t("newChat")} aria-label={t("newChat")}>
              <Plus size={14} aria-hidden="true" />
            </button>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => { stop(); clearChat(); }} title={t("clearChat")} aria-label={t("clearChat")}>
              <Trash2 size={14} aria-hidden="true" />
            </button>
          </div>
        </header>

        {user && guestStatus?.transferable_after_login && (
          <div className="alert alert-warn between" style={{ margin: ".6rem .85rem 0", fontSize: ".82rem" }}>
            <span>Save your previous guest conversation to your account?</span>
            <div className="row" style={{ gap: ".35rem" }}>
              <button type="button" className="btn btn-primary btn-sm" onClick={handleTransfer}>Yes, save it</button>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => dismissGuestChat()}>No thanks</button>
            </div>
          </div>
        )}
        {transferMsg && <div className="alert alert-success" style={{ margin: ".5rem .85rem 0", fontSize: ".82rem" }}>{transferMsg}</div>}
        {(voiceNotice || sttError) && (
          <div className="alert alert-warn between" style={{ margin: ".5rem .85rem 0", fontSize: ".8rem" }}>
            <span>{sttError || voiceNotice}</span>
            <button type="button" className="msg-action-btn" onClick={() => setSttError("")}><X size={13} aria-hidden="true" /></button>
          </div>
        )}

        <div className="chat-stream" aria-live="polite">
          {messages.length === 0 && (
            <div className="stack-lg" style={{ alignItems: "center", textAlign: "center", padding: "1.25rem .25rem", marginBlock: "auto" }}>
              <div className="ai-avatar" style={{ width: 52, height: 52, borderRadius: 16 }}>
                <Sparkles size={26} aria-hidden="true" />
              </div>
              <div style={{ maxWidth: 540 }}>
                <h2 style={{ fontSize: "clamp(1.15rem, 2.5vw, 1.4rem)", margin: "0 0 .35rem" }}>{t("greetingTitle")}</h2>
                <p style={{ margin: 0, fontSize: ".9rem", color: "var(--muted)" }}>{t("greetingSub")}</p>
              </div>
              <div className="qa-grid">
                {quickActions.map((qa) => {
                  const Icon = qa.icon;
                  return (
                    <button key={qa.label} type="button" className="qa-card" onClick={qa.action}>
                      <span className={`qa-icon ${qa.color}`}><Icon size={17} aria-hidden="true" /></span>
                      <span style={{ fontSize: ".8rem", fontWeight: 600, lineHeight: 1.25 }}>{qa.label}</span>
                    </button>
                  );
                })}
              </div>
              {!user && (
                <p style={{ fontSize: ".76rem", color: "var(--muted)", margin: 0 }}>
                  Emergency warning signs (112 / 108 / Tele-MANAS 14416) are never blocked by guest usage limits.
                </p>
              )}
            </div>
          )}

          {messages.map((m, idx) => {
            const msgId = `msg-${idx}`;
            const isActiveVoice = speakingId === msgId;
            return (
              <div key={idx} className={`msg-group ${m.role === "user" ? "user" : "ai"}`}>
                {m.role === "user" ? (
                  <div className="user-avatar" aria-hidden="true">{user?.full_name?.[0]?.toUpperCase() || <User size={15} />}</div>
                ) : (
                  <div className="ai-avatar" style={{ width: 30, height: 30, borderRadius: 10 }} aria-hidden="true"><Sparkles size={15} /></div>
                )}

                <div className={`msg-card${m.emergency ? " emergency" : ""}${m.failed ? " failed" : ""}${isActiveVoice ? " speaking-active" : ""}`}>
                  {m.emergency && (
                    <div className="row" style={{ gap: ".35rem", fontWeight: 700, marginBottom: ".4rem", color: "#B91C1C" }}>
                      <AlertTriangle size={16} aria-hidden="true" /> Emergency — Call 112 / 108 immediately
                    </div>
                  )}

                  <FormattedText text={m.content} />

                  {m.limitCard && (
                    <div className="row" style={{ marginTop: ".65rem" }}>
                      <Link className="btn btn-primary btn-sm" to="/register">Create Free Account</Link>
                      <Link className="btn btn-secondary btn-sm" to="/login">{t("login")}</Link>
                    </div>
                  )}

                  {m.role === "ai" && m.quickReplies?.length > 0 && idx === messages.length - 1 && (
                    <div className="row" style={{ marginTop: ".65rem" }}>
                      {m.quickReplies.map((qr) => (
                        <button key={qr} type="button" className="quick-chip" onClick={() => sendMessage(qr)}>{qr}</button>
                      ))}
                    </div>
                  )}

                  {m.expandableSections?.length > 0 && (
                    <div style={{ marginTop: ".5rem" }}>
                      {m.expandableSections.map((sec, si) => (
                        <details key={si} className="expand-box">
                          <summary>{sec.title}</summary>
                          <div style={{ marginTop: ".35rem" }}><FormattedText text={sec.content} /></div>
                        </details>
                      ))}
                    </div>
                  )}

                  {m.assessment && !m.emergency && (m.assessment.possible_conditions?.length > 0 || m.assessment.doctor_recommendations?.length > 0) && (
                    <div style={{ marginTop: ".65rem", paddingTop: ".55rem", borderTop: "1px solid var(--border)", fontSize: ".83rem" }}>
                      <strong>Assessment summary</strong>
                      <div style={{ color: "var(--muted)", margin: ".15rem 0 .35rem" }}>
                        Possible causes requiring medical evaluation
                        {m.assessment.possible_conditions?.length ? `: ${m.assessment.possible_conditions.slice(0, 3).map((c) => c.name).join(", ")}.` : "."}
                      </div>
                      {m.assessment.why_summary && (
                        <details className="expand-box"><summary>{t("whyAssessment")}</summary><p style={{ margin: ".35rem 0 0" }}>{m.assessment.why_summary}</p></details>
                      )}
                      {m.assessment.when_to_seek_help && (
                        <details className="expand-box"><summary>{t("whenHelp")}</summary><p style={{ margin: ".35rem 0 0" }}>{m.assessment.when_to_seek_help}</p></details>
                      )}
                      <div className="row" style={{ marginTop: ".5rem" }}>
                        <Link className="btn btn-secondary btn-sm" to="/hospitals"><MapPin size={14} aria-hidden="true" /> {t("findHospitals")}</Link>
                        {m.assessment.doctor_recommendations?.length > 0 && (
                          <Link className="btn btn-primary btn-sm" to="/appointments">{t("bookAppt")}</Link>
                        )}
                      </div>
                    </div>
                  )}

                  {m.requestLocation && (
                    <button type="button" className="btn btn-primary btn-sm" style={{ marginTop: ".55rem" }} onClick={handleShareLocation}>
                      <MapPin size={14} aria-hidden="true" /> Share My Location
                    </button>
                  )}

                  {m.hospitals && (
                    <div className="grid-2" style={{ marginTop: ".6rem", fontSize: ".8rem" }}>
                      <div style={{ background: "#F8FAFC", border: "1px solid var(--border)", borderRadius: 10, padding: ".5rem" }}>
                        <strong style={{ color: "var(--success)" }}>Government ({m.hospitals.government_hospitals?.length || 0})</strong>
                        {(m.hospitals.government_hospitals || []).slice(0, 3).map((h) => (
                          <div key={h.name} style={{ borderTop: "1px solid var(--border)", paddingTop: 4, marginTop: 4 }}>
                            <div style={{ fontWeight: 600 }}>{h.name}</div>
                            <div style={{ color: "var(--muted)" }}>{h.distance_km} km · {h.phone || "Phone unavailable"}</div>
                          </div>
                        ))}
                      </div>
                      <div style={{ background: "#F8FAFC", border: "1px solid var(--border)", borderRadius: 10, padding: ".5rem" }}>
                        <strong style={{ color: "var(--primary)" }}>Private ({m.hospitals.private_hospitals?.length || 0})</strong>
                        {(m.hospitals.private_hospitals || []).slice(0, 3).map((h) => (
                          <div key={h.name} style={{ borderTop: "1px solid var(--border)", paddingTop: 4, marginTop: 4 }}>
                            <div style={{ fontWeight: 600 }}>{h.name}</div>
                            <div style={{ color: "var(--muted)" }}>{h.distance_km} km · {h.phone || "Phone unavailable"}</div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Full Voice Controls + Copy + Regenerate + Feedback + Timestamp */}
                  {m.role === "ai" && (
                    <div className="msg-actions" style={{ justifyContent: "space-between", borderTop: "1px solid rgba(226,232,240,0.7)", paddingTop: ".35rem" }}>
                      <div className="row" style={{ gap: ".2rem" }}>
                        {!isActiveVoice ? (
                          <button type="button" className="msg-action-btn" onClick={() => speak(m.content, msgId)} aria-label="Read aloud">
                            <Volume2 size={13} aria-hidden="true" /> Read Aloud
                          </button>
                        ) : (
                          <>
                            {isPaused ? (
                              <button type="button" className="msg-action-btn" onClick={resume} aria-label="Resume voice">
                                <Play size={13} aria-hidden="true" /> Resume
                              </button>
                            ) : (
                              <button type="button" className="msg-action-btn" onClick={pause} aria-label="Pause voice">
                                <Pause size={13} aria-hidden="true" /> Pause
                              </button>
                            )}
                            <button type="button" className="msg-action-btn" onClick={stop} aria-label="Stop voice">
                              <Square size={12} aria-hidden="true" /> Stop
                            </button>
                          </>
                        )}
                        <button type="button" className="msg-action-btn" onClick={() => replay(m.content, msgId)} aria-label="Replay voice" title="Replay">
                          <RotateCcw size={12} aria-hidden="true" />
                        </button>
                        <button type="button" className="msg-action-btn" onClick={() => handleCopy(m.content, idx)} aria-label="Copy response">
                          {copiedIdx === idx ? <Check size={13} aria-hidden="true" /> : <Copy size={13} aria-hidden="true" />}
                          {copiedIdx === idx ? t("copied") : t("copy")}
                        </button>
                        {m.sourcePrompt && (
                          <button type="button" className="msg-action-btn" onClick={() => sendMessage(m.sourcePrompt, m.sourceCoords, idx)} aria-label={m.failed ? "Retry" : "Regenerate"}>
                            <RefreshCw size={12} aria-hidden="true" /> {m.failed ? t("retry") : "Regenerate"}
                          </button>
                        )}
                        {!m.failed && !m.limitCard && (
                          <>
                            <button
                              type="button"
                              className="msg-action-btn"
                              style={feedbackMap[idx] === 5 ? { color: "var(--success)" } : undefined}
                              onClick={() => handleFeedback(idx, 5)}
                              aria-label="Helpful"
                              title="Helpful"
                            >
                              <ThumbsUp size={12} aria-hidden="true" />
                            </button>
                            <button
                              type="button"
                              className="msg-action-btn"
                              style={feedbackMap[idx] === 1 ? { color: "var(--error)" } : undefined}
                              onClick={() => handleFeedback(idx, 1)}
                              aria-label="Not helpful"
                              title="Not helpful"
                            >
                              <ThumbsDown size={12} aria-hidden="true" />
                            </button>
                          </>
                        )}
                      </div>
                      {m.time && <span style={{ fontSize: ".68rem", color: "var(--muted)" }}>{fmtTime(m.time)}</span>}
                    </div>
                  )}

                  {m.role === "user" && m.time && (
                    <div style={{ fontSize: ".66rem", opacity: 0.8, marginTop: 4, textAlign: "end" }}>{fmtTime(m.time)}</div>
                  )}
                </div>
              </div>
            );
          })}

          {busy && (
            <div className="msg-group ai" role="status" aria-label="Assistant is typing">
              <div className="ai-avatar" style={{ width: 30, height: 30, borderRadius: 10 }} aria-hidden="true"><Sparkles size={15} /></div>
              <div className="msg-card"><span className="typing-dots"><span /><span /><span /></span></div>
            </div>
          )}
          <div ref={scrollEndRef} />
        </div>

        <form className="chat-composer" onSubmit={(e) => { e.preventDefault(); sendMessage(input); }}>
          <Link to="/reports" className="btn btn-secondary" style={{ minHeight: 44, padding: "0 11px" }} aria-label="Upload medical report">
            <Paperclip size={18} aria-hidden="true" />
          </Link>
          <button
            type="button"
            className={`btn ${listening ? "btn-danger" : "btn-secondary"}`}
            style={{ minHeight: 44, padding: "0 11px" }}
            onClick={() =>
              startListening((txt) => {
                // Place recognized speech into editable textarea so user reviews & edits before sending!
                setInput((prev) => (prev ? `${prev} ${txt}` : txt));
                textareaRef.current?.focus();
                setTimeout(() => resizeTextarea(textareaRef.current), 0);
              })
            }
            aria-label={listening ? "Stop voice input" : "Voice input"}
            title={listening ? "Listening… click to stop" : "Speak your question (review before sending)"}
          >
            <Mic size={18} aria-hidden="true" />
          </button>
          <textarea
            ref={textareaRef}
            rows={1}
            className="chat-textarea"
            value={input}
            onKeyDown={handleKeyDown}
            onChange={(e) => { setInput(e.target.value); resizeTextarea(e.target); }}
            placeholder={listening ? "Listening… speak now" : t("chatPlaceholder")}
            aria-label={t("chatPlaceholder")}
          />
          <button type="submit" className="btn btn-primary" style={{ minHeight: 44, padding: "0 16px" }} disabled={busy || !input.trim()} aria-label={t("send")}>
            {busy ? <Loader2 size={18} className="spin" aria-hidden="true" /> : <Send size={18} aria-hidden="true" />}
          </button>
        </form>
      </div>
    </div>
  );
}
