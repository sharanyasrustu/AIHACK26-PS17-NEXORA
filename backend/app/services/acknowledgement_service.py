"""Bilingual English & Telugu acknowledgement generator."""

from __future__ import annotations


def generate_acknowledgements(
    tracking_id: str,
    department_name: str,
    preferred_language: str = "en",
) -> tuple[str, str, str]:
    """Return (selected_ack, english_ack, telugu_ack) preserving tracking_id."""
    ack_en = (
        f"Your grievance has been successfully registered. Your complaint ID is {tracking_id}. "
        f"It has been forwarded to the {department_name}. "
        f"You can track its progress using your grievance ID."
    )
    ack_te = (
        f"మీ ఫిర్యాదు విజయవంతంగా నమోదు చేయబడింది. మీ ఫిర్యాదు ID {tracking_id}. "
        f"మీ సమస్య సంబంధిత శాఖ ({department_name})కు పంపబడింది. "
        f"మీ ఫిర్యాదు స్థితిని ID ద్వారా తెలుసుకోవచ్చు."
    )
    selected = ack_te if preferred_language == "te" else ack_en
    return selected, ack_en, ack_te

