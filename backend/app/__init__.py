"""Flask application factory for the Arogya AI Public Health Chatbot backend."""

from __future__ import annotations

import logging
import os

from flask import Flask, jsonify
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import HTTPException

from app.extensions import bcrypt, cors, db, limiter
from app.routes.admin import admin_bp
from app.routes.auth import auth_bp
from app.routes.chat import chat_bp
from app.routes.diseases import diseases_bp
from app.routes.feedback import feedback_bp
from app.routes.health import health_bp
from app.routes.history import history_bp
from app.routes.hospitals import hospitals_bp
from app.routes.voice import voice_bp
from config import get_config


def _configure_logging(app: Flask) -> None:
    level = logging.DEBUG if app.debug else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    # Keep verbose third-party HTTP/SDK loggers quiet so request payloads never flood logs
    for noisy in ("groq", "httpx", "httpcore", "urllib3", "openai", "google"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(HTTPException)
    def handle_http_error(exc: HTTPException):
        message = exc.description or exc.name
        if exc.code == 413:
            message = "Uploaded file or request body is too large."
        elif exc.code == 429:
            message = "Too many requests. Please slow down and try again shortly."
        elif exc.code == 404:
            message = "Requested endpoint or resource was not found."
        return (
            jsonify(
                {
                    "success": False,
                    "message": message,
                    "error": message,
                    "status": exc.code,
                }
            ),
            exc.code or 500,
        )

    @app.errorhandler(SQLAlchemyError)
    def handle_db_error(exc: SQLAlchemyError):
        db.session.rollback()
        app.logger.error("Database error (%s)", type(exc).__name__)
        return (
            jsonify(
                {
                    "success": False,
                    "message": "Database service is temporarily unavailable. Please try again shortly.",
                    "error": "Database unavailable",
                }
            ),
            503,
        )

    @app.errorhandler(Exception)
    def handle_unexpected_error(exc: Exception):
        app.logger.exception("Unhandled server error: %s", exc)
        return (
            jsonify(
                {
                    "success": False,
                    "message": "An unexpected server error occurred.",
                    "error": "Internal server error",
                }
            ),
            500,
        )


def _register_security_headers(app: Flask) -> None:
    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "geolocation=(self), camera=()")
        if app.config.get("ENV") == "production":
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        return response


def create_app(config_name: str | None = None, config_overrides: dict | None = None, auto_seed: bool = True) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__)
    cfg_class = get_config(config_name)
    app.config.from_object(cfg_class)

    if config_overrides:
        app.config.update(config_overrides)

    # Enforce strict config validation in production
    if app.config.get("ENV") == "production" and not app.config.get("TESTING"):
        cfg_class.validate()
        if app.config.get("SMS_PROVIDER") == "none":
            app.logger.warning("Production notice: SMS_PROVIDER is 'none'; phone OTP endpoints will return HTTP 503.")
        if not app.config.get("SMTP_HOST"):
            app.logger.warning("Production notice: SMTP_HOST is empty; email OTP and password reset emails will not send.")

    _configure_logging(app)

    # Initialize extensions
    db.init_app(app)
    bcrypt.init_app(app)
    allowed_origins: list = list(app.config["CORS_ORIGINS"])
    origin_regex = (app.config.get("CORS_ORIGIN_REGEX") or "").strip()
    if origin_regex:
        import re

        allowed_origins.append(re.compile(origin_regex))
    cors.init_app(
        app,
        resources={r"/api/*": {"origins": allowed_origins}},
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "Accept"],
        supports_credentials=True,
    )
    limiter.init_app(app)

    # Register blueprints
    app.register_blueprint(health_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(chat_bp)
    app.register_blueprint(diseases_bp)
    app.register_blueprint(history_bp)
    app.register_blueprint(hospitals_bp)
    app.register_blueprint(voice_bp)
    app.register_blueprint(feedback_bp)
    app.register_blueprint(admin_bp)

    _register_error_handlers(app)
    _register_security_headers(app)

    @app.get("/")
    def root_index():
        return jsonify(
            {
                "success": True,
                "service": "Arogya AI Public Health Chatbot API",
                "health": "/api/health",
            }
        )

    # Ensure database schema exists and optionally seed baseline public health content
    with app.app_context():
        # Import models so SQLAlchemy registers every table, run safe migrations, then create missing tables
        from app import models  # noqa: F401
        from app.migrate import ensure_schema_migrated
        from app.models import Disease
        from app.seed import seed_database

        ensure_schema_migrated(app)
        db.create_all()
        if auto_seed and not app.config.get("TESTING") and Disease.query.count() == 0:
            seed_database(
                admin_password=app.config.get("SEED_ADMIN_PASSWORD") or None,
                admin_email=app.config.get("SEED_ADMIN_EMAIL"),
                admin_name=app.config.get("SEED_ADMIN_NAME"),
                print_credentials=True,
            )

    # Clear cached NLP index when a fresh app instance starts
    from app.services.nlp_engine import invalidate_nlp_index

    invalidate_nlp_index()
    return app


def is_production() -> bool:
    return os.getenv("FLASK_ENV", "development").strip().lower() == "production"
