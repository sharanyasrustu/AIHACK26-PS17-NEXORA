"""Weekly administrative reports and PDF/CSV export routes."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from backend.app.core.deps import require_roles
from backend.app.database import get_db
from backend.app.models.user import User
from backend.app.schemas.report import WeeklyReportResponse
from backend.app.services.report_service import (
    build_weekly_report,
    export_weekly_report_csv,
    export_weekly_report_pdf,
)

router = APIRouter(prefix="/api/reports", tags=["Reports"])


@router.get("/weekly", response_model=WeeklyReportResponse)
def weekly_report(
    days: int = Query(default=7, ge=1, le=90),
    _: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> WeeklyReportResponse:
    """Generate a real-time weekly administrative report from database records."""
    return build_weekly_report(db, days=days)


@router.get("/export")
def export_report(
    format: Literal["csv", "pdf"] = "csv",
    days: int = Query(default=7, ge=1, le=90),
    _: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> Response:
    """Export the weekly report as CSV or PDF."""
    report = build_weekly_report(db, days=days)
    if format == "pdf":
        content = export_weekly_report_pdf(report)
        return Response(
            content=content,
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="vyora_weekly_report.pdf"'},
        )
    content = export_weekly_report_csv(report)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="vyora_weekly_report.csv"'},
    )

