import { useState } from "react";
import { Link } from "react-router-dom";
import { Eye, EyeOff } from "lucide-react";
import { useLanguage } from "../context/LanguageContext";
import { apiRequest } from "../services/api";

export function ForgotPasswordPage() {
  const { dir } = useLanguage();
  const [step, setStep] = useState("request"); // request | reset | done
  const [identifier, setIdentifier] = useState("");
  const [token, setToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const sendRequest = async (e) => {
    e.preventDefault();
    setErr("");
    setMsg("");
    setBusy(true);
    try {
      const res = await apiRequest("/api/auth/forgot-password", {
        method: "POST",
        body: JSON.stringify({ identifier: identifier.trim() }),
      });
      setMsg(res.message);
      setStep("reset");
    } catch (ex) {
      setErr(ex.message);
    } finally {
      setBusy(false);
    }
  };

  const submitReset = async (e) => {
    e.preventDefault();
    setErr("");
    setMsg("");
    if (newPassword.length < 8) {
      setErr("New password must be at least 8 characters.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setErr("Passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      const res = await apiRequest("/api/auth/reset-password", {
        method: "POST",
        body: JSON.stringify({ token: token.trim(), new_password: newPassword }),
      });
      setMsg(res.message);
      setStep("done");
    } catch (ex) {
      setErr(ex.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ maxWidth: 440, margin: "1.25rem auto" }} className="card stack" dir={dir}>
      <div>
        <h1 style={{ fontSize: "1.4rem", margin: "0 0 .25rem" }}>Reset Your Password</h1>
        <p style={{ margin: 0, fontSize: ".83rem", color: "var(--muted)" }}>
          {step === "request" && "Step 1: Enter your registered email or mobile number."}
          {step === "reset" && "Step 2: Enter the reset token and choose a new password."}
          {step === "done" && "Password reset complete. Previous sessions were signed out."}
        </p>
      </div>

      {step === "request" && (
        <form onSubmit={sendRequest} className="stack">
          <div>
            <label className="label" htmlFor="fp-id">Registered Email or Mobile Number</label>
            <input id="fp-id" className="input" required value={identifier} onChange={(e) => setIdentifier(e.target.value)} placeholder="name@example.com or 9876543210" />
          </div>
          <button className="btn btn-primary" disabled={busy} type="submit">{busy ? "Requesting…" : "Request Password Reset"}</button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => setStep("reset")}>Already have a reset token?</button>
        </form>
      )}

      {step === "reset" && (
        <form onSubmit={submitReset} className="stack">
          <div>
            <label className="label" htmlFor="fp-tok">Expiring Reset Token</label>
            <input id="fp-tok" className="input" required value={token} onChange={(e) => setToken(e.target.value)} />
          </div>
          <div>
            <label className="label" htmlFor="fp-pw">New Password (min 8 chars)</label>
            <div style={{ position: "relative" }}>
              <input id="fp-pw" className="input" type={showPw ? "text" : "password"} minLength={8} required style={{ paddingRight: 44 }} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} />
              <button type="button" onClick={() => setShowPw((v) => !v)} aria-label="Toggle password" style={{ position: "absolute", right: 10, top: "50%", transform: "translateY(-50%)", border: 0, background: "transparent", cursor: "pointer", color: "var(--muted)" }}>
                {showPw ? <EyeOff size={18} aria-hidden="true" /> : <Eye size={18} aria-hidden="true" />}
              </button>
            </div>
          </div>
          <div>
            <label className="label" htmlFor="fp-cpw">Confirm New Password</label>
            <input id="fp-cpw" className="input" type="password" minLength={8} required value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} />
          </div>
          <button className="btn btn-primary" disabled={busy} type="submit">{busy ? "Updating…" : "Set New Password"}</button>
        </form>
      )}

      {err && <div className="alert alert-error">{err}</div>}
      {msg && <div className="alert alert-success">{msg}</div>}
      <div style={{ fontSize: ".83rem", textAlign: "center" }}>
        <Link to="/login">← Back to Login</Link>
      </div>
    </div>
  );
}
