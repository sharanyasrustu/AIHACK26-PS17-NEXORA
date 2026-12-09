"""Configurable SLA policy lookup, deadline calculation, and escalation service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.department import SLAPolicy
from backend.app.models.grievance import Grievance, GrievanceHistory
from backend.app.schemas.analytics import SLAOverviewResponse

ACTIVE_SLA_STATUSES = ("SUBMITTED", "AI_ANALYSIS", "PENDING_VERIFICATION", "ASSIGNED", "IN_PROGRESS", "REASSIGNED", "REOPENED")


def ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def compute_sla_deadline(
    db: Session,
    *,
    department_id: int | None,
    priority: str,
    start_time: datetime | None = None,
) -> datetime:
    """Compute SLA deadline from department/priority policy (demo configurable values)."""
    base = ensure_utc(start_time) or datetime.now(timezone.utc)
    policy = None
    if department_id is not None:
        policy = db.scalar(
            select(SLAPolicy).where(
                SLAPolicy.department_id == department_id,
                SLAPolicy.priority == priority,
            )
        )
    fallback_hours = {"CRITICAL": 12, "HIGH": 24, "MEDIUM": 72, "LOW": 168}
    hours = policy.resolution_hours if policy else fallback_hours.get(priority, 72)
    return base + timedelta(hours=hours)


def time_remaining_hours(grievance: Grievance, now: datetime | None = None) -> tuple[float | None, bool]:
    """Return (hours_remaining, is_overdue) for a grievance."""
    deadline = ensure_utc(grievance.sla_deadline)
    if deadline is None:
        return None, False
    if grievance.status in ("RESOLVED", "REJECTED"):
        resolved = ensure_utc(grievance.resolved_at)
        if resolved is not None:
            diff = (deadline - resolved).total_seconds() / 3600.0
            return round(diff, 2), resolved > deadline
        return 0.0, False

    ref = ensure_utc(now) or datetime.now(timezone.utc)
    diff_hours = (deadline - ref).total_seconds() / 3600.0
    return round(diff_hours, 2), diff_hours < 0


def run_auto_escalation(db: Session, *, actor_user_id: int | None = None) -> int:
    """Escalate active grievances whose SLA deadline has expired."""
    now = datetime.now(timezone.utc)
    stmt = select(Grievance).where(
        Grievance.status.in_(ACTIVE_SLA_STATUSES),
        Grievance.sla_deadline.is_not(None),
    )
    escalated_count = 0
    for grievance in db.scalars(stmt).all():
        deadline = ensure_utc(grievance.sla_deadline)
        if deadline is not None and deadline < now:
            prev_status = grievance.status
            grievance.status = "ESCALATED"
            db.add(
                GrievanceHistory(
                    grievance_id=grievance.id,
                    from_status=prev_status,
                    to_status="ESCALATED",
                    actor_user_id=actor_user_id,
                    remarks="Automatically escalated after configured SLA deadline expired.",
                )
            )
            escalated_count += 1
    if escalated_count > 0:
        db.commit()
    return escalated_count


def get_sla_overview(db: Session) -> SLAOverviewResponse:
    """Compute SLA status summary across all grievances."""
    now = datetime.now(timezone.utc)
    grievances = db.scalars(select(Grievance)).all()

    total_active = 0
    approaching = 0
    overdue = 0
    escalated = 0
    compliant_completed_or_active = 0
    total_with_sla = 0

    for g in grievances:
        if g.status == "ESCALATED":
            escalated += 1
        if g.status in ACTIVE_SLA_STATUSES or g.status == "ESCALATED":
            total_active += 1

        rem, is_over = time_remaining_hours(g, now)
        if g.sla_deadline is not None:
            total_with_sla += 1
            if not is_over:
                compliant_completed_or_active += 1
            if is_over and g.status not in ("RESOLVED", "REJECTED"):
                overdue += 1
            elif rem is not None and 0 <= rem <= 6.0 and g.status not in ("RESOLVED", "REJECTED"):
                approaching += 1

    compliance_rate = (
        round((compliant_completed_or_active / total_with_sla) * 100.0, 1)
        if total_with_sla > 0
        else 100.0
    )

    return SLAOverviewResponse(
        total_active=total_active,
        approaching_deadline=approaching,
        overdue=overdue,
        escalated=escalated,
        compliance_rate=compliance_rate,
        demo_policy_note=(
            "SLA deadlines use configurable demonstration policies "
            "(CRITICAL: 12h, HIGH: 24h, MEDIUM: 72h, LOW: 168h)."
        ),
    )

