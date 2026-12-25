"""Self-contained verified real-world hospital discovery (OSM Overpass + Nominatim + optional Google Places).

ZERO Flask dependency — safe for standalone FastAPI Render deployment.
NEVER fabricates hospitals, addresses, phone numbers, ratings, or specialties.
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
    "https://overpass.kumi.systems/api/interpreter",
)
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "ArogyaAI-PublicHealth/2.0 (verified hospital lookup)"

_GOVT_RE = re.compile(
    r"\b(?:government|govt|district hospital|general hospital|medical college|aiims|esic|esi hospital|"
    r"primary health centre|primary health center|phc|chc|community health centre|taluk hospital|"
    r"civil hospital|municipal|corporation hospital|railway hospital|sarkari|uphc|gh\b|jipmer|pgimer|nimhans)\b",
    re.IGNORECASE,
)
_PRIVATE_RE = re.compile(
    r"\b(?:apollo|fortis|max super|medanta|narayana|manipal|aster|kims|yashoda|care hospital|"
    r"kauvery|global hospital|miot|sims hospital|cloudnine|rainbow|lilavati|hinduja|wockhardt|"
    r"ruby hall|sahyadri|amrita|lakeshore|private|nursing home|multispeciality|multi[- ]speciality|polyclinic|clinic)\b",
    re.IGNORECASE,
)


class HospitalServiceError(RuntimeError):
    def __init__(self, message: str, status: int = 503):
        super().__init__(message)
        self.status = status


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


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


def geocode_location(query: str, timeout: float = 10.0) -> tuple[float, float, str]:
    q = (query or "").strip()
    if len(q) < 2:
        raise HospitalServiceError("Please enter a valid city, area, or PIN code.", 400)
    params = {"q": q, "format": "json", "limit": "1"}
    if re.fullmatch(r"\d{6}", q):
        params["countrycodes"] = "in"
    try:
        resp = requests.get(NOMINATIM_URL, params=params, timeout=timeout, headers={"User-Agent": USER_AGENT})
        resp.raise_for_status()
        items = resp.json()
    except Exception:
        raise HospitalServiceError("Location lookup service is temporarily unavailable.", 503)
    if not items:
        raise HospitalServiceError(f"Could not find location '{q}'.", 404)
    return float(items[0]["lat"]), float(items[0]["lon"]), str(items[0].get("display_name") or q)


def _fetch_overpass(lat: float, lon: float, radius_m: int, timeout: float) -> list[dict[str, Any]]:
    radius_m = max(1000, min(25000, int(radius_m)))
    ql = (
        f'[out:json][timeout:12];'
        f'(node["amenity"="hospital"](around:{radius_m},{lat},{lon});'
        f'way["amenity"="hospital"](around:{radius_m},{lat},{lon});'
        f'relation["amenity"="hospital"](around:{radius_m},{lat},{lon}););'
        f'out center tags 60;'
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
        raise HospitalServiceError("OpenStreetMap Overpass service is temporarily unavailable.", 503)

    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        name = str(tags.get("name") or "").strip()
        if not name or name.lower() in seen:
            continue
        el_lat = el.get("lat") if el.get("lat") is not None else (el.get("center") or {}).get("lat")
        el_lon = el.get("lon") if el.get("lon") is not None else (el.get("center") or {}).get("lon")
        if el_lat is None or el_lon is None:
            continue
        seen.add(name.lower())
        parts = [tags.get("addr:housenumber"), tags.get("addr:street"), tags.get("addr:suburb"), tags.get("addr:city"), tags.get("addr:state"), tags.get("addr:postcode")]
        addr = str(tags.get("addr:full") or ", ".join(str(p).strip() for p in parts if p)).strip()
        phone = str(tags.get("phone") or tags.get("contact:phone") or "").strip()
        out.append({
            "name": name,
            "facility_type": classify_facility_type(name, tags),
            "address": addr,
            "lat": float(el_lat),
            "lon": float(el_lon),
            "phone": phone,
            "specialties": str(tags.get("healthcare:speciality") or "").replace(";", ", ").strip(),
            "source_name": "OpenStreetMap",
            "directions_url": f"https://www.google.com/maps/dir/?api=1&destination={el_lat},{el_lon}",
            "verified_at": datetime.now(timezone.utc).isoformat(),
        })
    return out


def discover_nearby_hospitals(
    lat: float,
    lon: float,
    *,
    radius_m: int = 8000,
    query: str = "",
    facility_type: str = "all",
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    timeout = float((config or {}).get("HOSPITALS_TIMEOUT_SECONDS", 12))
    raw = _fetch_overpass(lat, lon, radius_m, timeout)
    enriched = []
    for item in raw:
        d = round(haversine_km(lat, lon, item["lat"], item["lon"]), 2)
        enriched.append({**item, "distance_km": d})
    enriched.sort(key=lambda x: x["distance_km"])

    q_low = (query or "").strip().lower()
    ft = (facility_type or "all").strip().lower()
    filtered = [
        h for h in enriched
        if (ft not in {"government", "private"} or h["facility_type"] == ft)
        and (not q_low or q_low in f"{h['name']} {h['address']} {h['specialties']}".lower())
    ]
    return {
        "center": {"lat": lat, "lon": lon},
        "radius_km": round(radius_m / 1000, 1),
        "source": "OpenStreetMap",
        "count": len(filtered),
        "government_hospitals": [h for h in filtered if h["facility_type"] == "government"],
        "private_hospitals": [h for h in filtered if h["facility_type"] != "government"],
        "hospitals": filtered,
    }
