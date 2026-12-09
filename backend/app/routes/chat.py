"""VYORA Intelligence Hub chat, session, and role-specific tool endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from backend.app.core.deps import get_current_user, get_current_user_optional, require_roles
from backend.app.database import get_db
from backend.app.models.chat import ChatActionLog, ChatMessage, ChatSession
from backend.app.models.department import Department
from backend.app.models.grievance import Grievance, GrievanceHistory
from backend.app.models.user import User
from backend.app.schemas.chat import (
    AdminChatReportRequest,
    ChatMessageItem,
    ChatMessageRequest,
    ChatProfileResponse,
    ChatSessionSummary,
    ChatTurnResponse,
    CitizenChatRegisterRequest,
    CitizenReopenRequest,
    OfficerChatStatusUpdateRequest,
)
from backend.app.schemas.grievance import GrievanceCreateRequest
from backend.app.services.analytics_service import (
    get_department_analytics,
    get_hotspots,
    get_overview_analytics,
)
from backend.app.services.chat.nlu_service import extract_date_range
from backend.app.services.chat.orchestrator import get_profile_response, process_chat_turn
from backend.app.services.chat.db_query_service import (
    build_monthly_historical_analytics,
    query_grievances_scoped,
)
from backend.app.services.chat.voice_service import get_stt_service
from backend.app.services.report_service import build_weekly_report
from backend.app.services.routing_service import create_and_route_grievance, serialize_grievance
from backend.app.services.sla_service import get_sla_overview

router = APIRouter(prefix="/api/chat", tags=["VYORA Intelligence Hub"])


@router.get("/profile", response_model=ChatProfileResponse)
def chat_profile(
    current_user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> ChatProfileResponse:
    """Return the role-specific assistant greeting, name, capabilities, and suggested queries."""
    return get_profile_response(db, current_user)


@router.post("/message", response_model=ChatTurnResponse)
def chat_message(
    payload: ChatMessageRequest,
    current_user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> ChatTurnResponse:
    """Process a conversational turn for the authenticated user's role (or Citizen guest)."""
    try:
        return process_chat_turn(db, req=payload, user=current_user)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post("/voice", response_model=ChatTurnResponse)
async def chat_voice(
    session_id: str | None = Form(default=None),
    preferred_language: str = Form(default="auto"),
    client_transcript: str | None = Form(default=None),
    audio: UploadFile | None = File(default=None),
    current_user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> ChatTurnResponse:
    """Transcribe voice input (or accept edited browser transcript) and execute chat turn."""
    audio_bytes = await audio.read() if audio is not None else b""
    filename = audio.filename if audio and audio.filename else "recording.webm"
    try:
        stt = get_stt_service().transcribe_bytes(
            db,
            audio_bytes=audio_bytes,
            filename=filename,
            user=current_user,
            client_transcript=client_transcript,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if not stt.transcription:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=stt.warning or "Could not transcribe voice input.",
        )

    lang_val = preferred_language if preferred_language in ("auto", "en", "te") else "auto"
    req = ChatMessageRequest(
        message=stt.transcription,
        session_id=session_id,
        preferred_language=lang_val,  # type: ignore[arg-type]
    )
    return process_chat_turn(db, req=req, user=current_user)


@router.get("/sessions", response_model=list[ChatSessionSummary])
def list_chat_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ChatSessionSummary]:
    """List the authenticated user's chat sessions."""
    sessions = db.scalars(
        select(ChatSession)
        .where(ChatSession.user_id == current_user.id)
        .order_by(ChatSession.updated_at.desc())
        .limit(20)
    ).all()
    summaries: list[ChatSessionSummary] = []
    for s in sessions:
        cnt = db.scalar(select(func.count(ChatMessage.id)).where(ChatMessage.session_id == s.id)) or 0
        summaries.append(
            ChatSessionSummary(
                session_id=s.id,
                role=s.role,
                assistant_name=s.assistant_name,
                created_at=s.created_at,
                updated_at=s.updated_at,
                message_count=cnt,
            )
        )
    return summaries


