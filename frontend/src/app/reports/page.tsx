"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Download, Upload } from "lucide-react";
import { API_URL, apiFetch, getToken } from "@/lib/api";

interface TestRow { test_name: string; value: number; unit: string; reference_range: string; status: string; }
interface Report { id: number; filename: string; report_date: string; ocr_engine: string; extracted_tests: TestRow[]; explanation: string; }

export default function ReportsPage() {
  const [reports, setReports] = useState<Report[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const load = () => {
    if (!getToken()) return;
    apiFetch<{ reports: Report[] }>("/api/reports/mine").then((r) => setReports(r.reports || [])).catch(() => undefined);
  };
  useEffect(load, []);

  const upload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setErr("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      await apiFetch("/api/reports/upload", { method: "POST", body: fd });
      setFile(null);
      load();
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Upload failed.");
    } finally {
      setBusy(false);
    }
  };

  const openSigned = async (id: number) => {
    const r = await apiFetch<{ signed_url: string }>(`/api/reports/${id}/signed-url`);
    const url = r.signed_url.startsWith("http") ? r.signed_url : `${API_URL}${r.signed_url}`;
    window.open(url, "_blank", "noopener,noreferrer");
  };

  return (
    <div className="space-y-6">
      <div className="card space-y-3">
        <h1 className="text-xl font-bold text-slate-900">Medical Report Analyzer</h1>
        <p className="text-sm text-slate-600">Upload PDF, PNG, or JPEG reports to private storage (signed URLs only). Values outside the laboratory&apos;s printed reference range are highlighted for discussion with your doctor — never diagnosed.</p>
        {!getToken() ? (
          <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-xl p-3">Please <Link href="/auth" className="underline font-semibold">sign in</Link> to upload and view private medical reports.</p>
        ) : (
          <form onSubmit={upload} className="flex flex-wrap gap-2 items-center">
            <input type="file" accept=".pdf,.png,.jpg,.jpeg" onChange={(e) => setFile(e.target.files?.[0] || null)} className="text-sm" />
            <button type="submit" disabled={!file || busy} className="btn-primary"><Upload className="w-4 h-4" /> {busy ? "Analyzing…" : "Upload & Analyze"}</button>
          </form>
        )}
        {err && <p className="text-xs text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">{err}</p>}
      </div>

      <div className="space-y-4">
        {reports.map((r) => (
          <div key={r.id} className="card space-y-3">
            <div className="flex justify-between gap-2 flex-wrap">
              <div>
                <h2 className="font-semibold text-sm">{r.filename}</h2>
                <p className="text-xs text-slate-500">Parser: {r.ocr_engine} {r.report_date ? `· Date: ${r.report_date}` : ""}</p>
              </div>
              <button onClick={() => openSigned(r.id)} className="btn-secondary !py-1.5 !px-3 text-xs"><Download className="w-3.5 h-3.5" /> Signed Download</button>
            </div>
            <p className="text-sm text-slate-700 bg-slate-50 rounded-xl p-3">{r.explanation}</p>
            {r.extracted_tests.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="border-b text-slate-500"><tr><th className="py-1.5">Test</th><th>Value</th><th>Ref Range</th><th>Flag</th></tr></thead>
                  <tbody>
                    {r.extracted_tests.map((t, i) => (
                      <tr key={i} className="border-b border-slate-100">
                        <td className="py-1.5 font-medium">{t.test_name}</td>
                        <td>{t.value} {t.unit}</td>
                        <td>{t.reference_range}</td>
                        <td className={t.status === "within_range" ? "text-emerald-700 font-semibold" : "text-red-700 font-semibold"}>{t.status}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
