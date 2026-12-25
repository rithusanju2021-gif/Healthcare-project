"""Arogya AI Smart Healthcare Platform — FastAPI Application Entry Point."""

from __future__ import annotations

import logging
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.routers import (
    admin,
    analytics,
    appointments,
    assessment,
    auth,
    availability,
    chat,
    doctors,
    guest,
    health,
    hospitals,
    languages,
    notifications,
    patients,
    reports,
    specialties,
    symptoms,
)
from app.seed import seed_platform_data

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("arogya_api")


def init_db_and_seed() -> None:
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_platform_data(db)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db_and_seed()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Arogya AI — Smart Healthcare Assistance & Hospital Connectivity API",
        version="2.0.0",
        description=(
            "Modular FastAPI backend combining NLP symptom understanding, Entropy-Weighted Naive Bayes, "
            "rule-based medical safety, LLM explanation wrappers, 8-language support, verified hospital/doctor "
            "discovery, transactional appointment booking, and private medical report analysis."
        ),
        lifespan=lifespan,
    )

    cors_kwargs = {
        "allow_origins": settings.cors_origin_list,
        "allow_credentials": True,
        "allow_methods": ["*"],
        "allow_headers": ["*"],
    }
    if settings.cors_origin_regex.strip():
        cors_kwargs["allow_origin_regex"] = settings.cors_origin_regex.strip()
    app.add_middleware(CORSMiddleware, **cors_kwargs)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return resp

    @app.exception_handler(SQLAlchemyError)
    async def db_error_handler(_request: Request, exc: SQLAlchemyError):
        logger.error("Database error (%s)", type(exc).__name__)
        return JSONResponse(status_code=503, content={"success": False, "detail": "Database temporarily unavailable."})

    for r in (
        health.router,
        languages.router,
        auth.router,
        guest.router,
        patients.router,
        hospitals.router,
        doctors.router,
        specialties.router,
        symptoms.router,
        assessment.router,
        chat.router,
        availability.router,
        appointments.router,
        reports.router,
        notifications.router,
        admin.router,
        analytics.router,
    ):
        app.include_router(r)

    @app.get("/")
    def root():
        return {"success": True, "service": "Arogya AI Platform API", "docs": "/docs", "health": "/api/health"}

    return app


app = create_app()
