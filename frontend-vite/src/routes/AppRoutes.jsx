import { Route, Routes } from "react-router-dom";
import { PatientLayout } from "../layouts/PatientLayout";
import { PortalLayout } from "../layouts/PortalLayout";
import { ProtectedRoute } from "./ProtectedRoute";
import { HomePage } from "../pages/HomePage";
import { LoginPage } from "../pages/LoginPage";
import { RegisterPage } from "../pages/RegisterPage";
import { ForgotPasswordPage } from "../pages/ForgotPasswordPage";
import { AdminLoginPage } from "../pages/AdminLoginPage";
import { VerifyPage } from "../pages/VerifyPage";
import { DashboardPage } from "../pages/DashboardPage";
import { ChatbotPage } from "../pages/ChatbotPage";
import { HospitalsPage } from "../pages/HospitalsPage";
import { DoctorsPage } from "../pages/DoctorsPage";
import { AppointmentsPage } from "../pages/AppointmentsPage";
import { ReportsPage } from "../pages/ReportsPage";
import { HistoryPage } from "../pages/HistoryPage";
import { ProfilePage } from "../pages/ProfilePage";
import { DiseasesPage } from "../pages/DiseasesPage";
import { HospitalDashboardPage } from "../pages/HospitalDashboardPage";
import { DoctorDashboardPage } from "../pages/DoctorDashboardPage";
import { AdminDashboardPage } from "../pages/AdminDashboardPage";
import { AdminSettingsPage } from "../pages/AdminSettingsPage";
import { AboutPage, DisclaimerPage, PreventionPage, PrivacyPage } from "../pages/InfoPages";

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

export function AppRoutes() {
  return (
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
  );
}
