"""Unified AI orchestration pipeline combining NLP, classification, urgency, duplicates, and acks."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.department import Department
from backend.app.schemas.grievance import DuplicateMatchSummary
from backend.app.services.acknowledgement_service import generate_acknowledgements
from backend.app.services.classification_service import ClassificationResult, get_classifier_service
from backend.app.services.duplicate_service import find_similar_grievances
from backend.app.services.language_service import LanguageAnalysis, analyze_language
from backend.app.services.urgency_service import UrgencyResult, assess_urgency


@dataclass
class FullAIAnalysis:
    language: LanguageAnalysis
    classification: ClassificationResult
    department_id: int | None
    department_name: str | None
    urgency: UrgencyResult
    duplicates: list[DuplicateMatchSummary]


def run_ai_pipeline(
    db: Session,
    *,
    subject: str,
    text: str,
    district: str = "",
    locality: str = "",
    days_unresolved: int = 0,
    affected_citizens: int = 1,
    try_transformer: bool = True,
) -> FullAIAnalysis:
    """Execute the complete VYORA AI analysis pipeline for a grievance."""
    combined_text = f"{subject}. {text}".strip() if subject else text
    lang = analyze_language(combined_text)

    classifier = get_classifier_service()
    classification = classifier.classify(
        combined_text,
        lang_analysis=lang,
        try_transformer=try_transformer,
    )

    dept = db.scalar(select(Department).where(Department.code == classification.department_code))
    dept_id = dept.id if dept else None
    dept_name = dept.name if dept else classification.department_name

    urgency = assess_urgency(
        f"{combined_text} {lang.normalized_text}",
        department_code=classification.department_code,
        days_unresolved=days_unresolved,
        affected_citizens=affected_citizens,
    )

    duplicates = find_similar_grievances(
        db,
        query_text=combined_text,
        query_normalized_text=lang.normalized_text,
        district=district,
        locality=locality,
        predicted_dept_id=dept_id,
        try_transformer=try_transformer,
    )

    return FullAIAnalysis(
        language=lang,
        classification=classification,
        department_id=dept_id,
        department_name=dept_name,
        urgency=urgency,
        duplicates=duplicates,
    )


def preview_acknowledgements(
    tracking_id: str,
    department_name: str,
    preferred_language: str = "en",
) -> tuple[str, str, str]:
    """Generate English and Telugu acknowledgements for a grievance."""
    return generate_acknowledgements(tracking_id, department_name, preferred_language)

