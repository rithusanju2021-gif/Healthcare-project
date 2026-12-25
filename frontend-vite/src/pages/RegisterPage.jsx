import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, Eye, EyeOff, Mail, Phone } from "lucide-react";
import { GoogleSignInButton } from "../components/GoogleSignInButton";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";

const COUNTRY_CODES = [
  ["+91", "IN +91"],
  ["+1", "US +1"],
  ["+44", "UK +44"],
  ["+971", "AE +971"],
  ["+33", "FR +33"],
  ["+65", "SG +65"],
];

function passwordStrength(pw) {
  let score = 0;
  if (pw.length >= 8) score += 1;
  if (/[A-Z]/.test(pw)) score += 1;
  if (/[0-9]/.test(pw)) score += 1;
  if (/[^A-Za-z0-9]/.test(pw)) score += 1;
  if (score <= 1) return { label: "Weak", pct: 25, color: "#DC2626" };
  if (score === 2) return { label: "Fair", pct: 50, color: "#D97706" };
  if (score === 3) return { label: "Good", pct: 75, color: "#2563EB" };
  return { label: "Strong", pct: 100, color: "#15803D" };
}

export function RegisterPage() {
  const { register } = useAuth();
  const { lang, t, dir } = useLanguage();
  const nav = useNavigate();

  // null = show 3 clear choices; "email" | "phone" = show ONLY that method's fields!
  const [method, setMethod] = useState(null);
  const [countryCode, setCountryCode] = useState("+91");
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    phone: "",
    password: "",
    confirmPassword: "",
    role: "patient",
    consent_accepted: false,
  });
  const [showPw, setShowPw] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const strength = passwordStrength(form.password);

  const routeAfterAuth = (user) => {
    if (user.role === "hospital") nav("/hospital");
    else if (user.role === "doctor") nav("/doctor");
    else nav("/dashboard");
  };

  const onSubmit = async (e) => {
    e.preventDefault();
    setErr("");
    if (form.password.length < 8) {
      setErr("Password must be at least 8 characters.");
      return;
    }
    if (form.password !== form.confirmPassword) {
      setErr("Passwords do not match.");
      return;
    }
    if (!form.consent_accepted) {
      setErr("Please accept the privacy policy and non-diagnostic terms.");
      return;
    }
    if (method === "email" && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(form.email.trim())) {
      setErr("Please enter a valid email address.");
      return;
    }
    const phoneDigits = form.phone.replace(/\D/g, "");
    if (method === "phone" && (phoneDigits.length < 7 || phoneDigits.length > 14)) {
      setErr("Please enter a valid mobile number.");
      return;
    }

    setBusy(true);
    try {
      const payload = {
        full_name: form.full_name.trim(),
        email: method === "email" ? form.email.trim().toLowerCase() : null,
        phone_number: method === "phone" ? `${countryCode}${phoneDigits}` : null,
        password: form.password,
        role: form.role,
        preferred_language: lang,
        consent_accepted: true,
        cookie_consent: true,
        health_storage_consent: true,
      };
      const user = await register(payload);
      routeAfterAuth(user);
    } catch (ex) {
      setErr(ex.message || "Registration failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ maxWidth: 460, margin: "1.25rem auto" }} className="card stack" dir={dir}>
      <div>
        <h1 style={{ fontSize: "1.45rem", margin: "0 0 .25rem" }}>{t("register")}</h1>
        <p style={{ margin: 0, fontSize: ".86rem", color: "var(--muted)" }}>
          {method === null
            ? "Choose one simple way to create your free Arogya AI account."
            : method === "email"
              ? "Register with your email address — no phone number needed."
              : "Register with your mobile number — no email needed."}
        </p>
      </div>

      {/* Step 1: 3 clear separate choices */}
      {method === null && (
        <div className="stack" style={{ gap: ".7rem" }}>
          <button type="button" className="btn btn-primary" style={{ width: "100%" }} onClick={() => { setErr(""); setMethod("email"); }}>
            <Mail size={18} aria-hidden="true" /> Continue with Email
          </button>
          <button type="button" className="btn btn-secondary" style={{ width: "100%" }} onClick={() => { setErr(""); setMethod("phone"); }}>
            <Phone size={18} aria-hidden="true" /> Continue with Mobile
          </button>
          <div style={{ textAlign: "center", fontSize: ".76rem", color: "var(--muted)" }}>or</div>
          <GoogleSignInButton
            label="Continue with Google"
            onSuccess={(u) => routeAfterAuth(u)}
            onError={(m) => setErr(m)}
          />
          {err && <div className="alert alert-error">{err}</div>}
        </div>
      )}

      {/* Step 2: Only fields for the chosen method */}
      {method !== null && (
        <form onSubmit={onSubmit} className="stack" style={{ gap: ".75rem" }}>
          <button type="button" className="msg-action-btn" style={{ width: "fit-content", paddingLeft: 0 }} onClick={() => { setErr(""); setMethod(null); }}>
            <ArrowLeft size={14} aria-hidden="true" /> Choose another method
          </button>

          <div>
            <label className="label" htmlFor="reg-name">Full Name</label>
            <input id="reg-name" className="input" required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} placeholder="Your full name" />
          </div>

          {method === "email" ? (
            <div>
              <label className="label" htmlFor="reg-email">Email Address</label>
              <input id="reg-email" className="input" type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} placeholder="you@example.com" />
            </div>
          ) : (
            <div>
              <label className="label" htmlFor="reg-phone">Mobile Number</label>
              <div className="row" style={{ flexWrap: "nowrap", gap: ".45rem" }}>
                <select className="select" style={{ width: 108, flex: "none" }} aria-label="Country code" value={countryCode} onChange={(e) => setCountryCode(e.target.value)}>
                  {COUNTRY_CODES.map(([code, lbl]) => <option key={code} value={code}>{lbl}</option>)}
                </select>
                <input id="reg-phone" className="input" type="tel" required value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} placeholder="9876543210" />
              </div>
              <div style={{ fontSize: ".73rem", color: "var(--muted)", marginTop: 4 }}>
                Note: Live SMS OTP verification activates when SMS_PROVIDER is configured on the server.
              </div>
            </div>
          )}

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
                style={{ position: "absolute", right: 10, top: "50%", transform: "translateY(-50%)", border: 0, background: "transparent", cursor: "pointer", color: "var(--muted)" }}
              >
                {showPw ? <EyeOff size={18} aria-hidden="true" /> : <Eye size={18} aria-hidden="true" />}
              </button>
            </div>
            {form.password && (
              <div>
                <div className="pw-meter"><div className="pw-meter-bar" style={{ width: `${strength.pct}%`, background: strength.color }} /></div>
                <div style={{ fontSize: ".72rem", color: strength.color, fontWeight: 600 }}>Strength: {strength.label}</div>
              </div>
            )}
          </div>

          <div>
            <label className="label" htmlFor="reg-cpw">Confirm Password</label>
            <div style={{ position: "relative" }}>
              <input
                id="reg-cpw"
                className="input"
                type={showConfirm ? "text" : "password"}
                minLength={8}
                required
                style={{ paddingRight: 44 }}
                value={form.confirmPassword}
                onChange={(e) => setForm({ ...form, confirmPassword: e.target.value })}
              />
              <button
                type="button"
                onClick={() => setShowConfirm((v) => !v)}
                aria-label={showConfirm ? "Hide confirm password" : "Show confirm password"}
                style={{ position: "absolute", right: 10, top: "50%", transform: "translateY(-50%)", border: 0, background: "transparent", cursor: "pointer", color: "var(--muted)" }}
              >
                {showConfirm ? <EyeOff size={18} aria-hidden="true" /> : <Eye size={18} aria-hidden="true" />}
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

          <label className="row" style={{ alignItems: "flex-start", fontSize: ".79rem", color: "var(--muted)", flexWrap: "nowrap" }}>
            <input type="checkbox" required checked={form.consent_accepted} onChange={(e) => setForm({ ...form, consent_accepted: e.target.checked })} style={{ marginTop: 3 }} />
            <span>
              I agree to the <Link to="/privacy">Privacy Policy</Link> and understand Arogya AI provides educational awareness only — not a diagnosis.
            </span>
          </label>

          {err && <div className="alert alert-error">{err}</div>}
          <button className="btn btn-primary" disabled={busy} type="submit">
            {busy ? "Creating Account…" : "Create Free Account"}
          </button>
        </form>
      )}

      <div style={{ fontSize: ".84rem", textAlign: "center", borderTop: "1px solid var(--border)", paddingTop: ".75rem" }}>
        Already have an account? <Link to="/login">{t("login")}</Link>
      </div>
    </div>
  );
}
