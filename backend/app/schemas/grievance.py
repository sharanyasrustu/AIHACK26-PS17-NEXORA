"""Grievance submission, tracking, routing, and duplicate review schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

GrievanceStatus = Literal[
    "SUBMITTED",
    "AI_ANALYSIS",
    "PENDING_VERIFICATION",
    "ASSIGNED",
    "IN_PROGRESS",
    "REASSIGNED",
    "ESCALATED",
    "RESOLVED",
    "REOPENED",
    "REJECTED",
]

LocationSource = Literal["GPS", "MAP", "MANUAL"]


class GrievanceCreateRequest(BaseModel):
    citizen_name: str | None = Field(default=None, max_length=120)
    citizen_contact: str | None = Field(default=None, max_length=180)
    district: str = Field(..., min_length=2, max_length=100)
    mandal: str = Field(..., min_length=2, max_length=100)
    locality: str = Field(..., min_length=2, max_length=140)
    location_address: str | None = Field(default=None, max_length=300)
    landmark: str | None = Field(default=None, max_length=200)
    ward: str | None = Field(default=None, max_length=80)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    gps_accuracy: float | None = Field(default=None, ge=0, le=100000)
    location_source: LocationSource | None = None
    subject: str = Field(..., min_length=3, max_length=240)
    description: str = Field(..., min_length=5, max_length=4000)
    preferred_ack_language: Literal["en", "te"] = "en"

    @model_validator(mode="after")
    def validate_coordinate_pair(self) -> "GrievanceCreateRequest":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Both latitude and longitude must be provided together.")
        return self


class GrievanceLocationUpdateRequest(BaseModel):
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    location_address: str | None = Field(default=None, max_length=300)
    locality: str | None = Field(default=None, min_length=2, max_length=140)
    landmark: str | None = Field(default=None, max_length=200)
    ward: str | None = Field(default=None, max_length=80)
    gps_accuracy: float | None = Field(default=None, ge=0, le=100000)
    location_source: LocationSource = "MAP"

    @model_validator(mode="after")
    def validate_coordinate_pair(self) -> "GrievanceLocationUpdateRequest":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Both latitude and longitude must be provided together.")
        return self


class GrievanceHistoryResponse(BaseModel):
    id: int
    from_status: str | None
    to_status: str
    remarks: str
    created_at: datetime


class DuplicateMatchSummary(BaseModel):
    link_id: int | None = None
    matched_grievance_id: int
    matched_tracking_id: str
    matched_subject: str
    matched_locality: str
    matched_department: str | None = None
    semantic_similarity: float
    location_match: bool
    category_match: bool
    likelihood: str
    review_status: str = "PENDING"


class GrievancePublicResponse(BaseModel):
    """PII-free grievance representation for tracking, officer, and admin views."""

    id: int
    tracking_id: str
    district: str
    mandal: str
    locality: str
    location_address: str | None = None
    landmark: str | None = None
    ward: str | None = None
    latitude: float | None
    longitude: float | None
    gps_accuracy: float | None = None
    location_source: str | None = None
    subject: str
    original_text: str
    detected_language: str
    is_code_mixed: bool
    preferred_ack_language: str
    acknowledgement_text: str
    attachment_path: str | None
    assigned_department_id: int | None
    assigned_department_name: str | None
    assigned_officer_id: int | None
    assigned_officer_name: str | None
    predicted_subcategory: str
    classification_confidence: float
    manual_verification_required: bool
    priority: str
    urgency_score: float
    urgency_reason: str
    important_keywords: list[str]
    routing_explanation: str
    status: str
    rejection_reason: str | None = None
    created_at: datetime
    assigned_at: datetime | None
    sla_deadline: datetime | None
    resolved_at: datetime | None
    time_remaining_hours: float | None = None
    is_overdue: bool = False
    similar_grievances: list[DuplicateMatchSummary] = []
    history: list[GrievanceHistoryResponse] = []


class GrievanceListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[GrievancePublicResponse]


class GrievanceStatusUpdateRequest(BaseModel):
    status: GrievanceStatus
    remarks: str = Field(default="", max_length=1000)
    rejection_reason: str | None = Field(default=None, max_length=500)


class GrievanceReassignRequest(BaseModel):
    department_id: int
    officer_id: int | None = None
    remarks: str = Field(default="Manually reassigned by administrator.", max_length=500)


class DuplicateReviewRequest(BaseModel):
    review_status: Literal["CONFIRMED", "REJECTED"]

