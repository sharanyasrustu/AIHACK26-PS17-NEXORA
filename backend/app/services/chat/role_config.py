"""Role-based assistant profiles, permissions, greetings, and suggested queries."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from backend.app.models.department import Department
from backend.app.models.user import User


@dataclass(frozen=True)
class AssistantProfile:
    role_key: str
    assistant_name: str
    greeting: str
    suggested_queries: list[str]
    capabilities: list[str]
    scoped_department_code: str | None = None
    scoped_department_id: int | None = None


def resolve_assistant_profile(db: Session, user: User | None) -> AssistantProfile:
    """Resolve the specialized assistant persona and scope from the authenticated user."""
    if user is None or user.role == "CITIZEN":
        return AssistantProfile(
            role_key="CITIZEN",
            assistant_name="VYORA Citizen Companion",
            greeting=(
                "Hello! I'm your VYORA Citizen Companion. You can report an issue, track a grievance "
                "or ask questions in Telugu or English. You can simply speak to me."
            ),
            suggested_queries=[
                "Register a complaint",
                "Track my grievance",
                "Show my recent complaints",
                "Na last week complaint enti?",
            ],
            capabilities=[
                "Voice & text multilingual grievance registration",
                "Personal complaint history & status tracking",
                "Delay explanations & reopen requests",
                "English & Telugu acknowledgements",
            ],
        )

    if user.role == "ADMIN":
        return AssistantProfile(
            role_key="ADMIN",
            assistant_name="VYORA District Intelligence",
            greeting=(
                "Welcome to District Intelligence. Ask me about district-wide grievances, "
                "departmental performance, SLA compliance and operational trends."
            ),
            suggested_queries=[
                "District overview",
                "Department comparison",
                "SLA violations",
                "Generate weekly report",
                "Compare complaints across the last five months",
            ],
            capabilities=[
                "District-wide live & 5-month historical analytics",
                "Department & officer workload intelligence",
                "SLA compliance & hotspot analysis",
                "PDF & CSV report generation",
            ],
        )

    # Department Officer (Electricity, Water, or other civic department)
    dept = db.get(Department, user.department_id) if user.department_id else None
    dept_code = dept.code if dept else None

    if dept_code == "ELECTRICITY":
        return AssistantProfile(
            role_key="ELECTRICITY_OFFICER",
            assistant_name="VYORA Grid Intelligence",
            greeting=(
                "Welcome to Grid Intelligence. Ask me about your assigned electricity complaints, "
                "critical cases, pending workload or historical department trends."
            ),
            suggested_queries=[
                "My assigned complaints",
                "Critical complaints",
                "Overdue complaints",
                "Five-month report",
            ],
            capabilities=[
                "Assigned, pending, critical & overdue electricity queue",
                "Transformer, pole & streetlight malfunction filtering",
                "Multi-month historical electricity trends",
                "Confirmed status updates, remarks & resolution",
            ],
            scoped_department_code="ELECTRICITY",
            scoped_department_id=dept.id if dept else None,
        )

    if dept_code == "WATER":
        return AssistantProfile(
            role_key="WATER_OFFICER",
            assistant_name="VYORA Aqua Intelligence",
            greeting=(
                "Welcome to Aqua Intelligence. I can help you monitor water grievances, "
                "identify recurring issues, check SLA deadlines and analyse historical records."
            ),
            suggested_queries=[
                "Pending water complaints",
                "Leakage complaints",
                "Locality-wise trends",
                "Historical report",
            ],
            capabilities=[
                "Water supply, leakage, contamination & drainage filtering",
                "Recurring locality & mandal hotspot insights",
                "Multi-month historical water analytics",
                "Confirmed status updates, remarks & resolution",
            ],
            scoped_department_code="WATER",
            scoped_department_id=dept.id if dept else None,
        )

    dept_label = dept.name if dept else "Department"
    return AssistantProfile(
        role_key="OFFICER",
        assistant_name=f"VYORA {dept_label} Assistant",
        greeting=(
            f"Welcome to VYORA {dept_label} Assistant. Ask me about assigned grievances, "
            "SLA deadlines, historical trends, or update complaint statuses."
        ),
        suggested_queries=[
            "My assigned complaints",
            "Pending complaints",
            "Overdue complaints",
            "Historical report",
        ],
        capabilities=[
            f"Scoped {dept_label} queue & SLA monitoring",
            "Historical analytics & locality insights",
            "Confirmed status updates & resolution",
        ],
        scoped_department_code=dept_code,
        scoped_department_id=dept.id if dept else None,
    )

