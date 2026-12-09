"""VYORA GeoTrack GIS routes for Officer Complaint Maps and Admin Location Analytics."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.core.deps import require_roles
from backend.app.database import get_db
from backend.app.models.user import User
from backend.app.services.geotrack_service import (
    get_admin_location_analytics,
    get_related_and_nearby_incidents,
    query_geotrack_complaints,
)

router = APIRouter(prefix="/api/geotrack", tags=["VYORA GeoTrack"])


@router.get("/complaints")
def geotrack_complaints(
    department_id: int | None = None,
    subcategory: str | None = None,
    priority: str | None = None,
    status_filter: str | None = None,
    locality: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    search: str | None = None,
    current_user: User = Depends(require_roles("OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Return mapped and unmapped complaints scoped to the officer's department or district admin."""
    return query_geotrack_complaints(
        db,
        current_user=current_user,
        department_id=department_id,
        subcategory=subcategory,
        priority=priority,
        status_filter=status_filter,
        locality=locality,
        date_from=date_from,
        date_to=date_to,
        search=search,
    )


@router.get("/related/{tracking_id}")
def geotrack_related_incidents(
    tracking_id: str,
    radius_meters: float = 500.0,
    current_user: User = Depends(require_roles("OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Return linked duplicates and geographically nearby complaints within caller's scope."""
    try:
        return get_related_and_nearby_incidents(
            db,
            current_user=current_user,
            tracking_id=tracking_id,
            radius_meters=radius_meters,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.get("/analytics")
def geotrack_admin_analytics(
    department_id: int | None = None,
    subcategory: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    _: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    """District Administrator location coverage, density clusters, and real heatmap data."""
    return get_admin_location_analytics(
        db,
        department_id=department_id,
        subcategory=subcategory,
        date_from=date_from,
        date_to=date_to,
    )

