/* ==========================================================================
   hospitals.js — Real nearby Government & Private hospital discovery using
   browser geolocation (or manual city/area/PIN code) + Leaflet map.
   NEVER renders fake or fabricated hospital entries.
   ========================================================================== */
(() => {
  const { $, esc, fmtDate, toast } = PHC;
  const form = $("#hospitalSearchForm");
  const locInput = $("#locationInput"), filterInput = $("#filterInput"), radiusSel = $("#radiusSelect");
  const useLocBtn = $("#useLocationBtn"), searchBtn = $("#searchHospBtn");
  const errBox = $("#hospitalError"), loadingBox = $("#hospitalLoading"), resultsWrap = $("#hospitalResults");
  const summaryEl = $("#hospitalSummary"), noteEl = $("#hospitalStatusNote");
  const govtGrid = $("#govtHospitalsGrid"), privateGrid = $("#privateHospitalsGrid");
  const govtBadge = $("#govtCountBadge"), privateBadge = $("#privateCountBadge");
  const mapEl = $("#hospitalMap");

  let mapInstance = null;
  let markersLayer = null;
  let lastCoords = null;

  function showErr(msg) {
    errBox.querySelector("span").textContent = msg || "";
    errBox.hidden = !msg;
  }

  function setLoading(on) {
    loadingBox.hidden = !on;
    searchBtn.disabled = on;
    useLocBtn.disabled = on;
    if (on) {
      resultsWrap.hidden = true;
      showErr("");
    }
  }

  function hospitalCard(h) {
    const isGovt = h.facility_type === "government";
    const typeBadge = isGovt
      ? '<span class="badge blue">Government</span>'
      : h.facility_type === "private"
        ? '<span class="badge">Private</span>'
        : '<span class="badge muted">Ownership Unverified</span>';
    const emBadge = h.emergency_capable === true
      ? '<span class="badge green"><i class="fa-solid fa-check"></i> Emergency Dept</span>'
      : h.emergency_capable === false
        ? '<span class="badge amber">No Emergency Dept Tagged</span>'
        : '<span class="badge muted">Call to confirm ER</span>';
    const dist = h.distance_km !== undefined ? `${h.distance_km} km away` : "";
    const phoneHtml = h.phone
      ? `<div><i class="fa-solid fa-phone" aria-hidden="true"></i> <a href="tel:${esc(h.phone)}">${esc(h.phone)}</a></div>`
      : `<div><i class="fa-solid fa-phone-slash" aria-hidden="true"></i> Phone not listed in source</div>`;
    const addrHtml = h.address
      ? `<div><i class="fa-solid fa-location-dot" aria-hidden="true"></i> ${esc(h.address)}</div>`
      : `<div><i class="fa-solid fa-location-dot" aria-hidden="true"></i> Coordinates: ${esc(h.lat.toFixed(4))}, ${esc(h.lon.toFixed(4))}</div>`;
    const specHtml = h.specialties
      ? `<div><i class="fa-solid fa-stethoscope" aria-hidden="true"></i> ${esc(h.specialties)}</div>`
      : "";

    return `<article class="card hospital-card">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:.5rem;flex-wrap:wrap">
        <h3>${esc(h.name)}</h3>
        ${typeBadge}
      </div>
      <div style="display:flex;gap:.4rem;flex-wrap:wrap">
        ${dist ? `<span class="badge green">${esc(dist)}</span>` : ""}
        ${emBadge}
      </div>
      <div class="hospital-meta">${addrHtml}${phoneHtml}${specHtml}</div>
      <div class="hospital-source">Source: <a href="${esc(h.source_url || "#")}" target="_blank" rel="noopener noreferrer">${esc(h.source_name || "OpenStreetMap")}</a> · Checked ${esc(fmtDate(h.verified_at) || "today")}</div>
      <div class="hospital-actions">
        <a class="btn btn-primary btn-sm" href="${esc(h.directions_url)}" target="_blank" rel="noopener noreferrer">
          <i class="fa-solid fa-diamond-turn-right" aria-hidden="true"></i> Directions
        </a>
        ${h.phone ? `<a class="btn btn-secondary btn-sm" href="tel:${esc(h.phone)}"><i class="fa-solid fa-phone" aria-hidden="true"></i> Call</a>` : ""}
      </div>
    </article>`;
  }

  function renderMap(center, hospitals) {
    if (typeof window.L === "undefined" || !center) {
      mapEl.hidden = true;
      return;
    }
    mapEl.hidden = false;
    if (!mapInstance) {
      mapInstance = L.map(mapEl).setView([center.lat, center.lon], 13);
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        attribution: "&copy; OpenStreetMap contributors",
      }).addTo(mapInstance);
      markersLayer = L.layerGroup().addTo(mapInstance);
    } else {
      mapInstance.setView([center.lat, center.lon], 13);
      markersLayer.clearLayers();
    }

    L.circleMarker([center.lat, center.lon], {
      radius: 8, color: "#1d4ed8", fillColor: "#2563eb", fillOpacity: 0.9,
    }).addTo(markersLayer).bindPopup("<strong>Search Location</strong>");

    hospitals.forEach(h => {
      const color = h.facility_type === "government" ? "#1d4ed8" : h.facility_type === "private" ? "#0891b2" : "#64748b";
      L.circleMarker([h.lat, h.lon], {
        radius: 7, color, fillColor: color, fillOpacity: 0.85,
      }).addTo(markersLayer).bindPopup(
        `<strong>${esc(h.name)}</strong><br>${esc(h.facility_type)} · ${h.distance_km !== undefined ? h.distance_km + " km" : ""}<br>` +
        `<a href="${esc(h.directions_url)}" target="_blank" rel="noopener noreferrer">Google Maps Directions</a>`
      );
    });
    setTimeout(() => mapInstance.invalidateSize(), 150);
  }

  function renderResults(data, label) {
    const govt = data.government_hospitals || [];
    const priv = data.private_hospitals || [];
    const all = data.hospitals || [];

    govtBadge.textContent = govt.length;
    privateBadge.textContent = priv.length;
    summaryEl.textContent = `Showing ${all.length} verified hospital(s) within ${data.radius_km || 8} km of ${label} (source: ${data.source || "OpenStreetMap"}).`;
    noteEl.textContent = data.note || noteEl.textContent;

    govtGrid.innerHTML = govt.length
      ? govt.map(hospitalCard).join("")
      : '<p class="muted">No government hospitals matched this filter within the selected radius. Try increasing the radius or clearing the specialty filter.</p>';
    privateGrid.innerHTML = priv.length
      ? priv.map(hospitalCard).join("")
      : '<p class="muted">No private or other hospitals matched this filter within the selected radius.</p>';

    resultsWrap.hidden = false;
    renderMap(data.center, all);
  }

  async function runByCoords(lat, lon, label = "your location") {
    lastCoords = { lat, lon, label };
    setLoading(true);
    try {
      const data = await Api.nearbyHospitals({
        lat, lon,
        radius: radiusSel.value,
        q: filterInput.value.trim(),
      });
      renderResults(data, label);
    } catch (err) {
      showErr(err.message || "Could not load nearby hospitals right now.");
    } finally {
      setLoading(false);
    }
  }

  async function runByQuery() {
    const loc = locInput.value.trim();
    if (!loc) {
      if (lastCoords) {
        return runByCoords(lastCoords.lat, lastCoords.lon, lastCoords.label);
      }
      showErr("Enter a city, area, or 6-digit PIN code — or click 'Use My Current Location'.");
      return;
    }
    setLoading(true);
    try {
      const data = await Api.searchHospitals({
        location: loc,
        radius: radiusSel.value,
        q: filterInput.value.trim(),
      });
      if (data.center) lastCoords = { lat: data.center.lat, lon: data.center.lon, label: data.resolved_location || loc };
      renderResults(data, data.resolved_location || loc);
    } catch (err) {
      showErr(err.message || "Could not find hospitals for that location.");
    } finally {
      setLoading(false);
    }
  }

  useLocBtn.addEventListener("click", () => {
    showErr("");
    if (!navigator.geolocation) {
      showErr("Geolocation is not supported by your browser. Please enter your city or PIN code manually.");
      return;
    }
    useLocBtn.disabled = true;
    useLocBtn.innerHTML = '<span class="spinner" style="width:16px;height:16px;border-width:2px"></span> Detecting…';
    navigator.geolocation.getCurrentPosition(
      pos => {
        useLocBtn.innerHTML = '<i class="fa-solid fa-location-crosshairs" aria-hidden="true"></i> Use My Current Location';
        runByCoords(pos.coords.latitude, pos.coords.longitude, "your GPS location");
      },
      err => {
        useLocBtn.disabled = false;
        useLocBtn.innerHTML = '<i class="fa-solid fa-location-crosshairs" aria-hidden="true"></i> Use My Current Location';
        toast("Location permission denied — enter your city or PIN code manually.", "info");
        showErr(
          err.code === 1
            ? "Location access was denied. Please type your city, area, or 6-digit PIN code above."
            : "Could not detect your GPS location. Please enter your city or PIN code manually."
        );
        locInput.focus();
      },
      { timeout: 10000, enableHighAccuracy: false }
    );
  });

  form.addEventListener("submit", e => {
    e.preventDefault();
    runByQuery();
  });

  const qp = new URLSearchParams(location.search);
  if (qp.get("q")) locInput.value = qp.get("q");
  if (qp.get("specialty")) filterInput.value = qp.get("specialty");
  if (qp.get("q")) runByQuery();
})();
