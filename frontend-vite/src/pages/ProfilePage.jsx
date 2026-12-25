import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Building2, Download, FileText, History, LogOut, ShieldCheck, Stethoscope, Trash2 } from "lucide-react";
import { LanguageSelector } from "../components/LanguageSelector";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { apiRequest } from "../services/api";
import { formatDateTime } from "../utils/format";

export function ProfilePage() {
  const { user, preferences, logout, logoutAll, refreshUser } = useAuth();
  const { t, speechCode } = useLanguage();
  const [contacts, setContacts] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [savedHospitals, setSavedHospitals] = useState([]);
  const [newContactType, setNewContactType] = useState("email");
  const [newContactVal, setNewContactVal] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const loadAccountData = useCallback(async () => {
    if (!user) return;
    const [c, s, h] = await Promise.allSettled([
      apiRequest("/api/auth/contacts"),
      apiRequest("/api/auth/sessions"),
      apiRequest("/api/patients/saved-hospitals"),
    ]);
    if (c.status === "fulfilled") setContacts(c.value.contacts || []);
    if (s.status === "fulfilled") setSessions(s.value.sessions || []);
    if (h.status === "fulfilled") setSavedHospitals(h.value.hospitals || []);
  }, [user]);

  useEffect(() => { loadAccountData(); }, [loadAccountData]);

  const addContact = async (e) => {
    e.preventDefault();
    setErr("");
    setMsg("");
    try {
      const res = await apiRequest("/api/auth/contacts", {
        method: "POST",
        body: JSON.stringify({ contact_type: newContactType, value: newContactVal.trim() }),
      });
      setNewContactVal("");
      setMsg(res.message);
      loadAccountData();
    } catch (ex) {
      setErr(ex.message);
    }
  };

  const verifyContact = async (id) => {
    setErr("");
    setMsg("");
    try {
      const res = await apiRequest(`/api/auth/contacts/${id}/verify-request`, { method: "POST" });
      setMsg(res.message);
    } catch (ex) {
      setErr(ex.message);
    }
  };

  const makePrimary = async (id) => {
    setErr("");
    setMsg("");
    try {
      const res = await apiRequest(`/api/auth/contacts/${id}/set-primary`, { method: "POST" });
      setMsg(res.message);
      await refreshUser();
      loadAccountData();
    } catch (ex) {
      setErr(ex.message);
    }
  };

  const removeContact = async (id) => {
    setErr("");
    try {
      await apiRequest(`/api/auth/contacts/${id}`, { method: "DELETE" });
      loadAccountData();
    } catch (ex) {
      setErr(ex.message);
    }
  };

  const togglePref = async (key, val) => {
    try {
      await apiRequest("/api/auth/preferences", {
        method: "PUT",
        body: JSON.stringify({ [key]: val }),
      });
      await refreshUser();
      setMsg("Privacy preference saved.");
    } catch (ex) {
      setErr(ex.message);
    }
  };

  const revokeSession = async (id) => {
    await apiRequest(`/api/auth/sessions/${id}`, { method: "DELETE" });
    loadAccountData();
  };

  const removeSavedHospital = async (id) => {
    await apiRequest(`/api/patients/saved-hospitals/${id}`, { method: "DELETE" });
    loadAccountData();
  };

  const exportData = async () => {
    const data = await apiRequest("/api/auth/export");
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "arogya-my-data.json";
    a.click();
    setMsg("Your data export has been downloaded.");
  };

  const deleteAccount = async () => {
    if (!window.confirm("Deactivate your account and sign out all active sessions?")) return;
    await apiRequest("/api/auth/account", { method: "DELETE" });
    await logout();
  };

  return (
    <div className="stack-lg" style={{ maxWidth: 800, marginInline: "auto" }}>
      <section className="card stack">
        <div className="between">
          <div>
            <h1 style={{ fontSize: "1.45rem", margin: 0 }}>{t("profile")}</h1>
            <p style={{ margin: 0, fontSize: ".88rem", color: "var(--muted)" }}>
              {user ? `${user.full_name} · ${user.role}` : "Browsing as guest"}
            </p>
          </div>
          {user ? (
            <div className="row">
              <button className="btn btn-secondary btn-sm" onClick={logout}><LogOut size={15} aria-hidden="true" /> {t("logout")}</button>
            </div>
          ) : (
            <Link className="btn btn-primary btn-sm" to="/login">{t("login")}</Link>
          )}
        </div>
        <div>
          <span className="label">Preferred Language (8 languages)</span>
          <LanguageSelector />
        </div>
        {err && <div className="alert alert-error">{err}</div>}
        {msg && <div className="alert alert-success">{msg}</div>}
      </section>

      {user && (
        <>
          <section className="card stack">
            <h2 style={{ fontSize: "1.05rem", margin: 0 }}>Email &amp; Mobile Contacts</h2>
            <p style={{ margin: 0, fontSize: ".82rem", color: "var(--muted)" }}>
              Add an alternate email or mobile number. Only verified contacts can become your primary login method.
            </p>
            <div className="stack" style={{ gap: ".5rem" }}>
              {contacts.map((c) => (
                <div key={c.id} className="between" style={{ border: "1px solid var(--border)", borderRadius: 10, padding: ".6rem .75rem" }}>
                  <div>
                    <strong>{c.value}</strong>
                    <div className="row" style={{ gap: ".35rem", marginTop: 2 }}>
                      <span className="badge">{c.contact_type}</span>
                      {c.is_primary && <span className="badge badge-blue">Primary</span>}
                      <span className={`badge ${c.is_verified ? "badge-green" : "badge-amber"}`}>
                        {c.is_verified ? "Verified" : "Unverified"}
                      </span>
                    </div>
                  </div>
                  <div className="row" style={{ gap: ".35rem" }}>
                    {!c.is_verified && (
                      <button type="button" className="btn btn-secondary btn-sm" onClick={() => verifyContact(c.id)}>Verify</button>
                    )}
                    {c.is_verified && !c.is_primary && (
                      <button type="button" className="btn btn-primary btn-sm" onClick={() => makePrimary(c.id)}>Make Primary</button>
                    )}
                    {!c.is_primary && (
                      <button type="button" className="btn btn-secondary btn-sm" onClick={() => removeContact(c.id)} aria-label="Remove contact">
                        <Trash2 size={14} aria-hidden="true" />
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
            <form onSubmit={addContact} className="row">
              <select className="select" style={{ width: 130 }} value={newContactType} onChange={(e) => setNewContactType(e.target.value)}>
                <option value="email">Email</option>
                <option value="phone">Mobile</option>
              </select>
              <input
                className="input"
                style={{ flex: 1, minWidth: 180 }}
                placeholder={newContactType === "email" ? "alternate@example.com" : "+919876543210"}
                value={newContactVal}
                onChange={(e) => setNewContactVal(e.target.value)}
                required
              />
              <button type="submit" className="btn btn-primary btn-sm">Add Alternate</button>
            </form>
          </section>

          <section className="card stack">
            <h2 style={{ fontSize: "1.05rem", margin: 0 }}>Privacy &amp; Consent Controls</h2>
            <label className="row" style={{ fontSize: ".88rem" }}>
              <input
                type="checkbox"
                checked={Boolean(preferences?.health_storage_consent ?? true)}
                onChange={(e) => togglePref("health_storage_consent", e.target.checked)}
              />
              <span>Save my future consultation history &amp; symptom records in my private account</span>
            </label>
            <label className="row" style={{ fontSize: ".88rem" }}>
              <input
                type="checkbox"
                checked={Boolean(preferences?.notifications_enabled ?? true)}
                onChange={(e) => togglePref("notifications_enabled", e.target.checked)}
              />
              <span>Enable appointment &amp; account notifications</span>
            </label>
            <div className="row">
              <button type="button" className="btn btn-secondary btn-sm" onClick={exportData}>
                <Download size={14} aria-hidden="true" /> Export My Data
              </button>
              <button type="button" className="btn btn-danger btn-sm" onClick={deleteAccount}>
                Deactivate Account
              </button>
            </div>
          </section>

          <section className="card stack">
            <div className="between">
              <h2 style={{ fontSize: "1.05rem", margin: 0 }}>Active Login Sessions ({sessions.length})</h2>
              <button type="button" className="btn btn-secondary btn-sm" onClick={logoutAll}>Sign Out All Devices</button>
            </div>
            {sessions.map((s) => (
              <div key={s.id} className="between" style={{ fontSize: ".84rem", borderTop: "1px solid var(--border)", paddingTop: ".45rem" }}>
                <div>
                  <strong>{s.is_current ? "Current Session" : `Session #${s.id}`}</strong>
                  <div style={{ color: "var(--muted)", fontSize: ".76rem" }}>IP: {s.ip_address} · Started {formatDateTime(s.created_at, speechCode)}</div>
                </div>
                {!s.is_current && (
                  <button type="button" className="btn btn-secondary btn-sm" onClick={() => revokeSession(s.id)}>Revoke</button>
                )}
              </div>
            ))}
          </section>

          <section className="card stack">
            <h2 style={{ fontSize: "1.05rem", margin: 0 }}>Saved Hospitals ({savedHospitals.length})</h2>
            {savedHospitals.length === 0 ? (
              <p style={{ margin: 0, fontSize: ".84rem", color: "var(--muted)" }}>Bookmark hospitals from Find Hospitals to see them here.</p>
            ) : savedHospitals.map((h) => (
              <div key={h.id} className="between" style={{ borderTop: "1px solid var(--border)", paddingTop: ".5rem" }}>
                <div>
                  <strong>{h.hospital_name}</strong>
                  <div style={{ fontSize: ".78rem", color: "var(--muted)" }}>{h.facility_type} · {h.address || "Address unavailable"}</div>
                </div>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => removeSavedHospital(h.id)}>Remove</button>
              </div>
            ))}
          </section>
        </>
      )}

      <section className="card stack">
        <h2 style={{ fontSize: "1rem", margin: 0 }}>Health Tools</h2>
        <div className="grid-3">
          <Link to="/reports" className="btn btn-secondary"><FileText size={16} aria-hidden="true" /> {t("reports")}</Link>
          <Link to="/history" className="btn btn-secondary"><History size={16} aria-hidden="true" /> {t("history")}</Link>
          <Link to="/diseases" className="btn btn-secondary"><Stethoscope size={16} aria-hidden="true" /> {t("diseases")}</Link>
        </div>
      </section>

      <section className="card stack">
        <h2 style={{ fontSize: "1rem", margin: 0 }}>Partner &amp; Admin Portals</h2>
        <div className="grid-3">
          <Link to="/hospital" className="btn btn-secondary"><Building2 size={16} aria-hidden="true" /> Hospital Portal</Link>
          <Link to="/doctor" className="btn btn-secondary"><Stethoscope size={16} aria-hidden="true" /> Doctor Portal</Link>
          <Link to="/admin/login" className="btn btn-secondary"><ShieldCheck size={16} aria-hidden="true" /> Super Admin</Link>
        </div>
      </section>
    </div>
  );
}
