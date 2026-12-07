from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.dependencies import require_roles
from app.database.session import get_db
from app.models import SecurityEvent, User, UserSession
from app.schemas.admin import SecurityEventResponse, SecurityReviewUpdateRequest
from app.security.audit import record_audit_log

router = APIRouter(prefix="/security", tags=["Security Monitoring"])


@router.get("/dashboard")
def security_dashboard(
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict:
    successful_logins = db.execute(
        select(func.count(SecurityEvent.id)).where(SecurityEvent.event_type == "login_success")
    ).scalar_one()
    failed_logins = db.execute(
        select(func.count(SecurityEvent.id)).where(SecurityEvent.event_type == "login_failed")
    ).scalar_one()
    total_login_attempts = int(successful_logins) + int(failed_logins)

    suspicious_activities = db.execute(
        select(func.count(SecurityEvent.id)).where(
            SecurityEvent.review_status.in_(["suspicious", "requires_review"]),
            SecurityEvent.event_type != "login_success",
        )
    ).scalar_one()

    active_sessions = db.execute(
        select(func.count(UserSession.id)).where(UserSession.is_active.is_(True))
    ).scalar_one()

    blocked_requests = db.execute(
        select(func.count(SecurityEvent.id)).where(
            SecurityEvent.event_type.in_(
                [
                    "rate_limit_exceeded",
                    "blocked_admin_self_registration",
                    "login_blocked_locked_account",
                    "unauthorized_access_attempt",
                    "unauthorized_permission_attempt",
                ]
            )
        )
    ).scalar_one()

    recent_events = db.execute(
        select(SecurityEvent).order_by(SecurityEvent.created_at.desc()).limit(50)
    ).scalars().all()

    return {
        "summary": {
            "total_login_attempts": total_login_attempts,
            "successful_logins": int(successful_logins),
            "failed_login_attempts": int(failed_logins),
            "suspicious_activities": int(suspicious_activities),
            "active_sessions": int(active_sessions),
            "blocked_requests": int(blocked_requests),
        },
        "recent_events": [
            SecurityEventResponse(
                id=e.id,
                user_id=e.user_id,
                event_type=e.event_type,
                severity=e.severity,
                review_status=e.review_status,
                description=e.description,
                ip_address=e.ip_address,
                endpoint=e.endpoint,
                metadata_json=e.metadata_json,
                created_at=e.created_at,
            )
            for e in recent_events
        ],
    }


@router.get("/events", response_model=list[SecurityEventResponse])
def list_security_events(
    severity: Optional[str] = Query(default=None),
    review_status: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> list[SecurityEventResponse]:
    stmt = select(SecurityEvent)
    if severity:
        stmt = stmt.where(SecurityEvent.severity == severity)
    if review_status:
        stmt = stmt.where(SecurityEvent.review_status == review_status)
    rows = db.execute(stmt.order_by(SecurityEvent.created_at.desc()).limit(limit)).scalars().all()
    return [
        SecurityEventResponse(
            id=e.id,
            user_id=e.user_id,
            event_type=e.event_type,
            severity=e.severity,
            review_status=e.review_status,
            description=e.description,
            ip_address=e.ip_address,
            endpoint=e.endpoint,
            metadata_json=e.metadata_json,
            created_at=e.created_at,
        )
        for e in rows
    ]


@router.put("/events/{event_id}/review", response_model=SecurityEventResponse)
def update_event_review(
    event_id: uuid.UUID,
    payload: SecurityReviewUpdateRequest,
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> SecurityEventResponse:
    evt = db.execute(select(SecurityEvent).where(SecurityEvent.id == event_id)).scalar_one_or_none()
    if not evt:
        raise HTTPException(status_code=404, detail="Security event not found.")
    evt.review_status = payload.review_status
    db.commit()
    db.refresh(evt)
    record_audit_log(
        db,
        action="security_event_reviewed",
        resource_type="security_event",
        resource_id=str(evt.id),
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        details={"review_status": payload.review_status},
    )
    return SecurityEventResponse(
        id=evt.id,
        user_id=evt.user_id,
        event_type=evt.event_type,
        severity=evt.severity,
        review_status=evt.review_status,
        description=evt.description,
        ip_address=evt.ip_address,
        endpoint=evt.endpoint,
        metadata_json=evt.metadata_json,
        created_at=evt.created_at,
    )


@router.get("/sessions")
def list_active_sessions(
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = db.execute(
        select(UserSession, User.email, User.full_name)
        .join(User, User.id == UserSession.user_id)
        .where(UserSession.is_active.is_(True))
        .order_by(UserSession.last_used_at.desc())
        .limit(100)
    ).all()
    return [
        {
            "id": str(sess.id),
            "user_id": str(sess.user_id),
            "user_email": email,
            "user_name": full_name,
            "ip_address": sess.ip_address,
            "user_agent": sess.user_agent,
            "last_used_at": sess.last_used_at.isoformat(),
            "expires_at": sess.expires_at.isoformat(),
        }
        for sess, email, full_name in rows
    ]


@router.delete("/sessions/{session_id}")
def admin_revoke_session(
    session_id: uuid.UUID,
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict:
    sess = db.execute(select(UserSession).where(UserSession.id == session_id)).scalar_one_or_none()
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found.")
    sess.is_active = False
    sess.revoked_reason = f"revoked_by_admin:{current_user.email}"
    db.commit()
    record_audit_log(
        db,
        action="admin_revoked_session",
        resource_type="session",
        resource_id=str(session_id),
        user_id=current_user.id,
        organization_id=current_user.organization_id,
    )
    return {"message": "Session terminated."}
