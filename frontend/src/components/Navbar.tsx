"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Building2,
  CalendarCheck,
  Globe,
  HeartPulse,
  Home,
  MessageSquareHeart,
  User,
} from "lucide-react";
import { LANGUAGES, LangCode, useLanguage } from "@/lib/i18n";
import { getStoredUser } from "@/lib/api";

export function Navbar() {
  const { lang, setLang, t } = useLanguage();
  const pathname = usePathname();
  const [signedIn, setSignedIn] = useState(false);

  useEffect(() => {
    setSignedIn(Boolean(getStoredUser()));
  }, [pathname]);

  const desktopLinks = [
    { href: "/dashboard", label: t("dashboard") },
    { href: "/patient", label: t("assistant") },
    { href: "/hospitals", label: t("hospitals") },
    { href: "/doctors", label: t("doctors") },
    { href: "/appointments", label: t("appointments") },
    { href: "/reports", label: t("reports") },
    { href: "/history", label: t("history") },
    { href: "/profile", label: t("profile") },
  ];

  const mobileLinks = [
    { href: "/dashboard", label: t("mHome"), icon: Home },
    { href: "/patient", label: t("mChat"), icon: MessageSquareHeart },
    { href: "/hospitals", label: t("mHospitals"), icon: Building2 },
    { href: "/appointments", label: t("mAppointments"), icon: CalendarCheck },
    { href: "/profile", label: t("mProfile"), icon: User },
  ];

  return (
    <>
      <header className="sticky top-0 z-30 bg-white border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-4 h-16 flex items-center justify-between gap-3">
          <Link href="/dashboard" className="flex items-center gap-2 font-bold text-slate-900 text-base shrink-0">
            <span className="w-9 h-9 rounded-xl bg-sky-700 text-white grid place-items-center">
              <HeartPulse className="w-5 h-5" aria-hidden="true" />
            </span>
            <span className="whitespace-nowrap">{t("brand")}</span>
          </Link>

          <nav aria-label="Main navigation" className="hidden lg:flex items-center gap-1 overflow-x-auto">
            {desktopLinks.map((item) => {
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`px-2.5 py-2 rounded-xl text-xs xl:text-sm font-medium whitespace-nowrap transition ${
                    active ? "bg-sky-50 text-sky-800" : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>

          <div className="flex items-center gap-2 shrink-0">
            <label htmlFor="global-lang" className="sr-only">Language</label>
            <div className="flex items-center gap-1 border border-slate-200 rounded-xl px-2 py-1.5 bg-slate-50 min-h-[40px]">
              <Globe className="w-3.5 h-3.5 text-slate-500 shrink-0" aria-hidden="true" />
              <select
                id="global-lang"
                aria-label="Select language"
                value={lang}
                onChange={(e) => setLang(e.target.value as LangCode)}
                className="bg-transparent text-xs font-semibold text-slate-800 focus:outline-none max-w-[92px]"
              >
                {LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>{l.native}</option>
                ))}
              </select>
            </div>
            {!signedIn && (
              <Link href="/auth" className="btn-primary !py-2 !px-3 text-xs min-h-[40px]">
                {t("login")}
              </Link>
            )}
          </div>
        </div>
      </header>

      {/* Clean Mobile Bottom Navigation Bar */}
      <nav
        aria-label="Mobile navigation"
        className="lg:hidden fixed bottom-0 inset-x-0 z-40 bg-white border-t border-slate-200 grid grid-cols-5 h-16"
      >
        {mobileLinks.map(({ href, label, icon: Icon }) => {
          const active = pathname === href;
          return (
            <Link
              key={href}
              href={href}
              className={`flex flex-col items-center justify-center gap-0.5 text-[11px] font-medium px-1 min-h-[44px] ${
                active ? "text-sky-700" : "text-slate-500 hover:text-slate-800"
              }`}
            >
              <Icon className="w-5 h-5" aria-hidden="true" />
              <span className="truncate max-w-full">{label}</span>
            </Link>
          );
        })}
      </nav>
    </>
  );
}
