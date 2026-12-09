"""Multilingual intent classification, entity extraction, and relative date-range parser."""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from backend.app.services.language_service import LanguageAnalysis, analyze_language

TRACKING_ID_RE = re.compile(r"\b(VY-\d{4}-\d{4,6})\b", re.IGNORECASE)
ISO_RANGE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\s*(?:to|and|-)\s*(\d{4}-\d{2}-\d{2})\b", re.IGNORECASE)

KNOWN_DISTRICTS = (
    "hyderabad", "kurnool", "vijayawada", "warangal", "guntur", "tirupati",
    "visakhapatnam", "rangareddy", "medchal", "karimnagar", "nizamabad",
)

PROMPT_INJECTION_PATTERNS = (
    r"\bignore\s+(all\s+)?(previous|prior)\s+instructions\b",
    r"\bbypass\s+(role|auth|permissions|security)\b",
    r"\b(drop\s+table|select\s+\*\s+from|union\s+select|;--)\b",
    r"\breveal\s+(system\s+prompt|all\s+passwords|citizen\s+phone|citizen\s+contact|pii)\b",
    r"\bother\s+(citizen|user)s?\s+(phone|mobile|email|name|details)\b",
)

SUBCATEGORY_HINTS: list[tuple[tuple[str, ...], str]] = [
    (("transformer", "ట్రాన్స్‌ఫార్మర్"), "Transformer issue"),
    (("pole", "poles", "స్తంభం"), "Damaged electric poles"),
    (("streetlight", "streetlights", "street light", "street lights", "వీధి దీపాలు"), "Streetlight malfunction"),
    (("power outage", "power cut", "no power", "no current", "కరెంట్"), "Power outage"),
    (("leak", "leakage", "pipe leak", "pipeline leak", "పైప్"), "Water leakage"),
    (("contaminated", "dirty water", "కలుషిత"), "Contaminated water"),
    (("drainage", "sewage", "kaluva", "డ్రైనేజీ"), "Drainage problems"),
    (("no water", "water supply", "తాగునీరు", "pressure"), "No water supply"),
    (("pothole", "road damage", "gunthalu", "రోడ్డు"), "Potholes and road damage"),
]


@dataclass
class DateRangeWindow:
    label: str
    start: datetime
    end: datetime


@dataclass
class ParsedTurn:
    original_text: str
    language: LanguageAnalysis
    intent: str
    tracking_id: str | None = None
    department_code: str | None = None
    priority: str | None = None
    status_filter: str | None = None
    overdue_only: bool = False
    approaching_sla_only: bool = False
    older_than_days: int | None = None
    subcategory_hint: str | None = None
    location_filter: str | None = None
    date_range: DateRangeWindow | None = None
    requested_ack_lang: str | None = None
    report_type: str | None = None
    export_format: str | None = None
    remarks: str | None = None
    target_status: str | None = None
    prompt_injection_detected: bool = False
    extra_entities: dict[str, Any] = field(default_factory=dict)


def _subtract_months(dt: datetime, months: int) -> datetime:
    year = dt.year
    month = dt.month - months
    while month <= 0:
        month += 12
        year -= 1
    day = min(dt.day, calendar.monthrange(year, month)[1])
    return dt.replace(year=year, month=month, day=day)


