import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Eye, EyeOff, Mail, Phone, ShieldCheck } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { apiRequest } from "../services/api";

export function LoginPage() {
  const { login, continueAsGuest } = useAuth();
  const { t } = useLanguage();
  const nav = useNavigate();
  const [mode, setMode] = useState("email"); // email | phone
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [err, setErr] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  const onSubmit = async (e) => {
    e.preventDefault();
    setErr("");
    setNotice("");
    setBusy(true);
    try {
      const user = await login(identifier, password);
      if (user.role === "hospital") nav("/hospital");
      else if (user.role === "doctor") nav("/doctor");
      else if (user.role === "super_admin") nav("/admin");
      else nav("/dashboard");
    } catch (ex) {
      setErr(ex.message || "Login failed.");
    } finally {
      setBusy(false);
    }
  };

  const requestOtp = async () => {
    setErr("");
    setNotice("");
    if (!identifier.trim()) {
      setErr(`Enter your ${mode === "email" ? "email address" : "mobile number"} first.`);
      return;
    }
    try {
      await apiRequest("/api/auth/otp/request", {
        method: "POST",
        body: JSON.stringify({ contact_type: mode, value: identifier.trim() }),
      });
      setNotice("OTP sent.");
    } catch (ex) {
      setErr(ex.message);
    }
  };

  const handleGuest = async () => {
    setErr("");
    try {
      await continueAsGuest();
      nav("/chat");
    } catch (ex) {
      setErr(ex.message || "Unable to start guest session right now.");
    }
  };

  return (
    <div style={{ maxWidth: 440, margin: "1rem auto" }} className="card stack">
      <div>
        <h1 style={{ fontSize: "1.45rem", margin: "0 0 .25rem" }}>{t("login")}</h1>
        <p style={{ fontSize: ".86rem", color: "var(--muted)", margin: 0 }}>
          Continue with your email or mobile number.
        </p>
      </div>

      <div className="row" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: ".45rem" }}>
        <button
          type="button"
          className={`btn btn-sm ${mode === "email" ? "btn-primary" : "btn-secondary"}`}
          onClick={() => { setMode("email"); setErr(""); setNotice(""); }}
        >
          <Mail size={15} aria-hidden="true" /> Email
        </button>
        <button
          type="button"
          className={`btn btn-sm ${mode === "phone" ? "btn-primary" : "btn-secondary"}`}
          onClick={() => { setMode("phone"); setErr(""); setNotice(""); }}
        >
          <Phone size={15} aria-hidden="true" /> Mobile
        </button>
      </div>

      <form onSubmit={onSubmit} className="stack" style={{ gap: ".8rem" }}>
        <div>
          <label className="label" htmlFor="login-id">
            {mode === "email" ? "Email Address" : "Mobile Number (+91 or 10 digits)"}
          </label>
          <input
            id="login-id"
            className="input"
            type={mode === "email" ? "email" : "tel"}
            value={identifier}
            onChange={(e) => setIdentifier(e.target.value)}
            placeholder={mode === "email" ? "name@example.com" : "9876543210"}
            required
          />
        </div>
        <div>
          <div className="between" style={{ marginBottom: ".25rem" }}>
            <label className="label" htmlFor="login-pw" style={{ marginBottom: 0 }}>Password</label>
            <Link to="/forgot-password" style={{ fontSize: ".78rem" }}>Forgot password?</Link>
          </div>
          <div style={{ position: "relative" }}>
            <input
              id="login-pw"
              className="input"
              type={showPw ? "text" : "password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              style={{ paddingRight: 44 }}
              required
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
        {err && <div className="alert alert-error">{err}</div>}
        {notice && <div className="alert alert-success">{notice}</div>}
        <button className="btn btn-primary" disabled={busy} type="submit">
          {busy ? "Signing in…" : t("login")}
        </button>
        <button type="button" className="btn btn-secondary btn-sm" onClick={requestOtp}>
          Continue with OTP ({mode === "email" ? "Email" : "SMS"})
        </button>
      </form>

      <div className="stack" style={{ gap: ".5rem", borderTop: "1px solid var(--border)", paddingTop: ".85rem" }}>
        <button type="button" className="btn btn-secondary" onClick={handleGuest}>
          {t("guestContinue")}
        </button>
        <div className="between" style={{ fontSize: ".83rem" }}>
          <Link to="/register">Create free account</Link>
          <Link to="/admin/login" style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
            <ShieldCheck size={14} aria-hidden="true" /> Admin Login
          </Link>
        </div>
      </div>
    </div>
  );
}
