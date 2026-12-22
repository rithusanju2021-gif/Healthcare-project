"""Real verified nearby hospital discovery service.

Uses OpenStreetMap Overpass API + Nominatim geocoding (keyless, real-world data)
and optionally Google Places API when GOOGLE_MAPS_API_KEY is configured.
NEVER fabricates hospitals, addresses, phone numbers, open hours, or specialties.
"""

from __future__ import annotations

import logging
import math
import re
from typing import Any

import requests

from app.extensions import db
from app.models import HospitalRecord, utcnow

logger = logging.getLogger(__name__)

OVERPASS_URLS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "ArogyaAI-PublicHealth/1.0 (verified hospital lookup)"

_GOVT_NAME_RE = re.compile(
    r"\b(?:government|govt|district hospital|general hospital|medical college|aiims|esic|esi hospital|"
    r"primary health centre|primary health center|phc|chc|community health centre|taluk hospital|"
    r"civil hospital|municipal|corporation hospital|railway hospital|army hospital|military hospital|"
    r"cantonment hospital|sarkari|uphc|sub[- ]?district hospital|gh\b|stanley medical|rajiv gandhi government|"
    r"madras medical|victoria hospital|bowring|osmania|gandhi hospital|safdarjung|ram manohar lohia|"
    r"sawai man singh|king george|nizam'?s institute|nims|jipmer|pgimer|nimhans)\b",
    re.IGNORECASE,
)

_PRIVATE_NAME_RE = re.compile(
    r"\b(?:apollo|fortis|max super|medanta|narayana|manipal|aster|kims|yashoda|care hospital|"
    r"kauvery|global hospital|miot|simshospital|sims hospital|columbia asia|cloudnine|rainbow children|"
    r"lilavati|kokilaben|hinduja|breach candy|wockhardt|ruby hall|sahyadri|amrita|lakshore|lakeshore|"
    r"private|nursing home|multispeciality|multi[- ]speciality|polyclinic|clinic)\b",
    re.IGNORECASE,
)


class HospitalServiceError(RuntimeError):
    """Raised when external maps/places APIs are unavailable or input is invalid."""

    def __init__(self, message: str, status: int = 503):
        super().__init__(message)
        self.status = status


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def classify_facility_type(name: str, tags: dict[str, Any] | None = None) -> str:
    """Classify hospital honestly into government | private | unknown based on real tags/names."""
    t = tags or {}
    op_type = str(t.get("operator:type") or "").strip().lower()
    ownership = str(t.get("ownership") or "").strip().lower()
    operator = str(t.get("operator") or "").strip().lower()

    if op_type in {"government", "public", "state", "municipal", "community"} or ownership in {"public", "government", "state"}:
        return "government"
    if op_type in {"private", "commercial"} or ownership in {"private", "for_profit"}:
        return "private"
    if any(k in operator for k in ("government", "govt", "ministry of health", "corporation", "municipal", "state health", "railways")):
        return "government"
    if _GOVT_NAME_RE.search(name or ""):
        return "government"
    if _PRIVATE_NAME_RE.search(name or ""):
        return "private"
    return "private" if op_type == "ngo" or "trust" in operator else "unknown"


def _build_osm_address(tags: dict[str, Any]) -> tuple[str, str, str]:
    parts = [
        tags.get("addr:housenumber"),
        tags.get("addr:street"),
        tags.get("addr:suburb") or tags.get("addr:neighbourhood"),
        tags.get("addr:city") or tags.get("addr:town") or tags.get("addr:village"),
        tags.get("addr:state"),
        tags.get("addr:postcode"),
    ]
    cleaned = [str(p).strip() for p in parts if p and str(p).strip()]
    full_addr = tags.get("addr:full") or ", ".join(cleaned)
    city = str(tags.get("addr:city") or tags.get("addr:town") or tags.get("addr:district") or "").strip()
    pincode = str(tags.get("addr:postcode") or "").strip()
    return str(full_addr).strip(), city, pincode


