import { Link } from "react-router-dom";

export function VerifyPage() {
  return (
    <div style={{ maxWidth: 480, margin: "1rem auto" }} className="card stack">
      <h1 style={{ fontSize: "1.4rem", margin: 0 }}>Email &amp; Mobile Verification</h1>
      <p style={{ fontSize: ".9rem", color: "var(--muted)", margin: 0 }}>
        Live Email OTP and India (+91) SMS OTP are powered by your configured Supabase Auth / SMS provider.
        Never use fake OTP codes in production.
      </p>
      <div className="alert alert-warn">
        Configure <code>VITE_SUPABASE_URL</code> and <code>VITE_SUPABASE_PUBLISHABLE_KEY</code> (plus SMTP/SMS in Supabase Dashboard) to enable live OTP delivery.
      </div>
      <div className="row">
        <Link className="btn btn-primary" to="/login">Back to Sign In</Link>
        <Link className="btn btn-secondary" to="/chat">Continue as Guest</Link>
      </div>
    </div>
  );
}
