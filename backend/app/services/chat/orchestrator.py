"""Role-aware conversational orchestrator with automatic per-turn language matching."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.app.models.chat import ChatActionLog, ChatMessage, ChatSession
from backend.app.models.department import Department
from backend.app.models.grievance import Grievance, GrievanceHistory
from backend.app.models.user import User
from backend.app.schemas.chat import (
    ChatConfirmationPayload,
    ChatMessageItem,
    ChatMessageRequest,
    ChatProfileResponse,
    ChatStructuredPayload,
    ChatTurnResponse,
)
from backend.app.schemas.grievance import GrievanceCreateRequest
from backend.app.services.acknowledgement_service import generate_acknowledgements
from backend.app.services.ai_pipeline import run_ai_pipeline
from backend.app.services.analytics_service import (
    get_department_analytics,
    get_hotspots,
    get_overview_analytics,
)
from backend.app.services.chat.db_query_service import (
    build_monthly_historical_analytics,
    query_grievances_scoped,
    query_officer_workload,
)
from backend.app.services.chat.nlu_service import ParsedTurn, parse_user_message
from backend.app.services.chat.response_localizer import (
    localize_admin_overview,
    localize_citizen_delay,
    localize_citizen_history,
    localize_citizen_reg_ask_location,
    localize_citizen_reg_done,
    localize_citizen_status,
    localize_clarification,
    localize_historical_summary,
    localize_officer_query,
    resolve_reply_language,
)
from backend.app.services.chat.role_config import AssistantProfile, resolve_assistant_profile
from backend.app.services.language_service import build_single_language_tts_segments
from backend.app.services.report_service import build_weekly_report
from backend.app.services.routing_service import create_and_route_grievance
from backend.app.services.sla_service import get_sla_overview, time_remaining_hours

STATUS_GLOSSARY = (
    "SUBMITTED -> Registered | AI_ANALYSIS / PENDING_VERIFICATION -> Routed or awaiting manual verification | "
    "ASSIGNED -> Assigned to department officer | IN_PROGRESS -> Field work underway | "
    "ESCALATED -> SLA deadline exceeded | RESOLVED -> Rectified and closed | REOPENED -> Reopened on citizen request."
)


def get_profile_response(db: Session, user: User | None) -> ChatProfileResponse:
    profile = resolve_assistant_profile(db, user)
    return ChatProfileResponse(
        assistant_name=profile.assistant_name,
        assistant_role=profile.role_key,
        greeting=profile.greeting,
        suggested_queries=profile.suggested_queries,
        capabilities=profile.capabilities,
    )


def _get_or_create_session(
    db: Session,
    *,
    session_id: str | None,
    user: User | None,
    profile: AssistantProfile,
) -> ChatSession:
    if session_id:
        sess = db.get(ChatSession, session_id)
        if sess is not None:
            if user is not None and sess.user_id is not None and sess.user_id != user.id:
                raise PermissionError("You do not have access to this chat session.")
            if sess.role == profile.role_key:
                return sess

    sess = ChatSession(
        user_id=user.id if user else None,
        role=profile.role_key,
        assistant_name=profile.assistant_name,
        context_json={},
    )
    db.add(sess)
    db.flush()
    return sess


def _log_action(
    db: Session,
    *,
    user: User | None,
    role_key: str,
    action_type: str,
    target_record_id: str | None,
    action_status: str,
    remarks: str,
) -> None:
    db.add(
        ChatActionLog(
            user_id=user.id if user else None,
            role=role_key,
            action_type=action_type,
            target_record_id=target_record_id,
            action_status=action_status,
            remarks=remarks,
        )
    )


def _to_message_item(msg: ChatMessage) -> ChatMessageItem:
    return ChatMessageItem(
        message_id=msg.id,
        sender=msg.sender,  # type: ignore[arg-type]
        message_text=msg.message_text,
        detected_language=msg.detected_language,
        intent=msg.intent,
        structured_payload=msg.structured_payload,
        created_at=msg.created_at,
    )


def process_chat_turn(
    db: Session,
    *,
    req: ChatMessageRequest,
    user: User | None,
) -> ChatTurnResponse:
    """Process one user text/voice turn with per-turn language detection and same-language reply."""
    profile = resolve_assistant_profile(db, user)
    session = _get_or_create_session(db, session_id=req.session_id, user=user, profile=profile)
    ctx: dict[str, Any] = dict(session.context_json or {})

    parsed = parse_user_message(req.message, role_key=profile.role_key, context=ctx)
    if req.confirm_action is True and ctx.get("pending_action"):
        parsed.intent = "CONFIRM_ACTION"
    elif req.confirm_action is False and ctx.get("pending_action"):
        parsed.intent = "CANCEL_ACTION"

    # Always prioritize the latest user message's detected language
    reply_lang = resolve_reply_language(
        detected_response_lang=parsed.language.response_language,
        preferred_language=req.preferred_language,
    )
    if not parsed.language.needs_clarification:
        ctx["last_detected_language"] = reply_lang

    user_msg = ChatMessage(
        session_id=session.id,
        sender="user",
        message_text=req.message.strip(),
        detected_language=parsed.language.detected_language,
        intent=parsed.intent,
        structured_payload=None,
    )
    db.add(user_msg)
    db.flush()

    if parsed.prompt_injection_detected or parsed.intent == "SECURITY_BLOCKED":
        _log_action(
            db,
            user=user,
            role_key=profile.role_key,
            action_type="SECURITY_GUARD",
            target_record_id=None,
            action_status="DENIED",
            remarks="Blocked prompt injection or unauthorized PII/SQL request.",
        )
        reply_text = (
            "రోల్ అనుమతులను దాటి వ్యక్తిగత సమాచారం ఇవ్వడం సాధ్యం కాదు."
            if reply_lang == "te"
            else "I cannot bypass role permissions, expose personal citizen details, or execute raw database commands."
        )
        payload = ChatStructuredPayload(answer_summary="Security policy enforced.")
    elif parsed.language.needs_clarification and parsed.intent not in ("CONFIRM_ACTION", "CANCEL_ACTION"):
        reply_text = localize_clarification(parsed.language.detected_language)
        payload = ChatStructuredPayload(answer_summary="Language or speech clarification requested.")
    elif parsed.intent == "CONFIRM_ACTION" and ctx.get("pending_action"):
        reply_text, payload = _execute_pending_action(
            db, user=user, profile=profile, ctx=ctx, reply_lang=reply_lang
        )
    elif parsed.intent == "CANCEL_ACTION" and ctx.get("pending_action"):
        pending = ctx.pop("pending_action")
        _log_action(
            db,
            user=user,
            role_key=profile.role_key,
            action_type=pending.get("action_type", "ACTION"),
            target_record_id=pending.get("target_id"),
            action_status="CANCELLED",
            remarks="User cancelled pending confirmation.",
        )
        reply_text = (
            "చర్య రద్దు చేయబడింది. డేటాబేస్‌లో ఎలాంటి మార్పులు చేయలేదు."
            if reply_lang == "te"
            else "Action cancelled. No database changes were made."
        )
        payload = ChatStructuredPayload(answer_summary="Action cancelled.")
    elif profile.role_key == "CITIZEN":
        reply_text, payload = _handle_citizen_turn(
            db, user=user, profile=profile, parsed=parsed, ctx=ctx, req=req, reply_lang=reply_lang
        )
    elif profile.role_key in ("ELECTRICITY_OFFICER", "WATER_OFFICER", "OFFICER"):
        reply_text, payload = _handle_officer_turn(
            db, user=user, profile=profile, parsed=parsed, ctx=ctx, reply_lang=reply_lang
        )
    else:
        reply_text, payload = _handle_admin_turn(
            db, user=user, profile=profile, parsed=parsed, ctx=ctx, reply_lang=reply_lang
        )

    payload.response_language = reply_lang
    payload.language_confidence = parsed.language.confidence
    payload.tts_segments = build_single_language_tts_segments(reply_text, reply_lang)

    session.context_json = ctx
    session.updated_at = datetime.now(timezone.utc)

    assistant_msg = ChatMessage(
        session_id=session.id,
        sender="assistant",
        message_text=reply_text,
        detected_language=reply_lang,
        intent=parsed.intent,
        structured_payload=payload.model_dump(exclude_none=True),
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(user_msg)
    db.refresh(assistant_msg)

    return ChatTurnResponse(
        session_id=session.id,
        assistant_name=profile.assistant_name,
        assistant_role=profile.role_key,
        greeting=profile.greeting,
        suggested_queries=profile.suggested_queries,
        user_message=_to_message_item(user_msg),
        assistant_message=_to_message_item(assistant_msg),
    )


def _execute_pending_action(
    db: Session,
    *,
    user: User | None,
    profile: AssistantProfile,
    ctx: dict[str, Any],
    reply_lang: str,
) -> tuple[str, ChatStructuredPayload]:
    pending = ctx.pop("pending_action")
    action_type = pending.get("action_type")

    if action_type == "REGISTER_COMPLAINT":
        draft = pending["draft"]
        ack_lang = "te" if reply_lang in ("te", "te-en") else draft.get("preferred_ack_language", "en")
        req_payload = GrievanceCreateRequest(
            citizen_name=user.name if user else None,
            citizen_contact=user.email if user else None,
            district=draft["district"],
            mandal=draft["mandal"],
            locality=draft["locality"],
            subject=draft["subject"],
            description=draft["description"],
            preferred_ack_language=ack_lang,
        )
        g = create_and_route_grievance(db, req_payload, citizen_user=user)
        ctx["last_tracking_id"] = g.tracking_id
        _log_action(
            db,
            user=user,
            role_key=profile.role_key,
            action_type="REGISTER_COMPLAINT",
            target_record_id=g.tracking_id,
            action_status="EXECUTED",
            remarks=f"Created via {profile.assistant_name}.",
        )
        dept_name = g.department.name if g.department else "Concerned Department"
        reply = localize_citizen_reg_done(
            reply_lang,
            tracking_id=g.tracking_id,
            dept_name=dept_name,
            subcategory=g.predicted_subcategory,
            priority=g.priority,
            ack_text=g.acknowledgement_text,
        )
        return reply, ChatStructuredPayload(
            answer_summary=f"Registered {g.tracking_id}",
            department=dept_name,
            summary_cards=[
                {"label": "Tracking ID", "value": g.tracking_id},
                {"label": "Department", "value": dept_name},
                {"label": "Priority", "value": g.priority},
                {"label": "Confidence", "value": f"{round(g.classification_confidence * 100, 1)}%"},
            ],
            xai_notes=g.routing_explanation,
        )

    if action_type == "REOPEN_COMPLAINT":
        tid = pending["target_id"]
        reason = pending["reason"]
        g = db.scalar(select(Grievance).where(Grievance.tracking_id == tid))
        if g is None or (user is not None and g.citizen_user_id != user.id):
            msg = (
                "యాజమాన్య నిర్ధారణ లేనందున ఫిర్యాదును తిరిగి తెరవడం సాధ్యం కాలేదు."
                if reply_lang == "te"
                else "Unable to reopen this grievance due to ownership verification."
            )
            return msg, ChatStructuredPayload()
        prev = g.status
        g.status = "REOPENED"
        g.resolved_at = None
        db.add(
            GrievanceHistory(
                grievance_id=g.id,
                from_status=prev,
                to_status="REOPENED",
                actor_user_id=user.id if user else None,
                remarks=f"Reopened by citizen via VYORA Citizen Companion: {reason}",
            )
        )
        _log_action(
            db,
            user=user,
            role_key=profile.role_key,
            action_type="REOPEN_COMPLAINT",
            target_record_id=tid,
            action_status="EXECUTED",
            remarks=reason,
        )
        reply = (
            f"ఫిర్యాదు {tid} తిరిగి తెరవబడింది మరియు సంబంధిత శాఖకు పంపబడింది."
            if reply_lang == "te"
            else f"Grievance {tid} has been reopened and routed back for department follow-up."
        )
        return reply, ChatStructuredPayload(
            answer_summary=f"{tid} marked REOPENED",
            summary_cards=[
                {"label": "Tracking ID", "value": tid},
                {"label": "Status", "value": "REOPENED"},
            ],
        )

    if action_type in ("RESOLVE_COMPLAINT", "UPDATE_STATUS"):
        tid = pending["target_id"]
        new_status = pending["status"]
        remarks = pending["remarks"]
        g = db.scalar(select(Grievance).where(Grievance.tracking_id == tid))
        if g is None:
            return f"Grievance {tid} was not found.", ChatStructuredPayload()
        if (
            profile.scoped_department_id is not None
            and g.assigned_department_id != profile.scoped_department_id
        ):
            _log_action(
                db,
                user=user,
                role_key=profile.role_key,
                action_type=action_type,
                target_record_id=tid,
                action_status="DENIED",
                remarks="Cross-department modification attempt blocked.",
            )
            return "Access denied: you cannot modify complaints outside your authorized department.", ChatStructuredPayload()

        prev = g.status
        g.status = new_status
        if new_status == "RESOLVED":
            g.resolved_at = datetime.now(timezone.utc)
        elif new_status == "REOPENED":
            g.resolved_at = None

        db.add(
            GrievanceHistory(
                grievance_id=g.id,
                from_status=prev,
                to_status=new_status,
                actor_user_id=user.id if user else None,
                remarks=remarks,
            )
        )
        _log_action(
            db,
            user=user,
            role_key=profile.role_key,
            action_type=action_type,
            target_record_id=tid,
            action_status="EXECUTED",
            remarks=remarks,
        )
        reply = (
            f"నిర్ధారించబడింది: ఫిర్యాదు {tid} స్థితి {new_status} గా నవీకరించబడింది."
            if reply_lang == "te"
            else f"Confirmed: Grievance {tid} has been updated from {prev} to {new_status} and recorded in the audit log."
        )
        return reply, ChatStructuredPayload(
            answer_summary=f"{tid} updated to {new_status}",
            summary_cards=[
                {"label": "Tracking ID", "value": tid},
                {"label": "New Status", "value": new_status},
                {"label": "Remarks", "value": remarks},
            ],
        )

    return "No valid pending action found.", ChatStructuredPayload()


def _extract_location_from_draft_text(text: str) -> dict[str, str]:
    extracted: dict[str, str] = {}
    dist_match = re.search(
        r"\b(hyderabad|kurnool|vijayawada|warangal|guntur|tirupati|visakhapatnam|rangareddy|medchal|karimnagar|nizamabad)\b",
        text,
        re.IGNORECASE,
    )
    if dist_match:
        extracted["district"] = dist_match.group(1).title()

    parts = [p.strip() for p in text.split(",") if p.strip()]
    if len(parts) >= 3 and "district" not in extracted:
        extracted["district"] = parts[0]
        extracted["mandal"] = parts[1]
        extracted["locality"] = parts[2]
    elif len(parts) == 2 and "district" in extracted:
        extracted["mandal"] = parts[0] if extracted["district"].lower() not in parts[0].lower() else parts[1]
        extracted["locality"] = parts[1]
    return extracted


def _handle_citizen_turn(
    db: Session,
    *,
    user: User | None,
    profile: AssistantProfile,
    parsed: ParsedTurn,
    ctx: dict[str, Any],
    req: ChatMessageRequest,
    reply_lang: str,
) -> tuple[str, ChatStructuredPayload]:
    if parsed.intent == "REGISTER_COMPLAINT":
        draft = dict(ctx.get("registration_draft") or {})
        if not draft.get("description"):
            desc = parsed.original_text.strip()
            if desc.lower() in ("register a complaint", "submit complaint", "new complaint"):
                ctx["registration_draft"] = {"awaiting_description": True}
                msg = (
                    "దయచేసి మీ సమస్యను మరియు మీ District, Mandal, Locality వివరాలను చెప్పండి."
                    if reply_lang == "te"
                    else "Please describe your issue along with your District, Mandal, and Locality."
                )
                return msg, ChatStructuredPayload()
            draft["description"] = desc
            draft["subject"] = desc[:90] + ("..." if len(desc) > 90 else "")
        elif draft.get("awaiting_description"):
            draft["description"] = parsed.original_text.strip()
            draft["subject"] = parsed.original_text.strip()[:90]
            draft.pop("awaiting_description", None)

        loc_bits = _extract_location_from_draft_text(parsed.original_text)
        if parsed.location_filter and "district" not in draft:
            draft["district"] = parsed.location_filter
        draft.update({k: v for k, v in loc_bits.items() if v and k not in draft})

        if ctx.get("registration_draft") and not all(k in draft for k in ("district", "mandal", "locality")):
            words = [w.strip() for w in re.split(r"[,;/]+", parsed.original_text) if w.strip()]
            if len(words) >= 3:
                draft["district"], draft["mandal"], draft["locality"] = words[0], words[1], words[2]
            elif len(words) == 2 and "district" in draft:
                draft["mandal"], draft["locality"] = words[0], words[1]
            elif len(words) == 1 and "district" in draft and "mandal" not in draft:
                draft["mandal"] = words[0]
                draft["locality"] = words[0]

        draft["preferred_ack_language"] = "te" if reply_lang in ("te", "te-en") else "en"

        ai = run_ai_pipeline(
            db,
            subject=draft.get("subject", ""),
            text=draft["description"],
            district=draft.get("district", ""),
            locality=draft.get("locality", ""),
        )

        if not all(k in draft for k in ("district", "mandal", "locality")):
            ctx["registration_draft"] = draft
            msg = localize_citizen_reg_ask_location(
                reply_lang,
                detected_tag=parsed.language.detected_language,
                dept_name=ai.classification.department_name,
                subcategory=ai.classification.subcategory,
                priority=ai.urgency.priority,
            )
            return msg, ChatStructuredPayload(
                department=ai.classification.department_name,
                summary_cards=[
                    {"label": "Predicted Dept", "value": ai.classification.department_name},
                    {"label": "Subcategory", "value": ai.classification.subcategory},
                    {"label": "Priority", "value": ai.urgency.priority},
                    {"label": "Similar Cases", "value": len(ai.duplicates)},
                ],
                xai_notes=ai.classification.explanation,
            )

        ctx.pop("registration_draft", None)
        ctx["pending_action"] = {
            "action_type": "REGISTER_COMPLAINT",
            "draft": draft,
        }
        if reply_lang == "te":
            preview_text = (
                f"మీ ఫిర్యాదు వివరాలు సిద్ధంగా ఉన్నాయి:\n"
                f"- శాఖ: {ai.classification.department_name} ({ai.classification.subcategory})\n"
                f"- ప్రాధాన్యత: {ai.urgency.priority}\n"
                f"- ప్రాంతం: {draft['locality']}, {draft['mandal']}, {draft['district']}\n\n"
                f"దయచేసి నమోదు చేయడానికి నిర్ధారించండి."
            )
        else:
            dup_note = (
                f" Note: {len(ai.duplicates)} similar existing complaint(s) were detected nearby; yours will still be registered."
                if ai.duplicates
                else ""
            )
            preview_text = (
                f"Here is your complaint preview:\n"
                f"- **Department**: {ai.classification.department_name} ({ai.classification.subcategory})\n"
                f"- **Priority**: {ai.urgency.priority} (Score {ai.urgency.urgency_score}/100)\n"
                f"- **Location**: {draft['locality']}, {draft['mandal']}, {draft['district']}.{dup_note}\n\n"
                f"Please confirm to submit this grievance."
            )

        return preview_text, ChatStructuredPayload(
            department=ai.classification.department_name,
            summary_cards=[
                {"label": "Department", "value": ai.classification.department_name},
                {"label": "Priority", "value": ai.urgency.priority},
                {"label": "Confidence", "value": f"{round(ai.classification.confidence * 100, 1)}%"},
                {"label": "Similar Cases", "value": len(ai.duplicates)},
            ],
            xai_notes=ai.classification.explanation,
            pending_confirmation=ChatConfirmationPayload(
                action_type="REGISTER_COMPLAINT",
                title="Confirm Grievance Submission",
                summary=f"Submit complaint to {ai.classification.department_name} ({draft['locality']}, {draft['district']})",
                details=draft,
            ),
        )

    if parsed.intent == "REOPEN_COMPLAINT":
        if user is None:
            msg = (
                "దయచేసి ఫిర్యాదును తిరిగి తెరవడానికి ముందు మీ Citizen ఖాతాలో సైన్ ఇన్ చేయండి."
                if reply_lang == "te"
                else "Identity verification required: please sign in to your Citizen account before requesting a complaint reopen."
            )
            return msg, ChatStructuredPayload()
        if ctx.get("pending_reopen"):
            pending_tid = ctx.pop("pending_reopen")
            reason = parsed.original_text.strip()
            ctx["pending_action"] = {
                "action_type": "REOPEN_COMPLAINT",
                "target_id": pending_tid,
                "reason": reason,
            }
            msg = (
                f"ఫిర్యాదు {pending_tid} ను \"{reason}\" కారణంతో తిరిగి తెరవడానికి నిర్ధారిస్తున్నారా?"
                if reply_lang == "te"
                else f"Confirm reopening grievance {pending_tid} with reason: \"{reason}\"?"
            )
            return msg, ChatStructuredPayload(
                pending_confirmation=ChatConfirmationPayload(
                    action_type="REOPEN_COMPLAINT",
                    title=f"Confirm Reopen ({pending_tid})",
                    summary=f"Reason: {reason}",
                    target_id=pending_tid,
                )
            )

        tid = parsed.tracking_id or ctx.get("last_tracking_id")
        if not tid:
            latest = db.scalar(
                select(Grievance)
                .where(Grievance.citizen_user_id == user.id)
                .order_by(Grievance.created_at.desc())
            )
            tid = latest.tracking_id if latest else None
        if not tid:
            return "Please share the tracking ID (e.g., VY-2026-00001) of the resolved complaint you wish to reopen.", ChatStructuredPayload()

        g = db.scalar(select(Grievance).where(Grievance.tracking_id == tid))
        if g is None or g.citizen_user_id != user.id:
            return "I could only find grievances registered under your own verified citizen account for reopening.", ChatStructuredPayload()
        if g.status != "RESOLVED":
            return f"Grievance {tid} is currently '{g.status}', so it does not require reopening.", ChatStructuredPayload()

        ctx["pending_reopen"] = tid
        msg = (
            f"మీ ఫిర్యాదు {tid} ప్రస్తుతం పరిష్కరించబడినట్లు గుర్తించబడింది. తిరిగి తెరవడానికి దయచేసి కారణం చెప్పండి."
            if reply_lang == "te"
            else f"Your complaint {tid} is currently marked as Resolved. I can initiate a reopening request. Please provide the reason."
        )
        return msg, ChatStructuredPayload()

    if parsed.intent == "COMPLAINT_HISTORY":
        if user is None:
            msg = (
                "మీ గోప్యత కోసం, మీ వ్యక్తిగత ఫిర్యాదుల చరిత్రను చూడటానికి సైన్ ఇన్ చేయండి లేదా VY-2026-00001 వంటి ID ఇవ్వండి."
                if reply_lang == "te"
                else "To protect your privacy, please sign in to view your personal complaint history (or provide a specific tracking ID like VY-2026-00001)."
            )
            return msg, ChatStructuredPayload()
        res = query_grievances_scoped(db, citizen_user_id=user.id, date_range=parsed.date_range, limit=15)
        if res["total"] == 0:
            msg = (
                "అడిగిన వ్యవధిలో మీ ఖాతాలో ఫిర్యాదులు ఏవీ లేవు."
                if reply_lang == "te"
                else "No complaints were found under your account for the requested period."
            )
            return msg, ChatStructuredPayload(total_count=0)
        latest = res["raw_records"][0]
        ctx["last_tracking_id"] = latest.tracking_id
        msg = localize_citizen_history(
            reply_lang,
            total=res["total"],
            latest_tid=latest.tracking_id,
            latest_subject=latest.subject,
            latest_status=latest.status,
        )
        return msg, ChatStructuredPayload(
            total_count=res["total"],
            date_range_applied={"label": parsed.date_range.label} if parsed.date_range else None,
            summary_cards=[
                {"label": "Your Total", "value": res["total"]},
                {"label": "Pending", "value": res["pending_count"]},
                {"label": "Resolved", "value": res["resolved_count"]},
            ],
            table_rows=res["rows"],
        )

    if parsed.intent in ("CHECK_STATUS", "DELAY_REASON", "CHECK_DEPARTMENT", "ACKNOWLEDGEMENT_REQUEST"):
        g: Grievance | None = None
        if parsed.tracking_id:
            g = db.scalar(
                select(Grievance)
                .options(joinedload(Grievance.department))
                .where(Grievance.tracking_id == parsed.tracking_id)
            )
            if g is None:
                return f"No grievance found with tracking ID {parsed.tracking_id}.", ChatStructuredPayload()
        elif user is not None:
            g = db.scalar(
                select(Grievance)
                .options(joinedload(Grievance.department))
                .where(Grievance.citizen_user_id == user.id)
                .order_by(Grievance.created_at.desc())
            )
        if g is None:
            msg = (
                "దయచేసి మీ ఫిర్యాదు ID (ఉదా: VY-2026-00001) చెప్పండి లేదా సైన్ ఇన్ చేయండి."
                if reply_lang == "te"
                else "Please provide your grievance tracking ID (for example `VY-2026-00001`), or sign in so I can check your latest complaint."
            )
            return msg, ChatStructuredPayload()

        ctx["last_tracking_id"] = g.tracking_id
        dept_name = g.department.name if g.department else "Concerned Department"
        rem, is_over = time_remaining_hours(g)
        sla_text = g.sla_deadline.strftime("%d %B %Y %H:%M UTC") if g.sla_deadline else "Not set"

        if parsed.intent == "ACKNOWLEDGEMENT_REQUEST":
            lang_pref = parsed.requested_ack_lang or ("te" if reply_lang in ("te", "te-en") else "en")
            selected, _, _ = generate_acknowledgements(g.tracking_id, dept_name, lang_pref)
            return selected, ChatStructuredPayload(
                summary_cards=[
                    {"label": "Tracking ID", "value": g.tracking_id},
                    {"label": "Department", "value": dept_name},
                ]
            )

        if parsed.intent == "DELAY_REASON":
            msg = localize_citizen_delay(
                reply_lang,
                tracking_id=g.tracking_id,
                status=g.status,
                dept_name=dept_name,
                sla_text=sla_text,
                is_over=is_over,
                rem_hours=rem,
                manual_verif=g.manual_verification_required,
            )
            return msg, ChatStructuredPayload(xai_notes=g.routing_explanation)

        msg = localize_citizen_status(
            reply_lang,
            tracking_id=g.tracking_id,
            status=g.status,
            dept_name=dept_name,
            subcategory=g.predicted_subcategory,
            sla_text=sla_text,
        )
        return msg, ChatStructuredPayload(
            total_count=1,
            department=dept_name,
            summary_cards=[
                {"label": "Tracking ID", "value": g.tracking_id},
                {"label": "Status", "value": g.status},
                {"label": "Priority", "value": g.priority},
                {"label": "SLA Deadline", "value": sla_text},
            ],
            xai_notes=g.routing_explanation,
        )

    if parsed.intent == "PROCEDURES_GUIDANCE":
        if reply_lang == "te":
            msg = "ఫిర్యాదు నమోదు చేయడానికి మీ సమస్యను తెలుగు, ఇంగ్లీష్ లేదా తంగ్లీష్‌లో చెప్పి జిల్లా, మండలం, ప్రాంతం వివరాలు ఇవ్వండి."
        else:
            msg = (
                f"To register a grievance, simply describe the problem (in English, Telugu, or Tanglish) along with your District, Mandal, and Locality. "
                f"You can also attach supporting photos/PDFs (up to 5 MB) on the Submit Grievance page.\n\n**Status Meanings**: {STATUS_GLOSSARY}"
            )
        return msg, ChatStructuredPayload()

    if reply_lang == "te":
        return (
            "నమస్కారం! నేను మీ VYORA Citizen Companion. మీరు తెలుగు లేదా ఇంగ్లీష్‌లో ఫిర్యాదు నమోదు చేయవచ్చు లేదా స్థితిని తెలుసుకోవచ్చు.",
            ChatStructuredPayload(),
        )
    return profile.greeting, ChatStructuredPayload()


def _handle_officer_turn(
    db: Session,
    *,
    user: User | None,
    profile: AssistantProfile,
    parsed: ParsedTurn,
    ctx: dict[str, Any],
    reply_lang: str,
) -> tuple[str, ChatStructuredPayload]:
    dept_id = profile.scoped_department_id
    dept_code = profile.scoped_department_code

    if parsed.department_code and dept_code and parsed.department_code != dept_code:
        _log_action(
            db,
            user=user,
            role_key=profile.role_key,
            action_type="CROSS_DEPARTMENT_QUERY",
            target_record_id=None,
            action_status="DENIED",
            remarks=f"Requested {parsed.department_code} from {dept_code} officer scope.",
        )
        msg = (
            f"యాక్సెస్ పరిమితి: {profile.assistant_name} కేవలం {dept_code} శాఖ ఫిర్యాదులను మాత్రమే చూపిస్తుంది."
            if reply_lang == "te"
            else f"Access boundary: {profile.assistant_name} only accesses {dept_code} department records. I cannot retrieve {parsed.department_code} complaints."
        )
        return msg, ChatStructuredPayload()

    if parsed.intent == "GREETING_OR_HELP":
        if reply_lang == "te":
            return f"స్వాగతం! నేను {profile.assistant_name}. మీ శాఖకు సంబంధించిన ఫిర్యాదులు, పెండింగ్ మరియు చారిత్రక వివరాలను అడగండి.", ChatStructuredPayload()
        return profile.greeting, ChatStructuredPayload()

    if parsed.intent in ("RESOLVE_COMPLAINT", "UPDATE_STATUS"):
        if ctx.get("pending_status_remarks"):
            info = ctx.pop("pending_status_remarks")
            remarks = parsed.original_text.strip()
            ctx["pending_action"] = {
                "action_type": info["action_type"],
                "target_id": info["target_id"],
                "status": info["status"],
                "remarks": remarks,
            }
            msg = (
                f"ఫిర్యాదు {info['target_id']} ను {info['status']} గా \"{remarks}\" వ్యాఖ్యలతో నవీకరించడానికి నిర్ధారిస్తున్నారా?"
                if reply_lang == "te"
                else f"Confirm updating complaint {info['target_id']} to **{info['status']}** with remarks: \"{remarks}\"?"
            )
            return msg, ChatStructuredPayload(
                pending_confirmation=ChatConfirmationPayload(
                    action_type=info["action_type"],
                    title=f"Confirm {info['status']} ({info['target_id']})",
                    summary=f"Remarks: {remarks}",
                    target_id=info["target_id"],
                )
            )

        tid = parsed.tracking_id or ctx.get("last_tracking_id")
        if not tid:
            msg = (
                "నవీకరించడానికి ఫిర్యాదు ID (ఉదా: VY-2026-00001) చెప్పండి."
                if reply_lang == "te"
                else "Please specify the complaint tracking ID (e.g., VY-2026-00001) to update."
            )
            return msg, ChatStructuredPayload()

        g = db.scalar(select(Grievance).where(Grievance.tracking_id == tid))
        if g is None:
            return f"Grievance {tid} was not found.", ChatStructuredPayload()
        if dept_id is not None and g.assigned_department_id != dept_id:
            return f"Access denied: {tid} does not belong to your department.", ChatStructuredPayload()

        target_status = "RESOLVED" if parsed.intent == "RESOLVE_COMPLAINT" else "IN_PROGRESS"
        if "escalat" in parsed.original_text.lower():
            target_status = "ESCALATED"

        ctx["pending_status_remarks"] = {
            "action_type": parsed.intent,
            "target_id": tid,
            "status": target_status,
        }
        msg = (
            f"ఫిర్యాదు {tid} ను {target_status} గా గుర్తించే ముందు దయచేసి పరిష్కార వివరాలు (remarks) చెప్పండి."
            if reply_lang == "te"
            else f"Please provide the inspection or resolution remarks for {tid} before marking it {target_status}."
        )
        return msg, ChatStructuredPayload()

    if parsed.intent == "HISTORICAL_ANALYTICS":
        res = query_grievances_scoped(
            db,
            department_id=dept_id,
            subcategory_hint=parsed.subcategory_hint,
            location_filter=parsed.location_filter,
            date_range=parsed.date_range,
            limit=50,
        )
        hist = build_monthly_historical_analytics(res["raw_records"], date_range=parsed.date_range)
        ctx["last_department_code"] = dept_code
        ctx["last_location"] = parsed.location_filter

        summary = localize_historical_summary(
            reply_lang,
            scope_label=dept_code or "Department",
            date_label=hist["date_range"]["label"],
            total=hist["total"],
            pending=res["pending_count"],
            resolved=res["resolved_count"],
            overdue=res["overdue_count"],
        )
        if hist["total"] == 0:
            return summary, ChatStructuredPayload(
                total_count=0,
                date_range_applied=hist["date_range"],
                data_limitation_note=hist["data_limitation_note"],
            )

        return summary, ChatStructuredPayload(
            total_count=hist["total"],
            department=dept_code,
            date_range_applied=hist["date_range"],
            summary_cards=[
                {"label": "Total Matching", "value": hist["total"]},
                {"label": "Pending", "value": res["pending_count"]},
                {"label": "Resolved", "value": res["resolved_count"]},
                {"label": "Overdue", "value": res["overdue_count"]},
            ],
            status_distribution=res["status_distribution"],
            priority_distribution=res["priority_distribution"],
            chart_type="bar",
            chart_title=f"Monthly {dept_code or 'Department'} Trend ({hist['date_range']['label']})",
            chart_data=hist["monthly_series"],
            table_rows=res["rows"][:10],
            data_limitation_note=hist["data_limitation_note"],
        )

    assigned_only = "assigned to me" in parsed.original_text.lower() or "my assigned" in parsed.original_text.lower()
    priority = "CRITICAL" if parsed.intent == "CRITICAL_COMPLAINTS" else parsed.priority
    overdue_only = parsed.intent == "OVERDUE_COMPLAINTS" or parsed.overdue_only
    approaching = parsed.intent == "APPROACHING_SLA" or parsed.approaching_sla_only

    res = query_grievances_scoped(
        db,
        department_id=dept_id,
        assigned_officer_id=user.id if (assigned_only and user) else None,
        priority=priority,
        status_filter=parsed.status_filter,
        overdue_only=overdue_only,
        approaching_sla_only=approaching,
        older_than_days=parsed.older_than_days,
        subcategory_hint=parsed.subcategory_hint,
        location_filter=parsed.location_filter,
        date_range=parsed.date_range,
        limit=20,
    )
    ctx["last_department_code"] = dept_code
    ctx["last_location"] = parsed.location_filter
    if res["rows"]:
        ctx["last_tracking_id"] = res["rows"][0]["tracking_id"]

    top_loc = res["top_localities"][0]["locality"] if res["top_localities"] else "N/A"
    summary = localize_officer_query(
        reply_lang,
        total=res["total"],
        dept_label=dept_code or "Department",
        pending=res["pending_count"],
        critical=res["critical_count"],
        overdue=res["overdue_count"],
        top_loc=top_loc,
    )
    if res["total"] == 0:
        return summary, ChatStructuredPayload(total_count=0, department=dept_code)

    return summary, ChatStructuredPayload(
        total_count=res["total"],
        department=dept_code,
        summary_cards=[
            {"label": "Total", "value": res["total"]},
            {"label": "Pending", "value": res["pending_count"]},
            {"label": "Critical", "value": res["critical_count"]},
            {"label": "Overdue", "value": res["overdue_count"]},
        ],
        status_distribution=res["status_distribution"],
        priority_distribution=res["priority_distribution"],
        table_rows=res["rows"],
    )


def _handle_admin_turn(
    db: Session,
    *,
    user: User | None,
    profile: AssistantProfile,
    parsed: ParsedTurn,
    ctx: dict[str, Any],
    reply_lang: str,
) -> tuple[str, ChatStructuredPayload]:
    if parsed.intent == "GREETING_OR_HELP":
        if reply_lang == "te":
            return "స్వాగతం! నేను VYORA District Intelligence. జిల్లా స్థాయి ఫిర్యాదులు, SLA మరియు నివేదికల గురించి అడగండి.", ChatStructuredPayload()
        return profile.greeting, ChatStructuredPayload()

    if parsed.intent == "GENERATE_REPORT":
        days_map = {"daily": 1, "weekly": 7, "monthly": 30, "quarterly": 90, "five_month": 150}
        days = days_map.get(parsed.report_type or "weekly", 7)
        report = build_weekly_report(db, days=days)
        _log_action(
            db,
            user=user,
            role_key=profile.role_key,
            action_type="GENERATE_REPORT",
            target_record_id=parsed.report_type,
            action_status="EXECUTED",
            remarks=f"Generated {parsed.report_type} report ({days} days).",
        )
        msg = (
            f"లైవ్ {parsed.report_type or 'weekly'} జిల్లా నివేదిక సిద్ధంగా ఉంది: మొత్తం {report.total_grievances} ఫిర్యాదులు, "
            f"{report.resolution_rate}% పరిష్కారం, {report.sla_violations} SLA ఉల్లంఘనలు."
            if reply_lang == "te"
            else (
                f"Generated live **{parsed.report_type or 'weekly'}** district report ({report.total_grievances} grievances, "
                f"{report.resolution_rate}% resolved, {report.sla_violations} SLA violations)."
            )
        )
        return msg, ChatStructuredPayload(
            total_count=report.total_grievances,
            summary_cards=[
                {"label": "Total Grievances", "value": report.total_grievances},
                {"label": "Resolution Rate", "value": f"{report.resolution_rate}%"},
                {"label": "SLA Violations", "value": report.sla_violations},
                {"label": "Duplicates", "value": report.duplicates_detected},
            ],
            chart_type="bar",
            chart_title="Department Distribution",
            chart_data=[{"name": k[:16], "total": v} for k, v in report.department_distribution.items()],
            recommendations=report.recommendations,
            report_downloads=[
                {"label": "Download PDF Report", "url": f"/api/reports/export?format=pdf&days={days}", "format": "pdf"},
                {"label": "Download CSV Report", "url": f"/api/reports/export?format=csv&days={days}", "format": "csv"},
            ],
        )

    if parsed.intent == "OFFICER_WORKLOAD":
        rows = query_officer_workload(db)
        lead = rows[0] if rows else None
        msg = (
            f"ప్రస్తుతం {len(rows)} మంది శాఖాధికారులు ఉన్నారు."
            + (f" అత్యధిక పెండింగ్ పనిభారం: {lead['officer_name']} ({lead['pending']} పెండింగ్)." if lead else "")
            if reply_lang == "te"
            else (
                f"Active department officers: {len(rows)}. "
                + (f"Highest pending workload: {lead['officer_name']} ({lead['department']}, {lead['pending']} pending)." if lead else "")
            )
        )
        return msg, ChatStructuredPayload(
            total_count=len(rows),
            table_rows=rows,
            chart_type="bar",
            chart_title="Officer Pending & Resolved Workload",
            chart_data=[
                {"name": r["officer_name"].split()[0], "pending": r["pending"], "resolved": r["resolved"]}
                for r in rows
            ],
        )

    if parsed.intent == "HOTSPOT_ANALYSIS":
        spots = get_hotspots(db)
        msg = (
            f"జిల్లాలో {len(spots)} క్రియాశీల ప్రాంతాల క్లస్టర్లు గుర్తించబడ్డాయి."
            if reply_lang == "te"
            else f"Identified {len(spots)} active locality clusters across the district."
        )
        return msg, ChatStructuredPayload(
            total_count=len(spots),
            table_rows=[s.model_dump() for s in spots[:12]],
            chart_type="bar",
            chart_title="Top Locality Hotspots",
            chart_data=[{"name": s.locality[:14], "total": s.count, "critical": s.critical_count} for s in spots[:6]],
        )

    if parsed.intent == "SLA_ANALYSIS":
        sla = get_sla_overview(db)
        res = query_grievances_scoped(db, overdue_only=True, limit=15)
        dept_stats = get_department_analytics(db)
        worst_dept = max(dept_stats, key=lambda d: d.overdue) if dept_stats else None
        recs = []
        if worst_dept and worst_dept.overdue > 0:
            recs.append(f"Measured fact: {worst_dept.department_name} currently has the highest overdue count ({worst_dept.overdue}).")
        msg = (
            f"జిల్లా SLA సమ్మతి రేటు {sla.compliance_rate}% ({sla.overdue} గడువు దాటినవి, {sla.approaching_deadline} గడువుకు దగ్గరగా ఉన్నవి)."
            if reply_lang == "te"
            else f"District SLA compliance is **{sla.compliance_rate}%** ({sla.overdue} overdue, {sla.approaching_deadline} approaching deadline, {sla.escalated} escalated)."
        )
        return msg, ChatStructuredPayload(
            total_count=sla.overdue,
            summary_cards=[
                {"label": "SLA Compliance", "value": f"{sla.compliance_rate}%"},
                {"label": "Overdue", "value": sla.overdue},
                {"label": "Approaching", "value": sla.approaching_deadline},
                {"label": "Escalated", "value": sla.escalated},
            ],
            table_rows=res["rows"],
            recommendations=recs,
        )

    if parsed.intent == "TOP_PROBLEMS":
        report = build_weekly_report(db, days=150)
        msg = (
            f"నమోదైన రికార్డులలో అత్యధికంగా పునరావృతమవుతున్న {len(report.top_recurring_problems)} సమస్యలు:"
            if reply_lang == "te"
            else f"Top {len(report.top_recurring_problems)} recurring complaint categories across recorded history:"
        )
        return msg, ChatStructuredPayload(
            total_count=len(report.top_recurring_problems),
            table_rows=[p.model_dump() for p in report.top_recurring_problems],
            recommendations=report.recommendations,
        )

    if parsed.intent == "DEPARTMENT_WORKLOAD":
        dept_stats = get_department_analytics(db)
        busiest = max(dept_stats, key=lambda d: d.total - d.resolved) if dept_stats else None
        msg = (
            f"{len(dept_stats)} శాఖల పనితీరు పోలిక."
            + (f" అత్యధిక పెండింగ్: {busiest.department_name} ({busiest.total - busiest.resolved})." if busiest else "")
            if reply_lang == "te"
            else (
                f"Department comparison across {len(dept_stats)} civic departments."
                + (f" Highest open workload: {busiest.department_name} ({busiest.total - busiest.resolved} open)." if busiest else "")
            )
        )
        return msg, ChatStructuredPayload(
            total_count=len(dept_stats),
            table_rows=[d.model_dump() for d in dept_stats],
            chart_type="bar",
            chart_title="Department Total vs Resolved vs Overdue",
            chart_data=[
                {"name": d.department_code, "total": d.total, "resolved": d.resolved, "overdue": d.overdue}
                for d in dept_stats
            ],
        )

    if parsed.intent == "HISTORICAL_ANALYTICS":
        dept_id = None
        if parsed.department_code:
            dept = db.scalar(select(Department).where(Department.code == parsed.department_code))
            dept_id = dept.id if dept else None
        res = query_grievances_scoped(
            db,
            department_id=dept_id,
            location_filter=parsed.location_filter,
            date_range=parsed.date_range,
            limit=30,
        )
        hist = build_monthly_historical_analytics(res["raw_records"], date_range=parsed.date_range)
        recs: list[str] = []
        if hist["mom_change_pct"] is not None:
            recs.append(f"Measured change: Complaints changed by {hist['mom_change_pct']}% in the latest month compared with the prior month.")
        if hist["peak_month"]:
            recs.append(f"Peak month in window: {hist['peak_month']['month']} ({hist['peak_month']['total']} grievances).")
        summary = localize_historical_summary(
            reply_lang,
            scope_label=parsed.department_code or "District",
            date_label=hist["date_range"]["label"],
            total=hist["total"],
            pending=res["pending_count"],
            resolved=res["resolved_count"],
            overdue=res["overdue_count"],
        )
        return summary, ChatStructuredPayload(
            total_count=hist["total"],
            department=parsed.department_code,
            date_range_applied=hist["date_range"],
            summary_cards=[
                {"label": "Window Total", "value": hist["total"]},
                {"label": "Pending", "value": res["pending_count"]},
                {"label": "Resolved", "value": res["resolved_count"]},
                {"label": "Trend", "value": hist["trend_direction"]},
            ],
            chart_type="line",
            chart_title=f"Monthly Grievance Volume ({hist['date_range']['label']})",
            chart_data=hist["monthly_series"],
            table_rows=res["rows"][:10],
            recommendations=recs,
            data_limitation_note=hist["data_limitation_note"],
        )

    ov = get_overview_analytics(db)
    res = query_grievances_scoped(
        db,
        priority=parsed.priority,
        status_filter=parsed.status_filter,
        overdue_only=parsed.overdue_only,
        location_filter=parsed.location_filter,
        date_range=parsed.date_range,
        limit=15,
    )
    summary = localize_admin_overview(
        reply_lang,
        total=ov.total_grievances,
        resolved=ov.resolved,
        critical=ov.critical_count,
        overdue=ov.overdue_count,
        compliance_rate=ov.sla_compliance_rate,
    )
    return summary, ChatStructuredPayload(
        total_count=ov.total_grievances,
        summary_cards=[
            {"label": "Total", "value": ov.total_grievances},
            {"label": "Resolved", "value": ov.resolved},
            {"label": "Critical", "value": ov.critical_count},
            {"label": "SLA Compliance", "value": f"{ov.sla_compliance_rate}%"},
        ],
        status_distribution=res["status_distribution"],
        priority_distribution=res["priority_distribution"],
        table_rows=res["rows"][:10],
    )