def geocode_location(query: str, timeout: float = 10.0) -> tuple[float, float, str]:
    """Resolve a city, area, or PIN code via OpenStreetMap Nominatim."""
    q = (query or "").strip()
    if len(q) < 2:
        raise HospitalServiceError("Please enter a valid city, area, or PIN code.", 400)
    params = {"q": q, "format": "json", "limit": "1", "countrycodes": "in" if re.fullmatch(r"\d{6}", q) else ""}
    if not params["countrycodes"]:
        params.pop("countrycodes")
    try:
        resp = requests.get(
            NOMINATIM_URL,
            params=params,
            timeout=timeout,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        resp.raise_for_status()
        items = resp.json()
    except Exception as exc:
        logger.warning("Nominatim geocoding failed (%s)", type(exc).__name__)
        raise HospitalServiceError("Location lookup service is temporarily unavailable. Please try coordinates or retry shortly.", 503)

    if not items:
        raise HospitalServiceError(f"Could not find location '{q}'. Try a nearby city name or 6-digit PIN code.", 404)

    top = items[0]
    return float(top["lat"]), float(top["lon"]), str(top.get("display_name") or q)


def _upsert_cache(item: dict[str, Any]) -> HospitalRecord:
    existing = HospitalRecord.query.filter_by(external_id=item["external_id"]).first()
    if existing is None:
        existing = HospitalRecord(external_id=item["external_id"])
        db.session.add(existing)
    existing.name = item["name"][:220]
    existing.facility_type = item["facility_type"]
    existing.address = item["address"]
    existing.city = item["city"][:120]
    existing.pincode = item["pincode"][:20]
    existing.lat = float(item["lat"])
    existing.lon = float(item["lon"])
    existing.phone = item["phone"][:64]
    existing.emergency_capable = item["emergency_capable"]
    existing.specialties = item["specialties"]
    existing.source_name = item["source_name"][:80]
    existing.source_url = item["source_url"][:400]
    existing.verified_at = utcnow()
    return existing


def _fetch_overpass(lat: float, lon: float, radius_m: int, timeout: float) -> list[dict[str, Any]]:
    radius_m = max(1000, min(25000, int(radius_m)))
    ql = (
        f'[out:json][timeout:12];'
        f'(node["amenity"="hospital"](around:{radius_m},{lat},{lon});'
        f'way["amenity"="hospital"](around:{radius_m},{lat},{lon});'
        f'relation["amenity"="hospital"](around:{radius_m},{lat},{lon}););'
        f'out center tags 60;'
    )
    last_exc = None
    data = None
    for endpoint in OVERPASS_URLS:
        try:
            resp = requests.post(
                endpoint,
                data={"data": ql},
                timeout=timeout,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            )
            resp.raise_for_status()
            data = resp.json()
            break
        except Exception as exc:
            last_exc = exc
            logger.info("Overpass endpoint %s failed (%s)", endpoint, type(exc).__name__)
    if data is None:
        raise HospitalServiceError(
            "Verified hospital lookup service (OpenStreetMap Overpass) is temporarily unavailable. Please try again shortly.",
            503,
        ) from last_exc

    results: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        name = str(tags.get("name") or "").strip()
        if not name:
            continue
        el_lat = el.get("lat") if el.get("lat") is not None else (el.get("center") or {}).get("lat")
        el_lon = el.get("lon") if el.get("lon") is not None else (el.get("center") or {}).get("lon")
        if el_lat is None or el_lon is None:
            continue
        norm_key = name.lower()
        if norm_key in seen_names:
            continue
        seen_names.add(norm_key)

        address, city, pincode = _build_osm_address(tags)
        phone = str(tags.get("phone") or tags.get("contact:phone") or "").strip()
        em_tag = str(tags.get("emergency") or "").strip().lower()
        emergency_capable = True if em_tag == "yes" else (False if em_tag == "no" else None)
        specialties = str(tags.get("healthcare:speciality") or "").replace(";", ", ").strip()
        ext_id = f"osm:{el.get('type', 'node')}:{el.get('id')}"
        osm_url = f"https://www.openstreetmap.org/{el.get('type', 'node')}/{el.get('id')}"
        ftype = classify_facility_type(name, tags)

        results.append(
            {
                "external_id": ext_id,
                "name": name,
                "facility_type": ftype,
                "address": address,
                "city": city,
                "pincode": pincode,
                "lat": float(el_lat),
                "lon": float(el_lon),
                "phone": phone,
                "emergency_capable": emergency_capable,
                "specialties": specialties,
                "source_name": "OpenStreetMap",
                "source_url": osm_url,
            }
        )
    return results


def _fetch_google_places(lat: float, lon: float, radius_m: int, api_key: str, timeout: float) -> list[dict[str, Any]]:
    """Optional Google Places Nearby Search enhancement when GOOGLE_MAPS_API_KEY is configured."""
    if not api_key:
        return []
    try:
        resp = requests.get(
            "https://maps.googleapis.com/maps/api/place/nearbysearch/json",
            params={
                "location": f"{lat},{lon}",
                "radius": str(max(1000, min(25000, int(radius_m)))),
                "type": "hospital",
                "key": api_key,
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("status") not in {"OK", "ZERO_RESULTS"}:
            return []
    except Exception as exc:
        logger.warning("Google Places lookup failed (%s)", type(exc).__name__)
        return []

    out: list[dict[str, Any]] = []
    for place in (payload.get("results") or [])[:40]:
        name = str(place.get("name") or "").strip()
        loc = ((place.get("geometry") or {}).get("location")) or {}
        if not name or loc.get("lat") is None or loc.get("lng") is None:
            continue
        pid = place.get("place_id") or name.lower()
        out.append(
            {
                "external_id": f"gplaces:{pid}",
                "name": name,
                "facility_type": classify_facility_type(name),
                "address": str(place.get("vicinity") or "").strip(),
                "city": "",
                "pincode": "",
                "lat": float(loc["lat"]),
                "lon": float(loc["lng"]),
                "phone": "",
                "emergency_capable": None,
                "specialties": "",
                "source_name": "Google Places",
                "source_url": f"https://www.google.com/maps/search/?api=1&query={loc['lat']},{loc['lng']}&query_place_id={pid}",
            }
        )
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
    """Fetch real hospitals near (lat, lon), classify Govt vs Private, cache & sort by distance."""
    cfg = config or {}
    timeout = float(cfg.get("HOSPITALS_TIMEOUT_SECONDS", 12))
    gkey = (cfg.get("GOOGLE_MAPS_API_KEY") or "").strip()

    raw_items: list[dict[str, Any]] = []
    provider_used = "OpenStreetMap"
    if gkey:
        raw_items = _fetch_google_places(lat, lon, radius_m, gkey, timeout)
        if raw_items:
            provider_used = "Google Places"
    if not raw_items:
        raw_items = _fetch_overpass(lat, lon, radius_m, timeout)
        provider_used = "OpenStreetMap"

    cached_records: list[tuple[float, dict[str, Any]]] = []
    for item in raw_items:
        dist = haversine_km(lat, lon, item["lat"], item["lon"])
        try:
            rec = _upsert_cache(item)
            db.session.flush()
            serialized = rec.to_dict(distance_km=dist)
        except Exception:
            db.session.rollback()
            serialized = {
                **item,
                "distance_km": round(dist, 2),
                "directions_url": f"https://www.google.com/maps/dir/?api=1&destination={item['lat']},{item['lon']}",
                "verified_at": utcnow().isoformat(),
            }
        cached_records.append((dist, serialized))

    try:
        db.session.commit()
    except Exception:
        db.session.rollback()

    q_low = (query or "").strip().lower()
    ftype_filter = (facility_type or "all").strip().lower()
    filtered = []
    for dist, item in sorted(cached_records, key=lambda pair: pair[0]):
        if ftype_filter in {"government", "private", "unknown"} and item["facility_type"] != ftype_filter:
            continue
        if q_low and q_low not in f"{item['name']} {item['address']} {item['specialties']}".lower():
            continue
        filtered.append(item)

    government = [h for h in filtered if h["facility_type"] == "government"]
    private = [h for h in filtered if h["facility_type"] != "government"]

    return {
        "center": {"lat": lat, "lon": lon},
        "radius_km": round(radius_m / 1000, 1),
        "source": provider_used,
        "count": len(filtered),
        "government_hospitals": government,
        "private_hospitals": private,
        "hospitals": filtered,
        "note": (
            "Hospital details come from live external map data. "
            "Ownership, emergency availability, and contact numbers should be confirmed directly by phone when possible. "
            "In a life-threatening emergency in India, call 112 or 108 immediately."
        ),
    }
