"""VYORA GeoTrack GIS query, proximity, and location-analytics service."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from backend.app.models.department import Department
from backend.app.models.grievance import DuplicateLink, Grievance
from backend.app.models.user import User
from backend.app.services.sla_service import ensure_utc


def is_valid_coords(lat: float | None, lon: float | None) -> bool:
    return (
        lat is not None
        and lon is not None
        and -90.0 <= lat <= 90.0
        and -180.0 <= lon <= 180.0
    )


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in meters between two WGS84 coordinates."""
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _parse_date(date_str: str | None, *, end_of_day: bool = False) -> datetime | None:
    if not date_str:
        return None
    try:
        dt = datetime.fromisoformat(date_str.strip())
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if end_of_day:
            dt = dt.replace(hour=23, minute=59, second=59)
        return dt
    except ValueError:
        return None


def _serialize_geo_item(g: Grievance, related_ids: list[str] | None = None) -> dict[str, Any]:
    return {
        "id": g.id,
        "tracking_id": g.tracking_id,
        "subject": g.subject,
        "department_id": g.assigned_department_id,
        "department_name": g.department.name if g.department else "Unassigned",
        "department_code": g.department.code if g.department else None,
        "subcategory": g.predicted_subcategory,
        "priority": g.priority,
        "status": g.status,
        "district": g.district,
        "mandal": g.mandal,
        "locality": g.locality,
        "location_address": g.location_address,
        "landmark": g.landmark,
        "ward": g.ward,
        "latitude": g.latitude,
        "longitude": g.longitude,
        "gps_accuracy": g.gps_accuracy,
        "location_source": g.location_source,
        "created_at": g.created_at.isoformat(),
        "related_tracking_ids": related_ids or [],
    }


def query_geotrack_complaints(
    db: Session,
    *,
    current_user: User,
    department_id: int | None = None,
    subcategory: str | None = None,
    priority: str | None = None,
    status_filter: str | None = None,
    locality: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    search: str | None = None,
) -> dict[str, Any]:
    """Return mapped and unmapped complaints strictly within the caller's role scope."""
    stmt = select(Grievance).options(joinedload(Grievance.department))

    if current_user.role == "OFFICER" and current_user.department_id is not None:
        stmt = stmt.where(Grievance.assigned_department_id == current_user.department_id)
    elif department_id is not None:
        stmt = stmt.where(Grievance.assigned_department_id == department_id)

    if subcategory:
        stmt = stmt.where(Grievance.predicted_subcategory.ilike(f"%{subcategory.strip()}%"))
    if priority:
        stmt = stmt.where(Grievance.priority == priority.strip().upper())
    if status_filter:
        stmt = stmt.where(Grievance.status == status_filter.strip().upper())
    if locality:
        loc_pat = f"%{locality.strip()}%"
        stmt = stmt.where(
            or_(
                Grievance.locality.ilike(loc_pat),
                Grievance.ward.ilike(loc_pat),
                Grievance.district.ilike(loc_pat),
            )
        )
    if search:
        s_pat = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Grievance.tracking_id.ilike(s_pat),
                Grievance.locality.ilike(s_pat),
                Grievance.location_address.ilike(s_pat),
                Grievance.subject.ilike(s_pat),
            )
        )

    dt_from = _parse_date(date_from, end_of_day=False)
    dt_to = _parse_date(date_to, end_of_day=True)
    stmt = stmt.order_by(Grievance.created_at.desc())
    rows = db.scalars(stmt).unique().all()

    if dt_from or dt_to:
        filtered: list[Grievance] = []
        for g in rows:
            c_at = ensure_utc(g.created_at)
            if c_at is None:
                continue
            if dt_from and c_at < dt_from:
                continue
            if dt_to and c_at > dt_to:
                continue
            filtered.append(g)
        rows = filtered

    # Load duplicate links for incident relationship badges
    links = db.scalars(
        select(DuplicateLink).options(
            joinedload(DuplicateLink.source_grievance),
            joinedload(DuplicateLink.matched_grievance),
        )
    ).all()
    related_map: dict[int, list[str]] = defaultdict(list)
    for lk in links:
        if lk.source_grievance and lk.matched_grievance:
            related_map[lk.source_grievance_id].append(lk.matched_grievance.tracking_id)
            related_map[lk.matched_grievance_id].append(lk.source_grievance.tracking_id)

    mapped: list[dict[str, Any]] = []
    unmapped: list[dict[str, Any]] = []
    for g in rows:
        rel_ids = list(dict.fromkeys(related_map.get(g.id, [])))
        item = _serialize_geo_item(g, rel_ids)
        if is_valid_coords(g.latitude, g.longitude):
            mapped.append(item)
        else:
            unmapped.append(item)

    return {
        "summary": {
            "total": len(rows),
            "with_location": len(mapped),
            "without_location": len(unmapped),
        },
        "mapped_complaints": mapped,
        "unmapped_complaints": unmapped,
    }


