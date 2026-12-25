"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { CheckCircle2 } from "lucide-react";
import { apiFetch, getToken } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";

interface Specialty { id: number; slug: string; name: string; }
interface Hosp { id: number; name: string; city: string; facility_type: string; }
interface Doc { id: number; full_name: string; specialty: string; qualifications: string; consultation_fee: number | null; hospitals: { id: number; name: string }[]; }
interface Slot { id: number; starts_at: string; hospital_id: number; }
interface Appt { id: number; booking_ref: string; status: string; starts_at: string | null; hospital: { name: string } | null; doctor: { full_name: string } | null; }

const STEPS = ["Specialty", "Hospital", "Doctor", "Date & Time", "Confirm"];

export default function AppointmentsPage() {
  const { formatDateTime } = useLanguage();
  const [step, setStep] = useState(1);
  const [specialties, setSpecialties] = useState<Specialty[]>([]);
  const [hospitals, setHospitals] = useState<Hosp[]>([]);
  const [doctors, setDoctors] = useState<Doc[]>([]);
  const [slots, setSlots] = useState<Slot[]>([]);
  const [myAppts, setMyAppts] = useState<Appt[]>([]);

  const [pickedSpec, setPickedSpec] = useState<Specialty | null>(null);
  const [pickedHosp, setPickedHosp] = useState<Hosp | null>(null);
  const [pickedDoc, setPickedDoc] = useState<Doc | null>(null);
  const [pickedSlot, setPickedSlot] = useState<Slot | null>(null);
  const [reason, setReason] = useState("");
  const [confirmed, setConfirmed] = useState<Appt | null>(null);
  const [err, setErr] = useState("");

  const loadMine = () => {
    if (!getToken()) return;
    apiFetch<{ appointments: Appt[] }>("/api/appointments/mine").then((r) => setMyAppts(r.appointments || [])).catch(() => undefined);
  };

  useEffect(() => {
    apiFetch<{ specialties: Specialty[] }>("/api/specialties").then((r) => setSpecialties(r.specialties || [])).catch(() => undefined);
    apiFetch<{ hospitals: Hosp[] }>("/api/hospitals/verified").then((r) => setHospitals(r.hospitals || [])).catch(() => undefined);
    apiFetch<{ doctors: Doc[] }>("/api/doctors").then((r) => setDoctors(r.doctors || [])).catch(() => undefined);
    loadMine();
  }, []);

  const chooseDoctor = async (d: Doc) => {
    setPickedDoc(d);
    const qs = `doctor_id=${d.id}${pickedHosp ? `&hospital_id=${pickedHosp.id}` : ""}`;
    const r = await apiFetch<{ slots: Slot[] }>(`/api/availability/slots?${qs}`);
    setSlots(r.slots || []);
    setStep(4);
  };

  const submitBooking = async () => {
    if (!pickedSlot) return;
    setErr("");
    try {
      const r = await apiFetch<{ appointment: Appt }>("/api/appointments", {
        method: "POST",
        body: JSON.stringify({ slot_id: pickedSlot.id, reason_for_visit: reason }),
      });
      setConfirmed(r.appointment);
      loadMine();
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Could not complete booking.");
    }
  };

  const cancel = async (id: number) => {
    await apiFetch(`/api/appointments/${id}/cancel`, { method: "POST" });
    loadMine();
  };

  const filteredDocs = doctors.filter((d) => {
    const okSpec = !pickedSpec || d.specialty.toLowerCase().includes(pickedSpec.name.toLowerCase().split(" ")[0]);
    const okHosp = !pickedHosp || d.hospitals.some((h) => h.id === pickedHosp.id);
    return okSpec && okHosp;
  });

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="card space-y-4">
        <h1 className="text-xl font-bold text-slate-900">Book an Appointment</h1>
        {/* 5-step progress indicator */}
        <ol className="grid grid-cols-5 gap-1.5 text-center text-[11px] font-semibold">
          {STEPS.map((label, idx) => {
            const n = idx + 1;
            const active = step === n && !confirmed;
            const done = step > n || Boolean(confirmed);
            return (
              <li key={label} className={`rounded-xl py-2 px-1 border ${active ? "bg-sky-700 text-white border-sky-700" : done ? "bg-emerald-50 text-emerald-800 border-emerald-200" : "bg-slate-50 text-slate-500 border-slate-200"}`}>
                <span className="block">{n}. {label}</span>
              </li>
            );
          })}
        </ol>

        {!getToken() && (
          <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-xl p-3">
            Please <Link href="/auth" className="underline font-semibold">sign in</Link> before confirming a booking.
          </p>
        )}
        {err && <p className="text-xs text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">{err}</p>}

        {confirmed ? (
          <div className="rounded-2xl bg-emerald-50 border border-emerald-200 p-5 space-y-2 text-sm">
            <div className="flex items-center gap-2 font-bold text-emerald-800">
              <CheckCircle2 className="w-5 h-5" aria-hidden="true" /> Appointment Request Submitted
            </div>
            <p>Reference: <strong className="font-mono">{confirmed.booking_ref}</strong></p>
            <p>Status: <strong className="uppercase">{confirmed.status}</strong> (waiting for hospital confirmation)</p>
            <button onClick={() => { setConfirmed(null); setStep(1); setPickedSlot(null); }} className="btn-secondary !py-1.5 text-xs mt-2">Book Another</button>
          </div>
        ) : step === 1 ? (
          <div className="space-y-3">
            <h2 className="font-semibold text-sm">Step 1: Select specialty</h2>
            <div className="grid sm:grid-cols-2 gap-2">
              {specialties.map((s) => (
                <button key={s.id} onClick={() => { setPickedSpec(s); setStep(2); }} className="btn-secondary justify-start text-left min-h-[44px]">
                  {s.name}
                </button>
              ))}
            </div>
          </div>
        ) : step === 2 ? (
          <div className="space-y-3">
            <h2 className="font-semibold text-sm">Step 2: Select hospital</h2>
            {hospitals.length === 0 ? (
              <div className="text-sm text-slate-500 space-y-2">
                <p>No verified portal hospitals onboarded yet. You can still continue to view all verified doctors or check <Link href="/hospitals" className="text-sky-700 underline">nearby real hospitals</Link>.</p>
                <button onClick={() => { setPickedHosp(null); setStep(3); }} className="btn-primary text-xs">Skip to Doctors</button>
              </div>
            ) : (
              <div className="space-y-2">
                {hospitals.map((h) => (
                  <button key={h.id} onClick={() => { setPickedHosp(h); setStep(3); }} className="w-full text-left btn-secondary justify-between min-h-[44px]">
                    <span>{h.name} ({h.city})</span>
                    <span className="text-xs capitalize text-slate-500">{h.facility_type}</span>
                  </button>
                ))}
              </div>
            )}
            <button onClick={() => setStep(1)} className="text-xs text-slate-500 underline">← Back</button>
          </div>
        ) : step === 3 ? (
          <div className="space-y-3">
            <h2 className="font-semibold text-sm">Step 3: Select doctor</h2>
            {filteredDocs.length === 0 ? (
              <p className="text-sm text-slate-500">No verified doctors match this filter yet.</p>
            ) : (
              <div className="space-y-2">
                {filteredDocs.map((d) => (
                  <button key={d.id} onClick={() => chooseDoctor(d)} className="w-full text-left p-3 border border-slate-200 hover:border-sky-400 rounded-xl">
                    <div className="font-semibold text-sm">{d.full_name}</div>
                    <div className="text-xs text-slate-600">{d.specialty} · {d.qualifications} {d.consultation_fee !== null ? `· ₹${d.consultation_fee}` : ""}</div>
                  </button>
                ))}
              </div>
            )}
            <button onClick={() => setStep(2)} className="text-xs text-slate-500 underline">← Back</button>
          </div>
        ) : step === 4 ? (
          <div className="space-y-3">
            <h2 className="font-semibold text-sm">Step 4: Select date and time</h2>
            {slots.length === 0 ? (
              <p className="text-sm text-slate-500">No open slots currently available for {pickedDoc?.full_name}.</p>
            ) : (
              <div className="flex flex-wrap gap-2">
                {slots.map((sl) => (
                  <button key={sl.id} onClick={() => { setPickedSlot(sl); setStep(5); }} className="btn-secondary min-h-[44px] text-xs">
                    {formatDateTime(sl.starts_at)}
                  </button>
                ))}
              </div>
            )}
            <button onClick={() => setStep(3)} className="text-xs text-slate-500 underline">← Back</button>
          </div>
        ) : (
          <div className="space-y-3">
            <h2 className="font-semibold text-sm">Step 5: Confirm details</h2>
            <div className="bg-slate-50 border border-slate-200 rounded-xl p-3 text-sm space-y-1">
              <div><strong>Specialty:</strong> {pickedSpec?.name || "—"}</div>
              <div><strong>Hospital:</strong> {pickedHosp?.name || "Affiliated hospital"}</div>
              <div><strong>Doctor:</strong> {pickedDoc?.full_name}</div>
              <div><strong>Time:</strong> {formatDateTime(pickedSlot?.starts_at)}</div>
            </div>
            <input className="input-field" placeholder="Short reason for visit (optional)" value={reason} onChange={(e) => setReason(e.target.value)} />
            <div className="flex gap-2">
              <button onClick={() => setStep(4)} className="btn-secondary">← Back</button>
              <button onClick={submitBooking} className="btn-primary flex-1">Submit Appointment Request</button>
            </div>
          </div>
        )}
      </div>

      {getToken() && myAppts.length > 0 && (
        <section className="card space-y-3">
          <h2 className="font-semibold text-sm">My Bookings</h2>
          <div className="space-y-2">
            {myAppts.map((a) => (
              <div key={a.id} className="flex items-center justify-between gap-2 p-3 rounded-xl border border-slate-200 text-xs">
                <div>
                  <strong className="font-mono">{a.booking_ref}</strong> · {a.doctor?.full_name} · {formatDateTime(a.starts_at)}
                  <span className="ml-2 px-2 py-0.5 rounded-full bg-slate-100 font-semibold">{a.status}</span>
                </div>
                {(a.status === "pending" || a.status === "confirmed") && (
                  <button onClick={() => cancel(a.id)} className="text-red-600 underline">Cancel</button>
                )}
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
