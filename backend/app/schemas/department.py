"""Department, subcategory, and SLA policy schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SubcategoryResponse(BaseModel):
    id: int
    name: str
    default_priority: str


class SLAPolicyResponse(BaseModel):
    id: int
    priority: str
    response_hours: int
    resolution_hours: int
    is_demo_policy: bool


class DepartmentResponse(BaseModel):
    id: int
    code: str
    name: str
    description: str
    is_active: bool
    subcategories: list[SubcategoryResponse] = []
    sla_policies: list[SLAPolicyResponse] = []


class DepartmentCreateRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=40)
    name: str = Field(..., min_length=2, max_length=140)
    description: str = Field(default="", max_length=500)
    subcategories: list[str] = Field(default_factory=list)


class SubcategoryCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    default_priority: str = Field(default="MEDIUM", pattern="^(CRITICAL|HIGH|MEDIUM|LOW)$")

