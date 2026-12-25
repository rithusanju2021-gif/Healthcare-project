"use client";

import Link from "next/link";
import { MapPin, MessageSquareHeart, Stethoscope } from "lucide-react";
import { useLanguage } from "@/lib/i18n";

export default function HomePage() {
  const { t } = useLanguage();

  return (
    <div className="max-w-4xl mx-auto space-y-8 py-4">
      <section className="card bg-white border-sky-100 p-8 md:p-12 text-center space-y-5">
        <span className="inline-flex items-center rounded-full bg-sky-50 border border-sky-200 text-sky-800 text-xs font-semibold px-3 py-1">
          8 Languages · Simple &amp; Safe · Verified Real Data
        </span>
        <h1 className="text-3xl md:text-4xl font-bold tracking-tight text-slate-900">
          {t("heroTitle")}
        </h1>
        <p className="text-slate-600 max-w-2xl mx-auto text-base leading-relaxed">
          {t("heroSub")}
        </p>
        <div className="flex flex-wrap justify-center gap-3 pt-2">
          <Link href="/patient" className="btn-primary min-h-[46px] px-6">
            <MessageSquareHeart className="w-4 h-4" aria-hidden="true" /> {t("startChat")}
          </Link>
          <Link href="/hospitals" className="btn-secondary min-h-[46px] px-6">
            <MapPin className="w-4 h-4" aria-hidden="true" /> {t("findHospitals")}
          </Link>
          <Link href="/doctors" className="btn-secondary min-h-[46px] px-6">
            <Stethoscope className="w-4 h-4" aria-hidden="true" /> {t("findSpecialists")}
          </Link>
        </div>
      </section>

      <section className="grid sm:grid-cols-3 gap-4 text-center">
        <div className="card">
          <h2 className="font-semibold text-slate-900">1. Share how you feel</h2>
          <p className="text-xs text-slate-600 mt-1">Short, friendly questions — by text or voice in 8 languages.</p>
        </div>
        <div className="card">
          <h2 className="font-semibold text-slate-900">2. Find real hospitals</h2>
          <p className="text-xs text-slate-600 mt-1">Government &amp; private hospitals sorted by distance near you.</p>
        </div>
        <div className="card">
          <h2 className="font-semibold text-slate-900">3. Request an appointment</h2>
          <p className="text-xs text-slate-600 mt-1">Step-by-step booking with verified doctors and real slots.</p>
        </div>
      </section>
    </div>
  );
}