@router.get("/history", response_model=list[ChatMessageItem])
def get_chat_history(
    session_id: str = Query(...),
    current_user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> list[ChatMessageItem]:
    """Retrieve message history for a specific session owned by the caller."""
    sess = db.get(ChatSession, session_id)
    if sess is None:
        return []
    if sess.user_id is not None and (current_user is None or sess.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    msgs = db.scalars(
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.asc())
    ).all()
    return [
        ChatMessageItem(
            message_id=m.id,
            sender=m.sender,  # type: ignore[arg-type]
            message_text=m.message_text,
            detected_language=m.detected_language,
            intent=m.intent,
            structured_payload=m.structured_payload,
            created_at=m.created_at,
        )
        for m in msgs
    ]


@router.delete("/sessions/{session_id}")
def delete_chat_session(
    session_id: str,
    current_user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Delete a conversation session owned by the caller."""
    sess = db.get(ChatSession, session_id)
    if sess is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")
    if sess.user_id is not None and (current_user is None or sess.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    db.delete(sess)
    db.commit()
    return {"status": "deleted", "session_id": session_id}


# --- Citizen Tools ---


@router.post("/citizen/register-complaint", status_code=status.HTTP_201_CREATED)
def citizen_register_complaint(
    payload: CitizenChatRegisterRequest,
    current_user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    g = create_and_route_grievance(
        db,
        GrievanceCreateRequest(
            citizen_name=current_user.name if current_user else None,
            citizen_contact=current_user.email if current_user else None,
            district=payload.district,
            mandal=payload.mandal,
            locality=payload.locality,
            subject=payload.subject,
            description=payload.description,
            preferred_ack_language=payload.preferred_ack_language,
        ),
        citizen_user=current_user,
    )
    db.add(
        ChatActionLog(
            user_id=current_user.id if current_user else None,
            role="CITIZEN",
            action_type="REGISTER_COMPLAINT",
            target_record_id=g.tracking_id,
            action_status="EXECUTED",
            remarks="Registered via Citizen chat tool.",
        )
    )
    db.commit()
    loaded = db.scalar(
        select(Grievance)
        .options(
            joinedload(Grievance.department),
            joinedload(Grievance.assigned_officer),
            joinedload(Grievance.history),
        )
        .where(Grievance.id == g.id)
    )
    return serialize_grievance(db, loaded or g)


@router.get("/citizen/complaints")
def citizen_complaints(
    current_user: User = Depends(require_roles("CITIZEN")),
    db: Session = Depends(get_db),
):
    res = query_grievances_scoped(db, citizen_user_id=current_user.id, limit=50)
    return {"total": res["total"], "items": res["rows"]}


@router.get("/citizen/track/{tracking_id}")
def citizen_track(
    tracking_id: str,
    db: Session = Depends(get_db),
):
    g = db.scalar(
        select(Grievance)
        .options(
            joinedload(Grievance.department),
            joinedload(Grievance.assigned_officer),
            joinedload(Grievance.history),
        )
        .where(Grievance.tracking_id == tracking_id.strip().upper())
    )
    if g is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found.")
    return serialize_grievance(db, g)


@router.post("/citizen/reopen/{tracking_id}")
def citizen_reopen(
    tracking_id: str,
    payload: CitizenReopenRequest,
    current_user: User = Depends(require_roles("CITIZEN")),
    db: Session = Depends(get_db),
):
    g = db.scalar(select(Grievance).where(Grievance.tracking_id == tracking_id.strip().upper()))
    if g is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found.")
    if g.citizen_user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only reopen your own grievances.")
    if g.status != "RESOLVED":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only resolved grievances can be reopened.")

    prev = g.status
    g.status = "REOPENED"
    g.resolved_at = None
    db.add(
        GrievanceHistory(
            grievance_id=g.id,
            from_status=prev,
            to_status="REOPENED",
            actor_user_id=current_user.id,
            remarks=f"Reopened by citizen: {payload.reason}",
        )
    )
    db.add(
        ChatActionLog(
            user_id=current_user.id,
            role="CITIZEN",
            action_type="REOPEN_COMPLAINT",
            target_record_id=g.tracking_id,
            action_status="EXECUTED",
            remarks=payload.reason,
        )
    )
    db.commit()
    return {"tracking_id": g.tracking_id, "status": g.status}


# --- Officer Tools ---


@router.get("/officer/assigned")
def officer_assigned(
    current_user: User = Depends(require_roles("OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
):
    res = query_grievances_scoped(
        db,
        department_id=current_user.department_id if current_user.role == "OFFICER" else None,
        limit=50,
    )
    return {"total": res["total"], "pending": res["pending_count"], "items": res["rows"]}


@router.get("/officer/critical")
def officer_critical(
    current_user: User = Depends(require_roles("OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
):
    res = query_grievances_scoped(
        db,
        department_id=current_user.department_id if current_user.role == "OFFICER" else None,
        priority="CRITICAL",
        limit=50,
    )
    return {"total": res["total"], "items": res["rows"]}


@router.get("/officer/overdue")
def officer_overdue(
    current_user: User = Depends(require_roles("OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
):
    res = query_grievances_scoped(
        db,
        department_id=current_user.department_id if current_user.role == "OFFICER" else None,
        overdue_only=True,
        limit=50,
    )
    return {"total": res["total"], "items": res["rows"]}


@router.get("/officer/historical")
def officer_historical(
    period: str = Query(default="last 5 months"),
    locality: str | None = None,
    current_user: User = Depends(require_roles("OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
):
    window = extract_date_range(period.lower())
    res = query_grievances_scoped(
        db,
        department_id=current_user.department_id if current_user.role == "OFFICER" else None,
        location_filter=locality,
        date_range=window,
        limit=50,
    )
    hist = build_monthly_historical_analytics(res["raw_records"], date_range=window)
    return {**hist, "items": res["rows"]}


@router.post("/officer/update-status")
def officer_update_status(
    payload: OfficerChatStatusUpdateRequest,
    current_user: User = Depends(require_roles("OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
):
    g = db.scalar(select(Grievance).where(Grievance.tracking_id == payload.tracking_id.strip().upper()))
    if g is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found.")
    if (
        current_user.role == "OFFICER"
        and current_user.department_id is not None
        and g.assigned_department_id != current_user.department_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Officers may only update complaints in their assigned department.",
        )

    prev = g.status
    g.status = payload.status
    if payload.status == "RESOLVED":
        g.resolved_at = datetime.now(timezone.utc)
    db.add(
        GrievanceHistory(
            grievance_id=g.id,
            from_status=prev,
            to_status=payload.status,
            actor_user_id=current_user.id,
            remarks=payload.remarks,
        )
    )
    db.add(
        ChatActionLog(
            user_id=current_user.id,
            role=current_user.role,
            action_type="UPDATE_STATUS",
            target_record_id=g.tracking_id,
            action_status="EXECUTED",
            remarks=payload.remarks,
        )
    )
    db.commit()
    return {"tracking_id": g.tracking_id, "previous_status": prev, "status": g.status}


# --- Administrator Tools ---


@router.get("/admin/overview")
def admin_overview(
    _: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    return get_overview_analytics(db)


@router.get("/admin/department-analytics")
def admin_department_analytics(
    _: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    return get_department_analytics(db)


@router.get("/admin/historical")
def admin_historical(
    period: str = Query(default="last 5 months"),
    department_code: str | None = None,
    _: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    dept_id = None
    if department_code:
        dept = db.scalar(select(Department).where(Department.code == department_code.upper()))
        dept_id = dept.id if dept else None
    window = extract_date_range(period.lower())
    res = query_grievances_scoped(db, department_id=dept_id, date_range=window, limit=50)
    hist = build_monthly_historical_analytics(res["raw_records"], date_range=window)
    return {**hist, "items": res["rows"]}


@router.get("/admin/sla-analysis")
def admin_sla_analysis(
    _: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    return {
        "overview": get_sla_overview(db),
        "departments": get_department_analytics(db),
    }


@router.get("/admin/hotspots")
def admin_hotspots(
    _: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    return get_hotspots(db)


@router.post("/admin/generate-report")
def admin_generate_report(
    payload: AdminChatReportRequest,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    days_map = {"daily": 1, "weekly": 7, "monthly": 30, "quarterly": 90, "five_month": 150}
    days = days_map.get(payload.report_type, 7)
    report = build_weekly_report(db, days=days)
    db.add(
        ChatActionLog(
            user_id=current_user.id,
            role="ADMIN",
            action_type="GENERATE_REPORT",
            target_record_id=payload.report_type,
            action_status="EXECUTED",
            remarks=f"Generated {payload.report_type} report.",
        )
    )
    db.commit()
    return report

