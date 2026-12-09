"""SQLAlchemy database engine, session factory, and declarative base."""

from __future__ import annotations

from typing import Generator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.app.config import settings

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}

engine = create_engine(
    settings.database_url,
    connect_args=connect_args,
    future=True,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    future=True,
)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def ensure_geotrack_columns(target_engine: Engine | None = None) -> None:
    """Safely add GeoTrack columns to an existing grievances table without losing rows."""
    eng = target_engine or engine
    inspector = inspect(eng)
    if "grievances" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("grievances")}
    additions = {
        "location_address": "VARCHAR(300)",
        "landmark": "VARCHAR(200)",
        "ward": "VARCHAR(80)",
        "gps_accuracy": "FLOAT",
        "location_source": "VARCHAR(16)",
    }
    with eng.begin() as conn:
        for col_name, col_type in additions.items():
            if col_name not in existing:
                conn.execute(text(f"ALTER TABLE grievances ADD COLUMN {col_name} {col_type}"))


def get_db() -> Generator[Session, None, None]:
    """Yield a database session per request and ensure cleanup."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

