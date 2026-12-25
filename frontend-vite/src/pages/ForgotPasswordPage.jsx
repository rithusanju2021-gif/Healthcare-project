import { useState } from "react";
import { Link } from "react-router-dom";
import { apiRequest } from "../services/api";

export function ForgotPasswordPage() {
  const [tab, setTab] = useState("request"); // request | reset
  const [identifier, setIdentifier] = useState("");
  const [token, setToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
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
    setBusy(true);
    try {
      const res = await apiRequest("/api/auth/reset-password", {
        method: "POST",
        body: JSON.stringify({ token: token.trim(), new_password: newPassword }),
      });
      setMsg(res.message);
    } catch (ex) {
      setErr(ex.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ maxWidth: 440, margin: "1rem auto" }} className="card stack">
      <h1 style={{ fontSize: "1.4rem", margin: 0 }}>Account Recovery</h1>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: ".45rem" }}>
        <button type="button" className={`btn btn-sm ${tab === "request" ? "btn-primary" : "btn-secondary"}`} onClick={() => setTab("request")}>
          Request Reset
        </button>
        <button type="button" className={`btn btn-sm ${tab === "reset" ? "btn-primary" : "btn-secondary"}`} onClick={() => setTab("reset")}>
          Enter Reset Token
        </button>
      </div>

      {tab === "request" ? (
        <form onSubmit={sendRequest} className="stack">
          <div>
            <label className="label" htmlFor="fp-id">Registered Email or Mobile Number</label>
            <input id="fp-id" className="input" required value={identifier} onChange={(e) => setIdentifier(e.target.value)} placeholder="name@example.com or 9876543210" />
          </div>
          <button className="btn btn-primary" disabled={busy} type="submit">{busy ? "Sending…" : "Send Reset Instructions"}</button>
        </form>
      ) : (
        <form onSubmit={submitReset} className="stack">
          <div>
            <label className="label" htmlFor="fp-tok">Reset Token</label>
            <input id="fp-tok" className="input" required value={token} onChange={(e) => setToken(e.target.value)} />
          </div>
          <div>
            <label className="label" htmlFor="fp-pw">New Password (min 8 chars)</label>
            <input id="fp-pw" className="input" type="password" minLength={8} required value={newPassword} onChange={(e) => setNewPassword(e.target.value)} />
          </div>
          <button className="btn btn-primary" disabled={busy} type="submit">{busy ? "Updating…" : "Update Password"}</button>
        </form>
      )}

      {err && <div className="alert alert-error">{err}</div>}
      {msg && <div className="alert alert-success">{msg}</div>}
      <div style={{ fontSize: ".83rem", textAlign: "center" }}><Link to="/login">← Back to Login</Link></div>
    </div>
  );
}
