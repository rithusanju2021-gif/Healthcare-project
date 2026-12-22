"""Separate admin authentication, monitoring analytics, moderation, audit logs, and content CRUD APIs."""

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timedelta, timezone

from flask import Blueprint, current_app, jsonify, request, session
from sqlalchemy import func, select

from app.auth_utils import (
    admin_permission_required,
    admin_required,
    create_session_token,
    get_current_user,
    get_json_body,
    is_safe_http_url,
    json_error,
    revoke_current_session,
    rotate_session_tokens,
    validate_email,
    validate_language,
)
from app.extensions import bcrypt, db, limiter
from app.models import (
    AITelemetryLog,
    AdminActivityLog,
    ChatMessage,
    ChatSession,
    Disease,
    DiseaseSearchLog,
    DoctorRecommendation,
    EmergencyAlert,
    FAQ,
    HealthInfo,
    Language,
    PossibleCondition,
    Source,
    SymptomRecord,
    UsageDailyStat,
    User,
    UserFeedback,
    UserSession,
    utcnow,
)
from app.routes.diseases import create_disease_record, find_disease, update_disease_record
from app.services.audit import log_admin_action, refresh_daily_stat
from app.services.language_detection import LANGUAGE_NAMES
from app.services.nlp_engine import invalidate_nlp_index
from app.services.symptom_analyzer import SYMPTOM_LEXICON

admin_bp = Blueprint("admin", __name__)

SUPPORTED_LANG_ORDER = ("en", "ta", "hi", "te", "ml", "kn", "bn", "mr")


def _auth_limit() -> str:
    return current_app.config.get("RATELIMIT_AUTH", "15 per minute")


def _safe_int_param(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = request.args.get(name)
    try:
        val = int(raw) if raw is not None else default
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, val))


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _normalize_question(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "").strip().lower())
    cleaned = cleaned.rstrip("?!.")
    return cleaned[:140]


def _bucket_counts(items: list[datetime], periods: int, unit: str) -> list[dict]:
    """Group UTC timestamps into chronological daily, weekly, or monthly buckets."""
    now = utcnow()
    today = now.date()

    if unit == "day":
        keys = [(today - timedelta(days=offset)).isoformat() for offset in range(periods - 1, -1, -1)]
        counts = Counter(k for k in ())
        for dt in items:
            d = _as_utc(dt).date().isoformat()
            counts[d] += 1
        return [{"period": k, "count": counts.get(k, 0)} for k in keys]

    if unit == "week":
        current_monday = today - timedelta(days=today.weekday())
        keys = [(current_monday - timedelta(weeks=offset)).isoformat() for offset in range(periods - 1, -1, -1)]
        counts = Counter()
        for dt in items:
            d = _as_utc(dt).date()
            monday = (d - timedelta(days=d.weekday())).isoformat()
            counts[monday] += 1
        return [{"period": k, "count": counts.get(k, 0)} for k in keys]

    # Monthly buckets (YYYY-MM)
    keys = []
    y, m = today.year, today.month
    for _ in range(periods):
        keys.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    keys.reverse()
    counts = Counter()
    for dt in items:
        d = _as_utc(dt)
        counts[f"{d.year:04d}-{d.month:02d}"] += 1
    return [{"period": k, "count": counts.get(k, 0)} for k in keys]


def _compute_ai_performance(days: int | None = None) -> dict:
    q = AITelemetryLog.query
    if days is not None:
        cutoff = utcnow() - timedelta(days=days)
        q = q.filter(AITelemetryLog.created_at >= cutoff)
    logs = q.all()

    total_events = len(logs)
    providers = {}
    for prov in ("groq", "gemini", "openai"):
        p_logs = [l for l in logs if l.provider_attempted == prov]
        success = sum(1 for l in p_logs if l.status == "success")
        failure = sum(1 for l in p_logs if l.status == "failure")
        attempts = success + failure
        latencies = [l.latency_ms for l in p_logs if l.latency_ms is not None]
        providers[prov] = {
            "attempts": attempts,
            "success": success,
            "failure": failure,
            "success_rate_percent": round((success / attempts) * 100, 1) if attempts > 0 else None,
            "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
        }

    total_ai_attempts = sum(providers[p]["attempts"] for p in ("groq", "gemini", "openai"))
    total_ai_success = sum(providers[p]["success"] for p in ("groq", "gemini", "openai"))
    total_ai_failure = sum(providers[p]["failure"] for p in ("groq", "gemini", "openai"))

    nlp_direct = sum(1 for l in logs if l.engine == "nlp" and l.status == "success")
    nlp_fallback = sum(1 for l in logs if l.engine == "nlp" and l.status == "fallback")
    safety_handled = sum(1 for l in logs if l.engine == "safety")
    all_ai_latencies = [
        l.latency_ms for l in logs if l.provider_attempted is not None and l.latency_ms is not None
    ]

    err_counts = Counter(
        l.error_type or "unknown"
        for l in logs
        if l.provider_attempted is not None and l.status == "failure"
    )
    return {
        "telemetry_available": total_events > 0,
        "total_telemetry_events": total_events,
        "ai_api_attempts": total_ai_attempts,
        "ai_api_success": total_ai_success,
        "ai_api_failure": total_ai_failure,
        "ai_success_rate_percent": round((total_ai_success / total_ai_attempts) * 100, 1) if total_ai_attempts > 0 else None,
        "avg_ai_latency_ms": round(sum(all_ai_latencies) / len(all_ai_latencies), 1) if all_ai_latencies else None,
        "local_nlp_direct_count": nlp_direct,
        "local_nlp_fallback_count": nlp_fallback,
        "local_nlp_total_count": nlp_direct + nlp_fallback,
        "safety_only_count": safety_handled,
        "providers": providers,
        "failure_breakdown": [{"error_type": k, "count": v} for k, v in err_counts.most_common(10)],
        "notes": {
            "ai_success_rate": None if total_ai_attempts > 0 else "No external AI API requests recorded yet.",
            "avg_ai_latency_ms": None if all_ai_latencies else "No external AI API latency samples recorded yet.",
        },
    }


