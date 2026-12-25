import { useEffect, useState } from "react";
import { apiRequest } from "../services/api";

export function DoctorDashboardPage() {
  const [doc, setDoc] = useState(null);
  const [specs, setSpecs] = useState([]);
  const [appts, setAppts] = useState([]);
  const [form, setForm] = useState({ full_name: "", qualifications: "", specialty_id: "", consultation_fee: "" });
  const [msg, setMsg] = useState("");

  const load = async () => {
    const sp = await apiRequest("/api/specialties");
    setSpecs(sp.specialties || []);
    const d = await apiRequest("/api/doctors/portal/me");
    setDoc(d.doctor);
    setForm({
      full_name: d.doctor.full_name || "",
      qualifications: d.doctor.qualifications || "",
      specialty_id: d.doctor.specialty_id ? String(d.doctor.specialty_id) : "",
      consultation_fee: d.doctor.consultation_fee !== null && d.doctor.consultation_fee !== undefined ? String(d.doctor.consultation_fee) : "",
    });
    const a = await apiRequest("/api/doctors/portal/appointments");
    setAppts(a.appointments || []);
  };
  useEffect(() => { load().catch(() => undefined); }, []);

  const save = async () => {
    await apiRequest("/api/doctors/portal/me", {
      method: "PUT",
      body: JSON.stringify({
        full_name: form.full_name,
        qualifications: form.qualifications,
        specialty_id: form.specialty_id ? Number(form.specialty_id) : null,
        consultation_fee: form.consultation_fee ? Number(form.consultation_fee) : null,
      }),
    });
    setMsg("Doctor profile saved.");
    load();
  };

  const reqVerify = async () => {
    await apiRequest("/api/doctors/portal/verification-request", { method: "POST" });
    setMsg("Verification request submitted.");
  };

  return (
    <div className="stack-lg">
      <div className="card stack">
        <div className="between">
          <h1 style={{ fontSize: "1.4rem", margin: 0 }}>Doctor Dashboard</h1>
          <span className="badge badge-amber">Verification: {doc?.verification_status || "pending"}</span>
        </div>
        {msg && <div className="alert alert-success">{msg}</div>}
        <div className="grid-2">
          <input className="input" placeholder="Full Name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          <input className="input" placeholder="Qualifications (e.g. MBBS, MD)" value={form.qualifications} onChange={(e) => setForm({ ...form, qualifications: e.target.value })} />
          <select className="select" value={form.specialty_id} onChange={(e) => setForm({ ...form, specialty_id: e.target.value })}>
            <option value="">Select Specialty</option>
            {specs.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          <input className="input" type="number" placeholder="Fee (₹)" value={form.consultation_fee} onChange={(e) => setForm({ ...form, consultation_fee: e.target.value })} />
        </div>
        <div className="row">
          <button className="btn btn-primary" onClick={save}>Save Profile</button>
          <button className="btn btn-secondary" onClick={reqVerify}>Request Verification</button>
        </div>
      </div>

      <div className="card stack">
        <h2 style={{ fontSize: "1.1rem", margin: 0 }}>Assigned Appointments</h2>
        {appts.length === 0 ? <p style={{ margin: 0, color: "var(--muted)" }}>No appointments assigned yet.</p> : appts.map((a) => (
          <div key={a.id} className="between" style={{ border: "1px solid var(--border)", borderRadius: 12, padding: ".7rem" }}>
            <span><code>{a.booking_ref}</code> — {a.reason_for_visit || "General consultation"}</span>
            <span className="badge">{a.status}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
