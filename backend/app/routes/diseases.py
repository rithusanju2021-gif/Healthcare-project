"""Disease awareness directory, search, and admin CRUD endpoints."""

from __future__ import annotations

import re

from flask import Blueprint, jsonify, request
from sqlalchemy import or_

from app.auth_utils import admin_required, get_json_body, json_error, validate_language
from app.extensions import db
from app.models import Disease, DiseaseTranslation, HealthInfo, Prevention, Source, Symptom, WarningSign
from app.services.audit import record_disease_search
from app.services.nlp_engine import invalidate_nlp_index

diseases_bp = Blueprint("diseases", __name__)


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (value or "").strip().lower()).strip("-")
    return slug[:80] or "disease"


def parse_string_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    if isinstance(value, str):
        return [line.strip() for line in value.splitlines() if line.strip()]
    return []


def find_disease(id_or_slug: str | int) -> Disease | None:
    raw = str(id_or_slug).strip()
    if raw.isdigit():
        found = db.session.get(Disease, int(raw))
        if found is not None:
            return found
    return Disease.query.filter_by(slug=raw.lower()).first()


def create_disease_record(data: dict) -> tuple[Disease | None, str | None, int]:
    name = (data.get("name") or "").strip()
    category = (data.get("category") or "").strip()
    description = (data.get("description") or "").strip()
    if not name or not category or not description:
        return None, "Fields 'name', 'category', and 'description' are required.", 400

    slug = slugify(data.get("slug") or name)
    if Disease.query.filter_by(slug=slug).first() is not None:
        return None, f"A disease with identifier '{slug}' already exists.", 409

    disease = Disease(
        slug=slug,
        name=name,
        category=category,
        description=description,
        overview=(data.get("overview") or description).strip(),
        causes=(data.get("causes") or "").strip(),
    )
    db.session.add(disease)
    db.session.flush()

    for idx, item in enumerate(parse_string_list(data.get("symptoms"))):
        db.session.add(Symptom(disease_id=disease.id, description=item[:300], display_order=idx))
    for idx, item in enumerate(parse_string_list(data.get("prevention"))):
        db.session.add(Prevention(disease_id=disease.id, description=item[:400], display_order=idx))
    warn_input = data.get("warning_signs") if "warning_signs" in data else data.get("when_to_seek_help")
    for idx, item in enumerate(parse_string_list(warn_input)):
        db.session.add(WarningSign(disease_id=disease.id, description=item[:400], is_emergency=True, display_order=idx))

    source_ids = data.get("source_ids")
    if isinstance(source_ids, list):
        for sid in source_ids:
            if str(sid).isdigit():
                src = db.session.get(Source, int(sid))
                if src:
                    disease.sources.append(src)

    db.session.commit()
    invalidate_nlp_index()
    return disease, None, 201


def update_disease_record(disease: Disease, data: dict) -> tuple[Disease | None, str | None, int]:
    if "name" in data:
        name = (data.get("name") or "").strip()
        if not name:
            return None, "Disease 'name' cannot be empty.", 400
        disease.name = name
    if "category" in data:
        category = (data.get("category") or "").strip()
        if not category:
            return None, "Disease 'category' cannot be empty.", 400
        disease.category = category
    if "description" in data:
        desc = (data.get("description") or "").strip()
        if not desc:
            return None, "Disease 'description' cannot be empty.", 400
        disease.description = desc
    if "overview" in data:
        disease.overview = (data.get("overview") or "").strip()
    if "causes" in data:
        disease.causes = (data.get("causes") or "").strip()

    if "slug" in data and (data.get("slug") or "").strip():
        new_slug = slugify(data["slug"])
        conflict = Disease.query.filter(Disease.slug == new_slug, Disease.id != disease.id).first()
        if conflict:
            return None, f"Another disease already uses identifier '{new_slug}'.", 409
        disease.slug = new_slug

    if "symptoms" in data:
        Symptom.query.filter_by(disease_id=disease.id).delete()
        for idx, item in enumerate(parse_string_list(data.get("symptoms"))):
            db.session.add(Symptom(disease_id=disease.id, description=item[:300], display_order=idx))

    if "prevention" in data:
        Prevention.query.filter_by(disease_id=disease.id).delete()
        for idx, item in enumerate(parse_string_list(data.get("prevention"))):
            db.session.add(Prevention(disease_id=disease.id, description=item[:400], display_order=idx))

    if "warning_signs" in data or "when_to_seek_help" in data:
        warn_input = data.get("warning_signs") if "warning_signs" in data else data.get("when_to_seek_help")
        WarningSign.query.filter_by(disease_id=disease.id).delete()
        for idx, item in enumerate(parse_string_list(warn_input)):
            db.session.add(WarningSign(disease_id=disease.id, description=item[:400], is_emergency=True, display_order=idx))

    if "source_ids" in data and isinstance(data["source_ids"], list):
        disease.sources.clear()
        for sid in data["source_ids"]:
            if str(sid).isdigit():
                src = db.session.get(Source, int(sid))
                if src:
                    disease.sources.append(src)

    db.session.commit()
    invalidate_nlp_index()
    return disease, None, 200


