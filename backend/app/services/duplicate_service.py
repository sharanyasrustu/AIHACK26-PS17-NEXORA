"""Semantic duplicate grievance detection using FAISS CPU (with NumPy cosine fallback)."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.app.config import settings
from backend.app.models.grievance import Grievance
from backend.app.schemas.grievance import DuplicateMatchSummary
from backend.app.services.embedding_service import get_embedding_service
from backend.app.services.language_service import analyze_language

logger = logging.getLogger(__name__)

try:
    import faiss  # type: ignore

    HAS_FAISS = True
except ImportError:  # pragma: no cover
    faiss = None
    HAS_FAISS = False


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def find_similar_grievances(
    db: Session,
    *,
    query_text: str,
    query_normalized_text: str | None = None,
    district: str = "",
    locality: str = "",
    predicted_dept_id: int | None = None,
    exclude_grievance_id: int | None = None,
    top_k: int = 5,
    try_transformer: bool = True,
) -> list[DuplicateMatchSummary]:
    """Find semantically related grievances considering location, department, and recency."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    stmt = (
        select(Grievance)
        .options(joinedload(Grievance.department))
        .where(Grievance.created_at >= cutoff)
        .order_by(Grievance.created_at.desc())
        .limit(500)
    )
    candidates = [
        g for g in db.scalars(stmt).all() if exclude_grievance_id is None or g.id != exclude_grievance_id
    ]
    if not candidates:
        return []

    embedder = get_embedding_service()
    query_norm = (
        query_normalized_text
        if query_normalized_text is not None
        else analyze_language(query_text).normalized_text
    )
    candidate_texts = [g.normalized_text or g.original_text for g in candidates]

    cand_vecs = embedder.encode(candidate_texts, try_transformer=try_transformer)
    query_vec = embedder.encode([query_norm], try_transformer=try_transformer)

    k = min(top_k, len(candidates))
    if HAS_FAISS and cand_vecs.shape[0] > 0:
        index = faiss.IndexFlatIP(cand_vecs.shape[1])
        index.add(cand_vecs)
        scores, indices = index.search(query_vec, k)
        ranked = [(int(idx), float(score)) for idx, score in zip(indices[0], scores[0]) if idx >= 0]
    else:
        sims = (cand_vecs @ query_vec[0]).tolist()
        ranked = sorted(enumerate(sims), key=lambda pair: pair[1], reverse=True)[:k]

    district_l = district.strip().lower()
    locality_l = locality.strip().lower()
    matches: list[DuplicateMatchSummary] = []

    for idx, sim in ranked:
        cand = candidates[idx]
        sim_clamped = round(max(0.0, min(1.0, float(sim))), 3)

        loc_match = bool(
            (locality_l and cand.locality.strip().lower() == locality_l)
            or (district_l and locality_l and district_l == cand.district.strip().lower() and locality_l in cand.locality.strip().lower())
        )
        cat_match = bool(
            predicted_dept_id is not None and cand.assigned_department_id == predicted_dept_id
        )

        # Require either high semantic similarity or moderate similarity + location/category match
        effective_threshold = settings.duplicate_similarity_threshold
        if loc_match and cat_match:
            effective_threshold = min(effective_threshold, 0.42)
        elif loc_match or cat_match:
            effective_threshold = min(effective_threshold, 0.56)

        if sim_clamped < effective_threshold:
            continue

        composite = sim_clamped + (0.15 if loc_match else 0.0) + (0.10 if cat_match else 0.0)
        if composite >= 0.85:
            likelihood = "HIGH"
        elif composite >= 0.65:
            likelihood = "MEDIUM"
        else:
            likelihood = "LOW"

        matches.append(
            DuplicateMatchSummary(
                matched_grievance_id=cand.id,
                matched_tracking_id=cand.tracking_id,
                matched_subject=cand.subject,
                matched_locality=cand.locality,
                matched_department=cand.department.name if cand.department else None,
                semantic_similarity=sim_clamped,
                location_match=loc_match,
                category_match=cat_match,
                likelihood=likelihood,
            )
        )

    return matches

