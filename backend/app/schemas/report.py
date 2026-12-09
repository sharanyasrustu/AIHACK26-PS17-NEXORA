"""Weekly automated administrative report schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class TopProblemItem(BaseModel):
    department_name: str
    subcategory: str
    count: int


class WeeklyHotspotItem(BaseModel):
    district: str
    locality: str
    count: int
    critical_count: int


class WeeklyReportResponse(BaseModel):
    generated_at: datetime
    period_start: datetime
    period_end: datetime
    total_grievances: int
    resolved_count: int
    resolution_rate: float
    avg_resolution_hours: float | None
    sla_violations: int
    duplicates_detected: int
    department_distribution: dict[str, int]
    top_recurring_problems: list[TopProblemItem]
    critical_unresolved_ids: list[str]
    emerging_hotspots: list[WeeklyHotspotItem]
    recommendations: list[str]

