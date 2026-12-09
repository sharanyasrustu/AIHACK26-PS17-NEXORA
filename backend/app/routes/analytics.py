"""Analytics and anonymized geographical hotspot routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.core.deps import require_roles
from backend.app.database import get_db
from backend.app.models.user import User
from backend.app.schemas.analytics import (
    DepartmentAnalyticsItem,
    HotspotPoint,
    OverviewAnalyticsResponse,
    PriorityDistributionItem,
    TrendPoint,
)
from backend.app.services.analytics_service import (
    get_department_analytics,
    get_hotspots,
    get_overview_analytics,
    get_priority_distribution,
    get_trends,
)

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("/overview", response_model=OverviewAnalyticsResponse)
def analytics_overview(
    db: Session = Depends(get_db),
) -> OverviewAnalyticsResponse:
    """Public/operational anonymized KPI overview calculated from live database rows."""
    return get_overview_analytics(db)


@router.get("/departments", response_model=list[DepartmentAnalyticsItem])
def analytics_departments(
    _: User = Depends(require_roles("OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
) -> list[DepartmentAnalyticsItem]:
    """Department-wise grievance counts and SLA compliance."""
    return get_department_analytics(db)


@router.get("/priorities", response_model=list[PriorityDistributionItem])
def analytics_priorities(
    _: User = Depends(require_roles("OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
) -> list[PriorityDistributionItem]:
    """Priority distribution across CRITICAL, HIGH, MEDIUM, LOW."""
    return get_priority_distribution(db)


@router.get("/trends", response_model=list[TrendPoint])
def analytics_trends(
    _: User = Depends(require_roles("OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
) -> list[TrendPoint]:
    """Daily grievance submission and resolution trends."""
    return get_trends(db)


@router.get("/hotspots", response_model=list[HotspotPoint])
def analytics_hotspots(
    department_id: int | None = None,
    priority: str | None = None,
    _: User = Depends(require_roles("OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
) -> list[HotspotPoint]:
    """Anonymized locality-level grievance clusters for Leaflet OpenStreetMap visualization."""
    return get_hotspots(db, department_id=department_id, priority=priority)

