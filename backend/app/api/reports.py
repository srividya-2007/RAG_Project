from __future__ import annotations

import io
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.auth.dependencies import require_permissions
from app.database.session import get_db
from app.models import User
from app.schemas.report import (
    ReportCreateRequest,
    ReportResponse,
    ReportReviewRequest,
    ReportShareRequest,
    ReportUpdateRequest,
)
from app.security.audit import record_audit_log
from app.security.sanitization import sanitize_filename, sanitize_text
from app.services.report_service import (
    create_report,
    export_report_docx,
    export_report_pdf,
    get_report_for_user,
    list_accessible_reports,
    review_report,
    share_report,
    to_report_response,
)

router = APIRouter(prefix="/reports", tags=["Reports & Exports"])


@router.post("", response_model=ReportResponse, status_code=status.HTTP_201_CREATED)
def create_new_report(
    payload: ReportCreateRequest,
    current_user: User = Depends(require_permissions("reports:create")),
    db: Session = Depends(get_db),
) -> ReportResponse:
    report = create_report(db, current_user, payload)
    return to_report_response(report)


@router.get("", response_model=list[ReportResponse])
def get_reports(
    current_user: User = Depends(require_permissions("reports:create")),
    db: Session = Depends(get_db),
) -> list[ReportResponse]:
    reports = list_accessible_reports(db, current_user)
    return [to_report_response(r) for r in reports]


@router.get("/{report_id}", response_model=ReportResponse)
def get_single_report(
    report_id: uuid.UUID,
    current_user: User = Depends(require_permissions("reports:create")),
    db: Session = Depends(get_db),
) -> ReportResponse:
    report = get_report_for_user(db, current_user, report_id)
    return to_report_response(report)


@router.put("/{report_id}", response_model=ReportResponse)
def update_report(
    report_id: uuid.UUID,
    payload: ReportUpdateRequest,
    current_user: User = Depends(require_permissions("reports:create")),
    db: Session = Depends(get_db),
) -> ReportResponse:
    report = get_report_for_user(db, current_user, report_id, require_edit=True)
    if payload.title is not None:
        report.title = sanitize_text(payload.title, allow_newlines=False)
    if payload.executive_summary is not None:
        report.executive_summary = sanitize_text(payload.executive_summary)
    if payload.methodology is not None:
        report.methodology = sanitize_text(payload.methodology)
    if payload.key_findings is not None:
        report.key_findings_json = [sanitize_text(str(f)) for f in payload.key_findings]
    if payload.analysis_text is not None:
        report.analysis_text = sanitize_text(payload.analysis_text)
    if payload.limitations is not None:
        report.limitations = sanitize_text(payload.limitations)
    if payload.conclusion is not None:
        report.conclusion = sanitize_text(payload.conclusion)
    if payload.status is not None:
        report.status = payload.status
    db.commit()
    db.refresh(report)
    return to_report_response(report)


@router.delete("/{report_id}")
def delete_report(
    report_id: uuid.UUID,
    current_user: User = Depends(require_permissions("reports:create")),
    db: Session = Depends(get_db),
) -> dict:
    report = get_report_for_user(db, current_user, report_id, require_edit=True)
    if report.user_id != current_user.id and "administrator" not in current_user.role_names:
        raise HTTPException(status_code=403, detail="Only the owner or an administrator can delete a report.")
    db.delete(report)
    db.commit()
    record_audit_log(
        db,
        action="report_deleted",
        resource_type="report",
        resource_id=str(report_id),
        user_id=current_user.id,
        organization_id=current_user.organization_id,
    )
    return {"message": "Report deleted."}


@router.post("/{report_id}/share")
def share_report_endpoint(
    report_id: uuid.UUID,
    payload: ReportShareRequest,
    current_user: User = Depends(require_permissions("reports:share")),
    db: Session = Depends(get_db),
) -> dict:
    return share_report(db, current_user, report_id, payload)


@router.post("/{report_id}/review", response_model=ReportResponse)
def review_report_endpoint(
    report_id: uuid.UUID,
    payload: ReportReviewRequest,
    current_user: User = Depends(require_permissions("reports:approve")),
    db: Session = Depends(get_db),
) -> ReportResponse:
    report = review_report(
        db,
        reviewer=current_user,
        report_id=report_id,
        decision=payload.decision,
        review_notes=payload.review_notes,
        quality_score=payload.quality_score,
    )
    return to_report_response(report)


@router.get("/{report_id}/export")
def export_report(
    report_id: uuid.UUID,
    format: Literal["pdf", "docx"] = Query(default="pdf"),
    current_user: User = Depends(require_permissions("reports:export")),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    report = get_report_for_user(db, current_user, report_id)
    safe_base = sanitize_filename(report.title[:60]).replace(" ", "_") or "report"

    if format == "docx":
        data = export_report_docx(report)
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        filename = f"{safe_base}.docx"
    else:
        data = export_report_pdf(report)
        media_type = "application/pdf"
        filename = f"{safe_base}.pdf"

    return StreamingResponse(
        io.BytesIO(data),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
