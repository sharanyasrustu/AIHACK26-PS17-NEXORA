"""Role-scoped, parameterized SQLAlchemy query tools for VYORA Intelligence Hub."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.app.models.department import Department
from backend.app.models.grievance import Grievance
from backend.app.models.user import User
from backend.app.services.chat.nlu_service import DateRangeWindow
from backend.app.services.sla_service import ACTIVE_SLA_STATUSES, ensure_utc, time_remaining_hours


def _grievance_row_summary(g: Grievance, now: datetime) -> dict[str, Any]:
    rem, is_over = time_remaining_hours(g, now)
    return {
        "id": g.id,
        "tracking_id": g.tracking_id,
        "subject": g.subject,
        "department": g.department.name if g.department else "Unassigned",
        "department_code": g.department.code if g.department else None,
        "subcategory": g.predicted_subcategory,
        "district": g.district,
        "locality": g.locality,
        "priority": g.priority,
        "status": g.status,
        "submitted_at": g.created_at.strftime("%Y-%m-%d"),
        "sla_deadline": g.sla_deadline.strftime("%Y-%m-%d %H:%M") if g.sla_deadline else None,
        "time_remaining_hours": rem,
        "is_overdue": is_over and g.status not in ("RESOLVED", "REJECTED"),
    }


def query_grievances_scoped(
    db: Session,
    *,
    department_id: int | None = None,
    citizen_user_id: int | None = None,
    assigned_officer_id: int | None = None,
    priority: str | None = None,
    status_filter: str | None = None,
    overdue_only: bool = False,
    approaching_sla_only: bool = False,
    older_than_days: int | None = None,
    subcategory_hint: str | None = None,
    location_filter: str | None = None,
    date_range: DateRangeWindow | None = None,
    limit: int = 25,
) -> dict[str, Any]:
    """Execute parameterized SQLAlchemy grievance retrieval respecting strict role scopes."""
    now = datetime.now(timezone.utc)
    stmt = select(Grievance).options(
        joinedload(Grievance.department),
        joinedload(Grievance.assigned_officer),
    )

    if department_id is not None:
        stmt = stmt.where(Grievance.assigned_department_id == department_id)
    if citizen_user_id is not None:
        stmt = stmt.where(Grievance.citizen_user_id == citizen_user_id)
    if assigned_officer_id is not None:
        stmt = stmt.where(Grievance.assigned_officer_id == assigned_officer_id)
    if priority:
        stmt = stmt.where(Grievance.priority == priority)
    if status_filter == "PENDING_ACTIVE":
        stmt = stmt.where(Grievance.status.in_(ACTIVE_SLA_STATUSES))
    elif status_filter:
        stmt = stmt.where(Grievance.status == status_filter)
    if date_range is not None:
        stmt = stmt.where(
            Grievance.created_at >= date_range.start,
            Grievance.created_at <= date_range.end,
        )

    stmt = stmt.order_by(Grievance.created_at.desc())
    rows = db.scalars(stmt).unique().all()

    filtered: list[Grievance] = []
    for g in rows:
        if location_filter:
            loc_l = location_filter.lower()
            if loc_l not in g.district.lower() and loc_l not in g.locality.lower() and loc_l not in g.mandal.lower():
                continue
        if subcategory_hint:
            sub_l = subcategory_hint.lower()
            text_blob = f"{g.predicted_subcategory} {g.subject} {g.original_text}".lower()
            if sub_l.split()[0] not in text_blob:
                continue
        if older_than_days is not None:
            created = ensure_utc(g.created_at)
            if g.status in ("RESOLVED", "REJECTED") or created is None or (now - created) < timedelta(days=older_than_days):
                continue

        rem, is_over = time_remaining_hours(g, now)
        if overdue_only and not (is_over and g.status not in ("RESOLVED", "REJECTED")):
            continue
        if approaching_sla_only and not (
            rem is not None and 0 <= rem <= 6.0 and g.status not in ("RESOLVED", "REJECTED")
        ):
            continue
        filtered.append(g)

    status_counts = Counter(g.status for g in filtered)
    priority_counts = Counter(g.priority for g in filtered)
    locality_counts = Counter(f"{g.locality}, {g.district}" for g in filtered)

    overdue_count = sum(
        1
        for g in filtered
        if time_remaining_hours(g, now)[1] and g.status not in ("RESOLVED", "REJECTED")
    )
    pending_count = sum(1 for g in filtered if g.status not in ("RESOLVED", "REJECTED"))
    resolved_count = sum(1 for g in filtered if g.status == "RESOLVED")
    critical_count = sum(1 for g in filtered if g.priority == "CRITICAL")

    return {
        "total": len(filtered),
        "pending_count": pending_count,
        "resolved_count": resolved_count,
        "critical_count": critical_count,
        "overdue_count": overdue_count,
        "status_distribution": dict(status_counts),
        "priority_distribution": dict(priority_counts),
        "top_localities": [
            {"locality": loc, "count": cnt} for loc, cnt in locality_counts.most_common(5)
        ],
        "rows": [_grievance_row_summary(g, now) for g in filtered[:limit]],
        "raw_records": filtered,
    }


def build_monthly_historical_analytics(
    records: list[Grievance],
    *,
    date_range: DateRangeWindow | None = None,
) -> dict[str, Any]:
    """Aggregate real database grievances by month, compute MoM change and peak month."""
    now = datetime.now(timezone.utc)
    if date_range is None:
        # Default 5-month lookback
        start = (now - timedelta(days=150)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        end = now
        label = "Last 5 months"
    else:
        start = date_range.start
        end = date_range.end
        label = date_range.label

    # Build continuous month buckets between start and end
    month_keys: list[str] = []
    cursor = start.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end_month = end.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    while cursor <= end_month:
        month_keys.append(cursor.strftime("%Y-%m"))
        if cursor.month == 12:
            cursor = cursor.replace(year=cursor.year + 1, month=1)
        else:
            cursor = cursor.replace(month=cursor.month + 1)

    buckets: dict[str, list[Grievance]] = defaultdict(list)
    for g in records:
        c_at = ensure_utc(g.created_at)
        if c_at and start <= c_at <= end:
            buckets[c_at.strftime("%Y-%m")].append(g)

    monthly_series: list[dict[str, Any]] = []
    for mk in month_keys:
        items = buckets.get(mk, [])
        monthly_series.append(
            {
                "month": mk,
                "total": len(items),
                "resolved": sum(1 for i in items if i.status == "RESOLVED"),
                "critical": sum(1 for i in items if i.priority == "CRITICAL"),
            }
        )

    non_empty_months = [m for m in monthly_series if m["total"] > 0]
    total_in_window = sum(m["total"] for m in monthly_series)
    peak_month = max(monthly_series, key=lambda m: m["total"]) if monthly_series else None

    mom_change_pct: float | None = None
    trend_direction = "insufficient_data"
    if len(monthly_series) >= 2:
        prev_cnt = monthly_series[-2]["total"]
        curr_cnt = monthly_series[-1]["total"]
        if prev_cnt > 0:
            mom_change_pct = round(((curr_cnt - prev_cnt) / prev_cnt) * 100.0, 1)
        if curr_cnt > prev_cnt:
            trend_direction = "increasing"
        elif curr_cnt < prev_cnt:
            trend_direction = "decreasing"
        else:
            trend_direction = "stable"

    limitation_note = None
    if len(non_empty_months) < len(month_keys):
        limitation_note = (
            f"Database contains records in {len(non_empty_months)} of {len(month_keys)} "
            f"months within '{label}'; months with 0 represent no recorded rows in the database."
        )

    return {
        "date_range": {
            "label": label,
            "start": start.strftime("%Y-%m-%d"),
            "end": end.strftime("%Y-%m-%d"),
        },
        "total": total_in_window,
        "monthly_series": monthly_series,
        "peak_month": peak_month,
        "mom_change_pct": mom_change_pct,
        "trend_direction": trend_direction,
        "data_limitation_note": limitation_note,
    }


def query_officer_workload(db: Session) -> list[dict[str, Any]]:
    """Return anonymized officer workload counts for District Administrators."""
    now = datetime.now(timezone.utc)
    officers = db.scalars(
        select(User).options(joinedload(User.department)).where(User.role == "OFFICER")
    ).all()
    grievances = db.scalars(select(Grievance)).all()

    by_officer: dict[int, list[Grievance]] = defaultdict(list)
    for g in grievances:
        if g.assigned_officer_id is not None:
            by_officer[g.assigned_officer_id].append(g)

    rows: list[dict[str, Any]] = []
    for off in officers:
        assigned = by_officer.get(off.id, [])
        pending = [g for g in assigned if g.status not in ("RESOLVED", "REJECTED")]
        overdue = sum(1 for g in pending if time_remaining_hours(g, now)[1])
        rows.append(
            {
                "officer_id": off.id,
                "officer_name": off.name,
                "department": off.department.name if off.department else "Unassigned",
                "total_assigned": len(assigned),
                "pending": len(pending),
                "resolved": sum(1 for g in assigned if g.status == "RESOLVED"),
                "overdue": overdue,
            }
        )
    rows.sort(key=lambda r: (r["pending"], r["overdue"]), reverse=True)
    return rows