def _compute_stats() -> dict:
    now = utcnow()
    active_cutoff = now - timedelta(days=30)
    day_ago = now - timedelta(days=1)
    week_ago = now - timedelta(days=7)
    month_ago = now - timedelta(days=30)

    total_users = User.query.filter_by(role="user").count()
    verified_phone_users = User.query.filter_by(role="user", is_phone_verified=True).count()
    total_admins = User.query.filter_by(role="admin").count()
    active_users_30d = User.query.filter(
        User.role == "user",
        User.is_active.is_(True),
        User.last_active_at.isnot(None),
        User.last_active_at >= active_cutoff,
    ).count()

    total_conversations = ChatSession.query.count()
    total_messages = ChatMessage.query.count()
    user_messages_total = ChatMessage.query.filter_by(role="user").count()
    daily_messages = ChatMessage.query.filter(ChatMessage.role == "user", ChatMessage.created_at >= day_ago).count()
    weekly_messages = ChatMessage.query.filter(ChatMessage.role == "user", ChatMessage.created_at >= week_ago).count()
    monthly_messages = ChatMessage.query.filter(ChatMessage.role == "user", ChatMessage.created_at >= month_ago).count()

    total_diseases = Disease.query.count()
    total_faqs = FAQ.query.count()
    total_health_info = HealthInfo.query.count()
    total_sources = Source.query.count()
    total_languages = Language.query.filter_by(enabled=True).count()
    emergency_alerts = ChatMessage.query.filter_by(role="user", emergency=True).count()

    lang_rows = (
        db.session.query(ChatMessage.language, func.count(ChatMessage.id))
        .filter_by(role="user")
        .group_by(ChatMessage.language)
        .all()
    )
    lang_map = {code: 0 for code in SUPPORTED_LANG_ORDER}
    for lang, count in lang_rows:
        lang_map[lang] = count

    engine_rows = (
        db.session.query(ChatMessage.engine, func.count(ChatMessage.id))
        .filter_by(role="ai")
        .group_by(ChatMessage.engine)
        .all()
    )
    cat_rows = (
        db.session.query(Disease.category, func.count(Disease.id))
        .group_by(Disease.category)
        .all()
    )

    fb_row = db.session.query(func.count(UserFeedback.id), func.avg(UserFeedback.rating)).first()
    feedback_count = int(fb_row[0] or 0) if fb_row else 0
    avg_rating = round(float(fb_row[1]), 2) if (fb_row and fb_row[1] is not None) else None

    ai_perf = _compute_ai_performance()
    last_active_exists = User.query.filter(User.role == "user", User.last_active_at.isnot(None)).count() > 0

    return {
        "total_users": total_users,
        "total_registered_users": total_users,
        "verified_phone_users": verified_phone_users,
        "total_active_users": active_users_30d,
        "active_users_tracking_available": last_active_exists or total_users == 0,
        "total_admins": total_admins,
        "total_conversations": total_conversations,
        "total_messages": total_messages,
        "total_user_messages": user_messages_total,
        "usage_counts": {
            "daily": daily_messages,
            "weekly": weekly_messages,
            "monthly": monthly_messages,
        },
        "total_diseases": total_diseases,
        "total_faqs": total_faqs,
        "total_health_info": total_health_info,
        "total_sources": total_sources,
        "total_languages": total_languages,
        "emergency_alerts": emergency_alerts,
        "total_feedback": feedback_count,
        "average_rating": avg_rating,
        "ai_api_success": ai_perf["ai_api_success"],
        "ai_api_failure": ai_perf["ai_api_failure"],
        "ai_success_rate_percent": ai_perf["ai_success_rate_percent"],
        "nlp_fallback_count": ai_perf["local_nlp_fallback_count"],
        "messages_by_language": lang_map,
        "responses_by_engine": {eng: count for eng, count in engine_rows},
        "diseases_by_category": {cat: count for cat, count in cat_rows},
    }


# ---------- Separate Admin Authentication ----------
@admin_bp.post("/api/admin/login")
@limiter.limit(_auth_limit)
def admin_login():
    """Dedicated administrator login endpoint isolated from regular user login."""
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)

    ok_email, email_or_err = validate_email(data.get("email"))
    password = data.get("password")
    if not ok_email or not isinstance(password, str) or not password:
        return json_error("Valid admin email and password are required.", 400)

    user = User.query.filter_by(email=email_or_err).first()
    if (
        user is None
        or not user.is_active
        or user.role != "admin"
        or user.admin_profile is None
        or not user.password_hash
        or not bcrypt.check_password_hash(user.password_hash, password)
    ):
        log_admin_action(
            admin_user=user if (user and user.role == "admin") else None,
            action="admin_login_failed",
            target_type="auth",
            reason="Invalid credentials or unauthorized role",
            admin_email_override=email_or_err,
        )
        return json_error("Invalid administrator credentials.", 401)

    user.admin_profile.last_login_at = utcnow()
    raw_token, raw_refresh, user_session = create_session_token(user, auth_scope="admin")
    session.clear()
    session.permanent = True
    session["session_token"] = raw_token

    log_admin_action(
        admin_user=user,
        action="admin_login_success",
        target_type="auth",
        target_id=user.id,
        details={"scope": "admin"},
    )

    return jsonify(
        {
            "success": True,
            "message": "Administrator login successful.",
            "token": raw_token,
            "refresh_token": raw_refresh,
            "expires_at": user_session.expires_at.isoformat(),
            "refresh_expires_at": user_session.refresh_expires_at.isoformat() if user_session.refresh_expires_at else None,
            "admin": {
                **user.to_dict(),
                "title": user.admin_profile.title,
                "permissions": user.admin_profile.permissions,
                "last_login_at": user.admin_profile.to_dict()["last_login_at"],
            },
        }
    )


