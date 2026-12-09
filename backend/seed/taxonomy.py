"""Civic department taxonomy, subcategories, SLA demonstration policies, and seed logic."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.security import hash_password
from backend.app.models.department import Department, SLAPolicy, Subcategory
from backend.app.models.user import User

DEPARTMENT_TAXONOMY: list[dict] = [
    {
        "code": "WATER",
        "name": "Water Supply and Sanitation",
        "description": "Drinking water supply, pipeline leaks, water quality, drainage, and sewage.",
        "subcategories": [
            ("No water supply", "HIGH"),
            ("Water leakage", "HIGH"),
            ("Contaminated water", "CRITICAL"),
            ("Drainage problems", "HIGH"),
            ("Pipeline damage", "HIGH"),
        ],
    },
    {
        "code": "ELECTRICITY",
        "name": "Electricity Department",
        "description": "Power outages, transformers, electric poles, streetlights, and live wire hazards.",
        "subcategories": [
            ("Power outage", "HIGH"),
            ("Transformer issue", "HIGH"),
            ("Damaged electric poles", "CRITICAL"),
            ("Streetlight malfunction", "MEDIUM"),
            ("Electrical hazards", "CRITICAL"),
        ],
    },
    {
        "code": "ROADS",
        "name": "Roads and Public Infrastructure",
        "description": "Potholes, damaged roads, footpaths, bridges, culverts, and street signage.",
        "subcategories": [
            ("Potholes and road damage", "MEDIUM"),
            ("Bridge or culvert hazard", "CRITICAL"),
            ("Footpath encroachment", "LOW"),
            ("Waterlogging on road", "HIGH"),
            ("Damaged signage", "MEDIUM"),
        ],
    },
    {
        "code": "HEALTH",
        "name": "Public Health Department",
        "description": "Vector control, epidemic alerts, hospital sanitation, and food safety.",
        "subcategories": [
            ("Mosquito breeding and fogging", "HIGH"),
            ("Primary health center shortage", "HIGH"),
            ("Medical emergency support", "CRITICAL"),
            ("Food safety inspection", "MEDIUM"),
            ("Unsanitary public premises", "HIGH"),
        ],
    },
    {
        "code": "MUNICIPAL",
        "name": "Municipal Corporation",
        "description": "Civic amenities, property tax services, stray animals, parks, and building permits.",
        "subcategories": [
            ("Illegal construction", "MEDIUM"),
            ("Stray animal menace", "HIGH"),
            ("Park and playground maintenance", "LOW"),
            ("Civic certificate delay", "LOW"),
            ("Public toilet maintenance", "MEDIUM"),
        ],
    },
    {
        "code": "POLICE",
        "name": "Police and Public Safety",
        "description": "Traffic safety, neighborhood security, harassment, theft, and emergency hazards.",
        "subcategories": [
            ("Public safety threat", "CRITICAL"),
            ("Traffic signal malfunction", "HIGH"),
            ("Night patrolling request", "MEDIUM"),
            ("Noise nuisance", "MEDIUM"),
            ("Fire or gas safety alert", "CRITICAL"),
        ],
    },
    {
        "code": "REVENUE",
        "name": "Revenue Department",
        "description": "Land records, ration cards, caste/income certificates, and relief disbursement.",
        "subcategories": [
            ("Land record correction", "LOW"),
            ("Certificate verification delay", "MEDIUM"),
            ("Disaster relief disbursement", "HIGH"),
            ("Encroachment on government land", "MEDIUM"),
        ],
    },
    {
        "code": "EDUCATION",
        "name": "Education Department",
        "description": "Government school infrastructure, teacher attendance, mid-day meals, and scholarships.",
        "subcategories": [
            ("School infrastructure repair", "MEDIUM"),
            ("Mid-day meal quality", "HIGH"),
            ("Drinking water in school", "HIGH"),
            ("Scholarship disbursement", "LOW"),
        ],
    },
    {
        "code": "TRANSPORT",
        "name": "Transportation Department",
        "description": "Public bus services, bus shelters, vehicle permits, and pedestrian safety.",
        "subcategories": [
            ("Bus route shortage", "MEDIUM"),
            ("Damaged bus shelter", "LOW"),
            ("Overcharging or permit violation", "MEDIUM"),
            ("Unsafe school zone crossing", "HIGH"),
        ],
    },
    {
        "code": "ENVIRONMENT",
        "name": "Environment and Waste Management",
        "description": "Garbage collection, illegal dumping, air/noise pollution, and tree hazards.",
        "subcategories": [
            ("Uncollected garbage", "MEDIUM"),
            ("Illegal waste dumping", "HIGH"),
            ("Air or smoke pollution", "HIGH"),
            ("Fallen tree blocking road", "CRITICAL"),
            ("Drainage silt dumping", "MEDIUM"),
        ],
    },
]

DEFAULT_SLA_POLICIES: list[tuple[str, int, int]] = [
    ("CRITICAL", 2, 12),
    ("HIGH", 6, 24),
    ("MEDIUM", 24, 72),
    ("LOW", 48, 168),
]


def seed_taxonomy_and_users(db: Session) -> dict[str, Department]:
    """Ensure all 10 departments, subcategories, demo SLA policies, and default role users exist."""
    dept_map: dict[str, Department] = {}

    for item in DEPARTMENT_TAXONOMY:
        dept = db.scalar(select(Department).where(Department.code == item["code"]))
        if dept is None:
            dept = Department(
                code=item["code"],
                name=item["name"],
                description=item["description"],
                is_active=True,
            )
            db.add(dept)
            db.flush()

        existing_subs = {
            sub.name
            for sub in db.scalars(select(Subcategory).where(Subcategory.department_id == dept.id))
        }
        for sub_name, default_priority in item["subcategories"]:
            if sub_name not in existing_subs:
                db.add(
                    Subcategory(
                        department_id=dept.id,
                        name=sub_name,
                        default_priority=default_priority,
                    )
                )

        existing_slas = {
            sla.priority
            for sla in db.scalars(select(SLAPolicy).where(SLAPolicy.department_id == dept.id))
        }
        for priority, resp_hrs, res_hrs in DEFAULT_SLA_POLICIES:
            if priority not in existing_slas:
                db.add(
                    SLAPolicy(
                        department_id=dept.id,
                        priority=priority,
                        response_hours=resp_hrs,
                        resolution_hours=res_hrs,
                        is_demo_policy=True,
                    )
                )

        dept_map[dept.code] = dept

    db.flush()

    # Seed standard demonstration accounts (passwords hashed via bcrypt)
    demo_users = [
        ("District Administrator", "admin@vyora.gov.in", "ADMIN", None, "Admin@123"),
        ("Water Works Officer", "water.officer@vyora.gov.in", "OFFICER", dept_map["WATER"].id, "Officer@123"),
        ("Electricity Grid Officer", "power.officer@vyora.gov.in", "OFFICER", dept_map["ELECTRICITY"].id, "Officer@123"),
        ("Roads & Infra Officer", "roads.officer@vyora.gov.in", "OFFICER", dept_map["ROADS"].id, "Officer@123"),
        ("Public Safety Officer", "safety.officer@vyora.gov.in", "OFFICER", dept_map["POLICE"].id, "Officer@123"),
        ("Waste & Env Officer", "env.officer@vyora.gov.in", "OFFICER", dept_map["ENVIRONMENT"].id, "Officer@123"),
        ("Demo Citizen", "citizen@vyora.in", "CITIZEN", None, "Citizen@123"),
    ]
    for name, email, role, dept_id, raw_pw in demo_users:
        existing_user = db.scalar(select(User).where(User.email == email))
        if existing_user is None:
            db.add(
                User(
                    name=name,
                    email=email,
                    password_hash=hash_password(raw_pw),
                    role=role,
                    department_id=dept_id,
                )
            )

    db.commit()
    return dept_map

