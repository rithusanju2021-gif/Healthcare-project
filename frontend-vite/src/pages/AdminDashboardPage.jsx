import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { apiRequest } from "../services/api";

export function AdminDashboardPage() {
  const [params] = useSearchParams();
  const tab = params.get("tab") || "overview";

  const [analytics, setAnalytics] = useState(null);
  const [users, setUsers] = useState([]);
  const [userQuery, setUserQuery] = useState("");
  const [guests, setGuests] = useState(null);
  const [hospitals, setHospitals] = useState([]);
  const [doctors, setDoctors] = useState([]);
  const [appointments, setAppointments] = useState([]);
  const [chatbot, setChatbot] = useState(null);
  const [health, setHealth] = useState(null);
  const [kb, setKb] = useState(null);
  const [languages, setLanguages] = useState([]);
  const [settings, setSettings] = useState([]);
  const [draftSettings, setDraftSettings] = useState({});
  const [reqs, setReqs] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [authLogs, setAuthLogs] = useState([]);
  const [feedback, setFeedback] = useState([]);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const loadTab = useCallback(async () => {
    setErr("");
    try {
      if (tab === "overview" || tab === "analytics") {
        const [an, vr] = await Promise.all([apiRequest("/api/analytics/overview"), apiRequest("/api/admin/verifications")]);
        setAnalytics(an);
        setReqs(vr.requests || []);
        if (tab === "analytics") {
          const fb = await apiRequest("/api/admin/feedback");
          setFeedback(fb.feedback || []);
        }
      } else if (tab === "users") {
        const qs = userQuery.trim() ? `?q=${encodeURIComponent(userQuery.trim())}` : "";
        const res = await apiRequest(`/api/admin/users${qs}`);
        setUsers(res.users || []);
      } else if (tab === "guests") {
        setGuests(await apiRequest("/api/admin/guests"));
      } else if (tab === "hospitals") {
        const [h, vr] = await Promise.all([apiRequest("/api/admin/hospitals"), apiRequest("/api/admin/verifications")]);
        setHospitals(h.hospitals || []);
        setReqs(vr.requests || []);
      } else if (tab === "doctors") {
        const [d, vr] = await Promise.all([apiRequest("/api/admin/doctors"), apiRequest("/api/admin/verifications")]);
        setDoctors(d.doctors || []);
        setReqs(vr.requests || []);
      } else if (tab === "appointments") {
        const res = await apiRequest("/api/admin/appointments");
        setAppointments(res.appointments || []);
      } else if (tab === "chatbot") {
        setChatbot(await apiRequest("/api/admin/chatbot-monitoring"));
      } else if (tab === "nlp") {
        const [h, cb] = await Promise.all([apiRequest("/api/health"), apiRequest("/api/admin/chatbot-monitoring")]);
        setHealth(h);
        setChatbot(cb);
      } else if (tab === "kb") {
        setKb(await apiRequest("/api/admin/knowledge-base"));
      } else if (tab === "languages") {
        const res = await apiRequest("/api/admin/languages");
        setLanguages(res.languages || []);
      } else if (tab === "settings") {
        const [st, h] = await Promise.all([apiRequest("/api/admin/settings"), apiRequest("/api/health")]);
        setSettings(st.settings || []);
        setHealth(h);
        const init = {};
        for (const s of st.settings || []) init[s.key] = s.value;
        setDraftSettings(init);
      } else if (tab === "security") {
        const [al, aul] = await Promise.all([apiRequest("/api/admin/audit-logs"), apiRequest("/api/admin/auth-logs")]);
        setAuditLogs(al.logs || []);
        setAuthLogs(aul.logs || []);
      }
    } catch (ex) {
      setErr(ex.message);
    }
  }, [tab, userQuery]);

  useEffect(() => { loadTab(); }, [loadTab]);

  const review = async (id, decision) => {
    await apiRequest(`/api/admin/verifications/${id}/review`, { method: "POST", body: JSON.stringify({ decision }) });
    setMsg(`Verification request #${id} ${decision}.`);
    loadTab();
  };

  const toggleUserStatus = async (u) => {
    await apiRequest(`/api/admin/users/${u.id}/status`, { method: "PUT", body: JSON.stringify({ is_active: !u.is_active }) });
    setMsg(`Updated status for ${u.full_name}.`);
    loadTab();
  };

  const updateSetting = async (key) => {
    setErr("");
    setMsg("");
    try {
      await apiRequest(`/api/admin/settings/${key}`, { method: "PUT", body: JSON.stringify({ value: Number(draftSettings[key]) }) });
      setMsg(`Saved ${key} = ${draftSettings[key]}.`);
      loadTab();
    } catch (ex) {
      setErr(ex.message);
    }
  };

  const toggleLanguage = async (l) => {
    setErr("");
    try {
      await apiRequest(`/api/admin/languages/${l.code}`, { method: "PUT", body: JSON.stringify({ enabled: !l.enabled }) });
      setMsg(`${l.name} ${!l.enabled ? "enabled" : "disabled"}.`);
      loadTab();
    } catch (ex) {
      setErr(ex.message);
    }
  };

  return (
    <div className="stack-lg">
      <div className="between">
        <div>
          <h1 style={{ fontSize: "1.45rem", margin: 0, textTransform: "capitalize" }}>Super Admin — {tab === "kb" ? "Medical Knowledge Base" : tab === "nlp" ? "NLP & ML Monitoring" : tab}</h1>
          <p style={{ margin: 0, fontSize: ".82rem", color: "var(--muted)" }}>Real database metrics only. Zero private patient/guest messages exposed.</p>
        </div>
      </div>

      {err && <div className="alert alert-error">{err}</div>}
      {msg && <div className="alert alert-success">{msg}</div>}

      {(tab === "overview" || tab === "analytics") && analytics && (
        <>
          <div className="grid-4">
            {Object.entries(analytics.kpis).map(([k, v]) => (
              <div key={k} className="card">
                <div style={{ fontSize: ".72rem", color: "var(--muted)", textTransform: "uppercase" }}>{k.replace(/_/g, " ")}</div>
                <div style={{ fontSize: "1.55rem", fontWeight: 800, marginTop: 4 }}>{String(v)}</div>
              </div>
            ))}
          </div>
          <div className="grid-2" style={{ alignItems: "start" }}>
            <section className="card stack">
              <h2 style={{ fontSize: "1.05rem", margin: 0 }}>8-Language Usage</h2>
              {(analytics.language_usage || []).map((l) => (
                <div key={l.code} className="row" style={{ gap: ".6rem", fontSize: ".82rem" }}>
                  <span style={{ width: 88 }}>{l.name}</span>
                  <div style={{ flex: 1, height: 10, background: "#E2E8F0", borderRadius: 999, overflow: "hidden" }}>
                    <div style={{ width: `${Math.min(100, l.count * 20)}%`, height: "100%", background: "var(--primary)" }} />
                  </div>
                  <strong style={{ width: 28, textAlign: "right" }}>{l.count}</strong>
                </div>
              ))}
            </section>
            <section className="card stack">
              <h2 style={{ fontSize: "1.05rem", margin: 0 }}>Pending Verification Queue</h2>
              {reqs.length === 0 ? <p style={{ margin: 0, color: "var(--muted)" }}>No verification requests yet.</p> : reqs.map((r) => (
                <div key={r.id} className="between" style={{ border: "1px solid var(--border)", borderRadius: 10, padding: ".55rem" }}>
                  <span>{r.entity_type} #{r.entity_id} <span className="badge">{r.status}</span></span>
                  {r.status === "pending" && (
                    <div className="row">
                      <button className="btn btn-primary btn-sm" onClick={() => review(r.id, "approved")}>Approve</button>
                      <button className="btn btn-secondary btn-sm" onClick={() => review(r.id, "rejected")}>Reject</button>
                    </div>
                  )}
                </div>
              ))}
            </section>
          </div>
          {tab === "analytics" && (
            <section className="card stack">
              <h2 style={{ fontSize: "1.05rem", margin: 0 }}>User Feedback ({feedback.length})</h2>
              {feedback.length === 0 ? <p style={{ margin: 0, color: "var(--muted)" }}>No user feedback recorded yet.</p> : (
                <div className="table-wrap"><table className="data-table"><thead><tr><th>Rating</th><th>Language</th><th>Comment</th></tr></thead><tbody>
                  {feedback.map((f) => <tr key={f.id}><td>{f.rating}/5</td><td>{f.language}</td><td>{f.comment || "—"}</td></tr>)}
                </tbody></table></div>
              )}
            </section>
          )}
        </>
      )}

      {tab === "users" && (
        <section className="card stack">
          <div className="between">
            <h2 style={{ fontSize: "1.05rem", margin: 0 }}>Registered Users ({users.length})</h2>
            <input className="input" style={{ maxWidth: 260 }} placeholder="Search name / role…" value={userQuery} onChange={(e) => setUserQuery(e.target.value)} />
          </div>
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>Name</th><th>Masked Contact</th><th>Role</th><th>Verified</th><th>Status</th><th>Action</th></tr></thead>
              <tbody>
                {users.map((u) => (
                  <tr key={u.id}>
                    <td>{u.full_name}</td>
                    <td>{u.email || u.phone_number || "—"}</td>
                    <td><span className="badge badge-blue">{u.role}</span></td>
                    <td>{(u.is_email_verified || u.is_phone_verified) ? "Yes" : "No"}</td>
                    <td><span className={`badge ${u.is_active ? "badge-green" : "badge-red"}`}>{u.is_active ? "Active" : "Disabled"}</span></td>
                    <td><button className="btn btn-secondary btn-sm" onClick={() => toggleUserStatus(u)}>{u.is_active ? "Disable" : "Enable"}</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "guests" && guests && (
        <div className="stack">
          <div className="grid-4">
            {Object.entries(guests.summary || {}).map(([k, v]) => (
              <div key={k} className="card">
                <div style={{ fontSize: ".72rem", color: "var(--muted)", textTransform: "uppercase" }}>{k.replace(/_/g, " ")}</div>
                <div style={{ fontSize: "1.45rem", fontWeight: 800, marginTop: 4 }}>{v}</div>
              </div>
            ))}
          </div>
          <section className="card stack">
            <h2 style={{ fontSize: "1.05rem", margin: 0 }}>Recent Guest Sessions (Anonymized — Zero Message Text)</h2>
            <div className="table-wrap">
              <table className="data-table">
                <thead><tr><th>Browser Ref</th><th>Msgs Used</th><th>Emergency Bypass</th><th>Converted</th><th>Expires</th></tr></thead>
                <tbody>
                  {(guests.recent_sessions || []).map((g) => (
                    <tr key={g.id}>
                      <td>{g.browser_ref}</td>
                      <td>{g.messages_used}</td>
                      <td>{g.emergency_messages_used}</td>
                      <td>{g.converted ? "Yes" : "No"}</td>
                      <td>{new Date(g.expires_at).toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {tab === "hospitals" && (
        <section className="card stack">
          <h2 style={{ fontSize: "1.05rem", margin: 0 }}>Registered Hospitals ({hospitals.length})</h2>
          <div className="table-wrap"><table className="data-table"><thead><tr><th>Name</th><th>Type</th><th>City</th><th>Status</th></tr></thead><tbody>
            {hospitals.map((h) => <tr key={h.id}><td>{h.name}</td><td>{h.facility_type}</td><td>{h.city || "—"}</td><td><span className="badge">{h.verification_status}</span></td></tr>)}
          </tbody></table></div>
        </section>
      )}

      {tab === "doctors" && (
        <section className="card stack">
          <h2 style={{ fontSize: "1.05rem", margin: 0 }}>Registered Doctors ({doctors.length})</h2>
          <div className="table-wrap"><table className="data-table"><thead><tr><th>Name</th><th>Specialty</th><th>Reg #</th><th>Status</th></tr></thead><tbody>
            {doctors.map((d) => <tr key={d.id}><td>{d.full_name}</td><td>{d.specialty}</td><td>{d.registration_number || "—"}</td><td><span className="badge">{d.verification_status}</span></td></tr>)}
          </tbody></table></div>
        </section>
      )}

      {tab === "appointments" && (
        <section className="card stack">
          <h2 style={{ fontSize: "1.05rem", margin: 0 }}>Appointments Oversight ({appointments.length})</h2>
          <div className="table-wrap"><table className="data-table"><thead><tr><th>Ref</th><th>Patient (Masked)</th><th>Hospital</th><th>Doctor</th><th>Status</th></tr></thead><tbody>
            {appointments.map((a) => <tr key={a.id}><td>{a.booking_ref}</td><td>{a.patient_contact}</td><td>{a.hospital}</td><td>{a.doctor}</td><td><span className="badge">{a.status}</span></td></tr>)}
          </tbody></table></div>
        </section>
      )}

      {tab === "chatbot" && chatbot && (
        <div className="stack">
          <div className="grid-3">
            {Object.entries(chatbot.summary || {}).map(([k, v]) => (
              <div key={k} className="card">
                <div style={{ fontSize: ".72rem", color: "var(--muted)", textTransform: "uppercase" }}>{k.replace(/_/g, " ")}</div>
                <div style={{ fontSize: "1.4rem", fontWeight: 800, marginTop: 4 }}>{v === null ? "N/A" : v}</div>
              </div>
            ))}
          </div>
          <div className="grid-2">
            <section className="card stack"><h2 style={{ fontSize: "1rem", margin: 0 }}>Engine Usage</h2><pre style={{ margin: 0, fontSize: ".8rem" }}>{JSON.stringify(chatbot.engine_usage, null, 2)}</pre></section>
            <section className="card stack"><h2 style={{ fontSize: "1rem", margin: 0 }}>Urgency Distribution</h2><pre style={{ margin: 0, fontSize: ".8rem" }}>{JSON.stringify(chatbot.urgency_distribution, null, 2)}</pre></section>
          </div>
        </div>
      )}

      {tab === "nlp" && health && (
        <section className="card stack">
          <h2 style={{ fontSize: "1.05rem", margin: 0 }}>NLP &amp; ML Service Status</h2>
          <div className="grid-2" style={{ fontSize: ".88rem" }}>
            <div><strong>ML Classifier:</strong> {health.ml_service?.status}</div>
            <div><strong>LLM Provider Configured:</strong> {health.llm_configured ? "Yes" : "Local fallback"}</div>
            <div><strong>Database:</strong> {health.database} ({health.database_dialect})</div>
            <div><strong>Storage:</strong> {health.supabase_storage_configured ? "Supabase Storage" : "Local private fallback"}</div>
          </div>
          <p style={{ margin: 0, fontSize: ".8rem", color: "var(--muted)" }}>
            ML accuracy metrics are displayed strictly as unavailable until a validated clinical dataset is supplied.
          </p>
        </section>
      )}

      {tab === "kb" && kb && (
        <div className="stack">
          <div className="grid-4">
            {Object.entries(kb.counts || {}).map(([k, v]) => (
              <div key={k} className="card">
                <div style={{ fontSize: ".72rem", color: "var(--muted)", textTransform: "uppercase" }}>{k}</div>
                <div style={{ fontSize: "1.45rem", fontWeight: 800, marginTop: 4 }}>{v}</div>
              </div>
            ))}
          </div>
          <section className="card stack">
            <h2 style={{ fontSize: "1.05rem", margin: 0 }}>Curated Diseases ({kb.diseases?.length || 0})</h2>
            <div className="row">{(kb.diseases || []).map((d) => <span key={d.id} className="badge badge-blue">{d.name}</span>)}</div>
          </section>
          <section className="card stack">
            <h2 style={{ fontSize: "1.05rem", margin: 0 }}>Authoritative References</h2>
            {(kb.references || []).map((r) => (
              <div key={r.id} style={{ fontSize: ".84rem" }}>
                <strong>{r.name}</strong> — <a href={r.url} target="_blank" rel="noopener noreferrer">{r.url}</a>
              </div>
            ))}
          </section>
        </div>
      )}

      {tab === "languages" && (
        <section className="card stack">
          <h2 style={{ fontSize: "1.05rem", margin: 0 }}>Language Management (8 Languages)</h2>
          <div className="table-wrap"><table className="data-table"><thead><tr><th>Code</th><th>Name</th><th>Native</th><th>Speech</th><th>Enabled</th><th>Toggle</th></tr></thead><tbody>
            {languages.map((l) => (
              <tr key={l.code}>
                <td>{l.code}</td><td>{l.name}</td><td>{l.native_name}</td><td>{l.speech_code}</td>
                <td><span className={`badge ${l.enabled ? "badge-green" : "badge-red"}`}>{l.enabled ? "Enabled" : "Disabled"}</span></td>
                <td><button className="btn btn-secondary btn-sm" disabled={l.code === "en"} onClick={() => toggleLanguage(l)}>{l.enabled ? "Disable" : "Enable"}</button></td>
              </tr>
            ))}
          </tbody></table></div>
        </section>
      )}

      {tab === "settings" && (
        <section className="card stack">
          <h2 style={{ fontSize: "1.05rem", margin: 0 }}>Guest &amp; Fair-Use Settings (Live DB Config)</h2>
          {settings.map((s) => (
            <div key={s.key} className="between" style={{ borderTop: "1px solid var(--border)", paddingTop: ".6rem" }}>
              <div style={{ flex: 1 }}>
                <strong>{s.key}</strong>
                <div style={{ fontSize: ".78rem", color: "var(--muted)" }}>{s.description} (range {s.min}–{s.max})</div>
              </div>
              <div className="row" style={{ flexWrap: "nowrap" }}>
                <input
                  className="input"
                  type="number"
                  min={s.min}
                  max={s.max}
                  style={{ width: 96 }}
                  value={draftSettings[s.key] ?? s.value}
                  onChange={(e) => setDraftSettings({ ...draftSettings, [s.key]: e.target.value })}
                />
                <button className="btn btn-primary btn-sm" onClick={() => updateSetting(s.key)}>Save</button>
              </div>
            </div>
          ))}
        </section>
      )}

      {tab === "security" && (
        <div className="stack">
          <section className="card stack">
            <h2 style={{ fontSize: "1.05rem", margin: 0 }}>Authentication Logs (Masked — Zero Secrets)</h2>
            <div className="table-wrap"><table className="data-table"><thead><tr><th>Event</th><th>Account</th><th>OK</th><th>Reason</th><th>Time</th></tr></thead><tbody>
              {authLogs.map((l) => (
                <tr key={l.id}>
                  <td>{l.event_type}</td><td>{l.identifier_masked || "—"}</td>
                  <td>{l.success ? "Yes" : "No"}</td><td>{l.reason || "—"}</td>
                  <td>{new Date(l.created_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody></table></div>
          </section>
          <section className="card stack">
            <h2 style={{ fontSize: "1.05rem", margin: 0 }}>Admin Audit Logs</h2>
            <div className="table-wrap"><table className="data-table"><thead><tr><th>Action</th><th>Role</th><th>Entity</th><th>Time</th></tr></thead><tbody>
              {auditLogs.map((l) => (
                <tr key={l.id}><td>{l.action}</td><td>{l.actor_role}</td><td>{l.entity_type} {l.entity_id}</td><td>{new Date(l.created_at).toLocaleString()}</td></tr>
              ))}
            </tbody></table></div>
          </section>
        </div>
      )}
    </div>
  );
}
