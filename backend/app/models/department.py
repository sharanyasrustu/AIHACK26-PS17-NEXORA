"""Department, subcategory, and configurable SLA policy ORM models."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database import Base

if TYPE_CHECKING:
    from backend.app.models.user import User


class Department(Base):
    """Civic government department in the VYORA AI taxonomy."""

    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(140), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    subcategories: Mapped[list[Subcategory]] = relationship(
        "Subcategory", back_populates="department", cascade="all, delete-orphan"
    )
    sla_policies: Mapped[list[SLAPolicy]] = relationship(
        "SLAPolicy", back_populates="department", cascade="all, delete-orphan"
    )
    officers: Mapped[list[User]] = relationship("User", back_populates="department")


class Subcategory(Base):
    """Specific grievance category belonging to a department."""

    __tablename__ = "subcategories"
    __table_args__ = (UniqueConstraint("department_id", "name", name="uq_dept_subcategory"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    department_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("departments.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    default_priority: Mapped[str] = mapped_column(String(20), nullable=False, default="MEDIUM")

    department: Mapped[Department] = relationship("Department", back_populates="subcategories")


class SLAPolicy(Base):
    """Configurable demonstration SLA targets per department and priority."""

    __tablename__ = "sla_policies"
    __table_args__ = (UniqueConstraint("department_id", "priority", name="uq_dept_sla_priority"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    department_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("departments.id", ondelete="CASCADE"), nullable=False
    )
    priority: Mapped[str] = mapped_column(String(20), nullable=False)
    response_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    resolution_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    is_demo_policy: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    department: Mapped[Department] = relationship("Department", back_populates="sla_policies")

