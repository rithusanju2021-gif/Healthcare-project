"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { CalendarCheck, Clock, MapPin, MessageSquareHeart, Stethoscope } from "lucide-react";
import { apiFetch, getStoredUser, getToken } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";

interface Appt { id: number; booking_ref: string; status: string; starts_at: string | null; doctor: { full_name: string } | null; hospital: { name: string } | null; }
interface Sess { session_id: string; title: string; updated_at: string | null; }

export default function PatientDashboardPage() {
  const { t, formatDateTime } = useLanguage();
  const [name, setName] = useState<string>("");
  const [upcoming, setUpcoming] = useState<Appt | null>(null);
  const [recent, setRecent] = useState<Sess[]>([]);

  useEffect(() => {
    const u = getStoredUser();
    if (u) setName(u.full_name);
    if (!getToken()) return;
    apiFetch<{ appointments: Appt[] }>("/api/appointments/mine")
      .then((r) => {
        const active = (r.appointments || []).find((a) => a.status === "pending" || a.status === "confirmed") || null;
        setUpcoming(active);
      })
      .catch(() => undefined);
    apiFetch<{ sessions: Sess[] }>("/api/chat/sessions")
      .then((r) => setRecent((r.sessions || []).slice(0, 4)))
      .catch(() => undefined);
  }, []);

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      {/* 1. Welcome message */}
      <section className="card bg-white border-sky-100">
        <h1 className="text-2xl font-bold text-slate-900">
          {t("welcomeBack")}{name ? `, ${name}` : ""}
        </h1>
        <p className="text-sm text-slate-600 mt-1">{t("heroSub")}</p>
      </section>

      {/* 2–4. Primary quick-action cards */}
      <section className="grid sm:grid-cols-3 gap-4">
        <Link href="/patient" className="card hover:border-sky-400 transition flex flex-col gap-2 min-h-[120px]">
          <span className="w-10 h-10 rounded-xl bg-sky-700 text-white grid place-items-center">
            <MessageSquareHeart className="w-5 h-5" aria-hidden="true" />
          </span>
          <h2 className="font-semibold text-slate-900">{t("startChat")}</h2>
          <p className="text-xs text-slate-600">Share symptoms in plain words or by voice.</p>
        </Link>

        <Link href="/hospitals" className="card hover:border-sky-400 transition flex flex-col gap-2 min-h-[120px]">
          <span className="w-10 h-10 rounded-xl bg-emerald-600 text-white grid place-items-center">
            <MapPin className="w-5 h-5" aria-hidden="true" />
          </span>
          <h2 className="font-semibold text-slate-900">{t("findHospitals")}</h2>
          <p className="text-xs text-slate-600">See real Government and Private hospitals nearby.</p>
        </Link>

        <Link href="/doctors" className="card hover:border-sky-400 transition flex flex-col gap-2 min-h-[120px]">
          <span className="w-10 h-10 rounded-xl bg-cyan-600 text-white grid place-items-center">
            <Stethoscope className="w-5 h-5" aria-hidden="true" />
          </span>
          <h2 className="font-semibold text-slate-900">{t("findSpecialists")}</h2>
          <p className="text-xs text-slate-600">Browse verified doctors and request a slot.</p>
        </Link>
      </section>

      {/* 5–6. Upcoming Appointment & Recent Activity */}
      <section className="grid md:grid-cols-2 gap-4">
        <div className="card space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-slate-900 flex items-center gap-2">
              <CalendarCheck className="w-4 h-4 text-sky-700" aria-hidden="true" /> {t("upcomingAppt")}
            </h2>
            <Link href="/appointments" className="text-xs font-semibold text-sky-700 hover:underline">{t("bookAppt")}</Link>
          </div>
          {upcoming ? (
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-3 text-sm space-y-1">
              <div className="flex justify-between items-center gap-2">
                <strong className="font-mono text-xs">{upcoming.booking_ref}</strong>
                <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-sky-50 text-sky-800 border border-sky-200">{upcoming.status}</span>
              </div>
              <div className="font-medium text-slate-900">{upcoming.doctor?.full_name || "Doctor"}</div>
              <div className="text-xs text-slate-600">{upcoming.hospital?.name || "Hospital"} · {formatDateTime(upcoming.starts_at)}</div>
            </div>
          ) : (
            <p className="text-sm text-slate-500">No upcoming appointment. Request a visit when you need one.</p>
          )}
        </div>

        <div className="card space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-slate-900 flex items-center gap-2">
              <Clock className="w-4 h-4 text-sky-700" aria-hidden="true" /> {t("recentActivity")}
            </h2>
            <Link href="/history" className="text-xs font-semibold text-sky-700 hover:underline">{t("history")}</Link>
          </div>
          {recent.length > 0 ? (
            <ul className="space-y-2 text-sm">
              {recent.map((s) => (
                <li key={s.session_id} className="flex justify-between gap-2 rounded-xl bg-slate-50 border border-slate-200 px-3 py-2">
                  <span className="truncate font-medium text-slate-800">{s.title}</span>
                  <span className="text-xs text-slate-500 shrink-0">{formatDateTime(s.updated_at)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-slate-500">No recent health chats yet. Start your first conversation anytime.</p>
          )}
        </div>
      </section>
    </div>
  );
}
