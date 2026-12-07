from __future__ import annotations

import io
import uuid
from typing import Optional

from docx import Document as DocxDocument
from fastapi import HTTPException, status
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import Report, ReportShare, ReportSource, ResearchTask, TeamMember, User
from app.schemas.report import (
    ReportCreateRequest,
    ReportResponse,
    ReportShareRequest,
    ReportSourceResponse,
    ReportUpdateRequest,
)
from app.security.audit import record_audit_log
from app.security.sanitization import sanitize_text
from app.services.notification_service import create_notification


def to_report_response(report: Report) -> ReportResponse:
    return ReportResponse(
        id=report.id,
        user_id=report.user_id,
        organization_id=report.organization_id,
        team_id=report.team_id,
        research_task_id=report.research_task_id,
        title=report.title,
        executive_summary=report.executive_summary,
        research_question=report.research_question,
        methodology=report.methodology,
        key_findings_json=report.key_findings_json,
        analysis_text=report.analysis_text,
        verified_claims_json=report.verified_claims_json,
        limitations=report.limitations,
        conclusion=report.conclusion,
        status=report.status,
        quality_score=report.quality_score,
        reviewed_by=report.reviewed_by,
        review_notes=report.review_notes,
        created_at=report.created_at,
        updated_at=report.updated_at,
        sources=[
            ReportSourceResponse(
                id=s.id,
                report_id=s.report_id,
                source_type=s.source_type,
                document_id=s.document_id,
                title=s.title,
                url=s.url,
                page_or_section=s.page_or_section,
                excerpt=s.excerpt,
                relevance_score=s.relevance_score,
                publication_date=s.publication_date,
                verification_status=s.verification_status,
                created_at=s.created_at,
            )
            for s in report.sources
        ],
    )


def _user_can_access_report(db: Session, user: User, report: Report, require_edit: bool = False) -> bool:
    if report.organization_id != user.organization_id:
        return False
    if "administrator" in user.role_names:
        return True
    if report.user_id == user.id:
        return True
    if "team_manager" in user.role_names and not require_edit:
        return True

    user_team_ids = [
        r[0]
        for r in db.execute(
            select(TeamMember.team_id).where(TeamMember.user_id == user.id)
        ).all()
    ]
    for share in report.shares:
        if share.shared_with_user_id == user.id:
            if not require_edit or share.permission == "edit":
                return True
        if share.shared_with_team_id and share.shared_with_team_id in user_team_ids:
            if not require_edit or share.permission == "edit":
                return True
    return False


def create_report(db: Session, user: User, payload: ReportCreateRequest) -> Report:
    title = sanitize_text(payload.title, allow_newlines=False)
    exec_sum = sanitize_text(payload.executive_summary)
    question = sanitize_text(payload.research_question)
    methodology = sanitize_text(payload.methodology)
    analysis = sanitize_text(payload.analysis_text)
    limitations = sanitize_text(payload.limitations)
    conclusion = sanitize_text(payload.conclusion)
    findings = [sanitize_text(str(f)) for f in payload.key_findings]
    verified = payload.verified_claims
    sources_data = [s.model_dump() for s in payload.sources]

    if payload.research_task_id:
        task = db.execute(
            select(ResearchTask).where(
                ResearchTask.id == payload.research_task_id,
                ResearchTask.organization_id == user.organization_id,
            )
        ).scalar_one_or_none()
        if task:
            question = question or task.query
            if not exec_sum and task.result_summary:
                exec_sum = task.result_summary[:1200]
            if not verified and task.verification_summary_json:
                verified = task.verification_summary_json.get("claims", [])
            if not sources_data and task.citations_json:
                for cit in task.citations_json:
                    sources_data.append(
                        {
                            "source_type": cit.get("source_type", "document"),
                            "document_id": uuid.UUID(cit["document_id"]) if cit.get("document_id") else None,
                            "title": cit.get("title", "Cited Source"),
                            "url": cit.get("url"),
                            "page_or_section": cit.get("page_or_section"),
                            "excerpt": cit.get("excerpt", ""),
                            "relevance_score": float(cit.get("relevance_score", 0.0)),
                            "publication_date": cit.get("publication_date"),
                            "verification_status": cit.get("verification_status", "cited"),
                        }
                    )

    report = Report(
        user_id=user.id,
        organization_id=user.organization_id,
        team_id=payload.team_id,
        research_task_id=payload.research_task_id,
        title=title,
        executive_summary=exec_sum,
        research_question=question,
        methodology=methodology,
        key_findings_json=findings,
        analysis_text=analysis,
        verified_claims_json=verified,
        limitations=limitations,
        conclusion=conclusion,
        status="draft",
    )
    db.add(report)
    db.flush()

    for src in sources_data:
        db.add(ReportSource(report_id=report.id, **src))

    db.commit()
    loaded = db.execute(
        select(Report)
        .options(selectinload(Report.sources), selectinload(Report.shares))
        .where(Report.id == report.id)
    ).scalar_one()

    record_audit_log(
        db,
        action="report_created",
        resource_type="report",
        resource_id=str(report.id),
        user_id=user.id,
        organization_id=user.organization_id,
    )
    return loaded


