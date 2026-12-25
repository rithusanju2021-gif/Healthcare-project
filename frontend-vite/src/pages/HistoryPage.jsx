import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Search, Trash2 } from "lucide-react";
import { EmptyState } from "../components/EmptyState";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { apiRequest } from "../services/api";
import { formatDateTime } from "../utils/format";

export function HistoryPage() {
  const { user } = useAuth();
  const { t, speechCode } = useLanguage();
  const [sessions, setSessions] = useState([]);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(null);
  const [loaded, setLoaded] = useState(false);

  const load = useCallback((q = "") => {
    if (!user) {
      setLoaded(true);
      return;
    }
    const qs = q.trim() ? `?q=${encodeURIComponent(q.trim())}` : "";
    apiRequest(`/api/chat/sessions${qs}`)
      .then((r) => setSessions(r.sessions || []))
      .finally(() => setLoaded(true));
  }, [user]);

  useEffect(() => { load(query); }, [load, query]);

  const openSession = async (sid) => {
    const res = await apiRequest(`/api/chat/sessions/${encodeURIComponent(sid)}`);
    setSelected(res);
  };

  const remove = async (sid) => {
    await apiRequest(`/api/chat/sessions/${encodeURIComponent(sid)}`, { method: "DELETE" });
    if (selected?.session_id === sid) setSelected(null);
    load(query);
  };

  return (
    <div className="stack-lg" style={{ maxWidth: 820, marginInline: "auto" }}>
      <div className="card stack" style={{ gap: ".6rem" }}>
        <div>
          <h1 style={{ fontSize: "1.45rem", margin: 0 }}>{t("history")}</h1>
          <p style={{ margin: 0, fontSize: ".88rem", color: "var(--muted)" }}>Search and manage your private saved conversations.</p>
        </div>
        {user && (
          <div style={{ position: "relative" }}>
            <Search size={16} style={{ position: "absolute", left: 12, top: "50%", transform: "translateY(-50%)", color: "var(--muted)" }} aria-hidden="true" />
            <input
              className="input"
              style={{ paddingLeft: 38 }}
              placeholder="Search conversations…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
        )}
      </div>

      {!user ? (
        <EmptyState title="Sign in required" description="Sign in to access saved health conversations." action={<Link className="btn btn-primary" to="/login">{t("login")}</Link>} />
      ) : loaded && sessions.length === 0 ? (
        <EmptyState title="No matching conversations" description={query ? "Try a different keyword." : "Start a health conversation anytime."} action={<Link className="btn btn-primary" to="/chat">{t("startChat")}</Link>} />
      ) : (
        <div className="stack">
          {sessions.map((s) => (
            <div key={s.session_id} className="card between">
              <div style={{ flex: 1, cursor: "pointer" }} onClick={() => openSession(s.session_id)}>
                <strong>{s.title}</strong>
                {s.preview && <div style={{ fontSize: ".82rem", color: "var(--text-soft)" }}>{s.preview}</div>}
                <div style={{ fontSize: ".76rem", color: "var(--muted)" }}>
                  {formatDateTime(s.updated_at, speechCode)} · {s.message_count} messages · {s.language.toUpperCase()}
                </div>
              </div>
              <button className="btn btn-secondary btn-sm" onClick={() => remove(s.session_id)} aria-label={`Delete ${s.title}`}>
                <Trash2 size={14} aria-hidden="true" />
              </button>
            </div>
          ))}
        </div>
      )}

      {selected && (
        <div className="card stack">
          <div className="between">
            <h2 style={{ fontSize: "1.05rem", margin: 0 }}>{selected.title}</h2>
            <button className="btn btn-secondary btn-sm" onClick={() => setSelected(null)}>Close</button>
          </div>
          <div className="stack" style={{ gap: ".5rem", maxHeight: 360, overflowY: "auto" }}>
            {(selected.messages || []).map((m, i) => (
              <div key={i} className={`bubble-row ${m.role === "user" ? "user" : "ai"}`}>
                <div className="bubble" style={{ fontSize: ".86rem" }}>{m.content}</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
