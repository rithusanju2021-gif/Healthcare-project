import { useEffect, useState } from "react";
import { apiRequest } from "../services/api";

export function AdminSettingsPage() {
  const [health, setHealth] = useState(null);
  const [langs, setLangs] = useState([]);

  useEffect(() => {
    apiRequest("/api/health").then(setHealth).catch(() => undefined);
    apiRequest("/api/languages").then((r) => setLangs(r.languages || [])).catch(() => undefined);
  }, []);

  return (
    <div className="stack-lg">
      <h1 style={{ fontSize: "1.45rem", margin: 0 }}>Admin Settings &amp; System Readiness</h1>
      {health && (
        <div className="card stack">
          <h2 style={{ fontSize: "1.05rem", margin: 0 }}>Backend Health</h2>
          <div className="grid-2" style={{ fontSize: ".88rem" }}>
            <div><strong>Database:</strong> {health.database} ({health.database_dialect})</div>
            <div><strong>LLM Configured:</strong> {health.llm_configured ? "Yes" : "Local fallback"}</div>
            <div><strong>Supabase Storage:</strong> {health.supabase_storage_configured ? "Configured" : "Local private fallback"}</div>
            <div><strong>ML Classifier:</strong> {health.ml_service?.status}</div>
          </div>
        </div>
      )}
      <div className="card stack">
        <h2 style={{ fontSize: "1.05rem", margin: 0 }}>Configured Languages ({langs.length})</h2>
        <div className="row">{langs.map((l) => <span key={l.code} className="badge badge-blue">{l.native_name} ({l.code})</span>)}</div>
      </div>
    </div>
  );
}
