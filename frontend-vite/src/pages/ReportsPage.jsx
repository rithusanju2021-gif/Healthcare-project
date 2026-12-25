import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Download, Upload } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { API_URL, apiRequest } from "../services/api";

export function ReportsPage() {
  const { user } = useAuth();
  const [reports, setReports] = useState([]);
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const load = () => {
    if (!user) return;
    apiRequest("/api/reports/mine").then((r) => setReports(r.reports || [])).catch(() => undefined);
  };
  useEffect(load, [user]);

  const upload = async (e) => {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setErr("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      await apiRequest("/api/reports/upload", { method: "POST", body: fd });
      setFile(null);
      load();
    } catch (ex) {
      setErr(ex.message);
    } finally {
      setBusy(false);
    }
  };

  const openSigned = async (id) => {
    const r = await apiRequest(`/api/reports/${id}/signed-url`);
    const url = r.signed_url.startsWith("http") ? r.signed_url : `${API_URL}${r.signed_url}`;
    window.open(url, "_blank", "noopener,noreferrer");
  };

  return (
    <div className="stack-lg" style={{ maxWidth: 820, marginInline: "auto" }}>
      <section className="card stack">
        <h1 style={{ fontSize: "1.45rem", margin: 0 }}>Medical Report Analyzer</h1>
        <p style={{ margin: 0, fontSize: ".88rem", color: "var(--muted)" }}>Upload PDF, PNG, or JPEG reports privately (signed URLs only). Values outside the printed reference range are highlighted for discussion with your doctor.</p>
        {!user ? (
          <div className="alert alert-warn">Please <Link to="/login"><strong>sign in</strong></Link> to upload and view private reports.</div>
        ) : (
          <form onSubmit={upload} className="row">
            <input type="file" accept=".pdf,.png,.jpg,.jpeg" onChange={(e) => setFile(e.target.files?.[0] || null)} />
            <button type="submit" className="btn btn-primary" disabled={!file || busy}><Upload size={16} aria-hidden="true" /> {busy ? "Analyzing…" : "Upload & Analyze"}</button>
          </form>
        )}
        {err && <div className="alert alert-error">{err}</div>}
      </section>

      {reports.map((r) => (
        <article key={r.id} className="card stack">
          <div className="between">
            <div>
              <strong>{r.filename}</strong>
              <div style={{ fontSize: ".78rem", color: "var(--muted)" }}>Parser: {r.ocr_engine} {r.report_date ? `· ${r.report_date}` : ""}</div>
            </div>
            <button className="btn btn-secondary btn-sm" onClick={() => openSigned(r.id)}><Download size={14} aria-hidden="true" /> Signed Download</button>
          </div>
          <div className="alert">{r.explanation}</div>
          {r.extracted_tests?.length > 0 && (
            <div className="table-wrap">
              <table className="data-table">
                <thead><tr><th>Test</th><th>Value</th><th>Ref Range</th><th>Status</th></tr></thead>
                <tbody>
                  {r.extracted_tests.map((t, i) => (
                    <tr key={i}>
                      <td>{t.test_name}</td>
                      <td>{t.value} {t.unit}</td>
                      <td>{t.reference_range}</td>
                      <td><span className={`badge ${t.status === "within_range" ? "badge-green" : "badge-red"}`}>{t.status}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </article>
      ))}
    </div>
  );
}
