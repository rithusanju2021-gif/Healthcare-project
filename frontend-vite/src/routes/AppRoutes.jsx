import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";
import { PatientLayout } from "../layouts/PatientLayout";
import { PortalLayout } from "../layouts/PortalLayout";
import { ProtectedRoute } from "./ProtectedRoute";
import { HomePage } from "../pages/HomePage";
import { LoginPage } from "../pages/LoginPage";
import { RegisterPage } from "../pages/RegisterPage";
import { ChatbotPage } from "../pages/ChatbotPage";
import { AboutPage, DisclaimerPage, PreventionPage, PrivacyPage } from "../pages/InfoPages";

// Lazy-load secondary & partner/admin routes for faster initial mobile load
const ForgotPasswordPage = lazy(() => import("../pages/ForgotPasswordPage").then((m) => ({ default: m.ForgotPasswordPage })));
const AdminLoginPage = lazy(() => import("../pages/AdminLoginPage").then((m) => ({ default: m.AdminLoginPage })));
const VerifyPage = lazy(() => import("../pages/VerifyPage").then((m) => ({ default: m.VerifyPage })));
const DashboardPage = lazy(() => import("../pages/DashboardPage").then((m) => ({ default: m.DashboardPage })));
const HospitalsPage = lazy(() => import("../pages/HospitalsPage").then((m) => ({ default: m.HospitalsPage })));
const DoctorsPage = lazy(() => import("../pages/DoctorsPage").then((m) => ({ default: m.DoctorsPage })));
const AppointmentsPage = lazy(() => import("../pages/AppointmentsPage").then((m) => ({ default: m.AppointmentsPage })));
const ReportsPage = lazy(() => import("../pages/ReportsPage").then((m) => ({ default: m.ReportsPage })));
const HistoryPage = lazy(() => import("../pages/HistoryPage").then((m) => ({ default: m.HistoryPage })));
const ProfilePage = lazy(() => import("../pages/ProfilePage").then((m) => ({ default: m.ProfilePage })));
const DiseasesPage = lazy(() => import("../pages/DiseasesPage").then((m) => ({ default: m.DiseasesPage })));
const HospitalDashboardPage = lazy(() => import("../pages/HospitalDashboardPage").then((m) => ({ default: m.HospitalDashboardPage })));
const DoctorDashboardPage = lazy(() => import("../pages/DoctorDashboardPage").then((m) => ({ default: m.DoctorDashboardPage })));
const AdminDashboardPage = lazy(() => import("../pages/AdminDashboardPage").then((m) => ({ default: m.AdminDashboardPage })));
const AdminSettingsPage = lazy(() => import("../pages/AdminSettingsPage").then((m) => ({ default: m.AdminSettingsPage })));

const ADMIN_NAV = [
  ["/admin?tab=overview", "Overview"],
  ["/admin?tab=users", "Users"],
  ["/admin?tab=guests", "Guest Sessions"],
  ["/admin?tab=hospitals", "Hospitals"],
  ["/admin?tab=doctors", "Doctors"],
  ["/admin?tab=appointments", "Appointments"],
  ["/admin?tab=chatbot", "Chatbot Monitoring"],
  ["/admin?tab=nlp", "NLP & ML Monitoring"],
  ["/admin?tab=kb", "Medical Knowledge Base"],
  ["/admin?tab=languages", "Language Management"],
  ["/admin?tab=analytics", "Reports & Analytics"],
  ["/admin?tab=settings", "System Settings"],
  ["/admin?tab=security", "Security Logs"],
];

function RouteFallback() {
  return (
    <div className="container" style={{ padding: "1.5rem 0" }}>
      <div className="card stack" style={{ gap: ".6rem" }}>
        <div className="skeleton" style={{ height: 22, width: "36%" }} />
        <div className="skeleton" style={{ height: 14, width: "70%" }} />
        <div className="skeleton" style={{ height: 80, width: "100%" }} />
      </div>
    </div>
  );
}

export function AppRoutes() {
  return (
    <Suspense fallback={<RouteFallback />}>
      <Routes>
        <Route path="/" element={<PatientLayout><HomePage /></PatientLayout>} />
        <Route path="/login" element={<PatientLayout><LoginPage /></PatientLayout>} />
        <Route path="/register" element={<PatientLayout><RegisterPage /></PatientLayout>} />
        <Route path="/forgot-password" element={<PatientLayout><ForgotPasswordPage /></PatientLayout>} />
        <Route path="/verify" element={<PatientLayout><VerifyPage /></PatientLayout>} />
        <Route path="/admin/login" element={<PatientLayout><AdminLoginPage /></PatientLayout>} />
        <Route path="/dashboard" element={<PatientLayout><DashboardPage /></PatientLayout>} />
        <Route path="/chat" element={<PatientLayout><ChatbotPage /></PatientLayout>} />
        <Route path="/hospitals" element={<PatientLayout><HospitalsPage /></PatientLayout>} />
        <Route path="/doctors" element={<PatientLayout><DoctorsPage /></PatientLayout>} />
        <Route path="/appointments" element={<PatientLayout><AppointmentsPage /></PatientLayout>} />
        <Route path="/reports" element={<PatientLayout><ReportsPage /></PatientLayout>} />
        <Route path="/history" element={<PatientLayout><HistoryPage /></PatientLayout>} />
        <Route path="/diseases" element={<PatientLayout><DiseasesPage /></PatientLayout>} />
        <Route path="/profile" element={<PatientLayout><ProfilePage /></PatientLayout>} />
        <Route path="/prevention" element={<PatientLayout><PreventionPage /></PatientLayout>} />
        <Route path="/about" element={<PatientLayout><AboutPage /></PatientLayout>} />
        <Route path="/privacy" element={<PatientLayout><PrivacyPage /></PatientLayout>} />
        <Route path="/disclaimer" element={<PatientLayout><DisclaimerPage /></PatientLayout>} />

        <Route
          path="/hospital"
          element={
            <PortalLayout title="Hospital Portal" links={[["/hospital", "Dashboard"]]}>
              <ProtectedRoute roles={["hospital", "super_admin"]}><HospitalDashboardPage /></ProtectedRoute>
            </PortalLayout>
          }
        />
        <Route
          path="/doctor"
          element={
            <PortalLayout title="Doctor Portal" links={[["/doctor", "Dashboard"]]}>
              <ProtectedRoute roles={["doctor", "super_admin"]}><DoctorDashboardPage /></ProtectedRoute>
            </PortalLayout>
          }
        />
        <Route
          path="/admin"
          element={
            <PortalLayout title="Super Admin" links={ADMIN_NAV}>
              <ProtectedRoute roles={["super_admin"]}><AdminDashboardPage /></ProtectedRoute>
            </PortalLayout>
          }
        />
        <Route
          path="/admin/settings"
          element={
            <PortalLayout title="Super Admin" links={ADMIN_NAV}>
              <ProtectedRoute roles={["super_admin"]}><AdminSettingsPage /></ProtectedRoute>
            </PortalLayout>
          }
        />
      </Routes>
    </Suspense>
  );
}
