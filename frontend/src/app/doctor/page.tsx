"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiFetch, getStoredUser } from "@/lib/api";

export default function DoctorPortalPage() {
  const [doc, setDoc] = useState<Record<string, unknown> | null>(null);
  const [specs, setSpecs] = useState<{ id: number; name: string }[]>([]);
  const [appts, setAppts] = useState<{ id: number; booking_ref: string; status: string; reason_for_visit: string; consultation_notes: string }[]>([]);
  const [fullName, setFullName] = useState("");
  const [qual, setQual] = useState("");
  const [specId, setSpecId] = useState<string>("");
  const [fee, setFee] = useState("");
  const [msg, setMsg] = useState("");
  const user = getStoredUser();

  const load = async () => {
    const sp = await apiFetch<{ specialties: { id: number; name: string }[] }>("/api/specialties");
    setSpecs(sp.specialties || []);
    const d = await apiFetch<{ doctor: Record<string, unknown> }>("/api/doctors/portal/me");
    setDoc(d.doctor);
    setFullName(String(d.doctor.full_name || ""));
    setQual(String(d.doctor.qualifications || ""));
    setSpecId(d.doctor.specialty_id ? String(d.doctor.specialty_id) : "");
    setFee(d.doctor.consultation_fee !== null && d.doctor.consultation_fee !== undefined ? String(d.doctor.consultation_fee) : "");
    const a = await apiFetch<{ appointments: { id: number; booking_ref: string; status: string; reason_for_visit: string; consultation_notes: string }[] }>("/api/doctors/portal/appointments");
    setAppts(a.appointments || []);
  };

  useEffect(() => { if (user?.role === "doctor") load().catch(() => undefined); }, [user?.role]);

  const save = async () => {
    await apiFetch("/api/doctors/portal/me", {
      method: "PUT",
      body: JSON.stringify({ full_name: fullName, qualifications: qual, specialty_id: specId ? Number(specId) : null, consultation_fee: fee ? Number(fee) : null }),
    });
    setMsg("Doctor profile updated.");
    load();
  };

  const reqVerify = async () => {
    await apiFetch("/api/doctors/portal/verification-request", { method: "POST" });
    setMsg("Verification request submitted to Super Admin.");
  };

  if (!user || user.role !== "doctor") {
    return <div className="card">Doctor Portal requires a <strong>doctor</strong> account. <Link href="/auth" className="text-sky-700 underline">Sign in or register</Link>.</div>;
  }

  return (
    <div className="space-y-6">
      <div className="card space-y-3">
        <div className="flex justify-between items-center flex-wrap gap-2">
          <h1 className="text-xl font-bold">Doctor Portal</h1>
          <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100">Verification: {String(doc?.verification_status || "pending")}</span>
        </div>
        {msg && <p className="text-xs text-emerald-700 bg-emerald-50 rounded-xl p-2">{msg}</p>}
        <div className="grid sm:grid-cols-2 gap-3">
          <input className="input-field" placeholder="Full Name" value={fullName} onChange={(e) => setFullName(e.target.value)} />
          <input className="input-field" placeholder="Qualifications (e.g. MBBS, MD)" value={qual} onChange={(e) => setQual(e.target.value)} />
          <select className="input-field" value={specId} onChange={(e) => setSpecId(e.target.value)}>
            <option value="">Select Specialty</option>
            {specs.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          <input className="input-field" type="number" placeholder="Consultation Fee (₹)" value={fee} onChange={(e) => setFee(e.target.value)} />
        </div>
        <div className="flex gap-2">
          <button onClick={save} className="btn-primary">Save Profile</button>
          <button onClick={reqVerify} className="btn-secondary">Request Verification</button>
        </div>
      </div>

      <div className="card space-y-3">
        <h2 className="font-semibold">Upcoming & Past Appointments</h2>
        {appts.length === 0 ? <p className="text-sm text-slate-500">No assigned appointments yet.</p> : appts.map((a) => (
          <div key={a.id} className="p-3 border border-slate-200 rounded-xl text-sm flex justify-between gap-2">
            <div><strong>{a.booking_ref}</strong> — {a.reason_for_visit || "General consultation"}</div>
            <span className="text-xs bg-slate-100 px-2 py-0.5 rounded-full">{a.status}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
