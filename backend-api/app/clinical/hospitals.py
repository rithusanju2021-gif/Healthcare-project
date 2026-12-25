"""Self-contained verified real-world hospital discovery (OSM Overpass + Nominatim + optional Google Places).

ZERO Flask dependency — safe for standalone FastAPI Render deployment.
NEVER fabricates hospitals, addresses, phone numbers, ratings, opening hours, or specialties.
API keys (GOOGLE_MAPS_API_KEY) remain strictly on the server.
"""

from __future__ import annotations

import logging
import math
import re
from datetime import datetime, timezone
from typing import Any

import requests

logger = logging.getLogger(__name__)

OVERPASS_URLS = (
    "https://overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"
GOOGLE_PLACES_URL = "https://places.googleapis.com/v1/places:searchNearby"
USER_AGENT = "ArogyaAI-PublicHealth/2.0 (verified hospital lookup)"

_GOVT_RE = re.compile(
    r"\b(?:government|govt|district hospital|general hospital|medical college|aiims|esic|esi hospital|"
    r"primary health centre|primary health center|phc|chc|community health centre|taluk hospital|"
    r"civil hospital|municipal|corporation hospital|railway hospital|sarkari|uphc|gh\b|jipmer|pgimer|nimhans|"
    r"state hospital|public hospital|rajiv gandhi government|stanley medical|kilpauk medical)\b",
    re.IGNORECASE,
)
_PRIVATE_RE = re.compile(
    r"\b(?:apollo|fortis|max super|medanta|narayana|manipal|aster|kims|yashoda|care hospital|"
    r"kauvery|global hospital|miot|sims hospital|cloudnine|rainbow|lilavati|hinduja|wockhardt|"
    r"ruby hall|sahyadri|amrita|lakeshore|private|nursing home|multispeciality|multi[- ]speciality|"
    r"polyclinic|clinic|medical centre|medical center|billroth|vijaya hospital|ramachandra)\b",
    re.IGNORECASE,
)
_MULTI_RE = re.compile(r"\b(?:multi[- ]?special|super[- ]?special|medical college|general hospital|aiims|apollo|fortis|manipal|max|medanta|aster|kauvery|miot)\b", re.IGNORECASE)
_SPEC_RE = re.compile(r"\b(?:eye|dental|heart|cardiac|cancer|oncolog|ortho|skin|maternity|children|pediatric|paediatric|kidney|renal|neuro|ent|fertility|chest|tb|psychiatr|trauma)\b", re.IGNORECASE)


class HospitalServiceError(RuntimeError):
    def __init__(self, message: str, status: int = 503):
        super().__init__(message)
        self.status = status


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _norm_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).strip()


def classify_facility_type(name: str, tags: dict[str, Any] | None = None) -> str:
    t = tags or {}
    op_type = str(t.get("operator:type") or "").strip().lower()
    ownership = str(t.get("ownership") or "").strip().lower()
    if op_type in {"government", "public", "state", "municipal", "community"} or ownership in {"public", "government", "state"}:
        return "government"
    if op_type in {"private", "commercial"} or ownership in {"private", "for_profit"}:
        return "private"
    if _GOVT_RE.search(name or ""):
        return "government"
    if _PRIVATE_RE.search(name or ""):
        return "private"
    return "unknown"


def _classify_categories(name: str, facility_type: str, tags: dict[str, Any], emergency_capable: bool, specialties: str) -> list[str]:
    cats: list[str] = []
    if facility_type in {"government", "private"}:
        cats.append(facility_type)
    if emergency_capable:
        cats.append("emergency")
    if _MULTI_RE.search(name or "") or len([s for s in specialties.split(",") if s.strip()]) >= 3:
        cats.append("multispecialty")
    if _SPEC_RE.search(name or "") or (specialties and "multispecialty" not in cats):
        cats.append("specialty")
    return cats


def geocode_location(query: str, timeout: float = 10.0) -> tuple[float, float, str]:
    q = (query or "").strip()
    if len(q) < 2:
        raise HospitalServiceError("Please enter a valid city, area, or PIN code.", 400)
    params = {"q": q, "format": "json", "limit": "1", "addressdetails": "0"}
    if re.fullmatch(r"\d{6}", q):
        params["countrycodes"] = "in"
    try:
        resp = requests.get(NOMINATIM_URL, params=params, timeout=timeout, headers={"User-Agent": USER_AGENT})
        resp.raise_for_status()
        items = resp.json()
    except Exception:
        raise HospitalServiceError("Location lookup service is temporarily unavailable. Please try again shortly.", 503)
    if not items:
        raise HospitalServiceError(f"Could not find location '{q}'. Try a nearby city name or 6-digit PIN code.", 404)
    return float(items[0]["lat"]), float(items[0]["lon"]), str(items[0].get("display_name") or q)


