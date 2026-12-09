"""SLA monitoring and automatic escalation routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.app.core.deps import require_roles
from backend.app.database import get_db
from backend.app.models.grievance import Grievance
from backend.app.models.user import User
from backend.app.schemas.analytics import SLAOverviewResponse
from backend.app.schemas.grievance import GrievancePublicResponse
from backend.app.services.routing_service import serialize_grievance
from backend.app.services.sla_service import (
    get_sla_overview,
    run_auto_escalation,
    time_remaining_hours,
)

router = APIRouter(prefix="/api/sla", tags=["SLA Monitoring"])


@router.get("/overview", response_model=SLAOverviewResponse)
def sla_overview(
    _: User = Depends(require_roles("OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
) -> SLAOverviewResponse:
    """Return active, approaching-deadline, overdue, and compliance metrics."""
    return get_sla_overview(db)


@router.get("/overdue", response_model=list[GrievancePublicResponse])
def sla_overdue(
    current_user: User = Depends(require_roles("OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
) -> list[GrievancePublicResponse]:
    """List unresolved grievances whose SLA deadline has expired or is within 6 hours."""
    stmt = select(Grievance).options(
        joinedload(Grievance.department),
        joinedload(Grievance.assigned_officer),
        joinedload(Grievance.history),
    )
    if current_user.role == "OFFICER" and current_user.department_id is not None:
        stmt = stmt.where(Grievance.assigned_department_id == current_user.department_id)

    rows = db.scalars(stmt).unique().all()
    urgent: list[GrievancePublicResponse] = []
    for g in rows:
        if g.status in ("RESOLVED", "REJECTED"):
            continue
        rem, is_over = time_remaining_hours(g)
        if is_over or (rem is not None and rem <= 6.0):
            urgent.append(serialize_grievance(db, g))

    urgent.sort(key=lambda item: item.time_remaining_hours if item.time_remaining_hours is not None else 9999.0)
    return urgent


@router.post("/escalate")
def trigger_sla_escalation(
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    """Run SLA expiration check and escalate overdue active grievances."""
    count = run_auto_escalation(db, actor_user_id=current_user.id)
    return {"escalated_count": count}

