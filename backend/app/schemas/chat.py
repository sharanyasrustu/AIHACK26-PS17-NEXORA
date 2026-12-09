"""Pydantic schemas for VYORA Intelligence Hub chat, voice, and role-specific tools."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ChatMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    session_id: str | None = Field(default=None, max_length=64)
    preferred_language: Literal["auto", "en", "te"] = "auto"
    confirm_action: bool | None = None


class ChatConfirmationPayload(BaseModel):
    action_type: str
    title: str
    summary: str
    target_id: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class ChatStructuredPayload(BaseModel):
    answer_summary: str | None = None
    response_language: str | None = None
    language_confidence: float | None = None
    tts_segments: list[dict[str, str]] = Field(default_factory=list)
    total_count: int | None = None
    department: str | None = None
    priority_filter: str | None = None
    status_filter: str | None = None
    date_range_applied: dict[str, str] | None = None
    summary_cards: list[dict[str, Any]] = Field(default_factory=list)
    status_distribution: dict[str, int] = Field(default_factory=dict)
    priority_distribution: dict[str, int] = Field(default_factory=dict)
    table_rows: list[dict[str, Any]] = Field(default_factory=list)
    chart_type: Literal["bar", "line"] | None = None
    chart_title: str | None = None
    chart_data: list[dict[str, Any]] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    report_downloads: list[dict[str, str]] = Field(default_factory=list)
    pending_confirmation: ChatConfirmationPayload | None = None
    xai_notes: str | None = None
    data_limitation_note: str | None = None


class ChatMessageItem(BaseModel):
    message_id: int
    sender: Literal["user", "assistant"]
    message_text: str
    detected_language: str
    intent: str | None = None
    structured_payload: dict[str, Any] | None = None
    created_at: datetime


class ChatTurnResponse(BaseModel):
    session_id: str
    assistant_name: str
    assistant_role: str
    greeting: str | None = None
    suggested_queries: list[str] = Field(default_factory=list)
    user_message: ChatMessageItem
    assistant_message: ChatMessageItem


class ChatSessionSummary(BaseModel):
    session_id: str
    role: str
    assistant_name: str
    created_at: datetime
    updated_at: datetime
    message_count: int = 0


class ChatProfileResponse(BaseModel):
    assistant_name: str
    assistant_role: str
    greeting: str
    suggested_queries: list[str]
    capabilities: list[str]


class VoiceTranscribeResponse(BaseModel):
    interaction_id: int
    transcription: str
    normalized_text: str
    detected_language: str
    response_language: str = "en"
    language_confidence: float = 0.0
    needs_clarification: bool = False
    is_code_mixed: bool
    stt_backend: str
    processing_status: str
    warning: str | None = None


class VoiceSynthesizeRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    language: Literal["en", "te", "te-en", "te-translit"] = "en"


class VoiceSynthesizeResponse(BaseModel):
    text: str
    language: str
    bcp47_lang: str
    tts_segments: list[dict[str, str]] = Field(default_factory=list)
    use_browser_speech_synthesis: bool = True
    fallback_note: str


class CitizenChatRegisterRequest(BaseModel):
    district: str = Field(..., min_length=2, max_length=100)
    mandal: str = Field(..., min_length=2, max_length=100)
    locality: str = Field(..., min_length=2, max_length=140)
    subject: str = Field(..., min_length=3, max_length=240)
    description: str = Field(..., min_length=5, max_length=4000)
    preferred_ack_language: Literal["en", "te"] = "en"


class CitizenReopenRequest(BaseModel):
    reason: str = Field(..., min_length=4, max_length=500)


class OfficerChatStatusUpdateRequest(BaseModel):
    tracking_id: str = Field(..., min_length=3, max_length=32)
    status: Literal["IN_PROGRESS", "RESOLVED", "ESCALATED", "REASSIGNED", "REJECTED"]
    remarks: str = Field(..., min_length=3, max_length=1000)


class AdminChatReportRequest(BaseModel):
    report_type: Literal["daily", "weekly", "monthly", "quarterly", "five_month"] = "weekly"
    department_code: str | None = None

