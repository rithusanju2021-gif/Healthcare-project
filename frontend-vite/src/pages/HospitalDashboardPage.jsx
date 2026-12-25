import { useEffect, useState } from "react";
import { apiRequest } from "../services/api";

export function HospitalDashboardPage() {
  const [hospital, setHospital] = useState(null);
  const [appts, setAppts] = useState([]);
  const [form, setForm] = useState({ name: "", city: "", facility_type: "private", phone: "" });
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const load = async () => {
    try {
      const h = await apiRequest("/api/hospitals/portal/me");
      setHospital(h.hospital);
      setForm({ name: h.hospital.name || "", city: h.hospital.city || "", facility_type: h.hospital.facility_type || "private", phone: h.hospital.phone || "" });
      const a = await apiRequest("/api/appointments/mine");
      setAppts(a.appointments || []);
    } catch (ex) {
      setErr(ex.message);
    }
  };
  useEffect(() => { load(); }, []);

  const save = async () => {
    await apiRequest("/api/hospitals/portal/me", { method: "PUT", body: JSON.stringify(form) });
    setMsg("Hospital profile saved.");
    load();
  };

  const reqVerify = async () => {
    await apiRequest("/api/hospitals/portal/verification-request", { method: "POST" });
    setMsg("Verification request sent to Super Admin.");
  };

  const setStatus = async (id, status) => {
    await apiRequest(`/api/appointments/${id}/status`, { method: "PATCH", body: JSON.stringify({ status }) });
    load();
  };

  return (
    <div className="stack-lg">
      <div className="card stack">
        <div className="between">
          <h1 style={{ fontSize: "1.4rem", margin: 0 }}>Hospital Dashboard</h1>
          <span className="badge badge-amber">Verification: {hospital?.verification_status || "pending"}</span>
        </div>
        {msg && <div className="alert alert-success">{msg}</div>}
        {err && <div className="alert alert-error">{err}</div>}
        <div className="grid-2">
          <input className="input" placeholder="Hospital Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <input className="input" placeholder="City" value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} />
          <select className="select" value={form.facility_type} onChange={(e) => setForm({ ...form, facility_type: e.target.value })}>
            <option value="private">Private</option>
            <option value="government">Government</option>
          </select>
          <input className="input" placeholder="Contact Phone" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
        </div>
        <div className="row">
          <button className="btn btn-primary" onClick={save}>Save Profile</button>
          <button className="btn btn-secondary" onClick={reqVerify}>Request Verification</button>
        </div>
      </div>

      <div className="card stack">
        <h2 style={{ fontSize: "1.1rem", margin: 0 }}>Appointment Requests</h2>
        {appts.length === 0 ? <p style={{ margin: 0, color: "var(--muted)" }}>No appointment requests yet.</p> : appts.map((a) => (
          <div key={a.id} className="between" style={{ border: "1px solid var(--border)", borderRadius: 12, padding: ".7rem" }}>
            <div><code>{a.booking_ref}</code> — {a.reason_for_visit || "General visit"} <span className="badge">{a.status}</span></div>
            <div className="row">
              <button className="btn btn-primary btn-sm" onClick={() => setStatus(a.id, "confirmed")}>Approve</button>
              <button className="btn btn-secondary btn-sm" onClick={() => setStatus(a.id, "rejected")}>Reject</button>
              <button className="btn btn-secondary btn-sm" onClick={() => setStatus(a.id, "completed")}>Complete</button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