@admin_bp.post("/api/admin/refresh")
@limiter.limit(_auth_limit)
def admin_refresh():
    data = get_json_body() or {}
    raw_refresh = (data.get("refresh_token") or "").strip()
    if not raw_refresh:
        return json_error("Field 'refresh_token' is required.", 400)
    rotated = rotate_session_tokens(raw_refresh, required_scope="admin")
    if rotated is None:
        return json_error("Invalid or expired admin refresh token.", 401)
    new_access, new_refresh, user_session, user = rotated
    if user.role != "admin" or user.admin_profile is None:
        return json_error("Admin access revoked.", 403)
    session.clear()
    session.permanent = True
    session["session_token"] = new_access
    return jsonify(
        {
            "success": True,
            "token": new_access,
            "refresh_token": new_refresh,
            "expires_at": user_session.expires_at.isoformat(),
            "refresh_expires_at": user_session.refresh_expires_at.isoformat() if user_session.refresh_expires_at else None,
            "admin": {
                **user.to_dict(),
                "title": user.admin_profile.title,
                "permissions": user.admin_profile.permissions,
                "last_login_at": user.admin_profile.to_dict()["last_login_at"],
            },
        }
    )


@admin_bp.post("/api/admin/logout")
@admin_required
def admin_logout():
    admin_user = get_current_user()
    log_admin_action(admin_user=admin_user, action="admin_logout", target_type="auth", target_id=admin_user.id)
    revoke_current_session()
    return jsonify({"success": True, "message": "Administrator logged out."})


@admin_bp.get("/api/admin/me")
@admin_required
def admin_me():
    user = get_current_user()
    return jsonify(
        {
            "success": True,
            "admin": {
                **user.to_dict(),
                "title": user.admin_profile.title,
                "permissions": user.admin_profile.permissions,
                "last_login_at": user.admin_profile.to_dict()["last_login_at"],
            },
        }
    )


# ---------- Dashboard & Monitoring Analytics ----------
@admin_bp.get("/api/admin/dashboard")
@admin_required
def dashboard():
    stats = _compute_stats()
    recent_users = [u.to_dict(mask_contact=True) for u in User.query.filter_by(role="user").order_by(User.created_at.desc()).limit(5).all()]
    return jsonify(
        {
            "success": True,
            "stats": stats,
            "recent_users": recent_users,
            "availability": {
                "ai_success_rate": stats["ai_success_rate_percent"] is not None,
                "average_rating": stats["average_rating"] is not None,
                "active_users": stats["active_users_tracking_available"],
            },
        }
    )


@admin_bp.get("/api/admin/stats")
@admin_bp.get("/api/admin/statistics")
@admin_required
def statistics():
    stats = _compute_stats()
    return jsonify({"success": True, **stats, "stats": stats})


@admin_bp.get("/api/admin/analytics")
@admin_required
def analytics():
    """Return daily, weekly, monthly usage trends, user growth, and 6-language breakdowns."""
    refresh_daily_stat()
    now = utcnow()
    days_param = _safe_int_param("days", 14, 1, 180)
    lookback = max(190, days_param + 1)
    user_msgs_180d = [
        r[0]
        for r in db.session.query(ChatMessage.created_at)
        .filter(ChatMessage.role == "user", ChatMessage.created_at >= now - timedelta(days=lookback))
        .all()
    ]
    users_180d = [
        r[0]
        for r in db.session.query(User.created_at)
        .filter(User.role == "user", User.created_at >= now - timedelta(days=lookback))
        .all()
    ]
    active_180d = [
        r[0]
        for r in db.session.query(User.last_active_at)
        .filter(User.role == "user", User.last_active_at.isnot(None), User.last_active_at >= now - timedelta(days=lookback))
        .all()
    ]

    lang_rows = (
        db.session.query(ChatMessage.language, func.count(ChatMessage.id))
        .filter(ChatMessage.role == "user", ChatMessage.created_at >= now - timedelta(days=days_param))
        .group_by(ChatMessage.language)
        .all()
        if request.args.get("days")
        else db.session.query(ChatMessage.language, func.count(ChatMessage.id))
        .filter_by(role="user")
        .group_by(ChatMessage.language)
        .all()
    )
    lang_counts = {code: 0 for code in SUPPORTED_LANG_ORDER}
    for code, cnt in lang_rows:
        lang_counts[code] = cnt
    language_stats = [
        {"code": code, "name": LANGUAGE_NAMES.get(code, code), "count": lang_counts.get(code, 0)}
        for code in SUPPORTED_LANG_ORDER
    ]

    daily_rollups = [
        s.to_dict()
        for s in UsageDailyStat.query.order_by(UsageDailyStat.stat_date.desc()).limit(30).all()
    ]

    return jsonify(
        {
            "success": True,
            "days_window": days_param,
            "usage": {
                "daily": _bucket_counts(user_msgs_180d, days_param, "day"),
                "weekly": _bucket_counts(user_msgs_180d, 8, "week"),
                "monthly": _bucket_counts(user_msgs_180d, 6, "month"),
            },
            "registrations": {
                "daily": _bucket_counts(users_180d, days_param, "day"),
                "weekly": _bucket_counts(users_180d, 8, "week"),
                "monthly": _bucket_counts(users_180d, 6, "month"),
            },
            "active_users_trend": {
                "daily": _bucket_counts(active_180d, days_param, "day"),
            },
            "language_usage": language_stats,
            "daily_rollups": daily_rollups,
            "data_available": {
                "usage": len(user_msgs_180d) > 0,
                "registrations": len(users_180d) > 0,
                "active_users": len(active_180d) > 0,
            },
        }
    )


