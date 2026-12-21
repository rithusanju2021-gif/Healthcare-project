"""Audit logging, disease search tracking, AI telemetry, and daily usage rollup helpers."""

from __future__ import annotations

import json
import logging
from datetime import date, datetime, timezone

from flask import request
from sqlalchemy import func

from app.extensions import db
from app.models import (
    AITelemetryLog,
    AdminActivityLog,
    ChatMessage,
    ChatSession,
    DiseaseSearchLog,
    UsageDailyStat,
    User,
    UserFeedback,
    utcnow,
)

logger = logging.getLogger(__name__)


def log_admin_action(
    admin_user: User | None,
    action: str,
    target_type: str = "",
    target_id: str | int = "",
    reason: str = "",
    details: dict | None = None,
    admin_email_override: str = "",
) -> None:
    """Record an administrator action in the immutable admin_activity_logs table."""
    try:
        ip = ""
        try:
            ip = (request.remote_addr or "")[:64]
        except RuntimeError:
            ip = ""

        entry = AdminActivityLog(
            admin_user_id=admin_user.id if admin_user else None,
            admin_email=(admin_user.email if admin_user and admin_user.email else admin_email_override)[:255],
            action=action[:80],
            target_type=target_type[:50],
            target_id=str(target_id)[:100] if target_id != "" else "",
            reason=(reason or "")[:1000],
            details_json=json.dumps(details or {}, ensure_ascii=False),
            ip_address=ip,
        )
        db.session.add(entry)
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        logger.warning("Failed to record admin audit log (%s): %s", action, exc)


def record_disease_search(
    query_text: str,
    matched_disease_id: int | None = None,
    disease_name: str = "",
    language: str = "en",
    source: str = "search",
) -> None:
    """Record a disease search, detail view, or disease-matched chat query for analytics."""
    try:
        entry = DiseaseSearchLog(
            query_text=(query_text or "")[:200],
            matched_disease_id=matched_disease_id,
            disease_name=(disease_name or "")[:150],
            language=(language or "en")[:10],
            source=source[:24],
        )
        db.session.add(entry)
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        logger.warning("Failed to record disease search log: %s", exc)


def record_ai_telemetry(
    engine: str,
    status: str,
    provider_attempted: str | None = None,
    latency_ms: int | None = None,
    error_type: str | None = None,
    language: str = "en",
    session_id: str | None = None,
) -> None:
    """Record AI API outcome (success/failure/fallback) and latency without sensitive data."""
    try:
        entry = AITelemetryLog(
            engine=engine[:32],
            provider_attempted=provider_attempted[:32] if provider_attempted else None,
            status=status[:20],
            latency_ms=latency_ms,
            error_type=error_type[:100] if error_type else None,
            language=(language or "en")[:10],
            session_id=session_id[:100] if session_id else None,
        )
        db.session.add(entry)
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        logger.warning("Failed to record AI telemetry: %s", exc)


def refresh_daily_stat(target_date: date | None = None) -> UsageDailyStat:
    """Recompute and persist the aggregated usage_daily_stats row for a UTC date."""
    day = target_date or utcnow().date()
    day_start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    next_day = datetime.fromordinal(day.toordinal() + 1).replace(tzinfo=timezone.utc)

    total_messages = ChatMessage.query.filter(
        ChatMessage.role == "user",
        ChatMessage.created_at >= day_start,
        ChatMessage.created_at < next_day,
    ).count()
    total_sessions = ChatSession.query.filter(
        ChatSession.created_at >= day_start,
        ChatSession.created_at < next_day,
    ).count()
    new_users = User.query.filter(
        User.role == "user",
        User.created_at >= day_start,
        User.created_at < next_day,
    ).count()
    active_users = (
        db.session.query(func.count(func.distinct(ChatSession.user_id)))
        .filter(
            ChatSession.user_id.isnot(None),
            ChatSession.updated_at >= day_start,
            ChatSession.updated_at < next_day,
        )
        .scalar()
        or 0
    )
    ai_success = AITelemetryLog.query.filter(
        AITelemetryLog.provider_attempted.isnot(None),
        AITelemetryLog.status == "success",
        AITelemetryLog.created_at >= day_start,
        AITelemetryLog.created_at < next_day,
    ).count()
    ai_failure = AITelemetryLog.query.filter(
        AITelemetryLog.provider_attempted.isnot(None),
        AITelemetryLog.status == "failure",
        AITelemetryLog.created_at >= day_start,
        AITelemetryLog.created_at < next_day,
    ).count()
    nlp_fallback = AITelemetryLog.query.filter(
        AITelemetryLog.status == "fallback",
        AITelemetryLog.created_at >= day_start,
        AITelemetryLog.created_at < next_day,
    ).count()
    fb_row = (
        db.session.query(func.count(UserFeedback.id), func.coalesce(func.sum(UserFeedback.rating), 0))
        .filter(UserFeedback.created_at >= day_start, UserFeedback.created_at < next_day)
        .first()
    )
    fb_count = int(fb_row[0] or 0) if fb_row else 0
    rating_sum = int(fb_row[1] or 0) if fb_row else 0

    stat = UsageDailyStat.query.filter_by(stat_date=day).first()
    if stat is None:
        stat = UsageDailyStat(stat_date=day)
        db.session.add(stat)

    stat.total_messages = total_messages
    stat.total_sessions = total_sessions
    stat.new_users = new_users
    stat.active_users = active_users
    stat.ai_success_count = ai_success
    stat.ai_failure_count = ai_failure
    stat.nlp_fallback_count = nlp_fallback
    stat.feedback_count = fb_count
    stat.rating_sum = rating_sum
    stat.updated_at = utcnow()
    db.session.commit()
    return stat
