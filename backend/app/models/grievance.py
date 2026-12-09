"""Grievance, lifecycle history, and semantic duplicate link ORM models."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Grievance(Base):
    """Core citizen grievance record preserving original multilingual text and AI metadata."""

    __tablename__ = "grievances"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    tracking_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)

    citizen_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # PII fields - excluded from public & anonymized admin analytics responses
    citizen_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    citizen_contact: Mapped[str | None] = mapped_column(String(180), nullable=True)

    district: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    mandal: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    locality: Mapped[str] = mapped_column(String(140), nullable=False, index=True)
    location_address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    landmark: Mapped[str | None] = mapped_column(String(200), nullable=True)
    ward: Mapped[str | None] = mapped_column(String(80), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    gps_accuracy: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_source: Mapped[str | None] = mapped_column(String(16), nullable=True)

    subject: Mapped[str] = mapped_column(String(240), nullable=False)
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_text: Mapped[str] = mapped_column(Text, nullable=False)
    detected_language: Mapped[str] = mapped_column(String(32), nullable=False, default="en")
    is_code_mixed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    preferred_ack_language: Mapped[str] = mapped_column(String(10), nullable=False, default="en")
    acknowledgement_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    attachment_path: Mapped[str | None] = mapped_column(String(300), nullable=True)

    assigned_department_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    assigned_officer_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    predicted_subcategory: Mapped[str] = mapped_column(String(120), nullable=False, default="General")
    classification_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    manual_verification_required: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )

    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="MEDIUM", index=True)
    urgency_score: Mapped[float] = mapped_column(Float, nullable=False, default=50.0)
    urgency_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    important_keywords: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    routing_explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="SUBMITTED", index=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sla_deadline: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    department = relationship("Department", foreign_keys=[assigned_department_id])
    assigned_officer = relationship("User", foreign_keys=[assigned_officer_id])
    history: Mapped[list[GrievanceHistory]] = relationship(
        "GrievanceHistory",
        back_populates="grievance",
        cascade="all, delete-orphan",
        order_by="GrievanceHistory.created_at",
    )


class GrievanceHistory(Base):
    """Audit trail of every status change, assignment, escalation, or remark."""

    __tablename__ = "grievance_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    grievance_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("grievances.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    remarks: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    grievance: Mapped[Grievance] = relationship("Grievance", back_populates="history")


class DuplicateLink(Base):
    """Detected semantic duplicate relationship between two grievances."""

    __tablename__ = "duplicate_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    source_grievance_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("grievances.id", ondelete="CASCADE"), nullable=False, index=True
    )
    matched_grievance_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("grievances.id", ondelete="CASCADE"), nullable=False, index=True
    )
    semantic_similarity: Mapped[float] = mapped_column(Float, nullable=False)
    location_match: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    category_match: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    likelihood: Mapped[str] = mapped_column(String(20), nullable=False, default="MEDIUM")
    review_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="PENDING", index=True
    )
    reviewed_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    source_grievance: Mapped[Grievance] = relationship(
        "Grievance", foreign_keys=[source_grievance_id]
    )
    matched_grievance: Mapped[Grievance] = relationship(
        "Grievance", foreign_keys=[matched_grievance_id]
    )

