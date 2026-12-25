import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

function pinColor(ftype) {
  if (ftype === "government" || ftype === "phc_chc") return "#15803D";
  if (ftype === "private") return "#1D4ED8";
  if (ftype === "clinic" || ftype === "diagnostic" || ftype === "pharmacy") return "#0891B2";
  return "#475569";
}

function escapeHtml(raw) {
  return String(raw || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function HospitalMap({ center, hospitals = [], onSelect }) {
  const hostRef = useRef(null);
  const mapRef = useRef(null);
  const layerRef = useRef(null);

  useEffect(() => {
    if (!hostRef.current || mapRef.current) return;
    const initLat = center?.lat ?? 13.0827;
    const initLon = center?.lon ?? 80.2707;
    const map = L.map(hostRef.current).setView([initLat, initLon], 13);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);
    layerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      layerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const layer = layerRef.current;
    if (!map || !layer) return;
    layer.clearLayers();

    const bounds = [];
    if (center?.lat !== undefined && center?.lon !== undefined) {
      L.circleMarker([center.lat, center.lon], {
        radius: 9,
        color: "#0F172A",
        weight: 2,
        fillColor: "#F59E0B",
        fillOpacity: 1,
      })
        .bindPopup("<strong>Selected Location</strong>")
        .addTo(layer);
      bounds.push([center.lat, center.lon]);
    }

    for (const h of hospitals) {
      if (h.lat === undefined || h.lon === undefined) continue;
      const color = pinColor(h.facility_type);
      const marker = L.circleMarker([h.lat, h.lon], {
        radius: 7,
        color: "#FFFFFF",
        weight: 2,
        fillColor: color,
        fillOpacity: 0.92,
      });
      const phoneHtml = h.phone
        ? `<div><a href="tel:${escapeHtml(h.phone)}">${escapeHtml(h.phone)}</a></div>`
        : `<div style="color:#64748B">Phone unavailable</div>`;
      const dirHtml = h.directions_url
        ? `<a href="${escapeHtml(h.directions_url)}" target="_blank" rel="noopener noreferrer">Directions</a>`
        : "";
      marker.bindPopup(
        `<div style="font-family:system-ui,sans-serif;font-size:12px;line-height:1.4">
          <strong>${escapeHtml(h.name)}</strong>
          <div>${escapeHtml(h.facility_type)} · ${h.distance_km !== undefined ? `${Number(h.distance_km).toFixed(1)} km` : ""}</div>
          ${phoneHtml}
          <div style="margin-top:4px">${dirHtml}</div>
        </div>`
      );
      if (onSelect) {
        marker.on("click", () => onSelect(h));
      }
      marker.addTo(layer);
      bounds.push([h.lat, h.lon]);
    }

    if (bounds.length >= 2) {
      map.fitBounds(bounds, { padding: [30, 30], maxZoom: 15 });
    } else if (bounds.length === 1) {
      map.setView(bounds[0], 14);
    }
  }, [center, hospitals, onSelect]);

  return (
    <div className="card" style={{ padding: ".5rem", overflow: "hidden" }}>
      <div
        ref={hostRef}
        aria-label="Interactive OpenStreetMap view of nearby healthcare facilities"
        style={{ width: "100%", height: 420, borderRadius: 12 }}
      />
      <div className="row" style={{ gap: ".8rem", padding: ".55rem .4rem .2rem", fontSize: ".75rem", color: "var(--muted)" }}>
        <span><strong style={{ color: "#15803D" }}>●</strong> Government / PHC</span>
        <span><strong style={{ color: "#1D4ED8" }}>●</strong> Private Hospital</span>
        <span><strong style={{ color: "#0891B2" }}>●</strong> Clinic / Lab / Pharmacy</span>
        <span><strong style={{ color: "#475569" }}>●</strong> Unclassified</span>
        <span><strong style={{ color: "#F59E0B" }}>●</strong> Selected Location</span>
      </div>
    </div>
  );
}