@admin_bp.get("/api/admin/disease-statistics")
@admin_required
def disease_statistics():
    """Aggregate disease search & chat inquiry statistics from disease_search_logs."""
    total_logs = DiseaseSearchLog.query.count()
    top_rows = (
        db.session.query(DiseaseSearchLog.disease_name, func.count(DiseaseSearchLog.id))
        .filter(DiseaseSearchLog.disease_name != "")
        .group_by(DiseaseSearchLog.disease_name)
        .order_by(func.count(DiseaseSearchLog.id).desc())
        .limit(10)
        .all()
    )
    by_source_rows = (
        db.session.query(DiseaseSearchLog.source, func.count(DiseaseSearchLog.id))
        .group_by(DiseaseSearchLog.source)
        .all()
    )
    unmatched_rows = (
        db.session.query(DiseaseSearchLog.query_text, func.count(DiseaseSearchLog.id))
        .filter(DiseaseSearchLog.matched_disease_id.is_(None), DiseaseSearchLog.query_text != "")
        .group_by(DiseaseSearchLog.query_text)
        .order_by(func.count(DiseaseSearchLog.id).desc())
        .limit(10)
        .all()
    )
    cat_rows = (
        db.session.query(Disease.category, func.count(Disease.id))
        .group_by(Disease.category)
        .order_by(func.count(Disease.id).desc())
        .all()
    )

    return jsonify(
        {
            "success": True,
            "tracking_available": total_logs > 0,
            "total_disease_queries": total_logs,
            "top_diseases": [{"name": name, "count": cnt} for name, cnt in top_rows],
            "by_source": {src: cnt for src, cnt in by_source_rows},
            "unmatched_queries": [{"query": q, "count": cnt} for q, cnt in unmatched_rows],
            "catalog_by_category": [{"category": cat, "count": cnt} for cat, cnt in cat_rows],
        }
    )


@admin_bp.get("/api/admin/chat-statistics")
@admin_required
def chat_statistics():
    """Return aggregate conversation statistics separated from individual user identities."""
    total_sessions = ChatSession.query.count()
    total_messages = ChatMessage.query.count()
    user_messages = ChatMessage.query.filter_by(role="user").all()
    total_user_msgs = len(user_messages)
    emergency_count = sum(1 for m in user_messages if m.emergency)

    now = utcnow()
    daily_count = sum(1 for m in user_messages if _as_utc(m.created_at) >= now - timedelta(days=1))
    weekly_count = sum(1 for m in user_messages if _as_utc(m.created_at) >= now - timedelta(days=7))
    monthly_count = sum(1 for m in user_messages if _as_utc(m.created_at) >= now - timedelta(days=30))

    # Aggregated, anonymized top questions (no user identity or session ID returned)
    question_counter = Counter(
        _normalize_question(m.content)
        for m in user_messages
        if len((m.content or "").strip()) >= 5
    )
    top_questions = [{"question": q, "count": cnt} for q, cnt in question_counter.most_common(12)]

    lang_counter = Counter(m.language for m in user_messages)
    language_breakdown = [
        {"code": code, "name": LANGUAGE_NAMES.get(code, code), "count": lang_counter.get(code, 0)}
        for code in SUPPORTED_LANG_ORDER
    ]

    return jsonify(
        {
            "success": True,
            "total_conversations": total_sessions,
            "total_messages": total_messages,
            "total_user_questions": total_user_msgs,
            "avg_messages_per_conversation": round(total_messages / total_sessions, 2) if total_sessions > 0 else None,
            "emergency_detections": emergency_count,
            "usage_summary": {
                "daily": daily_count,
                "weekly": weekly_count,
                "monthly": monthly_count,
            },
            "top_questions": top_questions,
            "language_breakdown": language_breakdown,
        }
    )


@admin_bp.get("/api/admin/ai-performance")
@admin_required
def ai_performance():
    days = request.args.get("days")
    days_int = None
    if days is not None and str(days).strip():
        try:
            days_int = max(1, min(365, int(days)))
        except ValueError:
            return json_error("Query parameter 'days' must be a valid integer.", 400)
    data = _compute_ai_performance(days=days_int)
    return jsonify({"success": True, **data})


@admin_bp.get("/api/admin/clinical-analytics")
@admin_required
def clinical_analytics():
    """Anonymized clinical monitoring metrics (NO user PII or raw conversation text)."""
    import json as _json

    em_total = EmergencyAlert.query.count()
    self_harm_total = EmergencyAlert.query.filter_by(alert_type="self_harm").count()
    em_cats = Counter(
        r[0]
        for r in db.session.query(EmergencyAlert.matched_category).all()
        if r[0]
    )
    em_dates = [r[0] for r in db.session.query(EmergencyAlert.created_at).all() if r[0]]

    sym_cat_counter: Counter = Counter()
    sym_records = db.session.query(SymptomRecord.primary_symptoms_json, SymptomRecord.secondary_symptoms_json).all()
    for prim_raw, sec_raw in sym_records:
        try:
            ids = list(_json.loads(prim_raw or "[]")) + list(_json.loads(sec_raw or "[]"))
        except (ValueError, TypeError):
            ids = []
        for sid in ids:
            meta = SYMPTOM_LEXICON.get(sid)
            if meta:
                sym_cat_counter[meta["category"]] += 1

    cond_rows = (
        db.session.query(PossibleCondition.condition_name, func.count(PossibleCondition.id))
        .group_by(PossibleCondition.condition_name)
        .order_by(func.count(PossibleCondition.id).desc())
        .limit(10)
        .all()
    )
    spec_rows = (
        db.session.query(DoctorRecommendation.specialist, func.count(DoctorRecommendation.id))
        .group_by(DoctorRecommendation.specialist)
        .order_by(func.count(DoctorRecommendation.id).desc())
        .limit(10)
        .all()
    )
    lang_rows = (
        db.session.query(ChatMessage.language, func.count(ChatMessage.id))
        .filter_by(role="user")
        .group_by(ChatMessage.language)
        .all()
    )
    lang_map = {code: 0 for code in SUPPORTED_LANG_ORDER}
    for code, cnt in lang_rows:
        lang_map[code] = cnt

    return jsonify(
        {
            "success": True,
            "emergency_alerts": {
                "total": em_total,
                "medical_emergency": em_total - self_harm_total,
                "self_harm": self_harm_total,
                "by_category": [{"category": k, "count": v} for k, v in em_cats.most_common(10)],
                "daily": _bucket_counts(em_dates, 14, "day"),
            },
            "top_symptom_categories": [{"category": k, "count": v} for k, v in sym_cat_counter.most_common(10)],
            "top_preliminary_conditions": [{"name": n, "count": int(c)} for n, c in cond_rows],
            "top_recommended_specialists": [{"specialist": s, "count": int(c)} for s, c in spec_rows],
            "language_usage": [
                {"code": code, "name": LANGUAGE_NAMES.get(code, code), "count": lang_map.get(code, 0)}
                for code in SUPPORTED_LANG_ORDER
            ],
        }
    )


