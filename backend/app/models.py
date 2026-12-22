"""SQLAlchemy ORM models for the Public Health Chatbot database."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from app.extensions import db


def utcnow() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def iso_utc(dt: datetime | None) -> str | None:
    """Format a datetime as ISO-8601 UTC string."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def mask_phone(phone: str | None) -> str | None:
    """Return a privacy-masked phone number (e.g., +91******3210)."""
    if not phone:
        return None
    if len(phone) <= 4:
        return "****"
    prefix_len = 3 if phone.startswith("+") and len(phone) > 7 else 0
    middle_len = max(2, len(phone) - prefix_len - 4)
    return f"{phone[:prefix_len]}{'*' * middle_len}{phone[-4:]}"


disease_sources = db.Table(
    "disease_sources",
    db.Column("disease_id", db.Integer, db.ForeignKey("diseases.id", ondelete="CASCADE"), primary_key=True),
    db.Column("source_id", db.Integer, db.ForeignKey("sources.id", ondelete="CASCADE"), primary_key=True),
)


class Language(db.Model):
    __tablename__ = "languages"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(10), unique=True, nullable=False, index=True)
    name = db.Column(db.String(64), nullable=False)
    native_name = db.Column(db.String(64), nullable=False, default="")
    speech_code = db.Column(db.String(16), nullable=False, default="")
    enabled = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "native_name": self.native_name or self.name,
            "speech_code": self.speech_code or self.code,
            "enabled": bool(self.enabled),
        }


def mask_email(email: str | None) -> str | None:
    """Return a privacy-masked email address (e.g., r***h@example.com)."""
    if not email or "@" not in email:
        return None
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        masked_local = local[0] + "*"
    else:
        masked_local = f"{local[0]}{'*' * min(4, len(local) - 2)}{local[-1]}"
    return f"{masked_local}@{domain}"


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    supabase_uid = db.Column(db.String(36), unique=True, nullable=True, index=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=True, index=True)
    is_email_verified = db.Column(db.Boolean, nullable=False, default=False)
    phone_number = db.Column(db.String(20), unique=True, nullable=True, index=True)
    is_phone_verified = db.Column(db.Boolean, nullable=False, default=False)
    password_hash = db.Column(db.String(255), nullable=True)
    role = db.Column(db.String(20), nullable=False, default="user", index=True)
    preferred_language = db.Column(db.String(10), nullable=False, default="en")
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    last_active_at = db.Column(db.DateTime(timezone=True), nullable=True, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    admin_profile = db.relationship("Admin", back_populates="user", uselist=False, cascade="all, delete-orphan")
    sessions = db.relationship("UserSession", back_populates="user", cascade="all, delete-orphan")
    chat_sessions = db.relationship("ChatSession", back_populates="user", cascade="all, delete-orphan")
    otp_records = db.relationship("OTPVerification", back_populates="user")
    feedback_entries = db.relationship("UserFeedback", back_populates="user")

    def to_dict(self, include_stats: bool = False, mask_contact: bool = False) -> dict:
        phone_out = mask_phone(self.phone_number) if mask_contact else self.phone_number
        email_out = mask_email(self.email) if mask_contact else self.email
        data = {
            "id": self.id,
            "supabase_uid": self.supabase_uid,
            "name": self.name,
            "email": email_out,
            "email_masked": mask_email(self.email),
            "is_email_verified": bool(self.is_email_verified),
            "phone_number": phone_out,
            "phone_masked": mask_phone(self.phone_number),
            "is_phone_verified": bool(self.is_phone_verified),
            "has_password": bool(self.password_hash),
            "role": self.role,
            "language": self.preferred_language,
            "preferred_language": self.preferred_language,
            "is_active": bool(self.is_active),
            "last_active_at": iso_utc(self.last_active_at),
            "created_at": iso_utc(self.created_at),
            "updated_at": iso_utc(self.updated_at),
        }
        if include_stats:
            data["conversation_count"] = len(self.chat_sessions)
        return data


class Admin(db.Model):
    __tablename__ = "admins"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    title = db.Column(db.String(120), nullable=False, default="System Administrator")
    permissions = db.Column(db.Text, nullable=False, default="all")
    last_login_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="admin_profile")

    def has_permission(self, permission: str) -> bool:
        perms = {p.strip().lower() for p in (self.permissions or "").split(",") if p.strip()}
        return "all" in perms or permission.lower() in perms

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "title": self.title,
            "permissions": self.permissions,
            "last_login_at": iso_utc(self.last_login_at),
            "created_at": iso_utc(self.created_at),
        }


