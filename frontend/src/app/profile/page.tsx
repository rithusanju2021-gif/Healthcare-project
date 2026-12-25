"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Download, FileText, History, LogOut, ShieldCheck, Stethoscope, Building2 } from "lucide-react";
import { apiFetch, clearAuth, getStoredUser, getToken } from "@/lib/api";
import { LANGUAGES, LangCode, useLanguage } from "@/lib/i18n";

export default function ProfilePage() {
  const { lang, setLang, t } = useLanguage();
  const [user, setUser] = useState<{ full_name: string; role: string } | null>(null);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    setUser(getStoredUser());
  }, []);

  const exportData = async () => {
    const data = await apiFetch("/api/auth/export");
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "arogya-my-health-data.json";
    a.click();
    setMsg("Your data export has been downloaded.");
  };

  const logout = () => {
    clearAuth();
    window.location.href = "/";
  };

  return (
    <div className="max-w-3xl mx-auto space-y-5">
      <section className="card space-y-4">
        <h1 className="text-xl font-bold text-slate-900">{t("profile")}</h1>
        {user ? (
          <div className="flex items-center justify-between flex-wrap gap-3">
            <div>
              <div className="font-semibold text-slate-900">{user.full_name}</div>
              <div className="text-xs text-slate-500 capitalize">Account role: {user.role}</div>
            </div>
            <button onClick={logout} className="btn-secondary !py-2 !px-3 text-xs min-h-[40px]">
              <LogOut className="w-4 h-4" aria-hidden="true" /> {t("logout")}
            </button>
          </div>
        ) : (
          <p className="text-sm text-slate-600">
            <Link href="/auth" className="text-sky-700 font-semibold underline">{t("login")}</Link> to manage your profile, appointments, and reports.
          </p>
        )}

        <div className="pt-2 border-t border-slate-100">
          <label htmlFor="pref-lang" className="block text-xs font-semibold text-slate-600 mb-1.5">Preferred Language (8 languages)</label>
          <select id="pref-lang" className="input-field max-w-xs" value={lang} onChange={(e) => setLang(e.target.value as LangCode)}>
            {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.native} ({l.name})</option>)}
          </select>
        </div>

        {getToken() && (
          <div className="flex flex-wrap gap-2 pt-1">
            <button onClick={exportData} className="btn-secondary !py-2 text-xs min-h-[40px]">
              <Download className="w-4 h-4" aria-hidden="true" /> Export My Data
            </button>
          </div>
        )}
        {msg && <p className="text-xs text-emerald-700">{msg}</p>}
      </section>

      {/* Secondary sections tucked neatly inside Profile / More */}
      <section className="card space-y-2">
        <h2 className="font-semibold text-sm text-slate-900 mb-1">More Health Tools</h2>
        <div className="grid sm:grid-cols-2 gap-2 text-sm">
          <Link href="/reports" className="flex items-center gap-2 p-3 rounded-xl border border-slate-200 hover:border-sky-300"><FileText className="w-4 h-4 text-sky-700" aria-hidden="true" /> {t("reports")}</Link>
          <Link href="/history" className="flex items-center gap-2 p-3 rounded-xl border border-slate-200 hover:border-sky-300"><History className="w-4 h-4 text-sky-700" aria-hidden="true" /> {t("history")}</Link>
          <Link href="/doctors" className="flex items-center gap-2 p-3 rounded-xl border border-slate-200 hover:border-sky-300"><Stethoscope className="w-4 h-4 text-sky-700" aria-hidden="true" /> {t("doctors")}</Link>
        </div>
      </section>

      <section className="card space-y-2">
        <h2 className="font-semibold text-sm text-slate-900 mb-1">Partner &amp; Admin Portals</h2>
        <div className="grid sm:grid-cols-3 gap-2 text-xs">
          <Link href="/hospital" className="flex items-center gap-2 p-3 rounded-xl border border-slate-200 hover:border-sky-300"><Building2 className="w-4 h-4 text-slate-600" aria-hidden="true" /> Hospital Portal</Link>
          <Link href="/doctor" className="flex items-center gap-2 p-3 rounded-xl border border-slate-200 hover:border-sky-300"><Stethoscope className="w-4 h-4 text-slate-600" aria-hidden="true" /> Doctor Portal</Link>
          <Link href="/admin" className="flex items-center gap-2 p-3 rounded-xl border border-slate-200 hover:border-sky-300"><ShieldCheck className="w-4 h-4 text-slate-600" aria-hidden="true" /> Super Admin</Link>
        </div>
      </section>
    </div>
  );
}
