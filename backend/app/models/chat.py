"""Database ORM models for VYORA Intelligence Hub chat, voice, and action audit logs."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ChatSession(Base):
    """Stores role-bound conversational session state and multi-turn context."""

    __tablename__ = "chat_sessions"

    id: Mapped[str] = mapped_column(
        "session_id", String(64), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    assistant_name: Mapped[str] = mapped_column(String(80), nullable=False)
    context_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    messages: Mapped[list[ChatMessage]] = relationship(
        "ChatMessage",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at",
    )


class ChatMessage(Base):
    """Stores individual chat turns with detected language and structured UI payloads."""

    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column("message_id", Integer, primary_key=True, index=True)
    session_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("chat_sessions.session_id", ondelete="CASCADE"), nullable=False, index=True
    )
    sender: Mapped[str] = mapped_column(String(20), nullable=False)
    message_text: Mapped[str] = mapped_column(Text, nullable=False)
    detected_language: Mapped[str] = mapped_column(String(32), nullable=False, default="en")
    intent: Mapped[str | None] = mapped_column(String(64), nullable=True)
    structured_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    session: Mapped[ChatSession] = relationship("ChatSession", back_populates="messages")


class VoiceInteraction(Base):
    """Logs voice transcription metadata without permanently storing raw audio."""

    __tablename__ = "voice_interactions"

    id: Mapped[int] = mapped_column("interaction_id", Integer, primary_key=True, index=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    transcription: Mapped[str] = mapped_column(Text, nullable=False, default="")
    detected_language: Mapped[str] = mapped_column(String(32), nullable=False, default="en")
    processing_status: Mapped[str] = mapped_column(String(32), nullable=False, default="SUCCESS")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class ChatActionLog(Base):
    """Audit trail for authorized conversational actions and confirmation gates."""

    __tablename__ = "chat_action_logs"

    id: Mapped[int] = mapped_column("action_id", Integer, primary_key=True, index=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_record_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    action_status: Mapped[str] = mapped_column(String(32), nullable=False, default="EXECUTED")
    remarks: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

