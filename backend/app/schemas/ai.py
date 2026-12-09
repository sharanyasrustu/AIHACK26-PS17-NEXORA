"""AI analysis, classification, urgency, and duplicate detection schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from backend.app.schemas.grievance import DuplicateMatchSummary


class AIAnalyzeRequest(BaseModel):
    subject: str = Field(default="", max_length=240)
    text: str = Field(..., min_length=3, max_length=4000)
    district: str = Field(default="", max_length=100)
    locality: str = Field(default="", max_length=140)
    preferred_ack_language: str = Field(default="en")
    days_unresolved: int = Field(default=0, ge=0, le=365)
    affected_citizens: int = Field(default=1, ge=1, le=100000)


class ClassificationPrediction(BaseModel):
    department_code: str
    department_name: str
    subcategory: str
    confidence: float
    manual_verification_required: bool
    important_keywords: list[str]
    explanation: str
    embedding_backend: str


class UrgencyPrediction(BaseModel):
    priority: str
    urgency_score: float
    urgency_reason: str
    recommended_response_hours: int
    emergency_disclaimer: str


class AIAnalyzeResponse(BaseModel):
    detected_language: str
    is_code_mixed: bool
    normalized_text: str
    classification: ClassificationPrediction
    urgency: UrgencyPrediction
    duplicates: list[DuplicateMatchSummary]
    acknowledgement_en: str
    acknowledgement_te: str


class AIMetricsResponse(BaseModel):
    classifier_metrics: dict[str, Any]
    duplicate_metrics: dict[str, Any]
    multilingual_eval: dict[str, Any]
    embedding_backend: str

