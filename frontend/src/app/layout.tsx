import type { Metadata } from "next";
import "./globals.css";
import { LanguageProvider } from "@/lib/i18n";
import { Navbar } from "@/components/Navbar";

export const metadata: Metadata = {
  title: "Arogya AI — Smart Healthcare Assistance & Hospital Connectivity",
  description: "Multilingual AI public health assistant, verified hospital discovery, appointment booking, and medical report analysis.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen flex flex-col">
        <LanguageProvider>
          <Navbar />
          <main className="flex-1 max-w-7xl w-full mx-auto px-4 py-6 pb-24 lg:pb-8">{children}</main>
          <footer className="border-t border-slate-200 bg-white py-4 px-4 pb-20 lg:pb-4 text-center text-xs text-slate-500">
            Arogya AI provides educational public health awareness information only and does not replace professional medical diagnosis or treatment. In emergencies in India, call <strong>112</strong> or <strong>108</strong> (Mental health crisis: <strong>Tele-MANAS 14416</strong>).
          </footer>
        </LanguageProvider>
      </body>
    </html>
  );
}