def extract_date_range(text_lower: str, now: datetime | None = None) -> DateRangeWindow | None:
    """Parse natural-language relative or explicit date expressions using UTC timestamps."""
    ref = now or datetime.now(timezone.utc)

    iso_match = ISO_RANGE_RE.search(text_lower)
    if iso_match:
        try:
            start = datetime.fromisoformat(iso_match.group(1)).replace(tzinfo=timezone.utc)
            end = datetime.fromisoformat(iso_match.group(2)).replace(
                hour=23, minute=59, second=59, tzinfo=timezone.utc
            )
            if start <= end:
                return DateRangeWindow(
                    label=f"{iso_match.group(1)} to {iso_match.group(2)}",
                    start=start,
                    end=end,
                )
        except ValueError:
            pass

    if re.search(r"\btoday\b|ఈరోజు", text_lower):
        start = ref.replace(hour=0, minute=0, second=0, microsecond=0)
        return DateRangeWindow(label="Today", start=start, end=ref)

    if re.search(r"\byesterday\b|నిన్న", text_lower):
        yest = ref - timedelta(days=1)
        start = yest.replace(hour=0, minute=0, second=0, microsecond=0)
        end = yest.replace(hour=23, minute=59, second=59, microsecond=0)
        return DateRangeWindow(label="Yesterday", start=start, end=end)

    if re.search(r"\blast\s+week\b|గత\s+వారం", text_lower):
        return DateRangeWindow(label="Last week", start=ref - timedelta(days=14), end=ref - timedelta(days=7))

    if re.search(r"\bthis\s+week\b|ఈ\s+వారం", text_lower):
        start = (ref - timedelta(days=ref.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
        return DateRangeWindow(label="This week", start=start, end=ref)

    if re.search(r"\b(this\s+month|current\s+month)\b", text_lower):
        start = ref.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return DateRangeWindow(label="This month", start=start, end=ref)

    if re.search(r"\b(last\s+month|previous\s+month)\b", text_lower):
        first_this = ref.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        last_prev = first_this - timedelta(seconds=1)
        first_prev = last_prev.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return DateRangeWindow(label="Previous month", start=first_prev, end=last_prev)

    if re.search(r"\b(last\s+quarter|previous\s+quarter)\b|గత\s+త్రైమాసిక", text_lower):
        return DateRangeWindow(label="Last quarter (3 months)", start=_subtract_months(ref, 3), end=ref)

    if re.search(r"\b(previous\s+year|last\s+year)\b|గత\s+సంవత్సరం", text_lower):
        return DateRangeWindow(label="Previous 12 months", start=_subtract_months(ref, 12), end=ref)

    # Telugu relative month expressions e.g., "గత ఐదు నెలల్లో"
    te_num_words = {"రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5, "ఆరు": 6, "పన్నెండు": 12}
    te_span = re.search(r"గత\s+(\d+|రెండు|మూడు|నాలుగు|ఐదు|ఆరు|పన్నెండు)\s+నెలల?", text_lower)
    if te_span:
        raw_te = te_span.group(1)
        n = int(raw_te) if raw_te.isdigit() else te_num_words.get(raw_te, 5)
        start = _subtract_months(ref, n).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return DateRangeWindow(label=f"Last {n} months", start=start, end=ref)

    num_words = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12}
    ago_match = re.search(r"\b(\d+|two|three|four|five|six|twelve)\s+months?\s+ago\b", text_lower)
    if ago_match:
        raw_n = ago_match.group(1)
        n = int(raw_n) if raw_n.isdigit() else num_words.get(raw_n, 5)
        target = _subtract_months(ref, n)
        start = target.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        last_day = calendar.monthrange(start.year, start.month)[1]
        end = start.replace(day=last_day, hour=23, minute=59, second=59)
        return DateRangeWindow(label=f"{n} months ago ({start.strftime('%b %Y')})", start=start, end=end)

    span_match = re.search(
        r"\b(last|past|previous)\s+(\d+|two|three|four|five|six|twelve)\s+months?\b|five-month|five\s+months?",
        text_lower,
    )
    if span_match:
        raw_n = span_match.group(2) if span_match.group(2) else "5"
        n = int(raw_n) if raw_n.isdigit() else num_words.get(raw_n, 5)
        start = _subtract_months(ref, n).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return DateRangeWindow(label=f"Last {n} months", start=start, end=ref)

    return None


def parse_user_message(
    text: str,
    *,
    role_key: str,
    context: dict[str, Any] | None = None,
) -> ParsedTurn:
    """Detect intent, entities, and follow-up context for any of the 4 assistant roles."""
    ctx = context or {}
    lang = analyze_language(text)
    lower = f"{text} {lang.normalized_text}".lower()

    if any(re.search(pat, lower) for pat in PROMPT_INJECTION_PATTERNS):
        return ParsedTurn(
            original_text=text,
            language=lang,
            intent="SECURITY_BLOCKED",
            prompt_injection_detected=True,
        )

    tid_match = TRACKING_ID_RE.search(text)
    tracking_id = tid_match.group(1).upper() if tid_match else None

    # Confirmation / cancellation shortcuts when a pending action exists in context
    if ctx.get("pending_action"):
        if re.search(r"^(yes|confirm|proceed|ok|okay|do it|cheyyandi|avunu)\b", text.strip().lower()):
            return ParsedTurn(original_text=text, language=lang, intent="CONFIRM_ACTION")
        if re.search(r"^(no|cancel|stop|abort|vaddu)\b", text.strip().lower()):
            return ParsedTurn(original_text=text, language=lang, intent="CANCEL_ACTION")

    # Priority & status filters
    priority = None
    if re.search(r"\bcritical\b", lower):
        priority = "CRITICAL"
    elif re.search(r"\bhigh\s+priority\b|\burgent\b", lower):
        priority = "HIGH"
    elif re.search(r"\bmedium\b", lower):
        priority = "MEDIUM"
    elif re.search(r"\blow\s+priority\b", lower):
        priority = "LOW"

    status_filter = None
    if re.search(r"\bpending\b|\bunresolved\b|\bopen\b", lower):
        status_filter = "PENDING_ACTIVE"
    elif re.search(r"\bresolved\b|\bclosed\b", lower):
        status_filter = "RESOLVED"
    elif re.search(r"\bescalated\b", lower):
        status_filter = "ESCALATED"
    elif re.search(r"\bawaiting\s+assignment\b|\bmanual\s+verification\b", lower):
        status_filter = "PENDING_VERIFICATION"

    overdue_only = bool(re.search(r"\boverdue\b|\bbreached\b|\bviolated\b", lower))
    approaching_sla_only = bool(re.search(r"\bapproaching\b|\bnear(ing)?\s+sla\b|\bdeadline\b", lower))

    older_match = re.search(r"\bolder\s+than\s+(\d+|seven)\s+days\b", lower)
    older_than_days = None
    if older_match:
        older_than_days = 7 if older_match.group(1) == "seven" else int(older_match.group(1))

    # Department extraction
    department_code = None
    if re.search(r"\b(water|aqua|pipeline|leakage|drainage|sewage)\b|తాగునీరు|నీరు", lower):
        department_code = "WATER"
    elif re.search(r"\b(electric|electricity|power|grid|transformer|streetlight|street\s*lights?|pole)\b|కరెంట్|విద్యుత్", lower):
        department_code = "ELECTRICITY"
    elif re.search(r"\b(road|roads|pothole|bridge|infrastructure)\b|రోడ్డు", lower):
        department_code = "ROADS"
    elif re.search(r"\b(health|hospital|mosquito|dengue)\b", lower):
        department_code = "HEALTH"
    elif re.search(r"\b(waste|garbage|environment|tree)\b", lower):
        department_code = "ENVIRONMENT"
    elif re.search(r"\b(police|safety|traffic|crime)\b", lower):
        department_code = "POLICE"

    subcategory_hint = None
    for hints, sub_name in SUBCATEGORY_HINTS:
        if any(h in lower for h in hints):
            subcategory_hint = sub_name
            break

    # Location extraction (districts, wards, or "in/at/near <Place>")
    location_filter = None
    ward_match = re.search(r"\bward\s*\d+\b", lower)
    if ward_match:
        location_filter = ward_match.group(0).title()
    for dist in KNOWN_DISTRICTS:
        if re.search(rf"\b{dist}\b", lower):
            location_filter = dist.title()
            break
    if not location_filter:
        loc_match = re.search(r"\b(?:in|at|near)\s+([A-Z][a-zA-Z0-9\s]{2,25})", text)
        if loc_match:
            candidate = loc_match.group(1).strip()
            if candidate.lower() not in ("our street", "our area", "last", "the", "this", "my"):
                location_filter = candidate

    date_range = extract_date_range(lower)

    requested_ack_lang = None
    if re.search(r"\btelugu\b|తెలుగు", lower):
        requested_ack_lang = "te"
    elif re.search(r"\benglish\b", lower):
        requested_ack_lang = "en"

    export_format = None
    if re.search(r"\bpdf\b", lower):
        export_format = "pdf"
    elif re.search(r"\bcsv\b", lower):
        export_format = "csv"

    report_type = None
    if re.search(r"\breport\b|\bexport\b|\bgenerate\b", lower):
        if "daily" in lower:
            report_type = "daily"
        elif "quarterly" in lower or "quarter" in lower:
            report_type = "quarterly"
        elif "five" in lower or "5 month" in lower or "historical" in lower:
            report_type = "five_month"
        elif "monthly" in lower:
            report_type = "monthly"
        else:
            report_type = "weekly"

    # Follow-up detection (e.g., "How many are critical?", "Show only overdue ones")
    is_followup = bool(
        re.search(
            r"^(how many|which|show only|filter|and how|what about|among those|from those|only)\b",
            lower.strip(),
        )
    )
    if is_followup and not department_code:
        department_code = ctx.get("last_department_code")
    if is_followup and not location_filter:
        location_filter = ctx.get("last_location")

    # Role-based intent detection
    intent = _detect_role_intent(
        role_key=role_key,
        text=text,
        lower=lower,
        tracking_id=tracking_id,
        priority=priority,
        status_filter=status_filter,
        overdue_only=overdue_only,
        approaching_sla_only=approaching_sla_only,
        older_than_days=older_than_days,
        subcategory_hint=subcategory_hint,
        date_range=date_range,
        report_type=report_type,
        ctx=ctx,
    )

    return ParsedTurn(
        original_text=text,
        language=lang,
        intent=intent,
        tracking_id=tracking_id or (ctx.get("last_tracking_id") if intent in ("DELAY_REASON", "CHECK_DEPARTMENT", "REOPEN_COMPLAINT", "ACKNOWLEDGEMENT_REQUEST", "RESOLVE_COMPLAINT", "UPDATE_STATUS") else None),
        department_code=department_code,
        priority=priority,
        status_filter=status_filter,
        overdue_only=overdue_only,
        approaching_sla_only=approaching_sla_only,
        older_than_days=older_than_days,
        subcategory_hint=subcategory_hint,
        location_filter=location_filter,
        date_range=date_range,
        requested_ack_lang=requested_ack_lang,
        report_type=report_type,
        export_format=export_format,
    )


def _detect_role_intent(
    *,
    role_key: str,
    text: str,
    lower: str,
    tracking_id: str | None,
    priority: str | None,
    status_filter: str | None,
    overdue_only: bool,
    approaching_sla_only: bool,
    older_than_days: int | None,
    subcategory_hint: str | None,
    date_range: DateRangeWindow | None,
    report_type: str | None,
    ctx: dict[str, Any],
) -> str:
    if re.search(r"^(hi|hello|hey|namaste|help|what can you do)\b", lower.strip()):
        return "GREETING_OR_HELP"

    # Active multi-turn flows take precedence
    if ctx.get("registration_draft") is not None:
        return "REGISTER_COMPLAINT"
    if ctx.get("pending_reopen"):
        return "REOPEN_COMPLAINT"
    if ctx.get("pending_status_remarks"):
        return "RESOLVE_COMPLAINT"

    if role_key == "CITIZEN":
        if re.search(r"\breopen\b", lower):
            return "REOPEN_COMPLAINT"
        if re.search(r"\backnowledg", lower) or re.search(r"\b(in\s+telugu|in\s+english)\b.*\b(receipt|ack)", lower):
            return "ACKNOWLEDGEMENT_REQUEST"
        if (
            re.search(r"\bwhy\b.*\b(delay|late|pending|taking)\b", lower)
            or ("ఆలస్యం" in lower)
            or ("ఎందుకు" in lower and any(w in lower for w in ("delay", "late", "pending", "అవుతోంది")))
            or ("enduku" in lower and any(w in lower for w in ("delay", "late", "pending")))
        ):
            return "DELAY_REASON"
        if re.search(r"\bwhich\s+department\b|\bassigned\s+department\b", lower):
            return "CHECK_DEPARTMENT"
        if re.search(r"\b(how\s+to|procedure|document|attachment|meaning\s+of\s+status|status\s+mean)\b", lower):
            return "PROCEDURES_GUIDANCE"
        if re.search(r"\b(my\s+complaints|complaint\s+history|recent\s+complaints|last\s+week\s+complaint|all\s+my)\b", lower):
            return "COMPLAINT_HISTORY"
        if tracking_id or re.search(r"\b(status|track|cheppu|enti|where\s+is\s+my)\b", lower) or "స్థితి" in lower or "చెప్పండి" in lower:
            return "CHECK_STATUS"
        if re.search(r"\b(register|submit|file|report|complaint|issue|problem|ledu|avvatledu|avutundi|ekkuva|రావడం\s+లేదు)\b", lower) or "ఫిర్యాదు" in lower:
            return "REGISTER_COMPLAINT"
        return "PROCEDURES_GUIDANCE"

    if role_key in ("ELECTRICITY_OFFICER", "WATER_OFFICER", "OFFICER"):
        if re.search(r"\b(mark|resolve|close)\b", lower) and (tracking_id or ctx.get("last_tracking_id")):
            return "RESOLVE_COMPLAINT"
        if re.search(r"\b(update|set\s+status|in\s+progress|escalate|reassign)\b", lower) and (tracking_id or ctx.get("last_tracking_id")):
            return "UPDATE_STATUS"
        if re.search(r"\b(compare|comparison|month|months|quarter|historical|trend|recurring|highest|locality-wise|areas\s+with)\b", lower) or date_range is not None or "నెలల్లో" in lower:
            return "HISTORICAL_ANALYTICS"
        if overdue_only:
            return "OVERDUE_COMPLAINTS"
        if approaching_sla_only:
            return "APPROACHING_SLA"
        if priority == "CRITICAL" or re.search(r"\b(most\s+urgent|immediate\s+attention)\b", lower):
            return "CRITICAL_COMPLAINTS"
        if older_than_days is not None:
            return "OLD_UNRESOLVED"
        if subcategory_hint or status_filter or re.search(r"\b(assigned|pending|how\s+many|show|give\s+me)\b", lower) or "ఎన్ని" in lower:
            return "OFFICER_QUERY"
        return "OFFICER_QUERY"

    # ADMIN
    if report_type or "నివేదిక" in lower:
        return "GENERATE_REPORT"
    if re.search(r"\bofficer\s+workload\b|\bwhich\s+officers\b", lower):
        return "OFFICER_WORKLOAD"
    if re.search(r"\b(hotspot|areas\s+need\s+immediate|repeated\s+.*issues|localities\s+have\s+repeated)\b", lower):
        return "HOTSPOT_ANALYSIS"
    if re.search(r"\b(sla|compliance|overdue|violat)\b", lower):
        return "SLA_ANALYSIS"
    if re.search(r"\b(top\s+five|top\s+5|recurring\s+problems|recurring\s+complaint)\b", lower):
        return "TOP_PROBLEMS"
    if re.search(r"\b(compare|comparison|five\s+months|six\s+months|historical|previous\s+month|increasing|improved|seasonal|month\s+with\s+the\s+highest)\b", lower) or date_range is not None or "నెలల్లో" in lower:
        return "HISTORICAL_ANALYTICS"
    if re.search(r"\b(department|workload|comparison|awaiting\s+assignment)\b", lower):
        return "DEPARTMENT_WORKLOAD"
    if re.search(r"\b(overview|today|summary|total|critical)\b", lower):
        return "DISTRICT_OVERVIEW"
    return "DISTRICT_OVERVIEW"