class UserSession(db.Model):
    __tablename__ = "user_sessions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = db.Column(db.String(64), unique=True, nullable=False, index=True)
    refresh_token_hash = db.Column(db.String(64), unique=True, nullable=True, index=True)
    auth_scope = db.Column(db.String(16), nullable=False, default="user", index=True)  # "user" | "admin"
    user_agent = db.Column(db.String(255), nullable=True)
    ip_address = db.Column(db.String(64), nullable=True)
    revoked = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    refresh_expires_at = db.Column(db.DateTime(timezone=True), nullable=True)

    user = db.relationship("User", back_populates="sessions")


class OTPVerification(db.Model):
    __tablename__ = "otp_verifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    channel = db.Column(db.String(16), nullable=False, default="phone", index=True)  # "phone" | "email"
    destination = db.Column(db.String(255), nullable=True, index=True)
    phone_number = db.Column(db.String(20), nullable=True, index=True)
    purpose = db.Column(db.String(24), nullable=False, default="login", index=True)  # "registration" | "login" | "verify_email" | "verify_phone"
    otp_hash = db.Column(db.String(64), nullable=False)
    attempts = db.Column(db.Integer, nullable=False, default=0)
    max_attempts = db.Column(db.Integer, nullable=False, default=5)
    consumed = db.Column(db.Boolean, nullable=False, default=False)
    sms_provider = db.Column(db.String(32), nullable=False, default="none")
    ip_address = db.Column(db.String(64), nullable=True)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False, index=True)
    verified_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    user = db.relationship("User", back_populates="otp_records")


class PasswordResetToken(db.Model):
    __tablename__ = "password_reset_tokens"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = db.Column(db.String(64), unique=True, nullable=False, index=True)
    used = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)


class Source(db.Model):
    __tablename__ = "sources"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), unique=True, nullable=False)
    url = db.Column(db.String(500), nullable=False)
    organization = db.Column(db.String(160), nullable=False, default="")
    description = db.Column(db.Text, nullable=False, default="")
    verified = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "title": self.name,
            "url": self.url,
            "organization": self.organization or self.name,
            "description": self.description,
            "verified": bool(self.verified),
            "created_at": iso_utc(self.created_at),
        }


class Disease(db.Model):
    __tablename__ = "diseases"

    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(80), unique=True, nullable=False, index=True)
    name = db.Column(db.String(150), nullable=False, index=True)
    category = db.Column(db.String(100), nullable=False, index=True)
    description = db.Column(db.Text, nullable=False)
    overview = db.Column(db.Text, nullable=False, default="")
    causes = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    symptoms = db.relationship(
        "Symptom",
        back_populates="disease",
        cascade="all, delete-orphan",
        order_by="Symptom.display_order, Symptom.id",
    )
    prevention_methods = db.relationship(
        "Prevention",
        back_populates="disease",
        cascade="all, delete-orphan",
        order_by="Prevention.display_order, Prevention.id",
    )
    warning_signs = db.relationship(
        "WarningSign",
        back_populates="disease",
        cascade="all, delete-orphan",
        order_by="WarningSign.display_order, WarningSign.id",
    )
    faqs = db.relationship("FAQ", back_populates="disease", cascade="all, delete-orphan")
    sources = db.relationship("Source", secondary=disease_sources, lazy="select")
    translations = db.relationship(
        "DiseaseTranslation",
        back_populates="disease",
        cascade="all, delete-orphan",
    )

    def get_translation(self, lang: str) -> "DiseaseTranslation | None":
        code = (lang or "en").strip().lower()
        if code == "en":
            return None
        for tr in self.translations:
            if tr.language_code == code:
                return tr
        return None

    def to_dict(self, lang: str = "en", include_details: bool = True, admin_mode: bool = False) -> dict:
        requested = (lang or "en").strip().lower()
        tr = None if admin_mode else self.get_translation(requested)

        if tr is not None:
            name = tr.name or self.name
            category = tr.category or self.category
            description = tr.description or self.description
            overview = tr.overview or self.overview or description
            causes = tr.causes or self.causes
            symptoms_list = json.loads(tr.symptoms_json) if tr.symptoms_json else [s.description for s in self.symptoms]
            prevention_list = json.loads(tr.prevention_json) if tr.prevention_json else [p.description for p in self.prevention_methods]
            warning_list = json.loads(tr.warning_signs_json) if tr.warning_signs_json else [w.description for w in self.warning_signs]
            resolved_lang = requested
        else:
            name = self.name
            category = self.category
            description = self.description
            overview = self.overview or self.description
            causes = self.causes
            symptoms_list = [s.description for s in self.symptoms]
            prevention_list = [p.description for p in self.prevention_methods]
            warning_list = [w.description for w in self.warning_signs]
            resolved_lang = "en"

        payload = {
            "id": self.id,
            "slug": self.slug,
            "name": name,
            "english_name": self.name,
            "category": category,
            "description": description,
            "symptoms": symptoms_list,
            "prevention": prevention_list,
            "language": resolved_lang,
            "translated": resolved_lang == requested,
        }
        if include_details:
            payload.update(
                {
                    "overview": overview,
                    "causes": causes,
                    "warning_signs": warning_list,
                    "when_to_seek_help": warning_list,
                    "sources": [s.to_dict() for s in self.sources],
                    "created_at": iso_utc(self.created_at),
                    "updated_at": iso_utc(self.updated_at),
                }
            )
        return payload


