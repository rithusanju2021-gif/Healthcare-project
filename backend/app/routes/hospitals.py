"""Real verified hospital discovery API routes (OpenStreetMap Overpass / Nominatim / optional Google Places)."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from app.auth_utils import json_error
from app.extensions import limiter
from app.models import HospitalRecord
from app.services.hospitals import (
    HospitalServiceError,
    discover_nearby_hospitals,
    geocode_location,
)

hospitals_bp = Blueprint("hospitals", __name__)


def _parse_radius() -> int:
    raw = request.args.get("radius")
    try:
        val = int(raw) if raw else 8000
    except ValueError:
        return 8000
    return max(1000, min(25000, val))


@hospitals_bp.get("/api/hospitals/nearby")
@limiter.limit("20 per minute")
def nearby_hospitals():
    """Find real government & private hospitals near GPS coordinates."""
    try:
        lat = float(request.args.get("lat", ""))
        lon = float(request.args.get("lon", ""))
    except ValueError:
        return json_error("Valid numeric 'lat' and 'lon' query parameters are required.", 400)
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return json_error("Coordinates out of valid latitude/longitude range.", 400)

    radius_m = _parse_radius()
    q = (request.args.get("q") or "").strip()
    ftype = (request.args.get("type") or "all").strip().lower()

    try:
        result = discover_nearby_hospitals(
            lat,
            lon,
            radius_m=radius_m,
            query=q,
            facility_type=ftype,
            config=current_app.config,
        )
        return jsonify({"success": True, **result})
    except HospitalServiceError as exc:
        return json_error(str(exc), exc.status)


@hospitals_bp.get("/api/hospitals/search")
@limiter.limit("20 per minute")
def search_hospitals():
    """Geocode manual city, area, or PIN code and return real nearby hospitals."""
    location = (request.args.get("location") or request.args.get("pincode") or "").strip()
    if not location:
        return json_error("Provide 'location' (city/area) or 'pincode'.", 400)

    radius_m = _parse_radius()
    q = (request.args.get("q") or "").strip()
    ftype = (request.args.get("type") or "all").strip().lower()

    try:
        lat, lon, resolved_name = geocode_location(
            location,
            timeout=float(current_app.config.get("HOSPITALS_TIMEOUT_SECONDS", 10)),
        )
        result = discover_nearby_hospitals(
            lat,
            lon,
            radius_m=radius_m,
            query=q,
            facility_type=ftype,
            config=current_app.config,
        )
        return jsonify({"success": True, "resolved_location": resolved_name, **result})
    except HospitalServiceError as exc:
        return json_error(str(exc), exc.status)


@hospitals_bp.get("/api/hospitals/cached")
def cached_hospitals():
    """Return previously verified real cached hospital records (never dummy rows)."""
    q = (request.args.get("q") or "").strip().lower()
    ftype = (request.args.get("type") or "all").strip().lower()
    query = HospitalRecord.query
    if ftype in {"government", "private", "unknown"}:
        query = query.filter_by(facility_type=ftype)
    rows = query.order_by(HospitalRecord.verified_at.desc()).limit(100).all()
    if q:
        rows = [
            r for r in rows
            if q in f"{r.name} {r.address} {r.city} {r.pincode} {r.specialties}".lower()
        ]
    items = [r.to_dict() for r in rows]
    return jsonify(
        {
            "success": True,
            "count": len(items),
            "government_hospitals": [h for h in items if h["facility_type"] == "government"],
            "private_hospitals": [h for h in items if h["facility_type"] != "government"],
            "hospitals": items,
        }
    )
