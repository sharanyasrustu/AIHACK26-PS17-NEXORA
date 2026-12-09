"""Grievance submission, tracking, lifecycle management, and duplicate review routes."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from backend.app.config import settings
from backend.app.core.deps import get_current_user, get_current_user_optional, require_roles
from backend.app.database import get_db
from backend.app.models.department import Department
from backend.app.models.grievance import DuplicateLink, Grievance, GrievanceHistory
from backend.app.models.user import User
from backend.app.schemas.grievance import (
    DuplicateMatchSummary,
    DuplicateReviewRequest,
    GrievanceCreateRequest,
    GrievanceListResponse,
    GrievanceLocationUpdateRequest,
    GrievancePublicResponse,
    GrievanceReassignRequest,
    GrievanceStatusUpdateRequest,
)
from backend.app.services.routing_service import create_and_route_grievance, serialize_grievance
from backend.app.services.sla_service import compute_sla_deadline, time_remaining_hours

router = APIRouter(tags=["Grievances"])

ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".pdf", ".txt"}


@router.post(
    "/api/grievances",
    response_model=GrievancePublicResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_grievance(
    payload: GrievanceCreateRequest,
    current_user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> GrievancePublicResponse:
    """Submit a citizen grievance, run multilingual AI analysis, and route to a department."""
    if (payload.latitude is not None or payload.longitude is not None) and current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Only authenticated citizens can attach GPS or map coordinates to a complaint.",
        )

    grievance = create_and_route_grievance(db, payload, citizen_user=current_user)
    loaded = db.scalar(
        select(Grievance)
        .options(
            joinedload(Grievance.department),
            joinedload(Grievance.assigned_officer),
            joinedload(Grievance.history),
        )
        .where(Grievance.id == grievance.id)
    )
    return serialize_grievance(
        db,
        loaded or grievance,
        include_precise_location=current_user is not None,
    )


@router.post("/api/grievances/{tracking_id}/attachment", response_model=GrievancePublicResponse)
async def upload_attachment(
    tracking_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> GrievancePublicResponse:
    """Attach an image or document to a newly submitted grievance."""
    grievance = db.scalar(
        select(Grievance)
        .options(
            joinedload(Grievance.department),
            joinedload(Grievance.assigned_officer),
            joinedload(Grievance.history),
        )
        .where(Grievance.tracking_id == tracking_id.strip().upper())
    )
    if grievance is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found.")

    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{suffix}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Attachment size exceeds 5 MB limit.",
        )

    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{grievance.tracking_id}_{uuid.uuid4().hex[:8]}{suffix}"
    dest = settings.uploads_dir / safe_name
    dest.write_bytes(content)

    grievance.attachment_path = f"uploads/{safe_name}"
    db.commit()
    db.refresh(grievance)
    return serialize_grievance(db, grievance)


@router.get("/api/grievances/track/{tracking_id}", response_model=GrievancePublicResponse)
def track_grievance(
    tracking_id: str,
    current_user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> GrievancePublicResponse:
    """Public PII-free tracking endpoint by grievance tracking ID (hides precise GPS publicly)."""
    grievance = db.scalar(
        select(Grievance)
        .options(
            joinedload(Grievance.department),
            joinedload(Grievance.assigned_officer),
            joinedload(Grievance.history),
        )
        .where(Grievance.tracking_id == tracking_id.strip().upper())
    )
    if grievance is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No grievance found with tracking ID '{tracking_id}'.",
        )
    can_view_precise = current_user is not None and (
        current_user.role in ("ADMIN", "OFFICER") or grievance.citizen_user_id == current_user.id
    )
    return serialize_grievance(db, grievance, include_precise_location=can_view_precise)


@router.patch("/api/grievances/{grievance_id}/location", response_model=GrievancePublicResponse)
def update_grievance_location(
    grievance_id: int,
    payload: GrievanceLocationUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GrievancePublicResponse:
    """Allow authenticated grievance owner (or Admin) to attach or refine location coordinates."""
    grievance = db.scalar(
        select(Grievance)
        .options(
            joinedload(Grievance.department),
            joinedload(Grievance.assigned_officer),
            joinedload(Grievance.history),
        )
        .where(Grievance.id == grievance_id)
    )
    if grievance is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found.")
    if current_user.role != "ADMIN" and grievance.citizen_user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the authenticated complaint owner may update its location.",
        )

    if payload.latitude is not None and payload.longitude is not None:
        grievance.latitude = payload.latitude
        grievance.longitude = payload.longitude
        grievance.gps_accuracy = payload.gps_accuracy
        grievance.location_source = payload.location_source
    if payload.location_address is not None:
        grievance.location_address = payload.location_address.strip() or None
    if payload.locality is not None:
        grievance.locality = payload.locality.strip()
    if payload.landmark is not None:
        grievance.landmark = payload.landmark.strip() or None
    if payload.ward is not None:
        grievance.ward = payload.ward.strip() or None

    db.commit()
    db.refresh(grievance)
    return serialize_grievance(db, grievance, include_precise_location=True)


@router.get("/api/grievances/my", response_model=list[GrievancePublicResponse])
def list_my_grievances(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[GrievancePublicResponse]:
    """Return grievances submitted by the currently authenticated citizen."""
    stmt = (
        select(Grievance)
        .options(
            joinedload(Grievance.department),
            joinedload(Grievance.assigned_officer),
            joinedload(Grievance.history),
        )
        .where(Grievance.citizen_user_id == current_user.id)
        .order_by(Grievance.created_at.desc())
    )
    rows = db.scalars(stmt).unique().all()
    return [serialize_grievance(db, g) for g in rows]


@router.get("/api/grievances", response_model=GrievanceListResponse)
def list_grievances(
    search: str | None = None,
    department_id: int | None = None,
    category: str | None = None,
    priority: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    overdue_only: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(require_roles("OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
) -> GrievanceListResponse:
    """List grievances for officers (scoped to their department by default) and administrators."""
    stmt = (
        select(Grievance)
        .outerjoin(Department, Grievance.assigned_department_id == Department.id)
        .options(
            joinedload(Grievance.department),
            joinedload(Grievance.assigned_officer),
            joinedload(Grievance.history),
        )
    )

    if current_user.role == "OFFICER" and current_user.department_id is not None:
        stmt = stmt.where(Grievance.assigned_department_id == current_user.department_id)
    elif department_id is not None:
        stmt = stmt.where(Grievance.assigned_department_id == department_id)

    if category and category.strip():
        cat_clean = category.strip()
        stmt = stmt.where(
            or_(
                Department.name == cat_clean,
                Department.code == cat_clean.upper(),
                Department.name.ilike(f"%{cat_clean}%"),
            )
        )

    if priority:
        stmt = stmt.where(Grievance.priority == priority.upper())
    if status_filter:
        stmt = stmt.where(Grievance.status == status_filter.upper())
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Grievance.tracking_id.ilike(pattern),
                Grievance.subject.ilike(pattern),
                Grievance.original_text.ilike(pattern),
                Grievance.locality.ilike(pattern),
                Grievance.district.ilike(pattern),
            )
        )

    stmt = stmt.order_by(Grievance.created_at.desc())
    all_rows = db.scalars(stmt).unique().all()

    if overdue_only:
        all_rows = [
            g
            for g in all_rows
            if time_remaining_hours(g)[1] and g.status not in ("RESOLVED", "REJECTED")
        ]

    total = len(all_rows)
    start = (page - 1) * page_size
    page_rows = all_rows[start : start + page_size]

    return GrievanceListResponse(
        total=total,
        page=page,
        page_size=page_size,
        items=[serialize_grievance(db, g) for g in page_rows],
    )


@router.get("/api/grievances/{grievance_id}", response_model=GrievancePublicResponse)
def get_grievance_detail(
    grievance_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GrievancePublicResponse:
    """Fetch detailed PII-free grievance view for authorized users."""
    grievance = db.scalar(
        select(Grievance)
        .options(
            joinedload(Grievance.department),
            joinedload(Grievance.assigned_officer),
            joinedload(Grievance.history),
        )
        .where(Grievance.id == grievance_id)
    )
    if grievance is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found.")

    if current_user.role == "CITIZEN" and grievance.citizen_user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    return serialize_grievance(db, grievance)


@router.patch("/api/grievances/{grievance_id}/status", response_model=GrievancePublicResponse)
def update_grievance_status(
    grievance_id: int,
    payload: GrievanceStatusUpdateRequest,
    current_user: User = Depends(require_roles("OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
) -> GrievancePublicResponse:
    """Update grievance workflow status and log audit history."""
    grievance = db.scalar(
        select(Grievance)
        .options(
            joinedload(Grievance.department),
            joinedload(Grievance.assigned_officer),
            joinedload(Grievance.history),
        )
        .where(Grievance.id == grievance_id)
    )
    if grievance is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found.")

    if (
        current_user.role == "OFFICER"
        and current_user.department_id is not None
        and grievance.assigned_department_id != current_user.department_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Officers may only update grievances assigned to their department.",
        )

    prev_status = grievance.status
    grievance.status = payload.status
    if payload.status == "RESOLVED":
        grievance.resolved_at = datetime.now(timezone.utc)
        grievance.manual_verification_required = False
    elif payload.status == "REOPENED":
        grievance.resolved_at = None
    elif payload.status == "REJECTED":
        grievance.rejection_reason = payload.rejection_reason or payload.remarks or "Rejected by officer."
    elif payload.status == "ASSIGNED":
        grievance.manual_verification_required = False
        if grievance.assigned_at is None:
            grievance.assigned_at = datetime.now(timezone.utc)

    db.add(
        GrievanceHistory(
            grievance_id=grievance.id,
            from_status=prev_status,
            to_status=payload.status,
            actor_user_id=current_user.id,
            remarks=payload.remarks or f"Status updated to {payload.status} by {current_user.name}.",
        )
    )
    db.commit()
    db.refresh(grievance)
    return serialize_grievance(db, grievance)


@router.patch("/api/grievances/{grievance_id}/reassign", response_model=GrievancePublicResponse)
def reassign_grievance(
    grievance_id: int,
    payload: GrievanceReassignRequest,
    current_user: User = Depends(require_roles("OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
) -> GrievancePublicResponse:
    """Manually reassign a grievance to another department or officer."""
    grievance = db.scalar(
        select(Grievance)
        .options(
            joinedload(Grievance.department),
            joinedload(Grievance.assigned_officer),
            joinedload(Grievance.history),
        )
        .where(Grievance.id == grievance_id)
    )
    if grievance is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found.")

    target_dept = db.get(Department, payload.department_id)
    if target_dept is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target department not found.")

    officer_id = payload.officer_id
    if officer_id is None:
        officer = db.scalar(
            select(User)
            .where(User.role == "OFFICER", User.department_id == target_dept.id)
            .order_by(User.id)
        )
        officer_id = officer.id if officer else None

    prev_status = grievance.status
    grievance.assigned_department_id = target_dept.id
    grievance.assigned_officer_id = officer_id
    grievance.manual_verification_required = False
    grievance.status = "REASSIGNED"
    grievance.assigned_at = datetime.now(timezone.utc)
    grievance.sla_deadline = compute_sla_deadline(
        db,
        department_id=target_dept.id,
        priority=grievance.priority,
        start_time=grievance.created_at,
    )

    db.add(
        GrievanceHistory(
            grievance_id=grievance.id,
            from_status=prev_status,
            to_status="REASSIGNED",
            actor_user_id=current_user.id,
            remarks=f"{payload.remarks} (Department: {target_dept.name})",
        )
    )
    db.commit()
    db.refresh(grievance)
    return serialize_grievance(db, grievance)


@router.get("/api/duplicates", response_model=list[DuplicateMatchSummary])
def list_duplicate_links(
    review_status: str | None = None,
    _: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> list[DuplicateMatchSummary]:
    """List detected duplicate links for administrator confirmation or rejection."""
    stmt = select(DuplicateLink).options(
        joinedload(DuplicateLink.matched_grievance).joinedload(Grievance.department)
    )
    if review_status:
        stmt = stmt.where(DuplicateLink.review_status == review_status.upper())
    stmt = stmt.order_by(DuplicateLink.created_at.desc())
    links = db.scalars(stmt).all()
    return [
        DuplicateMatchSummary(
            link_id=link.id,
            matched_grievance_id=link.matched_grievance_id,
            matched_tracking_id=link.matched_grievance.tracking_id,
            matched_subject=link.matched_grievance.subject,
            matched_locality=link.matched_grievance.locality,
            matched_department=(
                link.matched_grievance.department.name
                if link.matched_grievance.department
                else None
            ),
            semantic_similarity=link.semantic_similarity,
            location_match=link.location_match,
            category_match=link.category_match,
            likelihood=link.likelihood,
            review_status=link.review_status,
        )
        for link in links
        if link.matched_grievance is not None
    ]


@router.patch("/api/duplicates/{link_id}", response_model=DuplicateMatchSummary)
def review_duplicate_link(
    link_id: int,
    payload: DuplicateReviewRequest,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> DuplicateMatchSummary:
    """Confirm or reject a semantic duplicate suggestion."""
    link = db.scalar(
        select(DuplicateLink)
        .options(joinedload(DuplicateLink.matched_grievance).joinedload(Grievance.department))
        .where(DuplicateLink.id == link_id)
    )
    if link is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Duplicate link not found.")

    link.review_status = payload.review_status
    link.reviewed_by = current_user.id
    db.commit()
    db.refresh(link)

    return DuplicateMatchSummary(
        link_id=link.id,
        matched_grievance_id=link.matched_grievance_id,
        matched_tracking_id=link.matched_grievance.tracking_id,
        matched_subject=link.matched_grievance.subject,
        matched_locality=link.matched_grievance.locality,
        matched_department=(
            link.matched_grievance.department.name
            if link.matched_grievance.department
            else None
        ),
        semantic_similarity=link.semantic_similarity,
        location_match=link.location_match,
        category_match=link.category_match,
        likelihood=link.likelihood,
        review_status=link.review_status,
    )

