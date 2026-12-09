"""FastAPI application entrypoint for VYORA AI."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from threading import Thread

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from backend.app.config import settings
from backend.app.database import Base, SessionLocal, engine, ensure_geotrack_columns
from backend.app.models.grievance import Grievance
from backend.app.routes import ai, analytics, auth, chat, departments, geotrack, grievances, reports, sla, voice
from backend.app.services.classification_service import get_classifier_service
from backend.app.services.embedding_service import get_embedding_service
from backend.seed.taxonomy import seed_taxonomy_and_users

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)


def _warmup_ai_models() -> None:
    """Preload ML classifier, embedding model, and recent grievance vectors in background."""
    if os.getenv("VYORA_OFFLINE_EMBEDDINGS") == "1":
        return
    try:
        get_classifier_service()._try_load_model()
        db = SessionLocal()
        try:
            cutoff = datetime.now(timezone.utc) - timedelta(days=30)
            recent_texts = [
                row[0] or row[1]
                for row in db.execute(
                    select(Grievance.normalized_text, Grievance.original_text)
                    .where(Grievance.created_at >= cutoff)
                    .order_by(Grievance.created_at.desc())
                    .limit(500)
                ).all()
                if (row[0] or row[1])
            ]
        finally:
            db.close()
        get_embedding_service().warm_up(recent_texts)
        logging.getLogger(__name__).info(
            "AI warmup complete (%d recent grievance embeddings cached).", len(recent_texts)
        )
    except Exception as exc:  # pragma: no cover - defensive startup guard
        logging.getLogger(__name__).warning("Background AI warmup skipped: %s", exc)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize database schema and ensure core civic taxonomy is seeded."""
    Base.metadata.create_all(bind=engine)
    ensure_geotrack_columns(engine)
    db = SessionLocal()
    try:
        seed_taxonomy_and_users(db)
    finally:
        db.close()
    if os.getenv("VYORA_OFFLINE_EMBEDDINGS") != "1":
        Thread(target=_warmup_ai_models, name="vyora-ai-warmup", daemon=True).start()
    yield


app = FastAPI(
    title=settings.project_name,
    version=settings.version,
    description=(
        "VYORA AI — Intelligent Citizen Grievance Classification, Prioritization & Smart Routing Platform"
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(departments.router)
app.include_router(grievances.router)
app.include_router(ai.router)
app.include_router(analytics.router)
app.include_router(sla.router)
app.include_router(reports.router)
app.include_router(chat.router)
app.include_router(voice.router)
app.include_router(geotrack.router)


@app.get("/api/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {"status": "ok", "service": settings.project_name, "version": settings.version}

