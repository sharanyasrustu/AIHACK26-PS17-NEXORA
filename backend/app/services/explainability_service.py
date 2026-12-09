"""Explainable AI formatting utilities for transparent department routing."""

from __future__ import annotations


def build_routing_explanation(
    *,
    department_name: str,
    subcategory: str,
    confidence: float,
    keywords: list[str],
    detected_language: str,
    is_code_mixed: bool,
    manual_verification_required: bool,
) -> str:
    """Create a clear, non-technical explanation of the AI routing decision."""
    lang_label = {
        "en": "English",
        "te": "Telugu",
        "te-en": "Telugu-English code-mixed",
    }.get(detected_language, detected_language)

    kw_text = ", ".join(f'"{k}"' for k in keywords[:5]) if keywords else "contextual semantic cues"
    confidence_pct = round(confidence * 100, 1)

    base = (
        f"Processed {lang_label} grievance ({'code-mixed' if is_code_mixed else 'single-script'}). "
        f"Detected key phrases: {kw_text}. "
        f"Routed to {department_name} ({subcategory}) with model confidence {confidence_pct}% "
        f"(confidence score reflects statistical similarity, not guaranteed accuracy)."
    )
    if manual_verification_required:
        base += " Flagged for manual verification because confidence is below the automatic routing threshold."
    return base

