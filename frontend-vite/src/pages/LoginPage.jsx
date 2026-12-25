import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Eye, EyeOff, ShieldCheck } from "lucide-react";
import { GoogleSignInButton } from "../components/GoogleSignInButton";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";

export function LoginPage() {
  const { login, continueAsGuest } = useAuth();
  const { t, dir } = useLanguage();
  const nav = useNavigate();

  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [rememberMe, setRememberMe] = useState(true);
  const [showPw, setShowPw] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const routeAfterAuth = (user) => {
    if (user.role === "hospital") nav("/hospital");
    else if (user.role === "doctor") nav("/doctor");
    else if (user.role === "super_admin") nav("/admin");
    else nav("/dashboard");
  };

  const onSubmit = async (e) => {
    e.preventDefault();
    setErr("");
    setBusy(true);
    try {
      const user = await login(identifier.trim(), password, rememberMe);
      routeAfterAuth(user);
    } catch (ex) {
      setErr(ex.message || "Invalid email/mobile number or password.");
    } finally {
      setBusy(false);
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
    <div style={{ maxWidth: 440, margin: "1.25rem auto" }} className="card stack" dir={dir}>
      <div>
        <h1 style={{ fontSize: "1.45rem", margin: "0 0 .25rem" }}>{t("login")}</h1>
        <p style={{ fontSize: ".86rem", color: "var(--muted)", margin: 0 }}>
          Sign in with your registered email or mobile number and password.
        </p>
      </div>

      {/* Password-First Login */}
      <form onSubmit={onSubmit} className="stack" style={{ gap: ".8rem" }}>
        <div>
          <label className="label" htmlFor="login-id">Email or Mobile Number</label>
          <input
            id="login-id"
            className="input"
            value={identifier}
            onChange={(e) => setIdentifier(e.target.value)}
            placeholder="name@example.com or +919876543210"
            autoComplete="username"
            required
          />
        </div>

        <div>
          <div className="between" style={{ marginBottom: ".25rem" }}>
            <label className="label" htmlFor="login-pw" style={{ marginBottom: 0 }}>Password</label>
            <Link to="/forgot-password" style={{ fontSize: ".79rem" }}>Forgot password?</Link>
          </div>
          <div style={{ position: "relative" }}>
            <input
              id="login-pw"
              className="input"
              type={showPw ? "text" : "password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
              style={{ paddingRight: 44 }}
              required
            />
            <button
              type="button"
              onClick={() => setShowPw((v) => !v)}
              aria-label={showPw ? "Hide password" : "Show password"}
              style={{ position: "absolute", right: 10, top: "50%", transform: "translateY(-50%)", border: 0, background: "transparent", cursor: "pointer", color: "var(--muted)", padding: 4 }}
            >
              {showPw ? <EyeOff size={18} aria-hidden="true" /> : <Eye size={18} aria-hidden="true" />}
            </button>
          </div>
        </div>

        <label className="row" style={{ fontSize: ".82rem", color: "var(--text-soft)" }}>
          <input type="checkbox" checked={rememberMe} onChange={(e) => setRememberMe(e.target.checked)} />
          <span>Remember me (stay signed in for 30 days)</span>
        </label>

        {err && <div className="alert alert-error">{err}</div>}
        <button className="btn btn-primary" disabled={busy} type="submit">
          {busy ? "Signing in…" : t("login")}
        </button>
      </form>

      <div style={{ textAlign: "center", fontSize: ".76rem", color: "var(--muted)" }}>or</div>

      <GoogleSignInButton
        label="Continue with Google"
        onSuccess={(u) => routeAfterAuth(u)}
        onError={(m) => setErr(m)}
      />

      <div className="stack" style={{ gap: ".5rem", borderTop: "1px solid var(--border)", paddingTop: ".85rem" }}>
        <button type="button" className="btn btn-secondary" onClick={handleGuest}>
          {t("guestContinue")}
        </button>
        <div className="between" style={{ fontSize: ".83rem" }}>
          <Link to="/register">Register new account</Link>
          <Link to="/admin/login" style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
            <ShieldCheck size={14} aria-hidden="true" /> Admin Login
          </Link>
        </div>
      </div>
    </div>
  );
}
