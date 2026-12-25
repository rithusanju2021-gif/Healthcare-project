"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiFetch, getStoredUser } from "@/lib/api";

export default function HospitalPortalPage() {
  const [hospital, setHospital] = useState<Record<string, unknown> | null>(null);
  const [appts, setAppts] = useState<{ id: number; booking_ref: string; status: string; reason_for_visit: string }[]>([]);
  const [name, setName] = useState("");
  const [city, setCity] = useState("");
  const [ftype, setFtype] = useState("private");
  const [phone, setPhone] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const user = getStoredUser();

  const load = async () => {
    try {
      const h = await apiFetch<{ hospital: Record<string, unknown> }>("/api/hospitals/portal/me");
      setHospital(h.hospital);
      setName(String(h.hospital.name || ""));
      setCity(String(h.hospital.city || ""));
      setFtype(String(h.hospital.facility_type || "private"));
      setPhone(String(h.hospital.phone || ""));
      const a = await apiFetch<{ appointments: { id: number; booking_ref: string; status: string; reason_for_visit: string }[] }>("/api/appointments/mine");
      setAppts(a.appointments || []);
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Hospital account required.");
    }
  };

  useEffect(() => { if (user?.role === "hospital") load(); }, [user?.role]);

  const save = async () => {
    await apiFetch("/api/hospitals/portal/me", { method: "PUT", body: JSON.stringify({ name, city, facility_type: ftype, phone }) });
    setMsg("Hospital profile updated.");
    load();
  };

  const reqVerify = async () => {
    await apiFetch("/api/hospitals/portal/verification-request", { method: "POST" });
    setMsg("Verification request submitted to Super Admin.");
  };

  const setStatus = async (id: number, status: string) => {
    await apiFetch(`/api/appointments/${id}/status`, { method: "PATCH", body: JSON.stringify({ status }) });
    load();
  };

  if (!user || user.role !== "hospital") {
    return <div className="card">Hospital Portal requires a <strong>hospital</strong> account. <Link href="/auth" className="text-sky-700 underline">Sign in or register</Link>.</div>;
  }

  return (
    <div className="space-y-6">
      <div className="card space-y-3">
        <div className="flex justify-between items-center flex-wrap gap-2">
          <h1 className="text-xl font-bold">Hospital Portal</h1>
          <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100">Verification: {String(hospital?.verification_status || "pending")}</span>
        </div>
        {msg && <p className="text-xs text-emerald-700 bg-emerald-50 rounded-xl p-2">{msg}</p>}
        {err && <p className="text-xs text-red-700 bg-red-50 rounded-xl p-2">{err}</p>}
        <div className="grid sm:grid-cols-2 gap-3">
          <input className="input-field" placeholder="Hospital Name" value={name} onChange={(e) => setName(e.target.value)} />
          <input className="input-field" placeholder="City" value={city} onChange={(e) => setCity(e.target.value)} />
          <select className="input-field" value={ftype} onChange={(e) => setFtype(e.target.value)}>
            <option value="private">Private</option>
            <option value="government">Government</option>
          </select>
          <input className="input-field" placeholder="Contact Phone" value={phone} onChange={(e) => setPhone(e.target.value)} />
        </div>
        <div className="flex gap-2">
          <button onClick={save} className="btn-primary">Save Profile</button>
          <button onClick={reqVerify} className="btn-secondary">Request Verification</button>
        </div>
      </div>

      <div className="card space-y-3">
        <h2 className="font-semibold">Appointment Approvals</h2>
        {appts.length === 0 ? <p className="text-sm text-slate-500">No appointment requests yet.</p> : (
          <div className="space-y-2">
            {appts.map((a) => (
              <div key={a.id} className="flex items-center justify-between gap-2 p-3 border border-slate-200 rounded-xl text-sm flex-wrap">
                <div><strong>{a.booking_ref}</strong> — {a.reason_for_visit || "General visit"} <span className="text-xs bg-slate-100 px-2 py-0.5 rounded-full ml-1">{a.status}</span></div>
                <div className="flex gap-2">
                  <button onClick={() => setStatus(a.id, "confirmed")} className="btn-primary !py-1 !px-3 text-xs">Approve</button>
                  <button onClick={() => setStatus(a.id, "rejected")} className="btn-secondary !py-1 !px-3 text-xs">Reject</button>
                  <button onClick={() => setStatus(a.id, "completed")} className="btn-secondary !py-1 !px-3 text-xs">Complete</button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
