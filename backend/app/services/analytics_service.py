"""Database-backed analytics, trends, and anonymized geographical hotspot service."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.app.models.department import Department
from backend.app.models.grievance import DuplicateLink, Grievance
from backend.app.schemas.analytics import (
    DepartmentAnalyticsItem,
    HotspotPoint,
    OverviewAnalyticsResponse,
    PriorityDistributionItem,
    TrendPoint,
)
from backend.app.services.sla_service import ensure_utc, time_remaining_hours


def get_overview_analytics(db: Session) -> OverviewAnalyticsResponse:
    """Compute real-time administrative overview KPIs from the database."""
    grievances = db.scalars(select(Grievance)).all()
    total = len(grievances)
    if total == 0:
        return OverviewAnalyticsResponse(
            total_grievances=0,
            newly_submitted=0,
            in_progress=0,
            resolved=0,
            critical_count=0,
            overdue_count=0,
            pending_verification_count=0,
            avg_resolution_hours=None,
            duplicates_detected=0,
            auto_routed_count=0,
            manual_verification_pct=0.0,
            sla_compliance_rate=100.0,
        )

    now = datetime.now(timezone.utc)
    newly_submitted = sum(1 for g in grievances if g.status in ("SUBMITTED", "ASSIGNED"))
    in_progress = sum(1 for g in grievances if g.status in ("IN_PROGRESS", "REASSIGNED", "ESCALATED"))
    resolved = sum(1 for g in grievances if g.status == "RESOLVED")
    critical_count = sum(1 for g in grievances if g.priority == "CRITICAL")
    pending_verif = sum(1 for g in grievances if g.manual_verification_required or g.status == "PENDING_VERIFICATION")
    auto_routed = sum(1 for g in grievances if not g.manual_verification_required)

    overdue_count = 0
    compliant_count = 0
    with_sla = 0
    resolution_durations: list[float] = []

    for g in grievances:
        _, is_over = time_remaining_hours(g, now)
        if g.sla_deadline is not None:
            with_sla += 1
            if not is_over:
                compliant_count += 1
            if is_over and g.status not in ("RESOLVED", "REJECTED"):
                overdue_count += 1
        if g.resolved_at is not None:
            created = ensure_utc(g.created_at)
            res_at = ensure_utc(g.resolved_at)
            if created and res_at:
                resolution_durations.append(max(0.0, (res_at - created).total_seconds() / 3600.0))

    avg_res = (
        round(sum(resolution_durations) / len(resolution_durations), 2)
        if resolution_durations
        else None
    )
    dup_links = db.scalars(select(DuplicateLink.source_grievance_id)).all()
    duplicates_detected = len(set(dup_links))

    return OverviewAnalyticsResponse(
        total_grievances=total,
        newly_submitted=newly_submitted,
        in_progress=in_progress,
        resolved=resolved,
        critical_count=critical_count,
        overdue_count=overdue_count,
        pending_verification_count=pending_verif,
        avg_resolution_hours=avg_res,
        duplicates_detected=duplicates_detected,
        auto_routed_count=auto_routed,
        manual_verification_pct=round((pending_verif / total) * 100.0, 1),
        sla_compliance_rate=round((compliant_count / with_sla) * 100.0, 1) if with_sla else 100.0,
    )


def get_department_analytics(db: Session) -> list[DepartmentAnalyticsItem]:
    """Compute department-wise counts, critical loads, and SLA compliance rates."""
    now = datetime.now(timezone.utc)
    depts = db.scalars(select(Department).order_by(Department.id)).all()
    grievances = db.scalars(select(Grievance)).all()

    by_dept: dict[int, list[Grievance]] = defaultdict(list)
    for g in grievances:
        if g.assigned_department_id is not None:
            by_dept[g.assigned_department_id].append(g)

    items: list[DepartmentAnalyticsItem] = []
    for dept in depts:
        rows = by_dept.get(dept.id, [])
        total = len(rows)
        resolved = sum(1 for r in rows if r.status == "RESOLVED")
        critical = sum(1 for r in rows if r.priority == "CRITICAL")
        overdue = 0
        compliant = 0
        for r in rows:
            _, is_over = time_remaining_hours(r, now)
            if not is_over:
                compliant += 1
            elif r.status not in ("RESOLVED", "REJECTED"):
                overdue += 1

        items.append(
            DepartmentAnalyticsItem(
                department_id=dept.id,
                department_code=dept.code,
                department_name=dept.name,
                total=total,
                resolved=resolved,
                overdue=overdue,
                critical=critical,
                sla_compliance_rate=round((compliant / total) * 100.0, 1) if total else 100.0,
            )
        )
    return items


def get_priority_distribution(db: Session) -> list[PriorityDistributionItem]:
    grievances = db.scalars(select(Grievance.priority)).all()
    counts = Counter(grievances)
    return [
        PriorityDistributionItem(priority=p, count=counts.get(p, 0))
        for p in ("CRITICAL", "HIGH", "MEDIUM", "LOW")
    ]


def get_trends(db: Session) -> list[TrendPoint]:
    grievances = db.scalars(select(Grievance).order_by(Grievance.created_at)).all()
    submitted_by_day: Counter[str] = Counter()
    resolved_by_day: Counter[str] = Counter()

    for g in grievances:
        if g.created_at:
            submitted_by_day[g.created_at.strftime("%Y-%m-%d")] += 1
        if g.resolved_at:
            resolved_by_day[g.resolved_at.strftime("%Y-%m-%d")] += 1

    all_days = sorted(set(submitted_by_day.keys()) | set(resolved_by_day.keys()))
    return [
        TrendPoint(
            date=day,
            submitted=submitted_by_day.get(day, 0),
            resolved=resolved_by_day.get(day, 0),
        )
        for day in all_days
    ]


def get_hotspots(
    db: Session,
    *,
    department_id: int | None = None,
    priority: str | None = None,
) -> list[HotspotPoint]:
    """Aggregate anonymized locality clusters for the Leaflet OpenStreetMap hotspot map."""
    stmt = select(Grievance).options(joinedload(Grievance.department))
    if department_id is not None:
        stmt = stmt.where(Grievance.assigned_department_id == department_id)
    if priority:
        stmt = stmt.where(Grievance.priority == priority.upper())

    grievances = db.scalars(stmt).all()
    clusters: dict[tuple[str, str, str], list[Grievance]] = defaultdict(list)
    for g in grievances:
        if g.latitude is not None and g.longitude is not None:
            key = (g.district, g.mandal, g.locality)
            clusters[key].append(g)

    priority_rank = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1}
    hotspots: list[HotspotPoint] = []
    for (district, mandal, locality), rows in clusters.items():
        avg_lat = sum(r.latitude for r in rows if r.latitude is not None) / len(rows)
        avg_lon = sum(r.longitude for r in rows if r.longitude is not None) / len(rows)
        dept_counts = Counter(r.department.name for r in rows if r.department is not None)
        top_dept = dept_counts.most_common(1)[0][0] if dept_counts else "Unassigned"
        top_priority = max(rows, key=lambda r: priority_rank.get(r.priority, 0)).priority
        crit_count = sum(1 for r in rows if r.priority == "CRITICAL")

        hotspots.append(
            HotspotPoint(
                district=district,
                mandal=mandal,
                locality=locality,
                latitude=round(avg_lat, 5),
                longitude=round(avg_lon, 5),
                count=len(rows),
                critical_count=crit_count,
                top_department=top_dept,
                top_priority=top_priority,
            )
        )
    hotspots.sort(key=lambda h: (h.count, h.critical_count), reverse=True)
    return hotspots