def list_accessible_reports(db: Session, user: User) -> list[Report]:
    user_team_ids = [
        r[0]
        for r in db.execute(
            select(TeamMember.team_id).where(TeamMember.user_id == user.id)
        ).all()
    ]
    stmt = (
        select(Report)
        .options(selectinload(Report.sources), selectinload(Report.shares))
        .where(Report.organization_id == user.organization_id)
    )
    if "administrator" not in user.role_names and "team_manager" not in user.role_names:
        shared_report_ids_stmt = select(ReportShare.report_id).where(
            or_(
                ReportShare.shared_with_user_id == user.id,
                ReportShare.shared_with_team_id.in_(user_team_ids) if user_team_ids else False,
            )
        )
        stmt = stmt.where(or_(Report.user_id == user.id, Report.id.in_(shared_report_ids_stmt)))

    return list(db.execute(stmt.order_by(Report.updated_at.desc())).scalars().unique().all())


def get_report_for_user(
    db: Session, user: User, report_id: uuid.UUID, require_edit: bool = False
) -> Report:
    report = db.execute(
        select(Report)
        .options(selectinload(Report.sources), selectinload(Report.shares))
        .where(Report.id == report_id)
    ).scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found.")
    if not _user_can_access_report(db, user, report, require_edit=require_edit):
        raise HTTPException(status_code=403, detail="Access denied for this report.")
    return report


