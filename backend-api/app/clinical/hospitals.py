"""Self-contained verified real-world healthcare facility discovery (OSM Overpass + Nominatim).

Features:
- Free, open-source OpenStreetMap data ONLY (optional server-side Google Places if key is provided).
- Supports hospitals, government/private hospitals, PHCs/CHCs, clinics, diagnostic centres & pharmacies.
- Thread-safe TTL response caching + retry backoff (respects Nominatim/Overpass usage policies).
- Structured reverse geocoding (city, district, state, postal_code, country).
- Honest specialty-aware recommendation (never claims a hospital has a specialty without OSM data).
- ZERO fabricated names, addresses, phone numbers, ratings, or bed availability.
"""

from __future__ import annotations

import logging
import math
import re
import threading
import time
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
USER_AGENT = "ArogyaAI-PublicHealth/2.0 (https://github.com/arogya-ai; non-commercial awareness)"
COVERAGE_NOTICE = (
    "OpenStreetMap is community-maintained and may not list every healthcare facility, "
    "specialty, or phone number. Confirm hours and availability directly before visiting."
)

# Simple thread-safe TTL caches (respects OSM rate limits; zero extra infra required)
_CACHE_LOCK = threading.Lock()
_OVERPASS_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_GEO_CACHE: dict[str, tuple[float, Any]] = {}
OVERPASS_TTL_S = 300.0   # 5 minutes
GEO_TTL_S = 1800.0       # 30 minutes

_GOVT_RE = re.compile(
    r"\b(?:government|govt|district hospital|general hospital|medical college|aiims|esic|esi hospital|"
    r"civil hospital|municipal|corporation hospital|railway hospital|sarkari|gh\b|jipmer|pgimer|nimhans|"
    r"state hospital|public hospital|rajiv gandhi government|stanley medical|kilpauk medical)\b",
    re.IGNORECASE,
)
_PHC_CHC_RE = re.compile(
    r"\b(?:primary health cent(?:re|er)|community health cent(?:re|er)|urban primary health|phc|chc|uphc|taluk hospital|health post|sub[- ]?centre)\b",
    re.IGNORECASE,
)
_DIAG_RE = re.compile(
    r"\b(?:diagnostic|pathology|scan cent(?:re|er)|mri|ct scan|x[- ]?ray|blood lab|laboratory|labs\b|microbiolog|metropolis|thyrocare|lal path|neuberg|aarthi scans)\b",
    re.IGNORECASE,
)
_PRIVATE_RE = re.compile(
    r"\b(?:apollo|fortis|max super|medanta|narayana|manipal|aster|kims|yashoda|care hospital|"
    r"kauvery|global hospital|miot|sims hospital|cloudnine|rainbow|lilavati|hinduja|wockhardt|"
    r"ruby hall|sahyadri|amrita|lakeshore|private|nursing home|multispeciality|multi[- ]speciality|"
    r"polyclinic|medical centre|medical center|billroth|vijaya hospital|ramachandra)\b",
    re.IGNORECASE,
)
_MULTI_RE = re.compile(r"\b(?:multi[- ]?special|super[- ]?special|medical college|general hospital|aiims|apollo|fortis|manipal|max|medanta|aster|kauvery|miot)\b", re.IGNORECASE)
_SPEC_RE = re.compile(r"\b(?:eye|dental|heart|cardiac|cancer|oncolog|ortho|skin|derma|maternity|children|pediatric|paediatric|kidney|renal|neuro|ent|fertility|chest|lung|pulmon|tb|psychiatr|trauma|gastro|endocrin)\b", re.IGNORECASE)

