"""Analytics, SLA overview, and hotspot schemas."""

from __future__ import annotations

from pydantic import BaseModel


class OverviewAnalyticsResponse(BaseModel):
    total_grievances: int
    newly_submitted: int
    in_progress: int
    resolved: int
    critical_count: int
    overdue_count: int
    pending_verification_count: int
    avg_resolution_hours: float | None
    duplicates_detected: int
    auto_routed_count: int
    manual_verification_pct: float
    sla_compliance_rate: float


class DepartmentAnalyticsItem(BaseModel):
    department_id: int
    department_code: str
    department_name: str
    total: int
    resolved: int
    overdue: int
    critical: int
    sla_compliance_rate: float


class PriorityDistributionItem(BaseModel):
    priority: str
    count: int


class TrendPoint(BaseModel):
    date: str
    submitted: int
    resolved: int


class HotspotPoint(BaseModel):
    district: str
    mandal: str
    locality: str
    latitude: float
    longitude: float
    count: int
    critical_count: int
    top_department: str
    top_priority: str


class SLAOverviewResponse(BaseModel):
    total_active: int
    approaching_deadline: int
    overdue: int
    escalated: int
    compliance_rate: float
    demo_policy_note: str

