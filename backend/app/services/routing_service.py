"""Smart department routing, grievance lifecycle, and serializer service."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from backend.app.models.department import Department
from backend.app.models.grievance import DuplicateLink, Grievance, GrievanceHistory
from backend.app.models.user import User
from backend.app.schemas.grievance import (
    DuplicateMatchSummary,
    GrievanceCreateRequest,
    GrievanceHistoryResponse,
    GrievancePublicResponse,
)
from backend.app.services.acknowledgement_service import generate_acknowledgements
from backend.app.services.ai_pipeline import run_ai_pipeline
from backend.app.services.sla_service import compute_sla_deadline, time_remaining_hours

def _resolve_location_source(payload: GrievanceCreateRequest) -> str | None:
    if payload.location_source:
        return payload.location_source
    if payload.latitude is not None and payload.longitude is not None:
        return "GPS" if payload.gps_accuracy is not None else "MAP"
    if payload.location_address or payload.landmark or payload.ward:
        return "MANUAL"
    return None


def _next_tracking_id(db: Session) -> str:
    year = datetime.now(timezone.utc).year
    count = db.scalar(select(func.count(Grievance.id))) or 0
    seq = count + 1
    while True:
        candidate = f"VY-{year}-{seq:05d}"
        exists = db.scalar(select(Grievance.id).where(Grievance.tracking_id == candidate))
        if exists is None:
            return candidate
        seq += 1


def create_and_route_grievance(
    db: Session,
    payload: GrievanceCreateRequest,
    *,
    citizen_user: User | None = None,
    attachment_path: str | None = None,
    try_transformer: bool = True,
) -> Grievance:
    """Create a grievance, execute the AI pipeline, route to department/officer, and persist."""
    ai = run_ai_pipeline(
        db,
        subject=payload.subject,
        text=payload.description,
        district=payload.district,
        locality=payload.locality,
        try_transformer=try_transformer,
    )

    tracking_id = _next_tracking_id(db)
    dept_name = ai.department_name or ai.classification.department_name

    officer = None
    if ai.department_id is not None:
        officer = db.scalar(
            select(User)
            .where(User.role == "OFFICER", User.department_id == ai.department_id)
            .order_by(User.id)
        )

    now = datetime.now(timezone.utc)
    initial_status = (
        "PENDING_VERIFICATION" if ai.classification.manual_verification_required else "ASSIGNED"
    )
    assigned_at = now if initial_status == "ASSIGNED" else None
    sla_deadline = compute_sla_deadline(
        db,
        department_id=ai.department_id,
        priority=ai.urgency.priority,
        start_time=now,
    )
    loc_source = _resolve_location_source(payload)
    ack_text, _, _ = generate_acknowledgements(
        tracking_id, dept_name, payload.preferred_ack_language
    )

    grievance = Grievance(
        tracking_id=tracking_id,
        citizen_user_id=citizen_user.id if citizen_user else None,
        citizen_name=payload.citizen_name.strip() if payload.citizen_name else None,
        citizen_contact=payload.citizen_contact.strip() if payload.citizen_contact else None,
        district=payload.district.strip(),
        mandal=payload.mandal.strip(),
        locality=payload.locality.strip(),
        location_address=payload.location_address.strip() if payload.location_address else None,
        landmark=payload.landmark.strip() if payload.landmark else None,
        ward=payload.ward.strip() if payload.ward else None,
        latitude=payload.latitude,
        longitude=payload.longitude,
        gps_accuracy=payload.gps_accuracy,
        location_source=loc_source,
        subject=payload.subject.strip(),
        original_text=payload.description,
        normalized_text=ai.language.normalized_text,
        detected_language=ai.language.detected_language,
        is_code_mixed=ai.language.is_code_mixed,
        preferred_ack_language=payload.preferred_ack_language,
        acknowledgement_text=ack_text,
        attachment_path=attachment_path,
        assigned_department_id=ai.department_id,
        assigned_officer_id=officer.id if officer else None,
        predicted_subcategory=ai.classification.subcategory,
        classification_confidence=ai.classification.confidence,
        manual_verification_required=ai.classification.manual_verification_required,
        priority=ai.urgency.priority,
        urgency_score=ai.urgency.urgency_score,
        urgency_reason=ai.urgency.urgency_reason,
        important_keywords=ai.classification.important_keywords,
        routing_explanation=ai.classification.explanation,
        status=initial_status,
        created_at=now,
        assigned_at=assigned_at,
        sla_deadline=sla_deadline,
    )
    db.add(grievance)
    db.flush()

    db.add(
        GrievanceHistory(
            grievance_id=grievance.id,
            from_status=None,
            to_status="SUBMITTED",
            actor_user_id=citizen_user.id if citizen_user else None,
            remarks="Grievance registered by citizen.",
            created_at=now,
        )
    )
    db.add(
        GrievanceHistory(
            grievance_id=grievance.id,
            from_status="SUBMITTED",
            to_status=initial_status,
            actor_user_id=None,
            remarks=ai.classification.explanation,
            created_at=now,
        )
    )

    for dup in ai.duplicates:
        db.add(
            DuplicateLink(
                source_grievance_id=grievance.id,
                matched_grievance_id=dup.matched_grievance_id,
                semantic_similarity=dup.semantic_similarity,
                location_match=dup.location_match,
                category_match=dup.category_match,
                likelihood=dup.likelihood,
                review_status="PENDING",
            )
        )

    db.commit()
    db.refresh(grievance)
    return grievance


def serialize_grievance(
    db: Session,
    grievance: Grievance,
    *,
    include_precise_location: bool = True,
) -> GrievancePublicResponse:
    """Serialize Grievance into PII-free public/operational response schema."""
    rem_hours, is_over = time_remaining_hours(grievance)

    dup_stmt = (
        select(DuplicateLink)
        .options(
            joinedload(DuplicateLink.matched_grievance).joinedload(Grievance.department)
        )
        .where(DuplicateLink.source_grievance_id == grievance.id)
        .order_by(DuplicateLink.semantic_similarity.desc())
    )
    dup_links = db.scalars(dup_stmt).all()
    similar_items = [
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
        for link in dup_links
        if link.matched_grievance is not None
    ]

    return GrievancePublicResponse(
        id=grievance.id,
        tracking_id=grievance.tracking_id,
        district=grievance.district,
        mandal=grievance.mandal,
        locality=grievance.locality,
        location_address=grievance.location_address if include_precise_location else None,
        landmark=grievance.landmark if include_precise_location else None,
        ward=grievance.ward,
        latitude=grievance.latitude if include_precise_location else None,
        longitude=grievance.longitude if include_precise_location else None,
        gps_accuracy=grievance.gps_accuracy if include_precise_location else None,
        location_source=grievance.location_source if include_precise_location else None,
        subject=grievance.subject,
        original_text=grievance.original_text,
        detected_language=grievance.detected_language,
        is_code_mixed=grievance.is_code_mixed,
        preferred_ack_language=grievance.preferred_ack_language,
        acknowledgement_text=grievance.acknowledgement_text,
        attachment_path=grievance.attachment_path,
        assigned_department_id=grievance.assigned_department_id,
        assigned_department_name=grievance.department.name if grievance.department else None,
        assigned_officer_id=grievance.assigned_officer_id,
        assigned_officer_name=grievance.assigned_officer.name if grievance.assigned_officer else None,
        predicted_subcategory=grievance.predicted_subcategory,
        classification_confidence=grievance.classification_confidence,
        manual_verification_required=grievance.manual_verification_required,
        priority=grievance.priority,
        urgency_score=grievance.urgency_score,
        urgency_reason=grievance.urgency_reason,
        important_keywords=grievance.important_keywords or [],
        routing_explanation=grievance.routing_explanation,
        status=grievance.status,
        rejection_reason=grievance.rejection_reason,
        created_at=grievance.created_at,
        assigned_at=grievance.assigned_at,
        sla_deadline=grievance.sla_deadline,
        resolved_at=grievance.resolved_at,
        time_remaining_hours=rem_hours,
        is_overdue=is_over,
        similar_grievances=similar_items,
        history=[
            GrievanceHistoryResponse(
                id=h.id,
                from_status=h.from_status,
                to_status=h.to_status,
                remarks=h.remarks,
                created_at=h.created_at,
            )
            for h in grievance.history
        ],
    )

