"""Strict single-language response generator: Telugu for te/te-en/te-translit, English for en."""

from __future__ import annotations

STATUS_TE: dict[str, str] = {
    "SUBMITTED": "నమోదు చేయబడింది",
    "AI_ANALYSIS": "AI విశ్లేషణలో ఉంది",
    "PENDING_VERIFICATION": "పరిశీలన కోసం పెండింగ్‌లో ఉంది",
    "ASSIGNED": "అధికారికి కేటాయించబడింది",
    "IN_PROGRESS": "పురోగతిలో ఉంది",
    "REASSIGNED": "మరో శాఖకు బదిలీ చేయబడింది",
    "ESCALATED": "ఎస్కలేట్ చేయబడింది",
    "RESOLVED": "పరిష్కరించబడింది",
    "REOPENED": "తిరిగి తెరవబడింది",
    "REJECTED": "తిరస్కరించబడింది",
}

DEPT_TE: dict[str, str] = {
    "Water Supply and Sanitation": "నీటి సరఫరా మరియు పారిశుద్ధ్య శాఖ",
    "Electricity Department": "విద్యుత్ శాఖ",
    "Roads and Public Infrastructure": "రోడ్లు మరియు ప్రజా మౌలిక సదుపాయాల శాఖ",
    "Public Health Department": "ప్రజా ఆరోగ్య శాఖ",
    "Municipal Corporation": "మున్సిపల్ కార్పొరేషన్",
    "Police and Public Safety": "పోలీసు మరియు ప్రజా భద్రత శాఖ",
    "Revenue Department": "రెవెన్యూ శాఖ",
    "Education Department": "విద్యా శాఖ",
    "Transportation Department": "రవాణా శాఖ",
    "Environment and Waste Management": "పర్యావరణ మరియు వ్యర్థ నిర్వహణ శాఖ",
    "WATER": "నీటి సరఫరా శాఖ",
    "ELECTRICITY": "విద్యుత్ శాఖ",
    "ROADS": "రోడ్ల శాఖ",
    "HEALTH": "ఆరోగ్య శాఖ",
    "MUNICIPAL": "మున్సిపల్ శాఖ",
    "POLICE": "పోలీసు శాఖ",
    "REVENUE": "రెవెన్యూ శాఖ",
    "EDUCATION": "విద్యా శాఖ",
    "TRANSPORT": "రవాణా శాఖ",
    "ENVIRONMENT": "పర్యావరణ శాఖ",
}


def _dept_te(name: str) -> str:
    return DEPT_TE.get(name, name)


def resolve_reply_language(
    *,
    detected_response_lang: str,
    preferred_language: str = "auto",
) -> str:
    """Return 'te' for Telugu / Telugu-English mixed / transliterated Telugu, or 'en' for English."""
    if preferred_language in ("en", "te"):
        return preferred_language
    if detected_response_lang in ("te", "te-en", "te-translit"):
        return "te"
    return "en"


def localize_clarification(detected_lang: str) -> str:
    if detected_lang == "unclear":
        return (
            "Your speech or message was unclear. Could you please repeat it clearly or type it? "
            "(మీ మాట స్పష్టంగా వినిపించలేదు, దయచేసి మళ్లీ చెప్పండి లేదా టైప్ చేయండి.)"
        )
    return (
        "I am not fully sure which language you prefer for this input. "
        "Please let me know whether you would like me to respond in English or Telugu "
        "(మీకు ఇంగ్లీష్ లేదా తెలుగులో సమాధానం కావాలా దయచేసి చెప్పండి)."
    )


def localize_citizen_status(
    lang: str,
    *,
    tracking_id: str,
    status: str,
    dept_name: str,
    subcategory: str,
    sla_text: str,
) -> str:
    st_clean = status.replace("_", " ")
    if lang == "te":
        st_te = STATUS_TE.get(status, st_clean)
        return (
            f"మీ ఫిర్యాదు {tracking_id} ప్రస్తుతం {st_te} స్థితిలో ఉంది. "
            f"ఇది {_dept_te(dept_name)} కు కేటాయించబడింది. "
            f"SLA గడువు: {sla_text}."
        )
    return (
        f"Your grievance {tracking_id} is currently {st_clean}. "
        f"It has been assigned to the {dept_name} ({subcategory}). "
        f"The recorded SLA deadline is {sla_text}."
    )


def localize_citizen_delay(
    lang: str,
    *,
    tracking_id: str,
    status: str,
    dept_name: str,
    sla_text: str,
    is_over: bool,
    rem_hours: float | None,
    manual_verif: bool,
) -> str:
    st_clean = status.replace("_", " ")
    if lang == "te":
        base = (
            f"మీ ఫిర్యాదు {tracking_id} ({_dept_te(dept_name)}) ప్రస్తుతం {STATUS_TE.get(status, st_clean)} స్థితిలో ఉంది. "
        )
        if is_over:
            base += f"SLA గడువు ({sla_text}) {abs(rem_hours or 0)} గంటల క్రితం ముగిసింది కాబట్టి ఆలస్యం కారణంగా ఎస్కలేట్ చేయబడింది."
        else:
            base += f"ఇంకా SLA గడువు లోపే ఉంది ({rem_hours} గంటలు మిగిలి ఉన్నాయి, గడువు: {sla_text})."
        if manual_verif:
            base += " తక్కువ AI నమ్మకం కారణంగా మాన్యువల్ పరిశీలనలో ఉంది."
        return base

    delay_note = (
        f"SLA deadline ({sla_text}) has passed by {abs(rem_hours or 0)} hours and the ticket is flagged for escalation."
        if is_over
        else f"It is still within the configured SLA window ({rem_hours} hours remaining until {sla_text})."
    )
    if manual_verif:
        delay_note += " It was placed in manual verification due to low initial classification confidence."
    return f"Grievance {tracking_id} is currently {st_clean} with {dept_name}. {delay_note}"