@admin_bp.get("/api/admin/feedback")
@admin_required
def admin_feedback():
    limit = _safe_int_param("limit", 50, 1, 200)
    total = UserFeedback.query.count()
    avg_val = db.session.query(func.avg(UserFeedback.rating)).scalar()
    dist_rows = (
        db.session.query(UserFeedback.rating, func.count(UserFeedback.id))
        .group_by(UserFeedback.rating)
        .all()
    )
    distribution = {str(r): 0 for r in range(1, 6)}
    for rating, cnt in dist_rows:
        distribution[str(rating)] = cnt

    rows = UserFeedback.query.order_by(UserFeedback.created_at.desc()).limit(limit).all()
    return jsonify(
        {
            "success": True,
            "feedback_available": total > 0,
            "total_feedback": total,
            "average_rating": round(float(avg_val), 2) if avg_val is not None else None,
            "rating_distribution": distribution,
            "items": [r.to_dict() for r in rows],
        }
    )


# ---------- Users (separated from private conversations) ----------
@admin_bp.get("/api/admin/users")
@admin_required
def list_users():
    admin_user = get_current_user()
    users = User.query.order_by(User.created_at.desc()).all()
    items = [u.to_dict(include_stats=True, mask_contact=True) for u in users]
    log_admin_action(admin_user=admin_user, action="view_users", target_type="users", details={"count": len(items)})
    return jsonify({"success": True, "count": len(items), "users": items, "items": items})


@admin_bp.get("/api/admin/users/<int:user_id>")
@admin_required
def get_user_detail(user_id: int):
    target = db.session.get(User, user_id)
    if target is None:
        return json_error("User not found.", 404)
    return jsonify({"success": True, "user": target.to_dict(include_stats=True, mask_contact=True)})


@admin_bp.put("/api/admin/users/<int:user_id>/status")
@admin_required
def update_user_status(user_id: int):
    """Activate or deactivate a user account. Prevents admin self-lockout and revokes sessions."""
    admin_user = get_current_user()
    target = db.session.get(User, user_id)
    if target is None:
        return json_error("User not found.", 404)
    data = get_json_body()
    if data is None or "is_active" not in data:
        return json_error("Field 'is_active' (boolean) is required.", 400)
    new_state = bool(data["is_active"])
    if target.id == admin_user.id and not new_state:
        return json_error("You cannot deactivate your own administrator account.", 400)
    if target.role == "admin" and not admin_user.admin_profile.has_permission("all"):
        return json_error("Only super-admins can modify another administrator's status.", 403)

    target.is_active = new_state
    revoked = 0
    if not new_state:
        revoked = UserSession.query.filter_by(user_id=target.id, revoked=False).update({"revoked": True})
    db.session.commit()

    log_admin_action(
        admin_user=admin_user,
        action="update_user_status",
        target_type="user",
        target_id=target.id,
        reason=(data.get("reason") or "").strip()[:300],
        details={"is_active": new_state, "revoked_sessions": revoked},
    )
    return jsonify(
        {
            "success": True,
            "message": f"User account {'activated' if new_state else 'deactivated'}.",
            "user": target.to_dict(include_stats=True, mask_contact=True),
        }
    )


# ---------- Controlled, Privacy-Aware Conversation Moderation & Retention ----------
@admin_bp.get("/api/admin/moderation/conversations")
@admin_permission_required("moderation")
def moderation_list_conversations():
    """List conversation metadata only (NO message text) for authorized moderators."""
    limit = _safe_int_param("limit", 50, 1, 200)
    only_emergency = (request.args.get("emergency") or "").strip().lower() in {"1", "true", "yes"}

    q = ChatSession.query
    if only_emergency:
        em_session_pks = select(ChatMessage.session_pk).where(ChatMessage.emergency.is_(True)).distinct()
        q = q.filter(ChatSession.id.in_(em_session_pks))

    sessions = q.order_by(ChatSession.updated_at.desc()).limit(limit).all()
    items = []
    for s in sessions:
        has_emergency = any(m.emergency for m in s.messages)
        flags = sorted({f for m in s.messages for f in (m.to_dict().get("safety_flags") or [])})
        items.append(
            {
                "session_id": s.session_id,
                "user_label": f"User #{s.user_id}" if s.user_id else "Guest",
                "language": s.language,
                "message_count": len(s.messages),
                "has_emergency": has_emergency,
                "safety_flags": flags,
                "created_at": s.to_dict(include_messages=False)["created_at"],
                "updated_at": s.to_dict(include_messages=False)["updated_at"],
            }
        )
    return jsonify({"success": True, "count": len(items), "items": items})


@admin_bp.post("/api/admin/moderation/conversations/<session_id>/review")
@admin_permission_required("moderation")
def moderation_review_conversation(session_id: str):
    """Reveal a specific conversation ONLY with a documented moderation reason; logs access."""
    data = get_json_body() or {}
    reason = (data.get("reason") or "").strip()
    if len(reason) < 5:
        return json_error("A moderation access reason (at least 5 characters) is required.", 400)

    chat_session = ChatSession.query.filter_by(session_id=session_id).first()
    if chat_session is None:
        return json_error("Conversation not found.", 404)

    admin_user = get_current_user()
    log_admin_action(
        admin_user=admin_user,
        action="view_conversation",
        target_type="chat_session",
        target_id=chat_session.session_id,
        reason=reason,
        details={"message_count": len(chat_session.messages)},
    )
    payload = chat_session.to_dict(include_messages=True)
    # Keep user identity minimized during moderation review
    payload["user_label"] = f"User #{chat_session.user_id}" if chat_session.user_id else "Guest"
    payload.pop("user_id", None)
    return jsonify({"success": True, "conversation": payload})


