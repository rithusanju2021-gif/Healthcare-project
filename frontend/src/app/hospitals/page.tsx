"use client";

import Link from "next/link";
import { useState } from "react";
import { MapPin, Navigation, Phone, Stethoscope } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";

interface Hosp {
  id?: number;
  name: string;
  facility_type: string;
  address: string;
  phone: string;
  distance_km?: number;
  directions_url?: string;
  specialties?: string | string[];
}

export default function HospitalsPage() {
  const { t } = useLanguage();
  const [location, setLocation] = useState("");
  const [ftype, setFtype] = useState("all");
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");
  const [gov, setGov] = useState<Hosp[]>([]);
  const [pvt, setPvt] = useState<Hosp[]>([]);
  const [searched, setSearched] = useState(false);

  const runSearch = async (url: string) => {
    setLoading(true);
    setErr("");
    setSearched(true);
    try {
      const res = await apiFetch<{ government_hospitals: Hosp[]; private_hospitals: Hosp[] }>(url);
      setGov(res.government_hospitals || []);
      setPvt(res.private_hospitals || []);
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Could not load hospitals right now.");
      setGov([]);
      setPvt([]);
    } finally {
      setLoading(false);
    }
  };

  const useGps = () => {
    if (!navigator.geolocation) {
      setErr("Location is not available in this browser. Enter a city or PIN code.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => runSearch(`/api/hospitals/nearby?lat=${pos.coords.latitude}&lon=${pos.coords.longitude}&type=${ftype}`),
      () => setErr("Location access denied. Type a city or 6-digit PIN code instead.")
    );
  };

  const renderCard = (h: Hosp) => {
    const specTxt = Array.isArray(h.specialties) ? h.specialties.join(", ") : h.specialties || "";
    return (
      <article key={h.name + (h.address || "")} className="card space-y-2.5">
        <div className="flex justify-between gap-2 items-start">
          <h3 className="font-semibold text-sm text-slate-900">{h.name}</h3>
          <span className={`text-[11px] font-semibold px-2 py-0.5 rounded-full shrink-0 ${h.facility_type === "government" ? "bg-emerald-50 text-emerald-800 border border-emerald-200" : "bg-sky-50 text-sky-800 border border-sky-200"}`}>
            {h.facility_type === "government" ? "Government" : "Private"}
          </span>
        </div>
        <p className="text-xs text-slate-600">{h.address || "Address unavailable"}</p>
        {specTxt && <p className="text-xs text-slate-500">Specialties: {specTxt}</p>}
        {h.distance_km !== undefined && <p className="text-xs font-medium text-slate-700">{h.distance_km.toFixed(1)} km away</p>}
        <div className="flex flex-wrap gap-2 pt-1">
          {h.phone ? (
            <a href={`tel:${h.phone}`} className="btn-secondary !py-1.5 !px-3 text-xs min-h-[38px]">
              <Phone className="w-3.5 h-3.5" aria-hidden="true" /> {t("contact")}
            </a>
          ) : (
            <span className="text-xs text-slate-400 self-center">Phone unavailable</span>
          )}
          {h.directions_url && (
            <a href={h.directions_url} target="_blank" rel="noopener noreferrer" className="btn-secondary !py-1.5 !px-3 text-xs min-h-[38px]">
              <Navigation className="w-3.5 h-3.5" aria-hidden="true" /> Directions
            </a>
          )}
          <Link href="/doctors" className="btn-primary !py-1.5 !px-3 text-xs min-h-[38px]">
            <Stethoscope className="w-3.5 h-3.5" aria-hidden="true" /> {t("viewDoctors")}
          </Link>
        </div>
      </article>
    );
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="card space-y-4">
        <h1 className="text-xl font-bold text-slate-900">{t("hospitals")}</h1>
        <div className="flex flex-wrap gap-2">
          <input className="input-field flex-1 min-w-[200px] min-h-[44px]" placeholder="City, area, or PIN code" value={location} onChange={(e) => setLocation(e.target.value)} aria-label="Search location" />
          <select className="input-field w-auto min-h-[44px]" value={ftype} onChange={(e) => setFtype(e.target.value)} aria-label="Hospital type">
            <option value="all">All Types</option>
            <option value="government">Government</option>
            <option value="private">Private</option>
          </select>
          <button onClick={() => runSearch(`/api/hospitals/search?location=${encodeURIComponent(location)}&type=${ftype}`)} disabled={!location.trim() || loading} className="btn-primary min-h-[44px]">Search</button>
          <button onClick={useGps} disabled={loading} className="btn-secondary min-h-[44px]"><MapPin className="w-4 h-4" aria-hidden="true" /> Use GPS</button>
        </div>
        {err && <p className="text-xs text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">{err}</p>}
      </div>

      {searched && !loading && gov.length === 0 && pvt.length === 0 && !err && (
        <div className="card text-center text-sm text-slate-600 py-10">No matching hospitals found in this area.</div>
      )}

      {(gov.length > 0 || pvt.length > 0) && (
        <div className="grid md:grid-cols-2 gap-6">
          <section className="space-y-3">
            <h2 className="font-bold text-emerald-800">Government Hospitals ({gov.length})</h2>
            {gov.length ? gov.map(renderCard) : <p className="text-xs text-slate-500">None listed in this radius.</p>}
          </section>
          <section className="space-y-3">
            <h2 className="font-bold text-sky-800">Private Hospitals ({pvt.length})</h2>
            {pvt.length ? pvt.map(renderCard) : <p className="text-xs text-slate-500">None listed in this radius.</p>}
          </section>
        </div>
      )}
    </div>
  );
}
