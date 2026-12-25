import { apiRequest } from "./api";

export const hospitalService = {
  nearby: (lat, lon, radius = 8000, type = "all", specialty = "", q = "") =>
    apiRequest(
      `/api/hospitals/nearby?lat=${lat}&lon=${lon}&radius=${radius}&type=${encodeURIComponent(type)}${specialty ? `&specialty=${encodeURIComponent(specialty)}` : ""}${q ? `&q=${encodeURIComponent(q)}` : ""}`
    ),
  search: (location, radius = 8000, type = "all", specialty = "", q = "") =>
    apiRequest(
      `/api/hospitals/search?location=${encodeURIComponent(location)}&radius=${radius}&type=${encodeURIComponent(type)}${specialty ? `&specialty=${encodeURIComponent(specialty)}` : ""}${q ? `&q=${encodeURIComponent(q)}` : ""}`
    ),
  reverseGeocode: (lat, lon) =>
    apiRequest(`/api/hospitals/reverse-geocode?lat=${lat}&lon=${lon}`),
  verified: (city = "", facility_type = "all") =>
    apiRequest(`/api/hospitals/verified?city=${encodeURIComponent(city)}&facility_type=${encodeURIComponent(facility_type)}`),
  listSaved: () => apiRequest("/api/patients/saved-hospitals"),
  save: (payload) =>
    apiRequest("/api/patients/saved-hospitals", { method: "POST", body: JSON.stringify(payload) }),
  removeSaved: (id) => apiRequest(`/api/patients/saved-hospitals/${id}`, { method: "DELETE" }),
};