def _search_diseases(query_text: str, category: str | None, lang: str) -> list[dict]:
    base_query = Disease.query
    if category and category.lower() != "all":
        cat_like = f"%{category.strip()}%"
        base_query = base_query.outerjoin(DiseaseTranslation).filter(
            or_(
                Disease.category.ilike(cat_like),
                DiseaseTranslation.category.ilike(cat_like),
            )
        ).distinct()

    diseases = base_query.order_by(Disease.name.asc()).all()
    q = (query_text or "").strip().lower()
    results: list[dict] = []
    for d in diseases:
        localized = d.to_dict(lang=lang, include_details=True)
        if not q:
            results.append(localized)
            continue
        haystack_parts = [
            d.name,
            d.slug,
            d.category,
            d.description,
            d.overview or "",
            d.causes or "",
            " ".join(s.description for s in d.symptoms),
            " ".join(p.description for p in d.prevention_methods),
            " ".join(w.description for w in d.warning_signs),
            localized["name"],
            localized["category"],
            localized["description"],
            " ".join(localized["symptoms"]),
            " ".join(localized["prevention"]),
            " ".join(localized["warning_signs"]),
        ]
        if q in " ".join(haystack_parts).lower():
            results.append(localized)
    return results


@diseases_bp.get("/api/diseases")
def list_diseases():
    ok_lang, lang_or_err = validate_language(
        request.args.get("lang") or request.args.get("language"),
        default="en",
    )
    if not ok_lang:
        return json_error(lang_or_err, 400)

    q = request.args.get("q", "")
    category = request.args.get("category")
    items = _search_diseases(q, category, lang_or_err)
    first_match = items[0] if items else None
    record_disease_search(
        query_text=q,
        matched_disease_id=first_match["id"] if first_match else None,
        disease_name=first_match["english_name"] if first_match else "",
        language=lang_or_err,
        source="search",
    )
    return jsonify(
        {
            "success": True,
            "language": lang_or_err,
            "count": len(items),
            "diseases": items,
        }
    )


@diseases_bp.get("/api/diseases/search")
def search_diseases():
    ok_lang, lang_or_err = validate_language(
        request.args.get("lang") or request.args.get("language"),
        default="en",
    )
    if not ok_lang:
        return json_error(lang_or_err, 400)

    q = (request.args.get("q") or "").strip()
    if not q:
        return json_error("Search query parameter 'q' is required.", 400)

    category = request.args.get("category")
    items = _search_diseases(q, category, lang_or_err)
    first_match = items[0] if items else None
    record_disease_search(
        query_text=q,
        matched_disease_id=first_match["id"] if first_match else None,
        disease_name=first_match["english_name"] if first_match else "",
        language=lang_or_err,
        source="search",
    )
    return jsonify(
        {
            "success": True,
            "query": q,
            "language": lang_or_err,
            "count": len(items),
            "diseases": items,
        }
    )


@diseases_bp.get("/api/disease/<id_or_slug>")
@diseases_bp.get("/api/diseases/<id_or_slug>")
def get_disease(id_or_slug: str):
    ok_lang, lang_or_err = validate_language(
        request.args.get("lang") or request.args.get("language"),
        default="en",
    )
    if not ok_lang:
        return json_error(lang_or_err, 400)

    disease = find_disease(id_or_slug)
    if disease is None:
        return json_error("Disease not found.", 404)

    record_disease_search(
        query_text=str(id_or_slug),
        matched_disease_id=disease.id,
        disease_name=disease.name,
        language=lang_or_err,
        source="detail",
    )
    return jsonify(
        {
            "success": True,
            "language": lang_or_err,
            "disease": disease.to_dict(lang=lang_or_err, include_details=True),
        }
    )


@diseases_bp.post("/api/diseases")
@admin_required
def create_disease():
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)
    disease, err, status = create_disease_record(data)
    if err:
        return json_error(err, status)
    return jsonify({"success": True, "message": "Disease created.", "disease": disease.to_dict()}), status


@diseases_bp.put("/api/diseases/<id_or_slug>")
@admin_required
def update_disease(id_or_slug: str):
    disease = find_disease(id_or_slug)
    if disease is None:
        return json_error("Disease not found.", 404)
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)
    updated, err, status = update_disease_record(disease, data)
    if err:
        return json_error(err, status)
    return jsonify({"success": True, "message": "Disease updated.", "disease": updated.to_dict()}), status


@diseases_bp.delete("/api/diseases/<id_or_slug>")
@admin_required
def delete_disease(id_or_slug: str):
    disease = find_disease(id_or_slug)
    if disease is None:
        return json_error("Disease not found.", 404)
    db.session.delete(disease)
    db.session.commit()
    invalidate_nlp_index()
    return jsonify({"success": True, "message": "Disease deleted."})


# ---------- Public Health Awareness Articles (Health Library) ----------
@diseases_bp.get("/api/health-info")
def list_public_health_info():
    """Return verified public health education articles for the library & dashboard."""
    ok_lang, lang_or_err = validate_language(
        request.args.get("lang") or request.args.get("language"),
        default="en",
    )
    if not ok_lang:
        return json_error(lang_or_err, 400)

    category = (request.args.get("category") or "").strip()
    q = (request.args.get("q") or "").strip().lower()

    query = HealthInfo.query
    if category and category.lower() != "all":
        query = query.filter(HealthInfo.category.ilike(f"%{category}%"))

    rows = query.order_by(HealthInfo.category.asc(), HealthInfo.id.desc()).all()
    if q:
        rows = [
            r for r in rows
            if q in f"{r.title} {r.category} {r.content}".lower()
        ]

    # Prefer requested language rows if available, otherwise include English verified articles
    lang_rows = [r for r in rows if r.language == lang_or_err]
    items = [r.to_dict() for r in (lang_rows if lang_rows else rows)]
    categories = sorted({r.category for r in HealthInfo.query.all() if r.category})
    return jsonify(
        {
            "success": True,
            "count": len(items),
            "categories": categories,
            "articles": items,
            "items": items,
        }
    )


@diseases_bp.get("/api/health-info/<int:info_id>")
def get_public_health_info(info_id: int):
    entry = db.session.get(HealthInfo, info_id)
    if entry is None:
        return json_error("Health article not found.", 404)
    return jsonify({"success": True, "article": entry.to_dict()})
