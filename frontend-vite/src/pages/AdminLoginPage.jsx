import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Eye, EyeOff, ShieldCheck } from "lucide-react";
import { useAuth } from "../context/AuthContext";

export function AdminLoginPage() {
  const { adminLogin } = useAuth();
  const nav = useNavigate();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const onSubmit = async (e) => {
    e.preventDefault();
    setErr("");
    setBusy(true);
    try {
      await adminLogin(identifier, password);
      nav("/admin");
    } catch (ex) {
      setErr(ex.message || "Administrator login failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ maxWidth: 420, margin: "2rem auto" }} className="card stack">
      <div className="row" style={{ gap: ".6rem" }}>
        <div className="icon-box"><ShieldCheck size={20} aria-hidden="true" /></div>
        <div>
          <h1 style={{ fontSize: "1.3rem", margin: 0 }}>Super Admin Portal</h1>
          <p style={{ margin: 0, fontSize: ".8rem", color: "var(--muted)" }}>Authorized administrators only.</p>
        </div>
      </div>

      <form onSubmit={onSubmit} className="stack" style={{ gap: ".8rem" }}>
        <div>
          <label className="label" htmlFor="adm-id">Admin Email or Mobile</label>
          <input id="adm-id" className="input" required value={identifier} onChange={(e) => setIdentifier(e.target.value)} placeholder="admin@arogya.health" />
        </div>
        <div>
          <label className="label" htmlFor="adm-pw">Password</label>
          <div style={{ position: "relative" }}>
            <input id="adm-pw" className="input" type={showPw ? "text" : "password"} required style={{ paddingRight: 44 }} value={password} onChange={(e) => setPassword(e.target.value)} />
            <button
              type="button"
              onClick={() => setShowPw((v) => !v)}
              aria-label={showPw ? "Hide password" : "Show password"}
              style={{ position: "absolute", right: 10, top: "50%", transform: "translateY(-50%)", border: 0, background: "transparent", cursor: "pointer", color: "var(--muted)" }}
            >
              {showPw ? <EyeOff size={18} aria-hidden="true" /> : <Eye size={18} aria-hidden="true" />}
            </button>
          </div>
        </div>
        {err && <div className="alert alert-error">{err}</div>}
        <button className="btn btn-primary" disabled={busy} type="submit">
          {busy ? "Verifying…" : "Sign In to Admin Portal"}
        </button>
      </form>
      <div style={{ fontSize: ".82rem", textAlign: "center" }}>
        <Link to="/login">← Patient / Partner Login</Link>
      </div>
    </div>
  );
}
