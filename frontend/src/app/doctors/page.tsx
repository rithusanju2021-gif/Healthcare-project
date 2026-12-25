"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";

interface Doc {
  id: number;
  full_name: string;
  specialty: string;
  qualifications: string;
  consultation_fee: number | null;
  consultation_mode: string;
  hospitals: { id: number; name: string; city: string }[];
}

export default function DoctorsPage() {
  const { t } = useLanguage();
  const [docs, setDocs] = useState<Doc[]>([]);
  const [spec, setSpec] = useState("");
  const [specs, setSpecs] = useState<{ slug: string; name: string }[]>([]);
  const [loaded, setLoaded] = useState(false);

  const load = async (s: string) => {
    const r = await apiFetch<{ doctors: Doc[] }>(`/api/doctors${s ? `?specialty=${encodeURIComponent(s)}` : ""}`);
    setDocs(r.doctors || []);
    setLoaded(true);
  };

  useEffect(() => {
    apiFetch<{ specialties: { slug: string; name: string }[] }>("/api/specialties").then((r) => setSpecs(r.specialties || [])).catch(() => undefined);
    load("").catch(() => setLoaded(true));
  }, []);

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="card space-y-3">
        <h1 className="text-xl font-bold text-slate-900">{t("doctors")}</h1>
        <p className="text-sm text-slate-600">Only verified doctors with confirmed profiles appear here. Unverified ratings or availability are never shown.</p>
        <div className="flex flex-wrap gap-2">
          <select className="input-field max-w-xs" value={spec} onChange={(e) => { setSpec(e.target.value); load(e.target.value); }} aria-label="Filter by specialty">
            <option value="">All specialties</option>
            {specs.map((s) => <option key={s.slug} value={s.slug}>{s.name}</option>)}
          </select>
        </div>
      </div>

      {loaded && docs.length === 0 ? (
        <div className="card text-center text-sm text-slate-600 py-10">
          No verified doctors are listed yet. Hospitals and doctors can register via Sign In to complete verification.
        </div>
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {docs.map((d) => (
            <article key={d.id} className="card flex flex-col justify-between gap-3">
              <div className="space-y-1">
                <h2 className="font-semibold text-slate-900">{d.full_name}</h2>
                <p className="text-xs font-medium text-sky-700">{d.specialty || "General"}</p>
                <p className="text-xs text-slate-600">{d.qualifications || "Qualifications pending"}</p>
                <p className="text-xs text-slate-500">
                  {d.hospitals.length ? d.hospitals.map((h) => h.name).join(", ") : "Hospital affiliation pending"}
                </p>
                <p className="text-xs font-semibold text-slate-800 pt-1">
                  {d.consultation_fee !== null ? `₹${d.consultation_fee} · ${d.consultation_mode.replace("_", " ")}` : "Fee not listed"}
                </p>
              </div>
              <Link href="/appointments" className="btn-primary w-full !py-2 text-xs min-h-[40px]">
                {t("bookAppt")}
              </Link>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