def localize_citizen_history(
    lang: str,
    *,
    total: int,
    latest_tid: str,
    latest_subject: str,
    latest_status: str,
) -> str:
    st_clean = latest_status.replace("_", " ")
    if lang == "te":
        return (
            f"మీ ఖాతాలో {total} ఫిర్యాదులు నమోదై ఉన్నాయి. తాజా ఫిర్యాదు {latest_tid} "
            f"— స్థితి: {STATUS_TE.get(latest_status, st_clean)}."
        )
    return (
        f"I found {total} complaint(s) under your account. Your most recent is {latest_tid} "
        f"({latest_subject}) — status: {st_clean}."
    )


def localize_citizen_reg_ask_location(
    lang: str,
    *,
    detected_tag: str,
    dept_name: str,
    subcategory: str,
    priority: str,
) -> str:
    if lang == "te":
        return (
            f"మీ ఫిర్యాదును {_dept_te(dept_name)} కోసం గుర్తించాము (ప్రాధాన్యత: {priority}). "
            "దయచేసి మీ జిల్లా, మండలం, ప్రాంతం వివరాలను (ఉదా: Hyderabad, Serilingampally, Madhapur) తెలియజేయండి."
        )
    return (
        f"I understood your complaint ({detected_tag}) for **{dept_name}** "
        f"({subcategory}, Priority: **{priority}**). "
        f"Please enter your **District, Mandal, Locality** (comma-separated, e.g., `Hyderabad, Serilingampally, Madhapur`) to preview and submit."
    )


def localize_citizen_reg_done(
    lang: str,
    *,
    tracking_id: str,
    dept_name: str,
    subcategory: str,
    priority: str,
    ack_text: str,
) -> str:
    if lang == "te":
        return (
            f"మీ ఫిర్యాదు విజయవంతంగా నమోదు చేయబడింది! ఫిర్యాదు సంఖ్య: {tracking_id}. "
            f"{_dept_te(dept_name)} కు {priority} ప్రాధాన్యతతో పంపబడింది.\n\n{ack_text}"
        )
    return (
        f"Your grievance has been registered! Tracking ID: {tracking_id}. "
        f"Routed to {dept_name} ({subcategory}) with {priority} priority.\n\n"
        f"Acknowledgement: {ack_text}"
    )


def localize_officer_query(
    lang: str,
    *,
    total: int,
    dept_label: str,
    pending: int,
    critical: int,
    overdue: int,
    top_loc: str,
) -> str:
    if total == 0:
        if lang == "te":
            return f"అడిగిన వివరాలకు సరిపోయే {_dept_te(dept_label)} ఫిర్యాదులు ఏవీ లేవు."
        return f"No matching {dept_label} complaints found for the requested filters."

    if lang == "te":
        return (
            f"{_dept_te(dept_label)} లో మొత్తం {total} ఫిర్యాదులు ఉన్నాయి "
            f"(పెండింగ్: {pending}, అత్యవసరం: {critical}, గడువు దాటినవి: {overdue}). "
            f"ఎక్కువ ఫిర్యాదులు ఉన్న ప్రాంతం: {top_loc}."
        )
    return (
        f"Found **{total}** matching {dept_label} complaint(s) "
        f"(Pending: {pending}, Critical: {critical}, Overdue: {overdue}). "
        f"Highest concentration: {top_loc}."
    )


def localize_historical_summary(
    lang: str,
    *,
    scope_label: str,
    date_label: str,
    total: int,
    pending: int,
    resolved: int,
    overdue: int,
) -> str:
    if total == 0:
        if lang == "te":
            return f"{date_label} వ్యవధిలో {_dept_te(scope_label)} ఫిర్యాదులు ఏవీ నమోదు కాలేదు."
        return f"No matching {scope_label} complaints were found for {date_label}."

    if lang == "te":
        return (
            f"ఈ వ్యవధిలో {_dept_te(scope_label)} కు సంబంధించి మొత్తం {total} ఫిర్యాదులు నమోదయ్యాయి "
            f"(పెండింగ్: {pending}, పరిష్కరించబడినవి: {resolved}, గడువు దాటినవి: {overdue})."
        )
    return (
        f"Found {total} matching {scope_label} complaint(s) for **{date_label}** "
        f"(Pending: {pending}, Resolved: {resolved}, Overdue: {overdue})."
    )


def localize_admin_overview(
    lang: str,
    *,
    total: int,
    resolved: int,
    critical: int,
    overdue: int,
    compliance_rate: float,
) -> str:
    if lang == "te":
        return (
            f"జిల్లా సమగ్ర నివేదిక: మొత్తం {total} ఫిర్యాదులు ఉన్నాయి "
            f"(పరిష్కరించబడినవి: {resolved}, అత్యవసరం: {critical}, గడువు దాటినవి: {overdue}, "
            f"SLA సమ్మతి రేటు: {compliance_rate}%)."
        )
    return (
        f"District Overview: **{total}** total grievances ({resolved} resolved, "
        f"{critical} critical, {overdue} overdue, SLA compliance {compliance_rate}%)."
    )
