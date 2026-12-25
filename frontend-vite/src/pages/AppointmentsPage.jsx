import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2 } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { apiRequest } from "../services/api";
import { formatDateTime } from "../utils/format";

const STEPS = ["Specialty", "Hospital", "Doctor", "Date & Time", "Confirm"];

export function AppointmentsPage() {
  const { user } = useAuth();
  const { speechCode } = useLanguage();
  const [step, setStep] = useState(1);
  const [specialties, setSpecialties] = useState([]);
  const [hospitals, setHospitals] = useState([]);
  const [doctors, setDoctors] = useState([]);
  const [slots, setSlots] = useState([]);
  const [myAppts, setMyAppts] = useState([]);
  const [picked, setPicked] = useState({ spec: null, hosp: null, doc: null, slot: null, reason: "" });
  const [done, setDone] = useState(null);
  const [err, setErr] = useState("");

  const loadMine = () => {
    if (user) apiRequest("/api/appointments/mine").then((r) => setMyAppts(r.appointments || [])).catch(() => undefined);
  };

  useEffect(() => {
    apiRequest("/api/specialties").then((r) => setSpecialties(r.specialties || [])).catch(() => undefined);
    apiRequest("/api/hospitals/verified").then((r) => setHospitals(r.hospitals || [])).catch(() => undefined);
    apiRequest("/api/doctors").then((r) => setDoctors(r.doctors || [])).catch(() => undefined);
    loadMine();
  }, [user]);

  const chooseDoc = async (doc) => {
    setPicked((p) => ({ ...p, doc }));
    const qs = `doctor_id=${doc.id}${picked.hosp ? `&hospital_id=${picked.hosp.id}` : ""}`;
    const r = await apiRequest(`/api/availability/slots?${qs}`);
    setSlots(r.slots || []);
    setStep(4);
  };

  const submit = async () => {
    setErr("");
    try {
      const r = await apiRequest("/api/appointments", {
        method: "POST",
        body: JSON.stringify({ slot_id: picked.slot.id, reason_for_visit: picked.reason }),
      });
      setDone(r.appointment);
      loadMine();
    } catch (ex) {
      setErr(ex.message);
    }
  };

  const cancel = async (id) => {
    await apiRequest(`/api/appointments/${id}/cancel`, { method: "POST" });
    loadMine();
  };

  const filteredDocs = doctors.filter((d) => {
    const okSpec = !picked.spec || d.specialty.toLowerCase().includes(picked.spec.name.toLowerCase().split(" ")[0]);
    const okHosp = !picked.hosp || d.hospitals?.some((h) => h.id === picked.hosp.id);
    return okSpec && okHosp;
  });

  return (
    <div className="stack-lg" style={{ maxWidth: 780, marginInline: "auto" }}>
      <section className="card stack">
        <h1 style={{ fontSize: "1.45rem", margin: 0 }}>Book an Appointment</h1>
        <div className="steps-grid">
          {STEPS.map((label, i) => (
            <div key={label} className={`step-pill${step === i + 1 && !done ? " active" : (step > i + 1 || done ? " done" : "")}`}>
              {i + 1}. {label}
            </div>
          ))}
        </div>

        {!user && <div className="alert alert-warn">Please <Link to="/login"><strong>sign in</strong></Link> before confirming a booking.</div>}
        {err && <div className="alert alert-error">{err}</div>}

        {done ? (
          <div className="alert alert-success stack" style={{ gap: ".4rem" }}>
            <div className="row"><CheckCircle2 size={18} aria-hidden="true" /> <strong>Appointment Request Submitted</strong></div>
            <div>Reference: <code>{done.booking_ref}</code> · Status: <strong>{done.status.toUpperCase()}</strong> (pending hospital confirmation)</div>
            <button className="btn btn-secondary btn-sm" style={{ width: "fit-content" }} onClick={() => { setDone(null); setStep(1); }}>Book Another</button>
          </div>
        ) : step === 1 ? (
          <div className="grid-2">{specialties.map((s) => <button key={s.id} className="btn btn-secondary" onClick={() => { setPicked((p) => ({ ...p, spec: s })); setStep(2); }}>{s.name}</button>)}</div>
        ) : step === 2 ? (
          <div className="stack">
            {hospitals.length === 0 ? (
              <>
                <p style={{ margin: 0, color: "var(--muted)", fontSize: ".9rem" }}>No verified portal hospitals onboarded yet.</p>
                <button className="btn btn-primary btn-sm" style={{ width: "fit-content" }} onClick={() => { setPicked((p) => ({ ...p, hosp: null })); setStep(3); }}>Continue to Doctors</button>
              </>
            ) : hospitals.map((h) => (
              <button key={h.id} className="btn btn-secondary between" onClick={() => { setPicked((p) => ({ ...p, hosp: h })); setStep(3); }}>
                <span>{h.name} ({h.city})</span><span className="badge">{h.facility_type}</span>
              </button>
            ))}
            <button className="btn btn-secondary btn-sm" style={{ width: "fit-content" }} onClick={() => setStep(1)}>← Back</button>
          </div>
        ) : step === 3 ? (
          <div className="stack">
            {filteredDocs.length === 0 ? <p style={{ color: "var(--muted)" }}>No verified doctors match this selection yet.</p> : filteredDocs.map((d) => (
              <button key={d.id} className="card card-link" style={{ textAlign: "left", cursor: "pointer" }} onClick={() => chooseDoc(d)}>
                <strong>{d.full_name}</strong>
                <span style={{ fontSize: ".82rem", color: "var(--muted)" }}>{d.specialty} · {d.qualifications}</span>
              </button>
            ))}
            <button className="btn btn-secondary btn-sm" style={{ width: "fit-content" }} onClick={() => setStep(2)}>← Back</button>
          </div>
        ) : step === 4 ? (
          <div className="stack">
            {slots.length === 0 ? <p style={{ color: "var(--muted)" }}>No open slots published yet for {picked.doc?.full_name}.</p> : (
              <div className="row">{slots.map((sl) => <button key={sl.id} className="btn btn-secondary btn-sm" onClick={() => { setPicked((p) => ({ ...p, slot: sl })); setStep(5); }}>{formatDateTime(sl.starts_at, speechCode)}</button>)}</div>
            )}
            <button className="btn btn-secondary btn-sm" style={{ width: "fit-content" }} onClick={() => setStep(3)}>← Back</button>
          </div>
        ) : (
          <div className="stack">
            <div style={{ background: "#F8FAFC", border: "1px solid var(--border)", borderRadius: 12, padding: ".85rem", fontSize: ".9rem" }}>
              <div><strong>Specialty:</strong> {picked.spec?.name}</div>
              <div><strong>Hospital:</strong> {picked.hosp?.name || "Affiliated hospital"}</div>
              <div><strong>Doctor:</strong> {picked.doc?.full_name}</div>
              <div><strong>Time:</strong> {formatDateTime(picked.slot?.starts_at, speechCode)}</div>
            </div>
            <input className="input" placeholder="Short reason for visit (optional)" value={picked.reason} onChange={(e) => setPicked((p) => ({ ...p, reason: e.target.value }))} />
            <div className="row">
              <button className="btn btn-secondary" onClick={() => setStep(4)}>← Back</button>
              <button className="btn btn-primary" style={{ flex: 1 }} onClick={submit}>Submit Appointment Request</button>
            </div>
          </div>
        )}
      </section>

      {user && myAppts.length > 0 && (
        <section className="card stack">
          <h2 style={{ fontSize: "1.1rem", margin: 0 }}>My Bookings</h2>
          {myAppts.map((a) => (
            <div key={a.id} className="between" style={{ border: "1px solid var(--border)", borderRadius: 12, padding: ".65rem .85rem", fontSize: ".84rem" }}>
              <div><code>{a.booking_ref}</code> · {a.doctor?.full_name} · {formatDateTime(a.starts_at, speechCode)} <span className="badge">{a.status}</span></div>
              {["pending", "confirmed"].includes(a.status) && <button className="btn btn-secondary btn-sm" onClick={() => cancel(a.id)}>Cancel</button>}
            </div>
          ))}
        </section>
      )}
    </div>
  );
}