def get_related_and_nearby_incidents(
    db: Session,
    *,
    current_user: User,
    tracking_id: str,
    radius_meters: float = 500.0,
) -> dict[str, Any]:
    """Return linked duplicate incidents and geographically close complaints without equating proximity to duplication."""
    target = db.scalar(
        select(Grievance)
        .options(joinedload(Grievance.department))
        .where(Grievance.tracking_id == tracking_id.strip().upper())
    )
    if target is None:
        raise LookupError(f"Grievance {tracking_id} not found.")
    if (
        current_user.role == "OFFICER"
        and current_user.department_id is not None
        and target.assigned_department_id != current_user.department_id
    ):
        raise PermissionError("Access denied outside your authorized department.")

    # Semantic duplicate links
    links = db.scalars(
        select(DuplicateLink)
        .options(
            joinedload(DuplicateLink.source_grievance).joinedload(Grievance.department),
            joinedload(DuplicateLink.matched_grievance).joinedload(Grievance.department),
        )
        .where(
            or_(
                DuplicateLink.source_grievance_id == target.id,
                DuplicateLink.matched_grievance_id == target.id,
            )
        )
    ).all()

    linked_items: list[dict[str, Any]] = []
    seen_ids: set[int] = {target.id}
    for lk in links:
        other = lk.matched_grievance if lk.source_grievance_id == target.id else lk.source_grievance
        if other is None or other.id in seen_ids:
            continue
        if (
            current_user.role == "OFFICER"
            and current_user.department_id is not None
            and other.assigned_department_id != current_user.department_id
        ):
            continue
        seen_ids.add(other.id)
        item = _serialize_geo_item(other)
        item["relationship"] = "SEMANTIC_DUPLICATE_LINK"
        item["semantic_similarity"] = lk.semantic_similarity
        item["review_status"] = lk.review_status
        linked_items.append(item)

    nearby_items: list[dict[str, Any]] = []
    if is_valid_coords(target.latitude, target.longitude):
        stmt = select(Grievance).options(joinedload(Grievance.department))
        if current_user.role == "OFFICER" and current_user.department_id is not None:
            stmt = stmt.where(Grievance.assigned_department_id == current_user.department_id)
        for cand in db.scalars(stmt).all():
            if cand.id in seen_ids or not is_valid_coords(cand.latitude, cand.longitude):
                continue
            dist = haversine_meters(
                target.latitude, target.longitude, cand.latitude, cand.longitude  # type: ignore[arg-type]
            )
            if dist <= radius_meters:
                item = _serialize_geo_item(cand)
                item["relationship"] = "GEOGRAPHICALLY_CLOSE"
                item["distance_meters"] = round(dist, 1)
                nearby_items.append(item)
        nearby_items.sort(key=lambda x: x["distance_meters"])

    return {
        "target": _serialize_geo_item(target),
        "linked_duplicates": linked_items,
        "nearby_complaints": nearby_items,
        "proximity_disclaimer": (
            "Geographical proximity alone does not confirm that complaints belong to the same incident; "
            "review complaint details before merging."
        ),
    }