SPECIALTY_TERMS: dict[str, tuple[str, ...]] = {
    "dermatologist": ("dermatolog", "skin", "derma"),
    "cardiologist": ("cardiolog", "heart", "cardiac"),
    "neurologist": ("neurolog", "neuro", "brain", "nerve"),
    "orthopedic": ("orthop", "bone", "joint", "spine"),
    "pediatrician": ("p?ediatri", "child", "kids", "neonat"),
    "gynecologist": ("gyn[ae]colog", "maternit", "obstetr", "women"),
    "ent": ("ent", "otolaryng", "ear", "nose", "throat"),
    "ophthalmologist": ("ophthalm", "eye", "vision", "retina"),
    "dentist": ("dent", "oral", "orthodont"),
    "psychiatrist": ("psychiatr", "mental", "psycholog"),
    "gastroenterologist": ("gastro", "digest", "liver"),
    "pulmonologist": ("pulmon", "chest", "lung", "respirat", "tb", "asthma"),
    "endocrinologist": ("endocrin", "diabet", "thyroid"),
    "nephrologist": ("nephrol", "kidney", "renal", "dialysis"),
    "oncologist": ("oncolog", "cancer", "tumor"),
    "general physician": ("general", "physician", "internal medicine", "family"),
}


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


def _cache_get(store: dict, key: str, ttl: float):
    with _CACHE_LOCK:
        entry = store.get(key)
        if not entry:
            return None
        ts, val = entry
        if (time.monotonic() - ts) > ttl:
            store.pop(key, None)
            return None
        return val


def _cache_set(store: dict, key: str, val: Any, max_items: int = 200) -> None:
    with _CACHE_LOCK:
        if len(store) >= max_items:
            oldest = min(store.items(), key=lambda kv: kv[1][0])[0]
            store.pop(oldest, None)
        store[key] = (time.monotonic(), val)


def classify_facility_type(name: str, tags: dict[str, Any] | None = None) -> str:
    t = tags or {}
    amenity = str(t.get("amenity") or "").strip().lower()
    healthcare = str(t.get("healthcare") or "").strip().lower()
    op_type = str(t.get("operator:type") or "").strip().lower()
    ownership = str(t.get("ownership") or "").strip().lower()

    if amenity == "pharmacy" or healthcare == "pharmacy":
        return "pharmacy"
    if healthcare in {"laboratory", "blood_bank", "imaging"} or _DIAG_RE.search(name or ""):
        return "diagnostic"
    if _PHC_CHC_RE.search(name or ""):
        return "phc_chc"
    if (amenity == "clinic" or healthcare == "clinic") and amenity != "hospital" and healthcare != "hospital":
        return "clinic"
    if op_type in {"government", "public", "state", "municipal", "community"} or ownership in {"public", "government", "state"}:
        return "government"
    if op_type in {"private", "commercial"} or ownership in {"private", "for_profit"}:
        return "private"
    if _GOVT_RE.search(name or ""):
        return "government"
    if _PRIVATE_RE.search(name or ""):
        return "private"
    return "unknown"


def _classify_categories(name: str, facility_type: str, emergency_capable: bool, specialties: str) -> list[str]:
    cats: list[str] = []
    if facility_type in {"government", "private", "phc_chc", "clinic", "diagnostic", "pharmacy"}:
        cats.append(facility_type)
    if emergency_capable:
        cats.append("emergency")
    if facility_type in {"government", "private", "unknown"}:
        if _MULTI_RE.search(name or "") or len([s for s in specialties.split(",") if s.strip()]) >= 3:
            cats.append("multispecialty")
        if _SPEC_RE.search(name or "") or (specialties and "multispecialty" not in cats):
            cats.append("specialty")
    return cats


def _matches_specialty(item: dict[str, Any], specialty_key: str) -> bool:
    sk = (specialty_key or "").strip().lower()
    if not sk:
        return False
    hay = f"{item.get('name', '')} {item.get('specialties', '')}".lower()
    pats = SPECIALTY_TERMS.get(sk) or (re.escape(sk),)
    return any(re.search(p, hay, re.IGNORECASE) for p in pats)