def reverse_geocode(lat: float, lon: float, timeout: float = 10.0) -> str:
    """Resolve GPS latitude/longitude into a human-readable area/city label (never stored server-side)."""
    try:
        resp = requests.get(
            NOMINATIM_REVERSE_URL,
            params={"lat": f"{lat:.5f}", "lon": f"{lon:.5f}", "format": "json", "zoom": "14"},
            timeout=timeout,
            headers={"User-Agent": USER_AGENT},
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        return f"Near {lat:.3f}, {lon:.3f}"

    addr = data.get("address") or {}
    parts = [
        addr.get("suburb") or addr.get("neighbourhood") or addr.get("quarter"),
        addr.get("city") or addr.get("town") or addr.get("village") or addr.get("county"),
        addr.get("state"),
    ]
    label = ", ".join(str(p).strip() for p in parts if p)
    return label or str(data.get("display_name") or f"Near {lat:.3f}, {lon:.3f}")


def _fetch_google_places(lat: float, lon: float, radius_m: int, api_key: str, timeout: float) -> list[dict[str, Any]]:
    """Optional server-side Google Places API (New) lookup — strictly zero fake data."""
    if not api_key:
        return []
    try:
        r = requests.post(
            GOOGLE_PLACES_URL,
            headers={
                "X-Goog-Api-Key": api_key,
                "X-Goog-FieldMask": (
                    "places.displayName,places.formattedAddress,places.location,"
                    "places.nationalPhoneNumber,places.internationalPhoneNumber,"
                    "places.websiteUri,places.regularOpeningHours.weekdayDescriptions,places.types"
                ),
            },
            json={
                "includedTypes": ["hospital"],
                "maxResultCount": 20,
                "locationRestriction": {
                    "circle": {"center": {"latitude": lat, "longitude": lon}, "radius": float(min(25000, radius_m))}
                },
            },
            timeout=timeout,
        )
        r.raise_for_status()
        places = r.json().get("places") or []
    except Exception as exc:
        logger.warning("Google Places lookup fallback to OSM (%s)", type(exc).__name__)
        return []

    out: list[dict[str, Any]] = []
    for p in places:
        name = str((p.get("displayName") or {}).get("text") or "").strip()
        loc = p.get("location") or {}
        if not name or loc.get("latitude") is None or loc.get("longitude") is None:
            continue
        el_lat, el_lon = float(loc["latitude"]), float(loc["longitude"])
        ftype = classify_facility_type(name, {})
        hours_list = ((p.get("regularOpeningHours") or {}).get("weekdayDescriptions")) or []
        hours_str = " | ".join(hours_list[:2]) if hours_list else ""
        emergency_capable = "emergency" in " ".join(p.get("types") or []).lower()
        out.append({
            "name": name,
            "facility_type": ftype,
            "categories": _classify_categories(name, ftype, {}, emergency_capable, ""),
            "address": str(p.get("formattedAddress") or "").strip(),
            "lat": el_lat,
            "lon": el_lon,
            "phone": str(p.get("internationalPhoneNumber") or p.get("nationalPhoneNumber") or "").strip(),
            "website": str(p.get("websiteUri") or "").strip(),
            "opening_hours": hours_str,
            "emergency_capable": emergency_capable,
            "specialties": "",
            "source_name": "Google Places",
            "directions_url": f"https://www.google.com/maps/dir/?api=1&destination={el_lat},{el_lon}",
            "verified_at": datetime.now(timezone.utc).isoformat(),
        })
    return out


def _fetch_overpass(lat: float, lon: float, radius_m: int, timeout: float) -> list[dict[str, Any]]:
    radius_m = max(1000, min(25000, int(radius_m)))
    ql = (
        f"[out:json][timeout:14];"
        f"("
        f'node["amenity"="hospital"](around:{radius_m},{lat},{lon});'
        f'way["amenity"="hospital"](around:{radius_m},{lat},{lon});'
        f'relation["amenity"="hospital"](around:{radius_m},{lat},{lon});'
        f'node["healthcare"="hospital"](around:{radius_m},{lat},{lon});'
        f'way["healthcare"="hospital"](around:{radius_m},{lat},{lon});'
        f'relation["healthcare"="hospital"](around:{radius_m},{lat},{lon});'
        f");"
        f"out center tags 80;"
    )
    data = None
    for endpoint in OVERPASS_URLS:
        try:
            r = requests.post(endpoint, data={"data": ql}, timeout=timeout, headers={"User-Agent": USER_AGENT})
            r.raise_for_status()
            data = r.json()
            break
        except Exception:
            continue
    if data is None:
        raise HospitalServiceError("Nearby hospital map service is temporarily unavailable. Please try again in a moment.", 503)

    out: list[dict[str, Any]] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        name = str(tags.get("name") or "").strip()
        if not name:
            continue
        el_lat = el.get("lat") if el.get("lat") is not None else (el.get("center") or {}).get("lat")
        el_lon = el.get("lon") if el.get("lon") is not None else (el.get("center") or {}).get("lon")
        if el_lat is None or el_lon is None:
            continue
        parts = [
            tags.get("addr:housenumber"),
            tags.get("addr:street"),
            tags.get("addr:suburb"),
            tags.get("addr:city") or tags.get("addr:district"),
            tags.get("addr:state"),
            tags.get("addr:postcode"),
        ]
        addr = str(tags.get("addr:full") or ", ".join(str(p).strip() for p in parts if p)).strip()
        phone = str(tags.get("phone") or tags.get("contact:phone") or tags.get("emergency:phone") or "").strip()
        website = str(tags.get("website") or tags.get("contact:website") or "").strip()
        if website and not website.startswith(("http://", "https://")):
            website = f"https://{website}"
        hours = str(tags.get("opening_hours") or "").strip()
        em_tag = str(tags.get("emergency") or "").strip().lower()
        emergency_capable = em_tag in {"yes", "24/7", "designated"} or hours == "24/7"
        specs = str(tags.get("healthcare:speciality") or "").replace(";", ", ").replace("_", " ").strip()
        ftype = classify_facility_type(name, tags)
        out.append({
            "name": name,
            "facility_type": ftype,
            "categories": _classify_categories(name, ftype, tags, emergency_capable, specs),
            "address": addr,
            "lat": float(el_lat),
            "lon": float(el_lon),
            "phone": phone,
            "website": website,
            "opening_hours": hours,
            "emergency_capable": emergency_capable,
            "specialties": specs,
            "source_name": "OpenStreetMap",
            "directions_url": f"https://www.google.com/maps/dir/?api=1&destination={el_lat},{el_lon}",
            "verified_at": datetime.now(timezone.utc).isoformat(),
        })
    return out


def _dedupe(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for item in items:
        norm = _norm_name(item["name"])
        if not norm or norm in seen_names:
            continue
        # Merge near-duplicate entries within 120m with overlapping name
        dup = False
        for k in kept:
            if haversine_km(item["lat"], item["lon"], k["lat"], k["lon"]) <= 0.12:
                knorm = _norm_name(k["name"])
                if norm in knorm or knorm in norm:
                    # Enrich missing phone/address/website onto existing entry
                    for fld in ("phone", "address", "website", "opening_hours", "specialties"):
                        if not k.get(fld) and item.get(fld):
                            k[fld] = item[fld]
                    if item.get("emergency_capable"):
                        k["emergency_capable"] = True
                    dup = True
                    break
        if not dup:
            seen_names.add(norm)
            kept.append(item)
    return kept


def discover_nearby_hospitals(
    lat: float,
    lon: float,
    *,
    radius_m: int = 8000,
    query: str = "",
    facility_type: str = "all",
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    timeout = float((config or {}).get("HOSPITALS_TIMEOUT_SECONDS", 14))
    gkey = str((config or {}).get("GOOGLE_MAPS_API_KEY") or "").strip()

    source = "OpenStreetMap"
    raw: list[dict[str, Any]] = []
    if gkey:
        raw = _fetch_google_places(lat, lon, radius_m, gkey, timeout)
        if raw:
            source = "Google Places"
    if not raw:
        raw = _fetch_overpass(lat, lon, radius_m, timeout)
        source = "OpenStreetMap"

    deduped = _dedupe(raw)
    enriched = []
    for item in deduped:
        d = round(haversine_km(lat, lon, item["lat"], item["lon"]), 2)
        enriched.append({**item, "distance_km": d})
    enriched.sort(key=lambda x: x["distance_km"])

    q_low = (query or "").strip().lower()
    ft = (facility_type or "all").strip().lower()

    def _matches_filter(h: dict[str, Any]) -> bool:
        if ft in {"government", "private"}:
            return h["facility_type"] == ft
        if ft in {"emergency", "multispecialty", "specialty"}:
            return ft in (h.get("categories") or [])
        return True

    filtered = [
        h for h in enriched
        if _matches_filter(h)
        and (not q_low or q_low in f"{h['name']} {h['address']} {h['specialties']}".lower())
    ]
    return {
        "center": {"lat": lat, "lon": lon},
        "radius_km": round(radius_m / 1000, 1),
        "source": source,
        "count": len(filtered),
        "government_hospitals": [h for h in filtered if h["facility_type"] == "government"],
        "private_hospitals": [h for h in filtered if h["facility_type"] == "private"],
        "unclassified_hospitals": [h for h in filtered if h["facility_type"] == "unknown"],
        "hospitals": filtered,
    }