def get_admin_location_analytics(
    db: Session,
    *,
    department_id: int | None = None,
    subcategory: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> dict[str, Any]:
    """Calculate real database-backed location analytics and heatmap intensity points."""
    stmt = select(Grievance).options(joinedload(Grievance.department))
    if department_id is not None:
        stmt = stmt.where(Grievance.assigned_department_id == department_id)
    if subcategory:
        stmt = stmt.where(Grievance.predicted_subcategory.ilike(f"%{subcategory.strip()}%"))

    rows = db.scalars(stmt).unique().all()
    dt_from = _parse_date(date_from, end_of_day=False)
    dt_to = _parse_date(date_to, end_of_day=True)
    if dt_from or dt_to:
        filtered: list[Grievance] = []
        for g in rows:
            c_at = ensure_utc(g.created_at)
            if c_at is None:
                continue
            if dt_from and c_at < dt_from:
                continue
            if dt_to and c_at > dt_to:
                continue
            filtered.append(g)
        rows = filtered

    total = len(rows)
    with_loc = [g for g in rows if is_valid_coords(g.latitude, g.longitude)]
    without_loc = [g for g in rows if not is_valid_coords(g.latitude, g.longitude)]

    # Locality-wise distribution
    loc_groups: dict[tuple[str, str], list[Grievance]] = defaultdict(list)
    for g in rows:
        loc_groups[(g.district, g.locality)].append(g)

    locality_distribution = sorted(
        [
            {
                "district": dist,
                "locality": loc,
                "total": len(items),
                "with_location": sum(1 for i in items if is_valid_coords(i.latitude, i.longitude)),
                "critical": sum(1 for i in items if i.priority == "CRITICAL"),
            }
            for (dist, loc), items in loc_groups.items()
        ],
        key=lambda x: (x["total"], x["critical"]),
        reverse=True,
    )

    # Department-wise geographical coverage
    depts = db.scalars(select(Department).order_by(Department.id)).all()
    by_dept: dict[int, list[Grievance]] = defaultdict(list)
    for g in rows:
        if g.assigned_department_id is not None:
            by_dept[g.assigned_department_id].append(g)

    department_geo_distribution = [
        {
            "department_id": d.id,
            "department_code": d.code,
            "department_name": d.name,
            "total": len(by_dept.get(d.id, [])),
            "with_location": sum(
                1 for i in by_dept.get(d.id, []) if is_valid_coords(i.latitude, i.longitude)
            ),
            "without_location": sum(
                1 for i in by_dept.get(d.id, []) if not is_valid_coords(i.latitude, i.longitude)
            ),
        }
        for d in depts
    ]

    # High-density & recurring locations (from real coordinates only)
    priority_weight = {"CRITICAL": 1.0, "HIGH": 0.75, "MEDIUM": 0.5, "LOW": 0.3}
    heatmap_points = [
        {
            "tracking_id": g.tracking_id,
            "latitude": g.latitude,
            "longitude": g.longitude,
            "intensity": priority_weight.get(g.priority, 0.5),
            "priority": g.priority,
            "locality": g.locality,
            "department_name": g.department.name if g.department else "Unassigned",
        }
        for g in with_loc
    ]

    coord_clusters: dict[tuple[str, str], list[Grievance]] = defaultdict(list)
    for g in with_loc:
        coord_clusters[(g.district, g.locality)].append(g)

    high_density_areas = sorted(
        [
            {
                "district": dist,
                "locality": loc,
                "latitude": round(sum(i.latitude for i in items if i.latitude is not None) / len(items), 5),
                "longitude": round(sum(i.longitude for i in items if i.longitude is not None) / len(items), 5),
                "count": len(items),
                "critical_count": sum(1 for i in items if i.priority == "CRITICAL"),
                "top_department": Counter(
                    i.department.name for i in items if i.department
                ).most_common(1)[0][0]
                if any(i.department for i in items)
                else "Unassigned",
            }
            for (dist, loc), items in coord_clusters.items()
        ],
        key=lambda x: (x["count"], x["critical_count"]),
        reverse=True,
    )

    recurring_locations = [a for a in high_density_areas if a["count"] >= 2]

    return {
        "total_complaints": total,
        "with_location_count": len(with_loc),
        "without_location_count": len(without_loc),
        "location_coverage_pct": round((len(with_loc) / total) * 100.0, 1) if total else 0.0,
        "locality_distribution": locality_distribution[:15],
        "department_geo_distribution": department_geo_distribution,
        "high_density_areas": high_density_areas[:12],
        "recurring_locations": recurring_locations[:10],
        "heatmap_points": heatmap_points,
    }

