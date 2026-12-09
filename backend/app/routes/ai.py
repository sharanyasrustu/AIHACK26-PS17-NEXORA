"""AI classification, urgency scoring, duplicate detection, and evaluation metrics routes."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.database import get_db
from backend.app.schemas.ai import (
    AIAnalyzeRequest,
    AIAnalyzeResponse,
    AIMetricsResponse,
    ClassificationPrediction,
    UrgencyPrediction,
)
from backend.app.schemas.grievance import DuplicateMatchSummary
from backend.app.services.acknowledgement_service import generate_acknowledgements
from backend.app.services.ai_pipeline import run_ai_pipeline
from backend.app.services.classification_service import get_classifier_service
from backend.app.services.duplicate_service import find_similar_grievances
from backend.app.services.embedding_service import get_embedding_service
from backend.app.services.language_service import analyze_language
from backend.app.services.urgency_service import assess_urgency

router = APIRouter(prefix="/api/ai", tags=["AI Pipeline"])


@router.post("/classify", response_model=ClassificationPrediction)
def classify_text(payload: AIAnalyzeRequest) -> ClassificationPrediction:
    """Predict department, subcategory, confidence, keywords, and explanation."""
    combined = f"{payload.subject}. {payload.text}".strip() if payload.subject else payload.text
    res = get_classifier_service().classify(combined)
    return ClassificationPrediction(
        department_code=res.department_code,
        department_name=res.department_name,
        subcategory=res.subcategory,
        confidence=res.confidence,
        manual_verification_required=res.manual_verification_required,
        important_keywords=res.important_keywords,
        explanation=res.explanation,
        embedding_backend=res.embedding_backend,
    )


@router.post("/urgency", response_model=UrgencyPrediction)
def score_urgency(payload: AIAnalyzeRequest) -> UrgencyPrediction:
    """Assess grievance urgency level and numerical score."""
    combined = f"{payload.subject}. {payload.text}".strip() if payload.subject else payload.text
    lang = analyze_language(combined)
    cls_res = get_classifier_service().classify(combined, lang_analysis=lang)
    urg = assess_urgency(
        f"{combined} {lang.normalized_text}",
        department_code=cls_res.department_code,
        days_unresolved=payload.days_unresolved,
        affected_citizens=payload.affected_citizens,
    )
    return UrgencyPrediction(
        priority=urg.priority,
        urgency_score=urg.urgency_score,
        urgency_reason=urg.urgency_reason,
        recommended_response_hours=urg.recommended_response_hours,
        emergency_disclaimer=urg.emergency_disclaimer,
    )


@router.post("/duplicates", response_model=list[DuplicateMatchSummary])
def detect_duplicates(
    payload: AIAnalyzeRequest,
    db: Session = Depends(get_db),
) -> list[DuplicateMatchSummary]:
    """Search existing grievances for semantic and geo-contextual duplicates."""
    combined = f"{payload.subject}. {payload.text}".strip() if payload.subject else payload.text
    return find_similar_grievances(
        db,
        query_text=combined,
        district=payload.district,
        locality=payload.locality,
    )


@router.post("/analyze", response_model=AIAnalyzeResponse)
def analyze_full(
    payload: AIAnalyzeRequest,
    db: Session = Depends(get_db),
) -> AIAnalyzeResponse:
    """Run the complete AI pipeline (language, classification, urgency, duplicates, acks)."""
    result = run_ai_pipeline(
        db,
        subject=payload.subject,
        text=payload.text,
        district=payload.district,
        locality=payload.locality,
        days_unresolved=payload.days_unresolved,
        affected_citizens=payload.affected_citizens,
    )
    _, ack_en, ack_te = generate_acknowledgements(
        "VY-PREVIEW-00001",
        result.classification.department_name,
        payload.preferred_ack_language,
    )
    return AIAnalyzeResponse(
        detected_language=result.language.detected_language,
        is_code_mixed=result.language.is_code_mixed,
        normalized_text=result.language.normalized_text,
        classification=ClassificationPrediction(
            department_code=result.classification.department_code,
            department_name=result.classification.department_name,
            subcategory=result.classification.subcategory,
            confidence=result.classification.confidence,
            manual_verification_required=result.classification.manual_verification_required,
            important_keywords=result.classification.important_keywords,
            explanation=result.classification.explanation,
            embedding_backend=result.classification.embedding_backend,
        ),
        urgency=UrgencyPrediction(
            priority=result.urgency.priority,
            urgency_score=result.urgency.urgency_score,
            urgency_reason=result.urgency.urgency_reason,
            recommended_response_hours=result.urgency.recommended_response_hours,
            emergency_disclaimer=result.urgency.emergency_disclaimer,
        ),
        duplicates=result.duplicates,
        acknowledgement_en=ack_en,
        acknowledgement_te=ack_te,
    )


@router.get("/metrics", response_model=AIMetricsResponse)
def get_model_metrics() -> AIMetricsResponse:
    """Return measured model evaluation metrics saved by the training pipeline."""
    metrics_path = settings.ml_artifacts_dir / "metrics.json"
    embedder = get_embedding_service()
    if metrics_path.exists():
        data = json.loads(metrics_path.read_text(encoding="utf-8"))
        return AIMetricsResponse(
            classifier_metrics=data.get("classifier_metrics", {}),
            duplicate_metrics=data.get("duplicate_metrics", {}),
            multilingual_eval=data.get("multilingual_eval", {}),
            embedding_backend=data.get("embedding_backend", embedder.active_backend),
        )
    return AIMetricsResponse(
        classifier_metrics={"status": "not_trained_yet"},
        duplicate_metrics={"status": "not_evaluated_yet"},
        multilingual_eval={"status": "not_evaluated_yet"},
        embedding_backend=embedder.active_backend,
    )

