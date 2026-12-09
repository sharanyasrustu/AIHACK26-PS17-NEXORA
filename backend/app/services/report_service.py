"""Weekly automated administrative report builder with real-DB CSV and PDF export."""

from __future__ import annotations

import csv
import io
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.app.models.grievance import DuplicateLink, Grievance
from backend.app.schemas.report import TopProblemItem, WeeklyHotspotItem, WeeklyReportResponse
from backend.app.services.sla_service import ensure_utc, time_remaining_hours


def build_weekly_report(db: Session, *, days: int = 7) -> WeeklyReportResponse:
    """Aggregate real database grievances for the past `days` into a weekly report."""
    now = datetime.now(timezone.utc)
    period_start = now - timedelta(days=days)

    stmt = (
        select(Grievance)
        .options(joinedload(Grievance.department))
        .where(Grievance.created_at >= period_start)
        .order_by(Grievance.created_at.desc())
    )
    rows = db.scalars(stmt).all()

    total = len(rows)
    resolved_rows = [r for r in rows if r.status == "RESOLVED"]
    resolved_count = len(resolved_rows)
    resolution_rate = round((resolved_count / total) * 100.0, 1) if total else 0.0

    durations: list[float] = []
    sla_violations = 0
    critical_unresolved: list[str] = []
    dept_dist: Counter[str] = Counter()
    problem_counts: Counter[tuple[str, str]] = Counter()
    hotspot_groups: dict[tuple[str, str], list[Grievance]] = defaultdict(list)

    for g in rows:
        dept_name = g.department.name if g.department else "Unassigned"
        dept_dist[dept_name] += 1
        problem_counts[(dept_name, g.predicted_subcategory)] += 1
        hotspot_groups[(g.district, g.locality)].append(g)

        _, is_over = time_remaining_hours(g, now)
        if is_over:
            sla_violations += 1
        if g.priority == "CRITICAL" and g.status not in ("RESOLVED", "REJECTED"):
            critical_unresolved.append(g.tracking_id)
        if g.resolved_at is not None:
            c_at = ensure_utc(g.created_at)
            r_at = ensure_utc(g.resolved_at)
            if c_at and r_at:
                durations.append(max(0.0, (r_at - c_at).total_seconds() / 3600.0))

    avg_res = round(sum(durations) / len(durations), 2) if durations else None

    row_ids = {r.id for r in rows}
    dup_links = db.scalars(select(DuplicateLink)).all()
    duplicates_detected = len(
        {link.source_grievance_id for link in dup_links if link.source_grievance_id in row_ids}
    )

    top_problems = [
        TopProblemItem(department_name=dept, subcategory=sub, count=cnt)
        for (dept, sub), cnt in problem_counts.most_common(5)
    ]

    hotspots = sorted(
        [
            WeeklyHotspotItem(
                district=dist,
                locality=loc,
                count=len(items),
                critical_count=sum(1 for i in items if i.priority == "CRITICAL"),
            )
            for (dist, loc), items in hotspot_groups.items()
        ],
        key=lambda h: (h.count, h.critical_count),
        reverse=True,
    )[:5]

    recommendations: list[str] = []
    if critical_unresolved:
        recommendations.append(
            f"Prioritize immediate dispatch for {len(critical_unresolved)} unresolved CRITICAL grievance(s): "
            f"{', '.join(critical_unresolved[:5])}."
        )
    if sla_violations > 0:
        recommendations.append(
            f"Address {sla_violations} SLA-overdue grievance(s) and review officer workload balance."
        )
    if top_problems:
        lead = top_problems[0]
        recommendations.append(
            f"Conduct preventive inspection for top recurring issue: {lead.subcategory} ({lead.department_name}, {lead.count} cases)."
        )
    if duplicates_detected > 0:
        recommendations.append(
            f"Merge or batch-resolve {duplicates_detected} detected duplicate cluster report(s) to reduce field duplication."
        )
    if not recommendations:
        recommendations.append("Operations within SLA targets; continue routine monitoring.")

    return WeeklyReportResponse(
        generated_at=now,
        period_start=period_start,
        period_end=now,
        total_grievances=total,
        resolved_count=resolved_count,
        resolution_rate=resolution_rate,
        avg_resolution_hours=avg_res,
        sla_violations=sla_violations,
        duplicates_detected=duplicates_detected,
        department_distribution=dict(dept_dist),
        top_recurring_problems=top_problems,
        critical_unresolved_ids=critical_unresolved,
        emerging_hotspots=hotspots,
        recommendations=recommendations,
    )


