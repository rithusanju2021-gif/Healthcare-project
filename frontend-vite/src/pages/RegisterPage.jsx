import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Eye, EyeOff, Mail, Phone } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";

export function RegisterPage() {
  const { register } = useAuth();
  const { lang, t } = useLanguage();
  const nav = useNavigate();
  const [contactMode, setContactMode] = useState("phone"); // phone | email
  const [form, setForm] = useState({
    full_name: "",
    contact: "",
    password: "",
    role: "patient",
    consent_accepted: false,
  });
  const [showPw, setShowPw] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const onSubmit = async (e) => {
    e.preventDefault();
    setErr("");
    setBusy(true);
    try {
      const payload = {
        full_name: form.full_name.trim(),
        email: contactMode === "email" ? form.contact.trim() : null,
        phone_number: contactMode === "phone" ? form.contact.trim() : null,
        password: form.password,
        role: form.role,
        preferred_language: lang,
        consent_accepted: form.consent_accepted,
        cookie_consent: true,
        health_storage_consent: true,
      };
      const user = await register(payload);
      if (user.role === "hospital") nav("/hospital");
      else if (user.role === "doctor") nav("/doctor");
      else nav("/dashboard");
    } catch (ex) {
      setErr(ex.message || "Registration failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ maxWidth: 460, margin: "1rem auto" }} className="card stack">
      <div>
        <h1 style={{ fontSize: "1.45rem", margin: "0 0 .25rem" }}>{t("register")}</h1>
        <p style={{ margin: 0, fontSize: ".85rem", color: "var(--muted)" }}>
          Use just your mobile number <strong>or</strong> email — you can add an alternate contact later.
        </p>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: ".45rem" }}>
        <button
          type="button"
          className={`btn btn-sm ${contactMode === "phone" ? "btn-primary" : "btn-secondary"}`}
          onClick={() => setContactMode("phone")}
        >
          <Phone size={15} aria-hidden="true" /> Mobile Number
        </button>
        <button
          type="button"
          className={`btn btn-sm ${contactMode === "email" ? "btn-primary" : "btn-secondary"}`}
          onClick={() => setContactMode("email")}
        >
          <Mail size={15} aria-hidden="true" /> Email Address
        </button>
      </div>

      <form onSubmit={onSubmit} className="stack" style={{ gap: ".75rem" }}>
        <div>
          <label className="label" htmlFor="reg-name">Full Name</label>
          <input
            id="reg-name"
            className="input"
            required
            value={form.full_name}
            onChange={(e) => setForm({ ...form, full_name: e.target.value })}
          />
        </div>
        <div>
          <label className="label" htmlFor="reg-contact">
            {contactMode === "email" ? "Email Address" : "Mobile Number (+91 or 10 digits)"}
          </label>
          <input
            id="reg-contact"
            className="input"
            type={contactMode === "email" ? "email" : "tel"}
            placeholder={contactMode === "email" ? "you@example.com" : "9876543210"}
            required
            value={form.contact}
            onChange={(e) => setForm({ ...form, contact: e.target.value })}
          />
        </div>
        <div>
          <label className="label" htmlFor="reg-pw">Password (min 8 characters)</label>
          <div style={{ position: "relative" }}>
            <input
              id="reg-pw"
              className="input"
              type={showPw ? "text" : "password"}
              minLength={8}
              required
              style={{ paddingRight: 44 }}
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
            />
            <button
              type="button"
              onClick={() => setShowPw((v) => !v)}
              aria-label={showPw ? "Hide password" : "Show password"}
              style={{
                position: "absolute",
                right: 10,
                top: "50%",
                transform: "translateY(-50%)",
                border: 0,
                background: "transparent",
                cursor: "pointer",
                color: "var(--muted)",
                padding: 4,
              }}
            >
              {showPw ? <EyeOff size={18} aria-hidden="true" /> : <Eye size={18} aria-hidden="true" />}
            </button>
          </div>
        </div>
        <div>
          <label className="label" htmlFor="reg-role">Account Type</label>
          <select id="reg-role" className="select" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
            <option value="patient">Patient</option>
            <option value="hospital">Hospital (pending Super Admin verification)</option>
            <option value="doctor">Doctor (pending Super Admin verification)</option>
          </select>
        </div>
        <label className="row" style={{ alignItems: "flex-start", fontSize: ".8rem", color: "var(--muted)", flexWrap: "nowrap" }}>
          <input
            type="checkbox"
            required
            checked={form.consent_accepted}
            onChange={(e) => setForm({ ...form, consent_accepted: e.target.checked })}
            style={{ marginTop: 3 }}
          />
          <span>
            I agree to the <Link to="/privacy">Privacy Policy</Link> and understand Arogya AI gives educational awareness only — not a medical diagnosis.
          </span>
        </label>
        {err && <div className="alert alert-error">{err}</div>}
        <button className="btn btn-primary" disabled={busy} type="submit">
          {busy ? "Creating…" : "Create Free Account"}
        </button>
      </form>
      <div style={{ fontSize: ".84rem", textAlign: "center" }}>
        Already have an account? <Link to="/login">{t("login")}</Link>
      </div>
    </div>
  );
}