def geocode_location(query: str, timeout: float = 10.0) -> tuple[float, float, str]:
    q = (query or "").strip()
    if len(q) < 2:
        raise HospitalServiceError("Please enter a valid city, area, or PIN code.", 400)
    ckey = f"fwd:{q.lower()}"
    cached = _cache_get(_GEO_CACHE, ckey, GEO_TTL_S)
    if cached is not None:
        return cached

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
    res = (float(items[0]["lat"]), float(items[0]["lon"]), str(items[0].get("display_name") or q))
    _cache_set(_GEO_CACHE, ckey, res)
    return res


def reverse_geocode_structured(lat: float, lon: float, timeout: float = 10.0) -> dict[str, str]:
    """Resolve GPS latitude/longitude into structured area details (city, district, state, postal_code, country)."""
    ckey = f"rev:{round(lat, 3)},{round(lon, 3)}"
    cached = _cache_get(_GEO_CACHE, ckey, GEO_TTL_S)
    if cached is not None:
        return cached

    fallback = {
        "label": f"Near {lat:.3f}, {lon:.3f}",
        "city": "",
        "district": "",
        "state": "",
        "postal_code": "",
        "country": "",
    }
    try:
        resp = requests.get(
            NOMINATIM_REVERSE_URL,
            params={"lat": f"{lat:.5f}", "lon": f"{lon:.5f}", "format": "json", "zoom": "14", "addressdetails": "1"},
            timeout=timeout,
            headers={"User-Agent": USER_AGENT},
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        return fallback

    addr = data.get("address") or {}
    suburb = str(addr.get("suburb") or addr.get("neighbourhood") or addr.get("quarter") or "").strip()
    city = str(addr.get("city") or addr.get("town") or addr.get("village") or "").strip()
    district = str(addr.get("state_district") or addr.get("county") or "").strip()
    state = str(addr.get("state") or "").strip()
    postal_code = str(addr.get("postcode") or "").strip()
    country = str(addr.get("country") or "").strip()
    label = ", ".join(p for p in (suburb, city or district, state) if p) or str(data.get("display_name") or fallback["label"])
    out = {
        "label": label,
        "city": city,
        "district": district,
        "state": state,
        "postal_code": postal_code,
        "country": country,
    }
    _cache_set(_GEO_CACHE, ckey, out)
    return out


def reverse_geocode(lat: float, lon: float, timeout: float = 10.0) -> str:
    return reverse_geocode_structured(lat, lon, timeout=timeout)["label"]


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
        emergency_capable = "emergency" in " ".join(p.get("types") or []).lower()
        out.append({
            "name": name,
            "facility_type": ftype,
            "categories": _classify_categories(name, ftype, emergency_capable, ""),
            "address": str(p.get("formattedAddress") or "").strip(),
            "lat": el_lat,
            "lon": el_lon,
            "phone": str(p.get("internationalPhoneNumber") or p.get("nationalPhoneNumber") or "").strip(),
            "website": str(p.get("websiteUri") or "").strip(),
            "opening_hours": " | ".join(hours_list[:2]) if hours_list else "",
            "emergency_capable": emergency_capable,
            "specialties": "",
            "source_name": "Google Places",
            "directions_url": f"https://www.google.com/maps/dir/?api=1&destination={el_lat},{el_lon}",
            "verified_at": datetime.now(timezone.utc).isoformat(),
        })
    return out


def _fetch_overpass(lat: float, lon: float, radius_m: int, timeout: float, include_extended: bool = True) -> list[dict[str, Any]]:
    radius_m = max(1000, min(25000, int(radius_m)))
    # Round to ~100m grid so nearby repeated requests share cached Overpass results politely
    ckey = f"ov:{round(lat, 3)},{round(lon, 3)}:{radius_m}:{int(include_extended)}"
    cached = _cache_get(_OVERPASS_CACHE, ckey, OVERPASS_TTL_S)
    if cached is not None:
        return [dict(item) for item in cached]

    extended_ql = ""
    if include_extended:
        extended_ql = (
            f'node["amenity"="clinic"](around:{radius_m},{lat},{lon});'
            f'way["amenity"="clinic"](around:{radius_m},{lat},{lon});'
            f'node["healthcare"="laboratory"](around:{radius_m},{lat},{lon});'
            f'node["amenity"="pharmacy"](around:{radius_m},{lat},{lon});'
        )
    ql = (
        f"[out:json][timeout:14];"
        f"("
        f'node["amenity"="hospital"](around:{radius_m},{lat},{lon});'
        f'way["amenity"="hospital"](around:{radius_m},{lat},{lon});'
        f'relation["amenity"="hospital"](around:{radius_m},{lat},{lon});'
        f'node["healthcare"="hospital"](around:{radius_m},{lat},{lon});'
        f'way["healthcare"="hospital"](around:{radius_m},{lat},{lon});'
        f"{extended_ql}"
        f");"
        f"out center tags 120;"
    )

    data = None
    for idx, endpoint in enumerate(OVERPASS_URLS):
        try:
            r = requests.post(endpoint, data={"data": ql}, timeout=timeout, headers={"User-Agent": USER_AGENT})
            r.raise_for_status()
            data = r.json()
            break
        except Exception:
            if idx < len(OVERPASS_URLS) - 1:
                time.sleep(0.35 * (idx + 1))
            continue
    if data is None:
        raise HospitalServiceError("Nearby healthcare map service is temporarily unavailable. Please retry shortly.", 503)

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
            "categories": _classify_categories(name, ftype, emergency_capable, specs),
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
    _cache_set(_OVERPASS_CACHE, ckey, out)
    return [dict(item) for item in out]


def _dedupe(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for item in items:
        norm = _norm_name(item["name"])
        if not norm or norm in seen_names:
            continue
        dup = False
        for k in kept:
            if haversine_km(item["lat"], item["lon"], k["lat"], k["lon"]) <= 0.12:
                knorm = _norm_name(k["name"])
                if norm in knorm or knorm in norm:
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
    specialty: str = "",
    include_extended: bool = True,
    limit: int = 80,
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
        raw = _fetch_overpass(lat, lon, radius_m, timeout, include_extended=include_extended)
        source = "OpenStreetMap"

    deduped = _dedupe(raw)
    enriched = []
    for item in deduped:
        d = round(haversine_km(lat, lon, item["lat"], item["lon"]), 2)
        sp_match = _matches_specialty(item, specialty) if specialty else False
        enriched.append({**item, "distance_km": d, "specialty_match": sp_match})

    # If a specialty is requested, place honestly documented specialty matches first, then sort by distance!
    if specialty:
        enriched.sort(key=lambda x: (0 if x["specialty_match"] else 1, x["distance_km"]))
    else:
        enriched.sort(key=lambda x: x["distance_km"])

    q_low = (query or "").strip().lower()
    ft = (facility_type or "all").strip().lower()

    def _matches_filter(h: dict[str, Any]) -> bool:
        if ft in {"government", "private", "phc_chc", "clinic", "diagnostic", "pharmacy"}:
            return h["facility_type"] == ft
        if ft in {"emergency", "multispecialty", "specialty"}:
            return ft in (h.get("categories") or [])
        return True

    filtered = [
        h for h in enriched
        if _matches_filter(h)
        and (not q_low or q_low in f"{h['name']} {h['address']} {h['specialties']}".lower())
    ][:max(10, min(120, limit))]

    specialty_matches_count = sum(1 for h in filtered if h.get("specialty_match"))
    return {
        "center": {"lat": lat, "lon": lon},
        "radius_km": round(radius_m / 1000, 1),
        "source": source,
        "coverage_notice": COVERAGE_NOTICE,
        "specialty_requested": specialty or None,
        "specialty_verified_matches": specialty_matches_count,
        "count": len(filtered),
        "government_hospitals": [h for h in filtered if h["facility_type"] in {"government", "phc_chc"}],
        "private_hospitals": [h for h in filtered if h["facility_type"] == "private"],
        "unclassified_hospitals": [h for h in filtered if h["facility_type"] == "unknown"],
        "clinics_and_services": [h for h in filtered if h["facility_type"] in {"clinic", "diagnostic", "pharmacy"}],
        "hospitals": filtered,
    }
