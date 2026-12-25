import { apiRequest } from "./api";

export const userService = {
  specialties: () => apiRequest("/api/specialties"),
  doctors: (specialty = "") =>
    apiRequest(`/api/doctors${specialty ? `?specialty=${encodeURIComponent(specialty)}` : ""}`),
  diseases: (lang = "en") => apiRequest(`/api/assessment/diseases?lang=${encodeURIComponent(lang)}`),
  myAppointments: () => apiRequest("/api/appointments/mine"),
  bookAppointment: (slot_id, reason_for_visit = "") =>
    apiRequest("/api/appointments", { method: "POST", body: JSON.stringify({ slot_id, reason_for_visit }) }),
  cancelAppointment: (id) => apiRequest(`/api/appointments/${id}/cancel`, { method: "POST" }),
  slots: (doctor_id, hospital_id = null) =>
    apiRequest(`/api/availability/slots?doctor_id=${doctor_id}${hospital_id ? `&hospital_id=${hospital_id}` : ""}`),
};