def export_report_pdf(report: Report) -> bytes:
    """Render an enterprise-formatted PDF document using ReportLab."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=LETTER, title=report.title)
    styles = getSampleStyleSheet()
    heading_style = ParagraphStyle(
        "EmeraldHeading",
        parent=styles["Heading2"],
        textColor=colors.HexColor("#14532D"),
        spaceBefore=12,
        spaceAfter=4,
    )
    title_style = ParagraphStyle(
        "EmeraldTitle",
        parent=styles["Title"],
        textColor=colors.HexColor("#14532D"),
    )
    body_style = styles["BodyText"]

    def esc(val: str) -> str:
        return (val or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>")

    story = [
        Paragraph(esc(report.title), title_style),
        Paragraph(
            f"Status: {report.status.upper()} | Quality Score: {report.quality_score:.1f}/100 | "
            f"Created: {report.created_at.strftime('%Y-%m-%d %H:%M UTC')}",
            styles["Normal"],
        ),
        Spacer(1, 14),
    ]

    sections = [
        ("Executive Summary", report.executive_summary),
        ("Research Question", report.research_question),
        ("Methodology", report.methodology),
        ("Analysis", report.analysis_text),
        ("Limitations", report.limitations),
        ("Conclusion", report.conclusion),
    ]
    for label, content in sections:
        if content:
            story.append(Paragraph(label, heading_style))
            story.append(Paragraph(esc(content), body_style))

    if report.key_findings_json:
        story.append(Paragraph("Key Findings", heading_style))
        for item in report.key_findings_json:
            story.append(Paragraph(f"• {esc(str(item))}", body_style))

    if report.verified_claims_json:
        story.append(Paragraph("Verified Claims", heading_style))
        for claim in report.verified_claims_json:
            if isinstance(claim, dict):
                story.append(
                    Paragraph(
                        f"• [{esc(str(claim.get('status', 'cited')).upper())}] {esc(str(claim.get('claim', '')))}",
                        body_style,
                    )
                )

    if report.sources:
        story.append(Paragraph("References & Sources", heading_style))
        for idx, src in enumerate(report.sources, start=1):
            loc = src.url or src.page_or_section or "Document excerpt"
            story.append(
                Paragraph(
                    f"[{idx}] {esc(src.title)} ({esc(loc)}) — Relevance {src.relevance_score:.2f}",
                    body_style,
                )
            )

    doc.build(story)
    return buffer.getvalue()


def export_report_docx(report: Report) -> bytes:
    """Render an enterprise-formatted DOCX document using python-docx."""
    doc = DocxDocument()
    doc.add_heading(report.title, level=0)
    doc.add_paragraph(
        f"Status: {report.status.upper()} | Quality Score: {report.quality_score:.1f}/100 | "
        f"Created: {report.created_at.strftime('%Y-%m-%d %H:%M UTC')}"
    )

    sections = [
        ("Executive Summary", report.executive_summary),
        ("Research Question", report.research_question),
        ("Methodology", report.methodology),
        ("Analysis", report.analysis_text),
        ("Limitations", report.limitations),
        ("Conclusion", report.conclusion),
    ]
    for label, content in sections:
        if content:
            doc.add_heading(label, level=1)
            doc.add_paragraph(content)

    if report.key_findings_json:
        doc.add_heading("Key Findings", level=1)
        for item in report.key_findings_json:
            doc.add_paragraph(str(item), style="List Bullet")

    if report.verified_claims_json:
        doc.add_heading("Verified Claims", level=1)
        for claim in report.verified_claims_json:
            if isinstance(claim, dict):
                doc.add_paragraph(
                    f"[{str(claim.get('status', 'cited')).upper()}] {claim.get('claim', '')}",
                    style="List Bullet",
                )

    if report.sources:
        doc.add_heading("References & Sources", level=1)
        for idx, src in enumerate(report.sources, start=1):
            loc = src.url or src.page_or_section or "Document excerpt"
            doc.add_paragraph(f"[{idx}] {src.title} ({loc}) — Relevance {src.relevance_score:.2f}")

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def share_report(
    db: Session, user: User, report_id: uuid.UUID, payload: ReportShareRequest
) -> dict:
    report = get_report_for_user(db, user, report_id, require_edit=True)
    if not payload.shared_with_user_id and not payload.shared_with_team_id:
        raise HTTPException(
            status_code=400,
            detail="Specify either shared_with_user_id or shared_with_team_id.",
        )

    if payload.shared_with_user_id:
        target_user = db.execute(
            select(User).where(
                User.id == payload.shared_with_user_id,
                User.organization_id == user.organization_id,
            )
        ).scalar_one_or_none()
        if not target_user:
            raise HTTPException(status_code=404, detail="Target user not found in your organization.")

    share = ReportShare(
        report_id=report.id,
        shared_with_user_id=payload.shared_with_user_id,
        shared_with_team_id=payload.shared_with_team_id,
        permission=payload.permission,
        shared_by=user.id,
    )
    db.add(share)
    db.commit()

    if payload.shared_with_user_id:
        create_notification(
            db,
            user_id=payload.shared_with_user_id,
            organization_id=user.organization_id,
            category="report_shared",
            title="Report Shared With You",
            message=f"{user.full_name} shared report '{report.title}' ({payload.permission} access).",
            severity="info",
            link="/reports",
        )
    return {"message": "Report shared successfully."}


def review_report(
    db: Session,
    reviewer: User,
    report_id: uuid.UUID,
    decision: str,
    review_notes: Optional[str],
    quality_score: Optional[float],
) -> Report:
    report = get_report_for_user(db, reviewer, report_id)
    report.status = decision
    report.reviewed_by = reviewer.id
    report.review_notes = sanitize_text(review_notes or "")
    if quality_score is not None:
        report.quality_score = quality_score
    db.commit()
    db.refresh(report)

    create_notification(
        db,
        user_id=report.user_id,
        organization_id=report.organization_id,
        category="report_reviewed",
        title=f"Report {decision.capitalize()}",
        message=f"Your report '{report.title}' was marked '{decision}' by {reviewer.full_name}.",
        severity="success" if decision == "approved" else "warning",
        link="/reports",
    )
    record_audit_log(
        db,
        action=f"report_{decision}",
        resource_type="report",
        resource_id=str(report.id),
        user_id=reviewer.id,
        organization_id=reviewer.organization_id,
    )
    return report
