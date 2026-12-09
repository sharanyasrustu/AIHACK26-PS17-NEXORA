"""Hybrid rule + contextual urgency scoring and priority assignment engine."""

from __future__ import annotations

import re
from dataclasses import dataclass

EMERGENCY_DISCLAIMER = (
    "Automated priority scoring supports administrative triage only and is NOT a substitute "
    "for emergency services. Dial 100 / 108 / 112 immediately for life-threatening emergencies."
)

CRITICAL_PATTERNS: list[tuple[str, str]] = [
    (r"\b(live\s*wire|electrocut\w*|short\s*circuit|sparking|transformer\s*(blast|fire|burst))\b", "Electrical hazard / live wire risk"),
    (r"\b(fire|burning|flames|gas\s*leak|cylinder\s*leak|explosion)\b", "Fire or gas leak hazard"),
    (r"\b(contaminat\w*|sewage\s*mix\w*|dirty\s*drinking|toxic\s*water|poison\w*)\b", "Contaminated water / public health threat"),
    (r"\b(collapse|sinkhole|bridge\s*crack|fallen\s*tree|fallen\s*pole|open\s*manhole)\b", "Severe public infrastructure hazard"),
    (r"\b(assault|attack|weapon|robbery|threat|medical\s*emergency|ambulance)\b", "Immediate public safety or medical emergency"),
    (r"(ప్రమాదం|మంటలు|షార్ట్\s*సర్క్యూట్|కలుషిత\s*నీరు|విద్యుత్\s*షాక్)", "Critical safety keyword detected in Telugu"),
]

HIGH_PATTERNS: list[tuple[str, str]] = [
    (r"\b(no\s*(drinking\s*)?water|water\s*supply\s*(stop|stopped|cut|ledu)|pipeline\s*(leak|burst|damage))\b", "Essential water supply disruption"),
    (r"\b(power\s*(outage|cut)|no\s*(power|electricity|current)|transformer\s*issue)\b", "Power outage affecting residents"),
    (r"\b(drainage\s*overflow|sewage\s*overflow|waterlogging|flooded)\b", "Sanitation / waterlogging hazard"),
    (r"\b(mosquito|dengue|malaria|hospital|garbage\s*pile|uncollected\s*waste)\b", "Public health & sanitation concern"),
    (r"(తాగునీరు\s*రావడం\s*లేదు|కరెంట్\s*లేదు|డ్రైనేజీ|దోమలు)", "High-impact civic disruption in Telugu"),
]

MEDIUM_PATTERNS: list[tuple[str, str]] = [
    (r"\b(street\s*light|streetlight|pothole|gunthalu|road\s*damage|traffic\s*signal|bus)\b", "Standard municipal/infrastructure disruption"),
    (r"\b(certificate|ration|land\s*record|school|park|stray)\b", "Citizen service or local infrastructure issue"),
]

DURATION_MULTI_DAY_RE = re.compile(
    r"\b(\d+|two|three|four|five|six|seven|many|several)\s*(days?|weeks?|months?|rojulu|rojuluga)\b|మూడు\s*రోజుల|రోజులుగా",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class UrgencyResult:
    """Computed urgency level, score, rationale, and recommended response hours."""

    priority: str
    urgency_score: float
    urgency_reason: str
    recommended_response_hours: int
    emergency_disclaimer: str = EMERGENCY_DISCLAIMER


def assess_urgency(
    text: str,
    *,
    department_code: str = "",
    days_unresolved: int = 0,
    affected_citizens: int = 1,
) -> UrgencyResult:
    """Compute urgency priority (CRITICAL/HIGH/MEDIUM/LOW), score (0-100), and rationale."""
    lower = text.lower()
    reasons: list[str] = []
    score = 32.0

    critical_hits = [label for pattern, label in CRITICAL_PATTERNS if re.search(pattern, lower)]
    high_hits = [label for pattern, label in HIGH_PATTERNS if re.search(pattern, lower)]
    medium_hits = [label for pattern, label in MEDIUM_PATTERNS if re.search(pattern, lower)]

    if critical_hits:
        score = max(score, 88.0)
        reasons.extend(critical_hits)
    elif high_hits:
        score = max(score, 66.0)
        reasons.extend(high_hits)
    elif medium_hits:
        score = max(score, 45.0)
        reasons.extend(medium_hits)

    # Duration escalation
    if days_unresolved >= 7:
        score += 15.0
        reasons.append(f"Unresolved for {days_unresolved} days")
    elif days_unresolved >= 3 or DURATION_MULTI_DAY_RE.search(lower):
        score += 10.0
        reasons.append("Multi-day unresolved service disruption")

    # Community impact escalation
    if affected_citizens >= 50 or any(w in lower for w in ("entire street", "whole colony", "village", "ward", "school", "hospital", "వీధిలో", "maa area")):
        score += 8.0
        reasons.append("Affects multiple households or public facility")

    # Department sensitivity baseline
    if department_code in ("HEALTH", "POLICE") and score < 60.0:
        score += 8.0

    score = min(round(score, 1), 100.0)

    if score >= 80.0:
        priority = "CRITICAL"
        resp_hours = 2
    elif score >= 60.0:
        priority = "HIGH"
        resp_hours = 6
    elif score >= 38.0:
        priority = "MEDIUM"
        resp_hours = 24
    else:
        priority = "LOW"
        resp_hours = 48

    if not reasons:
        reasons.append("General civic service request without immediate hazard indicators")

    return UrgencyResult(
        priority=priority,
        urgency_score=score,
        urgency_reason="; ".join(dict.fromkeys(reasons)),
        recommended_response_hours=resp_hours,
    )