@admin_bp.delete("/api/admin/moderation/conversations/<session_id>")
@admin_permission_required("moderation")
def moderation_delete_conversation(session_id: str):
    data = get_json_body() or {}
    reason = (data.get("reason") or request.args.get("reason") or "").strip()
    if len(reason) < 5:
        return json_error("A deletion reason (at least 5 characters) is required.", 400)

    chat_session = ChatSession.query.filter_by(session_id=session_id).first()
    if chat_session is None:
        return json_error("Conversation not found.", 404)

    msg_count = len(chat_session.messages)
    admin_user = get_current_user()
    db.session.delete(chat_session)
    db.session.commit()
    log_admin_action(
        admin_user=admin_user,
        action="delete_conversation",
        target_type="chat_session",
        target_id=session_id,
        reason=reason,
        details={"deleted_messages": msg_count},
    )
    return jsonify({"success": True, "message": "Conversation deleted and audit event logged."})


@admin_bp.post("/api/admin/retention/preview")
@admin_permission_required("moderation")
def retention_preview():
    data = get_json_body() or {}
    default_days = int(current_app.config.get("DEFAULT_RETENTION_DAYS", 90))
    try:
        days = int(data.get("retention_days", default_days))
    except (TypeError, ValueError):
        return json_error("retention_days must be an integer.", 400)
    if days < 1 or days > 3650:
        return json_error("retention_days must be between 1 and 3650.", 400)

    cutoff = utcnow() - timedelta(days=days)
    count = ChatSession.query.filter(ChatSession.updated_at < cutoff).count()
    return jsonify(
        {
            "success": True,
            "retention_days": days,
            "cutoff_iso": cutoff.isoformat(),
            "matching_conversations": count,
        }
    )


@admin_bp.post("/api/admin/retention/purge")
@admin_permission_required("moderation")
def retention_purge():
    data = get_json_body() or {}
    if not data.get("confirm"):
        return json_error("Explicit confirmation ('confirm': true) is required to purge data.", 400)
    reason = (data.get("reason") or "").strip()
    if len(reason) < 5:
        return json_error("A purge reason (at least 5 characters) is required.", 400)

    default_days = int(current_app.config.get("DEFAULT_RETENTION_DAYS", 90))
    try:
        days = int(data.get("retention_days", default_days))
    except (TypeError, ValueError):
        return json_error("retention_days must be an integer.", 400)
    if days < 1 or days > 3650:
        return json_error("retention_days must be between 1 and 3650.", 400)

    cutoff = utcnow() - timedelta(days=days)
    expired = ChatSession.query.filter(ChatSession.updated_at < cutoff).all()
    deleted_sessions = len(expired)
    deleted_messages = sum(len(s.messages) for s in expired)
    for s in expired:
        db.session.delete(s)
    db.session.commit()

    admin_user = get_current_user()
    log_admin_action(
        admin_user=admin_user,
        action="retention_purge",
        target_type="chat_sessions",
        reason=reason,
        details={
            "retention_days": days,
            "deleted_conversations": deleted_sessions,
            "deleted_messages": deleted_messages,
        },
    )
    return jsonify(
        {
            "success": True,
            "retention_days": days,
            "deleted_conversations": deleted_sessions,
            "deleted_messages": deleted_messages,
        }
    )


# ---------- Audit Logs ----------
@admin_bp.get("/api/admin/audit-logs")
@admin_required
def list_audit_logs():
    limit = _safe_int_param("limit", 100, 1, 500)
    action_filter = (request.args.get("action") or "").strip()
    q = AdminActivityLog.query
    if action_filter:
        q = q.filter_by(action=action_filter)
    rows = q.order_by(AdminActivityLog.created_at.desc(), AdminActivityLog.id.desc()).limit(limit).all()
    return jsonify({"success": True, "count": len(rows), "items": [r.to_dict() for r in rows]})


# ---------- Diseases CRUD ----------
@admin_bp.get("/api/admin/diseases")
@admin_required
def admin_list_diseases():
    diseases = Disease.query.order_by(Disease.name.asc()).all()
    items = [d.to_dict(lang="en", include_details=True, admin_mode=True) for d in diseases]
    return jsonify({"success": True, "count": len(items), "diseases": items, "items": items})


@admin_bp.post("/api/admin/diseases")
@admin_required
def admin_create_disease():
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)
    disease, err, status = create_disease_record(data)
    if err:
        return json_error(err, status)
    log_admin_action(get_current_user(), "create_disease", "disease", disease.id, details={"name": disease.name})
    item = disease.to_dict(lang="en", include_details=True, admin_mode=True)
    return jsonify({"success": True, "message": "Disease added.", "disease": item, "item": item}), status


@admin_bp.put("/api/admin/diseases/<id_or_slug>")
@admin_required
def admin_update_disease(id_or_slug: str):
    disease = find_disease(id_or_slug)
    if disease is None:
        return json_error("Disease not found.", 404)
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)
    updated, err, status = update_disease_record(disease, data)
    if err:
        return json_error(err, status)
    log_admin_action(get_current_user(), "update_disease", "disease", updated.id, details={"name": updated.name})
    item = updated.to_dict(lang="en", include_details=True, admin_mode=True)
    return jsonify({"success": True, "message": "Disease updated.", "disease": item, "item": item}), status


@admin_bp.delete("/api/admin/diseases/<id_or_slug>")
@admin_required
def admin_delete_disease(id_or_slug: str):
    disease = find_disease(id_or_slug)
    if disease is None:
        return json_error("Disease not found.", 404)
    did, dname = disease.id, disease.name
    db.session.delete(disease)
    db.session.commit()
    invalidate_nlp_index()
    log_admin_action(get_current_user(), "delete_disease", "disease", did, details={"name": dname})
    return jsonify({"success": True, "message": "Disease deleted."})