class DiseaseTranslation(db.Model):
    __tablename__ = "disease_translations"
    __table_args__ = (
        db.UniqueConstraint("disease_id", "language_code", name="uq_disease_language"),
    )

    id = db.Column(db.Integer, primary_key=True)
    disease_id = db.Column(db.Integer, db.ForeignKey("diseases.id", ondelete="CASCADE"), nullable=False, index=True)
    language_code = db.Column(db.String(10), db.ForeignKey("languages.code", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(150), nullable=False, default="")
    description = db.Column(db.Text, nullable=False, default="")
    overview = db.Column(db.Text, nullable=False, default="")
    causes = db.Column(db.Text, nullable=False, default="")
    symptoms_json = db.Column(db.Text, nullable=False, default="[]")
    prevention_json = db.Column(db.Text, nullable=False, default="[]")
    warning_signs_json = db.Column(db.Text, nullable=False, default="[]")

    disease = db.relationship("Disease", back_populates="translations")


class Symptom(db.Model):
    __tablename__ = "symptoms"

    id = db.Column(db.Integer, primary_key=True)
    disease_id = db.Column(db.Integer, db.ForeignKey("diseases.id", ondelete="CASCADE"), nullable=False, index=True)
    description = db.Column(db.String(300), nullable=False)
    severity = db.Column(db.String(30), nullable=False, default="common")
    display_order = db.Column(db.Integer, nullable=False, default=0)

    disease = db.relationship("Disease", back_populates="symptoms")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "disease_id": self.disease_id,
            "description": self.description,
            "severity": self.severity,
        }


class Prevention(db.Model):
    __tablename__ = "prevention"

    id = db.Column(db.Integer, primary_key=True)
    disease_id = db.Column(db.Integer, db.ForeignKey("diseases.id", ondelete="CASCADE"), nullable=False, index=True)
    description = db.Column(db.String(400), nullable=False)
    display_order = db.Column(db.Integer, nullable=False, default=0)

    disease = db.relationship("Disease", back_populates="prevention_methods")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "disease_id": self.disease_id,
            "description": self.description,
        }


class WarningSign(db.Model):
    __tablename__ = "warning_signs"

    id = db.Column(db.Integer, primary_key=True)
    disease_id = db.Column(db.Integer, db.ForeignKey("diseases.id", ondelete="CASCADE"), nullable=False, index=True)
    description = db.Column(db.String(400), nullable=False)
    is_emergency = db.Column(db.Boolean, nullable=False, default=True)
    display_order = db.Column(db.Integer, nullable=False, default=0)

    disease = db.relationship("Disease", back_populates="warning_signs")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "disease_id": self.disease_id,
            "description": self.description,
            "is_emergency": bool(self.is_emergency),
        }