def export_weekly_report_csv(report: WeeklyReportResponse) -> bytes:
    """Serialize weekly report summary and department breakdown as UTF-8 CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["VYORA AI Weekly Administrative Report"])
    writer.writerow(["Generated At (UTC)", report.generated_at.isoformat()])
    writer.writerow(["Period", f"{report.period_start.date()} to {report.period_end.date()}"])
    writer.writerow(["Total Grievances", report.total_grievances])
    writer.writerow(["Resolved Count", report.resolved_count])
    writer.writerow(["Resolution Rate (%)", report.resolution_rate])
    writer.writerow(["Avg Resolution Hours", report.avg_resolution_hours if report.avg_resolution_hours is not None else "N/A"])
    writer.writerow(["SLA Violations", report.sla_violations])
    writer.writerow(["Duplicates Detected", report.duplicates_detected])
    writer.writerow([])
    writer.writerow(["Department", "Grievance Count"])
    for dept, cnt in report.department_distribution.items():
        writer.writerow([dept, cnt])
    writer.writerow([])
    writer.writerow(["Top Recurring Department", "Subcategory", "Count"])
    for item in report.top_recurring_problems:
        writer.writerow([item.department_name, item.subcategory, item.count])
    writer.writerow([])
    writer.writerow(["Hotspot District", "Locality", "Total", "Critical"])
    for hs in report.emerging_hotspots:
        writer.writerow([hs.district, hs.locality, hs.count, hs.critical_count])
    writer.writerow([])
    writer.writerow(["Recommendations"])
    for rec in report.recommendations:
        writer.writerow([rec])
    return buf.getvalue().encode("utf-8")


def export_weekly_report_pdf(report: WeeklyReportResponse) -> bytes:
    """Render a clean PDF administrative report using ReportLab."""
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=letter)
    width, height = letter
    y = height - 50

    def draw_line(text: str, *, bold: bool = False, size: int = 10, gap: int = 16) -> None:
        nonlocal y
        if y < 60:
            pdf.showPage()
            y = height - 50
        pdf.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        pdf.drawString(48, y, text[:105])
        y -= gap

    draw_line("VYORA AI - Weekly Citizen Grievance Intelligence Report", bold=True, size=14, gap=22)
    draw_line(
        f"Period: {report.period_start.strftime('%Y-%m-%d')} to {report.period_end.strftime('%Y-%m-%d')} | Generated: {report.generated_at.strftime('%Y-%m-%d %H:%M UTC')}",
        size=9,
        gap=20,
    )
    draw_line("Executive Summary", bold=True, size=12, gap=18)
    draw_line(f"Total Grievances: {report.total_grievances}   |   Resolved: {report.resolved_count} ({report.resolution_rate}%)")
    draw_line(
        f"SLA Violations: {report.sla_violations}   |   Duplicates Detected: {report.duplicates_detected}   |   Avg Resolution (hrs): {report.avg_resolution_hours or 'N/A'}"
    )
    y -= 6

    draw_line("Department Distribution", bold=True, size=12, gap=18)
    for dept, cnt in report.department_distribution.items():
        draw_line(f"  - {dept}: {cnt}")
    y -= 6

    draw_line("Top Recurring Problems", bold=True, size=12, gap=18)
    for prob in report.top_recurring_problems:
        draw_line(f"  - {prob.subcategory} ({prob.department_name}): {prob.count}")
    y -= 6

    draw_line("Emerging Geographical Hotspots", bold=True, size=12, gap=18)
    for hs in report.emerging_hotspots:
        draw_line(f"  - {hs.locality}, {hs.district}: {hs.count} total ({hs.critical_count} critical)")
    y -= 6

    draw_line("Administrative Recommendations", bold=True, size=12, gap=18)
    for rec in report.recommendations:
        draw_line(f"  * {rec}")

    pdf.save()
    return buf.getvalue()

