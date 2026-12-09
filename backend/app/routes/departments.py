"""Department and taxonomy management routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.app.core.deps import require_roles
from backend.app.database import get_db
from backend.app.models.department import Department, SLAPolicy, Subcategory
from backend.app.models.user import User
from backend.app.schemas.department import (
    DepartmentCreateRequest,
    DepartmentResponse,
    SLAPolicyResponse,
    SubcategoryCreateRequest,
    SubcategoryResponse,
)
from backend.seed.taxonomy import DEFAULT_SLA_POLICIES

router = APIRouter(prefix="/api/departments", tags=["Departments"])


def _serialize_department(dept: Department) -> DepartmentResponse:
    return DepartmentResponse(
        id=dept.id,
        code=dept.code,
        name=dept.name,
        description=dept.description,
        is_active=dept.is_active,
        subcategories=[
            SubcategoryResponse(id=s.id, name=s.name, default_priority=s.default_priority)
            for s in dept.subcategories
        ],
        sla_policies=[
            SLAPolicyResponse(
                id=p.id,
                priority=p.priority,
                response_hours=p.response_hours,
                resolution_hours=p.resolution_hours,
                is_demo_policy=p.is_demo_policy,
            )
            for p in dept.sla_policies
        ],
    )


@router.get("", response_model=list[DepartmentResponse])
def list_departments(db: Session = Depends(get_db)) -> list[DepartmentResponse]:
    """List all active civic departments, subcategories, and demonstration SLA policies."""
    stmt = (
        select(Department)
        .options(selectinload(Department.subcategories), selectinload(Department.sla_policies))
        .order_by(Department.id)
    )
    departments = db.scalars(stmt).all()
    return [_serialize_department(d) for d in departments]


@router.post("", response_model=DepartmentResponse, status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreateRequest,
    _: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> DepartmentResponse:
    """Create a new department with optional subcategories and default SLA policies."""
    code = payload.code.strip().upper()
    name = payload.name.strip()

    existing = db.scalar(
        select(Department).where((Department.code == code) | (Department.name == name))
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Department with this code or name already exists.",
        )

    dept = Department(code=code, name=name, description=payload.description.strip(), is_active=True)
    db.add(dept)
    db.flush()

    for sub_name in payload.subcategories:
        clean = sub_name.strip()
        if clean:
            db.add(Subcategory(department_id=dept.id, name=clean, default_priority="MEDIUM"))

    for priority, resp_hrs, res_hrs in DEFAULT_SLA_POLICIES:
        db.add(
            SLAPolicy(
                department_id=dept.id,
                priority=priority,
                response_hours=resp_hrs,
                resolution_hours=res_hrs,
                is_demo_policy=True,
            )
        )

    db.commit()
    db.refresh(dept)
    return _serialize_department(dept)


@router.post(
    "/{department_id}/subcategories",
    response_model=SubcategoryResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_subcategory(
    department_id: int,
    payload: SubcategoryCreateRequest,
    _: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> SubcategoryResponse:
    """Add a subcategory to an existing department."""
    dept = db.get(Department, department_id)
    if dept is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found.")

    clean_name = payload.name.strip()
    existing = db.scalar(
        select(Subcategory).where(
            Subcategory.department_id == department_id, Subcategory.name == clean_name
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Subcategory already exists in this department.",
        )

    sub = Subcategory(
        department_id=department_id,
        name=clean_name,
        default_priority=payload.default_priority,
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)
    return SubcategoryResponse(id=sub.id, name=sub.name, default_priority=sub.default_priority)