class FAQ(db.Model):
    __tablename__ = "faqs"

    id = db.Column(db.Integer, primary_key=True)
    disease_id = db.Column(db.Integer, db.ForeignKey("diseases.id", ondelete="SET NULL"), nullable=True, index=True)
    question = db.Column(db.String(500), nullable=False)
    answer = db.Column(db.Text, nullable=False)
    language = db.Column(db.String(10), nullable=False, default="en", index=True)
    keywords = db.Column(db.String(500), nullable=False, default="")
    source_id = db.Column(db.Integer, db.ForeignKey("sources.id", ondelete="SET NULL"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    disease = db.relationship("Disease", back_populates="faqs")
    source = db.relationship("Source")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "disease_id": self.disease_id,
            "question": self.question,
            "answer": self.answer,
            "language": self.language,
            "keywords": self.keywords,
            "source": self.source.to_dict() if self.source else None,
            "created_at": iso_utc(self.created_at),
            "updated_at": iso_utc(self.updated_at),
        }


class HealthInfo(db.Model):
    __tablename__ = "health_info"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(100), nullable=False, default="General")
    content = db.Column(db.Text, nullable=False)
    language = db.Column(db.String(10), nullable=False, default="en", index=True)
    source_id = db.Column(db.Integer, db.ForeignKey("sources.id", ondelete="SET NULL"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    source = db.relationship("Source")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "category": self.category,
            "content": self.content,
            "language": self.language,
            "source": self.source.to_dict() if self.source else None,
            "created_at": iso_utc(self.created_at),
            "updated_at": iso_utc(self.updated_at),
        }


class ChatSession(db.Model):
    __tablename__ = "chat_sessions"

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.String(100), unique=True, nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    title = db.Column(db.String(160), nullable=False, default="New chat")
    language = db.Column(db.String(10), nullable=False, default="en", index=True)
    retained_until = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow, index=True)

    user = db.relationship("User", back_populates="chat_sessions")
    messages = db.relationship(
        "ChatMessage",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at, ChatMessage.id",
    )

    def to_dict(self, include_messages: bool = True) -> dict:
        preview = ""
        if self.messages:
            last_msg = self.messages[-1]
            preview = (last_msg.content or "")[:120]
        data = {
            "id": self.session_id,
            "db_id": self.id,
            "session_id": self.session_id,
            "user_id": self.user_id,
            "title": self.title,
            "language": self.language,
            "preview": preview,
            "message_count": len(self.messages),
            "retained_until": iso_utc(self.retained_until),
            "created_at": iso_utc(self.created_at),
            "updated_at": iso_utc(self.updated_at),
        }
        if include_messages:
            data["messages"] = [m.to_dict() for m in self.messages]
        return data