# ---------- FAQs CRUD ----------
@admin_bp.get("/api/admin/faqs")
@admin_required
def admin_list_faqs():
    faqs = FAQ.query.order_by(FAQ.id.desc()).all()
    items = [f.to_dict() for f in faqs]
    return jsonify({"success": True, "count": len(items), "faqs": items, "items": items})


@admin_bp.post("/api/admin/faqs")
@admin_required
def admin_create_faq():
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)
    question = (data.get("question") or "").strip()
    answer = (data.get("answer") or "").strip()
    if not question or not answer:
        return json_error("Both 'question' and 'answer' are required.", 400)
    ok_lang, lang_or_err = validate_language(data.get("language"), default="en")
    if not ok_lang:
        return json_error(lang_or_err, 400)

    disease_id = None
    if data.get("disease_id") not in (None, ""):
        found = find_disease(data["disease_id"])
        if found is None:
            return json_error("Referenced disease_id does not exist.", 400)
        disease_id = found.id

    faq = FAQ(
        question=question[:500],
        answer=answer,
        language=lang_or_err,
        keywords=(data.get("keywords") or "").strip()[:500],
        disease_id=disease_id,
    )
    db.session.add(faq)
    db.session.commit()
    invalidate_nlp_index()
    log_admin_action(get_current_user(), "create_faq", "faq", faq.id)
    item = faq.to_dict()
    return jsonify({"success": True, "message": "FAQ added.", "faq": item, "item": item}), 201


@admin_bp.put("/api/admin/faqs/<int:faq_id>")
@admin_required
def admin_update_faq(faq_id: int):
    faq = db.session.get(FAQ, faq_id)
    if faq is None:
        return json_error("FAQ not found.", 404)
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)
    if "question" in data:
        q = (data.get("question") or "").strip()
        if not q:
            return json_error("Question cannot be empty.", 400)
        faq.question = q[:500]
    if "answer" in data:
        a = (data.get("answer") or "").strip()
        if not a:
            return json_error("Answer cannot be empty.", 400)
        faq.answer = a
    if "language" in data:
        ok_lang, lang_or_err = validate_language(data.get("language"), default=faq.language)
        if not ok_lang:
            return json_error(lang_or_err, 400)
        faq.language = lang_or_err
    if "keywords" in data:
        faq.keywords = (data.get("keywords") or "").strip()[:500]
    db.session.commit()
    invalidate_nlp_index()
    log_admin_action(get_current_user(), "update_faq", "faq", faq.id)
    item = faq.to_dict()
    return jsonify({"success": True, "message": "FAQ updated.", "faq": item, "item": item})


@admin_bp.delete("/api/admin/faqs/<int:faq_id>")
@admin_required
def admin_delete_faq(faq_id: int):
    faq = db.session.get(FAQ, faq_id)
    if faq is None:
        return json_error("FAQ not found.", 404)
    db.session.delete(faq)
    db.session.commit()
    invalidate_nlp_index()
    log_admin_action(get_current_user(), "delete_faq", "faq", faq_id)
    return jsonify({"success": True, "message": "FAQ deleted."})


# ---------- Health Info CRUD ----------
@admin_bp.get("/api/admin/health-info")
@admin_required
def admin_list_health_info():
    rows = HealthInfo.query.order_by(HealthInfo.id.desc()).all()
    items = [r.to_dict() for r in rows]
    return jsonify({"success": True, "count": len(items), "items": items})


@admin_bp.post("/api/admin/health-info")
@admin_required
def admin_create_health_info():
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)
    title = (data.get("title") or "").strip()
    content = (data.get("content") or "").strip()
    if not title or not content:
        return json_error("Both 'title' and 'content' are required.", 400)
    ok_lang, lang_or_err = validate_language(data.get("language"), default="en")
    if not ok_lang:
        return json_error(lang_or_err, 400)
    entry = HealthInfo(
        title=title[:200],
        category=(data.get("category") or "General").strip()[:100],
        content=content,
        language=lang_or_err,
    )
    db.session.add(entry)
    db.session.commit()
    invalidate_nlp_index()
    log_admin_action(get_current_user(), "create_health_info", "health_info", entry.id)
    item = entry.to_dict()
    return jsonify({"success": True, "message": "Health information added.", "item": item}), 201


@admin_bp.put("/api/admin/health-info/<int:info_id>")
@admin_required
def admin_update_health_info(info_id: int):
    entry = db.session.get(HealthInfo, info_id)
    if entry is None:
        return json_error("Health information entry not found.", 404)
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)
    if "title" in data:
        title = (data.get("title") or "").strip()
        if not title:
            return json_error("Title cannot be empty.", 400)
        entry.title = title[:200]
    if "category" in data:
        entry.category = (data.get("category") or "General").strip()[:100]
    if "content" in data:
        content = (data.get("content") or "").strip()
        if not content:
            return json_error("Content cannot be empty.", 400)
        entry.content = content
    if "language" in data:
        ok_lang, lang_or_err = validate_language(data.get("language"), default=entry.language)
        if not ok_lang:
            return json_error(lang_or_err, 400)
        entry.language = lang_or_err
    db.session.commit()
    invalidate_nlp_index()
    log_admin_action(get_current_user(), "update_health_info", "health_info", entry.id)
    item = entry.to_dict()
    return jsonify({"success": True, "message": "Health information updated.", "item": item})


@admin_bp.delete("/api/admin/health-info/<int:info_id>")
@admin_required
def admin_delete_health_info(info_id: int):
    entry = db.session.get(HealthInfo, info_id)
    if entry is None:
        return json_error("Health information entry not found.", 404)
    db.session.delete(entry)
    db.session.commit()
    invalidate_nlp_index()
    log_admin_action(get_current_user(), "delete_health_info", "health_info", info_id)
    return jsonify({"success": True, "message": "Health information deleted."})