class ChatMessage(db.Model):
    __tablename__ = "chat_messages"

    id = db.Column(db.Integer, primary_key=True)
    session_pk = db.Column(db.Integer, db.ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    role = db.Column(db.String(16), nullable=False, index=True)  # "user" or "ai"
    content = db.Column(db.Text, nullable=False)
    language = db.Column(db.String(10), nullable=False, default="en", index=True)
    detected_language = db.Column(db.String(10), nullable=False, default="en")
    sources_json = db.Column(db.Text, nullable=False, default="[]")
    engine = db.Column(db.String(32), nullable=False, default="nlp", index=True)
    emergency = db.Column(db.Boolean, nullable=False, default=False, index=True)
    safety_flags_json = db.Column(db.Text, nullable=False, default="[]")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    session = db.relationship("ChatSession", back_populates="messages")

    def to_dict(self) -> dict:
        try:
            sources = json.loads(self.sources_json) if self.sources_json else []
        except (ValueError, TypeError):
            sources = []
        try:
            flags = json.loads(self.safety_flags_json) if self.safety_flags_json else []
        except (ValueError, TypeError):
            flags = []
        timestamp = iso_utc(self.created_at)
        return {
            "id": self.id,
            "role": self.role,
            "text": self.content,
            "content": self.content,
            "language": self.language,
            "detected_language": self.detected_language,
            "sources": sources,
            "engine": self.engine,
            "emergency": bool(self.emergency),
            "safety_flags": flags,
            "time": timestamp,
            "created_at": timestamp,
        }


class UserFeedback(db.Model):
    __tablename__ = "user_feedback"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    session_id = db.Column(db.String(100), nullable=True, index=True)
    message_id = db.Column(db.Integer, db.ForeignKey("chat_messages.id", ondelete="SET NULL"), nullable=True)
    rating = db.Column(db.Integer, nullable=False, index=True)  # 1 to 5
    comment = db.Column(db.Text, nullable=False, default="")
    language = db.Column(db.String(10), nullable=False, default="en", index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    user = db.relationship("User", back_populates="feedback_entries")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "user_label": f"User #{self.user_id}" if self.user_id else "Guest",
            "session_id": self.session_id,
            "message_id": self.message_id,
            "rating": self.rating,
            "comment": self.comment,
            "language": self.language,
            "created_at": iso_utc(self.created_at),
        }


class AdminActivityLog(db.Model):
    __tablename__ = "admin_activity_logs"

    id = db.Column(db.Integer, primary_key=True)
    admin_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    admin_email = db.Column(db.String(255), nullable=False, default="")
    action = db.Column(db.String(80), nullable=False, index=True)
    target_type = db.Column(db.String(50), nullable=False, default="")
    target_id = db.Column(db.String(100), nullable=False, default="")
    reason = db.Column(db.Text, nullable=False, default="")
    details_json = db.Column(db.Text, nullable=False, default="{}")
    ip_address = db.Column(db.String(64), nullable=False, default="")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    def to_dict(self) -> dict:
        try:
            details = json.loads(self.details_json) if self.details_json else {}
        except (ValueError, TypeError):
            details = {}
        return {
            "id": self.id,
            "admin_user_id": self.admin_user_id,
            "admin_email": self.admin_email,
            "action": self.action,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "reason": self.reason,
            "details": details,
            "ip_address": self.ip_address,
            "created_at": iso_utc(self.created_at),
        }


class DiseaseSearchLog(db.Model):
    __tablename__ = "disease_search_logs"

    id = db.Column(db.Integer, primary_key=True)
    query_text = db.Column(db.String(200), nullable=False, default="")
    matched_disease_id = db.Column(db.Integer, db.ForeignKey("diseases.id", ondelete="SET NULL"), nullable=True, index=True)
    disease_name = db.Column(db.String(150), nullable=False, default="", index=True)
    language = db.Column(db.String(10), nullable=False, default="en", index=True)
    source = db.Column(db.String(24), nullable=False, default="search", index=True)  # "search" | "detail" | "chat"
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class AITelemetryLog(db.Model):
    __tablename__ = "ai_telemetry_logs"

    id = db.Column(db.Integer, primary_key=True)
    engine = db.Column(db.String(32), nullable=False, index=True)  # "gemini" | "openai" | "nlp" | "safety"
    provider_attempted = db.Column(db.String(32), nullable=True, index=True)  # "gemini" | "openai" | None
    status = db.Column(db.String(20), nullable=False, index=True)  # "success" | "failure" | "fallback"
    latency_ms = db.Column(db.Integer, nullable=True)
    error_type = db.Column(db.String(100), nullable=True)
    language = db.Column(db.String(10), nullable=False, default="en", index=True)
    session_id = db.Column(db.String(100), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class UsageDailyStat(db.Model):
    __tablename__ = "usage_daily_stats"

    id = db.Column(db.Integer, primary_key=True)
    stat_date = db.Column(db.Date, unique=True, nullable=False, index=True)
    total_messages = db.Column(db.Integer, nullable=False, default=0)
    total_sessions = db.Column(db.Integer, nullable=False, default=0)
    new_users = db.Column(db.Integer, nullable=False, default=0)
    active_users = db.Column(db.Integer, nullable=False, default=0)
    ai_success_count = db.Column(db.Integer, nullable=False, default=0)
    ai_failure_count = db.Column(db.Integer, nullable=False, default=0)
    nlp_fallback_count = db.Column(db.Integer, nullable=False, default=0)
    feedback_count = db.Column(db.Integer, nullable=False, default=0)
    rating_sum = db.Column(db.Integer, nullable=False, default=0)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    def to_dict(self) -> dict:
        avg_rating = round(self.rating_sum / self.feedback_count, 2) if self.feedback_count > 0 else None
        return {
            "date": self.stat_date.isoformat(),
            "total_messages": self.total_messages,
            "total_sessions": self.total_sessions,
            "new_users": self.new_users,
            "active_users": self.active_users,
            "ai_success_count": self.ai_success_count,
            "ai_failure_count": self.ai_failure_count,
            "nlp_fallback_count": self.nlp_fallback_count,
            "feedback_count": self.feedback_count,
            "average_rating": avg_rating,
        }


# ---------- Clinical Consultation, Recommendations, Hospitals & Emergency Alerts ----------
class SymptomRecord(db.Model):
    """Persistent structured consultation state per chat session (no duplicate Qs)."""

    __tablename__ = "symptom_records"

    id = db.Column(db.Integer, primary_key=True)
    session_pk = db.Column(db.Integer, db.ForeignKey("chat_sessions.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    primary_symptoms_json = db.Column(db.Text, nullable=False, default="[]")
    secondary_symptoms_json = db.Column(db.Text, nullable=False, default="[]")
    negated_symptoms_json = db.Column(db.Text, nullable=False, default="[]")
    duration_text = db.Column(db.String(80), nullable=False, default="")
    duration_days = db.Column(db.Integer, nullable=True)
    severity = db.Column(db.String(24), nullable=False, default="unspecified")
    age_group = db.Column(db.String(24), nullable=False, default="unspecified")
    medical_history_json = db.Column(db.Text, nullable=False, default="[]")
    risk_factors_json = db.Column(db.Text, nullable=False, default="[]")
    followups_asked_json = db.Column(db.Text, nullable=False, default="[]")
    measured_temp = db.Column(db.String(32), nullable=False, default="")
    consultation_stage = db.Column(db.String(32), nullable=False, default="gathering")  # gathering | assessment | emergency
    urgency_level = db.Column(db.String(24), nullable=False, default="routine", index=True)
    language = db.Column(db.String(10), nullable=False, default="en")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    def to_dict(self) -> dict:
        def _j(raw: str) -> list:
            try:
                val = json.loads(raw or "[]")
                return val if isinstance(val, list) else []
            except (ValueError, TypeError):
                return []

        return {
            "primary_symptoms": _j(self.primary_symptoms_json),
            "secondary_symptoms": _j(self.secondary_symptoms_json),
            "negated_symptoms": _j(self.negated_symptoms_json),
            "duration_text": self.duration_text,
            "duration_days": self.duration_days,
            "severity": self.severity,
            "age_group": self.age_group,
            "medical_history": _j(self.medical_history_json),
            "risk_factors": _j(self.risk_factors_json),
            "followups_asked": _j(self.followups_asked_json),
            "measured_temp": self.measured_temp,
            "consultation_stage": self.consultation_stage,
            "urgency_level": self.urgency_level,
            "language": self.language,
            "updated_at": iso_utc(self.updated_at),
        }


class PossibleCondition(db.Model):
    """Preliminary non-diagnostic condition ranking from entropy-weighted Naive Bayes."""

    __tablename__ = "possible_conditions"

    id = db.Column(db.Integer, primary_key=True)
    session_pk = db.Column(db.Integer, db.ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    condition_slug = db.Column(db.String(80), nullable=False, index=True)
    condition_name = db.Column(db.String(150), nullable=False)
    score = db.Column(db.Float, nullable=False, default=0.0)
    matching_symptoms_json = db.Column(db.Text, nullable=False, default="[]")
    missing_symptoms_json = db.Column(db.Text, nullable=False, default="[]")
    rationale = db.Column(db.Text, nullable=False, default="")
    urgency_level = db.Column(db.String(24), nullable=False, default="routine")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    def to_dict(self) -> dict:
        return {
            "slug": self.condition_slug,
            "name": self.condition_name,
            "score": round(float(self.score), 3),
            "matching_symptoms": json.loads(self.matching_symptoms_json or "[]"),
            "missing_symptoms": json.loads(self.missing_symptoms_json or "[]"),
            "rationale": self.rationale,
            "urgency_level": self.urgency_level,
        }


class DoctorRecommendation(db.Model):
    """Appropriate medical specialist category recommended for a consultation."""

    __tablename__ = "doctor_recommendations"

    id = db.Column(db.Integer, primary_key=True)
    session_pk = db.Column(db.Integer, db.ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    specialist = db.Column(db.String(120), nullable=False, index=True)
    reason = db.Column(db.Text, nullable=False, default="")
    when_to_consult = db.Column(db.String(255), nullable=False, default="")
    urgency_level = db.Column(db.String(24), nullable=False, default="routine")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    def to_dict(self) -> dict:
        return {
            "specialist": self.specialist,
            "reason": self.reason,
            "when_to_consult": self.when_to_consult,
            "urgency_level": self.urgency_level,
        }


class RecommendedTest(db.Model):
    """Diagnostic test suggestions for discussion with a qualified physician."""

    __tablename__ = "recommended_tests"

    id = db.Column(db.Integer, primary_key=True)
    session_pk = db.Column(db.Integer, db.ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    test_name = db.Column(db.String(160), nullable=False)
    what_it_checks = db.Column(db.Text, nullable=False, default="")
    why_considered = db.Column(db.Text, nullable=False, default="")
    recommended_by = db.Column(db.String(120), nullable=False, default="General Physician")
    requires_evaluation = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    def to_dict(self) -> dict:
        return {
            "test_name": self.test_name,
            "what_it_checks": self.what_it_checks,
            "why_considered": self.why_considered,
            "recommended_by": self.recommended_by,
            "requires_evaluation": bool(self.requires_evaluation),
        }


class HospitalRecord(db.Model):
    """Cache of real, externally verified hospitals (OpenStreetMap / Google Places)."""

    __tablename__ = "hospital_records"

    id = db.Column(db.Integer, primary_key=True)
    external_id = db.Column(db.String(120), unique=True, nullable=False, index=True)
    name = db.Column(db.String(220), nullable=False, index=True)
    facility_type = db.Column(db.String(24), nullable=False, default="unknown", index=True)  # government | private | unknown
    address = db.Column(db.Text, nullable=False, default="")
    city = db.Column(db.String(120), nullable=False, default="", index=True)
    pincode = db.Column(db.String(20), nullable=False, default="", index=True)
    lat = db.Column(db.Float, nullable=False)
    lon = db.Column(db.Float, nullable=False)
    phone = db.Column(db.String(64), nullable=False, default="")
    emergency_capable = db.Column(db.Boolean, nullable=True)
    specialties = db.Column(db.Text, nullable=False, default="")
    source_name = db.Column(db.String(80), nullable=False, default="OpenStreetMap")
    source_url = db.Column(db.String(400), nullable=False, default="")
    verified_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    def to_dict(self, distance_km: float | None = None) -> dict:
        data = {
            "id": self.id,
            "external_id": self.external_id,
            "name": self.name,
            "facility_type": self.facility_type,
            "address": self.address,
            "city": self.city,
            "pincode": self.pincode,
            "lat": self.lat,
            "lon": self.lon,
            "phone": self.phone,
            "emergency_capable": self.emergency_capable,
            "specialties": self.specialties,
            "directions_url": f"https://www.google.com/maps/dir/?api=1&destination={self.lat},{self.lon}",
            "source_name": self.source_name,
            "source_url": self.source_url,
            "verified_at": iso_utc(self.verified_at),
        }
        if distance_km is not None:
            data["distance_km"] = round(distance_km, 2)
        return data


class EmergencyAlert(db.Model):
    """Privacy-minimized emergency alert records for analytics (no raw message PII)."""

    __tablename__ = "emergency_alerts"

    id = db.Column(db.Integer, primary_key=True)
    session_pk = db.Column(db.Integer, db.ForeignKey("chat_sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    alert_type = db.Column(db.String(32), nullable=False, index=True)  # medical_emergency | self_harm
    matched_category = db.Column(db.String(80), nullable=False, default="red_flag")
    language = db.Column(db.String(10), nullable=False, default="en", index=True)
    urgency_level = db.Column(db.String(24), nullable=False, default="emergency")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "alert_type": self.alert_type,
            "matched_category": self.matched_category,
            "language": self.language,
            "urgency_level": self.urgency_level,
            "created_at": iso_utc(self.created_at),
        }