# ---------- Sources CRUD ----------
@admin_bp.get("/api/admin/sources")
@admin_required
def admin_list_sources():
    rows = Source.query.order_by(Source.name.asc()).all()
    items = [s.to_dict() for s in rows]
    return jsonify({"success": True, "count": len(items), "sources": items, "items": items})


@admin_bp.post("/api/admin/sources")
@admin_required
def admin_create_source():
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)
    name = (data.get("name") or data.get("title") or "").strip()
    url = (data.get("url") or "").strip()
    if not name or not url:
        return json_error("Both 'name' and 'url' are required.", 400)
    if not is_safe_http_url(url):
        return json_error("Source URL must be a valid http:// or https:// address.", 400)
    if Source.query.filter_by(name=name).first() is not None:
        return json_error("A source with this name already exists.", 409)

    source = Source(
        name=name[:200],
        url=url[:500],
        organization=(data.get("organization") or name).strip()[:160],
        description=(data.get("description") or "").strip(),
        verified=bool(data.get("verified", True)),
    )
    db.session.add(source)
    db.session.commit()
    log_admin_action(get_current_user(), "create_source", "source", source.id, details={"name": source.name})
    item = source.to_dict()
    return jsonify({"success": True, "message": "Source added.", "source": item, "item": item}), 201


@admin_bp.put("/api/admin/sources/<int:source_id>")
@admin_required
def admin_update_source(source_id: int):
    source = db.session.get(Source, source_id)
    if source is None:
        return json_error("Source not found.", 404)
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)
    if "name" in data or "title" in data:
        name = (data.get("name") or data.get("title") or "").strip()
        if not name:
            return json_error("Source name cannot be empty.", 400)
        conflict = Source.query.filter(Source.name == name, Source.id != source.id).first()
        if conflict:
            return json_error("Another source with this name already exists.", 409)
        source.name = name[:200]
    if "url" in data:
        url = (data.get("url") or "").strip()
        if not is_safe_http_url(url):
            return json_error("Source URL must be a valid http:// or https:// address.", 400)
        source.url = url[:500]
    if "organization" in data:
        source.organization = (data.get("organization") or "").strip()[:160]
    if "description" in data:
        source.description = (data.get("description") or "").strip()
    if "verified" in data:
        source.verified = bool(data["verified"])
    db.session.commit()
    log_admin_action(get_current_user(), "update_source", "source", source.id)
    item = source.to_dict()
    return jsonify({"success": True, "message": "Source updated.", "source": item, "item": item})


@admin_bp.delete("/api/admin/sources/<int:source_id>")
@admin_required
def admin_delete_source(source_id: int):
    source = db.session.get(Source, source_id)
    if source is None:
        return json_error("Source not found.", 404)
    db.session.delete(source)
    db.session.commit()
    log_admin_action(get_current_user(), "delete_source", "source", source_id)
    return jsonify({"success": True, "message": "Source deleted."})


# ---------- Languages CRUD ----------
@admin_bp.get("/api/admin/languages")
@admin_required
def admin_list_languages():
    rows = Language.query.order_by(Language.id.asc()).all()
    items = [l.to_dict() for l in rows]
    return jsonify({"success": True, "count": len(items), "languages": items, "items": items})


@admin_bp.post("/api/admin/languages")
@admin_required
def admin_create_language():
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)
    code = (data.get("code") or "").strip().lower()
    name = (data.get("name") or "").strip()
    if not code or not name:
        return json_error("Both 'code' and 'name' are required.", 400)
    if Language.query.filter_by(code=code).first() is not None:
        return json_error(f"Language code '{code}' already exists.", 409)
    lang = Language(
        code=code[:10],
        name=name[:64],
        native_name=(data.get("native_name") or name).strip()[:64],
        speech_code=(data.get("speech_code") or f"{code}-IN").strip()[:16],
        enabled=bool(data.get("enabled", True)),
    )
    db.session.add(lang)
    db.session.commit()
    log_admin_action(get_current_user(), "create_language", "language", lang.id, details={"code": lang.code})
    item = lang.to_dict()
    return jsonify({"success": True, "message": "Language added.", "language": item, "item": item}), 201


@admin_bp.put("/api/admin/languages/<int:lang_id>")
@admin_required
def admin_update_language(lang_id: int):
    lang = db.session.get(Language, lang_id)
    if lang is None:
        return json_error("Language not found.", 404)
    data = get_json_body()
    if data is None:
        return json_error("Invalid JSON request body.", 400)
    if "code" in data:
        code = (data.get("code") or "").strip().lower()
        if not code:
            return json_error("Language code cannot be empty.", 400)
        conflict = Language.query.filter(Language.code == code, Language.id != lang.id).first()
        if conflict:
            return json_error(f"Language code '{code}' already exists.", 409)
        lang.code = code[:10]
    if "name" in data:
        name = (data.get("name") or "").strip()
        if not name:
            return json_error("Language name cannot be empty.", 400)
        lang.name = name[:64]
    if "native_name" in data:
        lang.native_name = (data.get("native_name") or "").strip()[:64]
    if "speech_code" in data:
        lang.speech_code = (data.get("speech_code") or "").strip()[:16]
    if "enabled" in data:
        lang.enabled = bool(data["enabled"])
    db.session.commit()
    log_admin_action(get_current_user(), "update_language", "language", lang.id, details={"code": lang.code})
    item = lang.to_dict()
    return jsonify({"success": True, "message": "Language updated.", "language": item, "item": item})


@admin_bp.delete("/api/admin/languages/<int:lang_id>")
@admin_required
def admin_delete_language(lang_id: int):
    lang = db.session.get(Language, lang_id)
    if lang is None:
        return json_error("Language not found.", 404)
    db.session.delete(lang)
    db.session.commit()
    log_admin_action(get_current_user(), "delete_language", "language", lang_id)
    return jsonify({"success": True, "message": "Language deleted."})
