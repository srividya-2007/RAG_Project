from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.websocket_manager import ws_manager
from app.models import AuditLog, Notification, Role, SecurityEvent, User, UserRole

logger = logging.getLogger(__name__)


def _schedule_ws_broadcast(room: str, payload: dict[str, Any]) -> None:
    """Safely emit WebSocket broadcast from sync or async contexts."""
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(ws_manager.broadcast(room, payload))
    except RuntimeError:
        # Outside an active asyncio loop (e.g., synchronous unit test)
        pass


def record_audit_log(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    user_id: Optional[uuid.UUID] = None,
    organization_id: Optional[uuid.UUID] = None,
    details: Optional[dict[str, Any]] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
    status_code: int = 200,
    commit: bool = True,
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        organization_id=organization_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details_json=details or {},
        ip_address=ip_address,
        user_agent=(user_agent or "")[:500] if user_agent else None,
        status_code=status_code,
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    else:
        db.flush()
    return entry


def record_security_event(
    db: Session,
    *,
    event_type: str,
    severity: str,
    description: str,
    review_status: str = "requires_review",
    user_id: Optional[uuid.UUID] = None,
    organization_id: Optional[uuid.UUID] = None,
    ip_address: Optional[str] = None,
    endpoint: Optional[str] = None,
    metadata: Optional[dict[str, Any]] = None,
    notify_admins: bool = False,
    commit: bool = True,
) -> SecurityEvent:
    """
    Record a security observation. Never labels unconfirmed anomalies as malicious;
    uses 'requires_review' or 'suspicious' pending verification.
    """
    evt = SecurityEvent(
        user_id=user_id,
        organization_id=organization_id,
        event_type=event_type,
        severity=severity,
        review_status=review_status,
        description=description,
        ip_address=ip_address,
        endpoint=endpoint,
        metadata_json=metadata or {},
    )
    db.add(evt)
    if commit:
        db.commit()
        db.refresh(evt)
    else:
        db.flush()

    payload = {
        "type": "security_event",
        "event": {
            "id": str(evt.id),
            "event_type": evt.event_type,
            "severity": evt.severity,
            "review_status": evt.review_status,
            "description": evt.description,
            "ip_address": evt.ip_address,
            "endpoint": evt.endpoint,
            "created_at": evt.created_at.isoformat(),
        },
    }
    _schedule_ws_broadcast("security:alerts", payload)

    if notify_admins and severity in {"high", "critical"}:
        _notify_admins_of_security_event(db, evt, commit=commit)

    return evt


def _notify_admins_of_security_event(
    db: Session, evt: SecurityEvent, commit: bool = True
) -> None:
    admin_ids = (
        db.execute(
            select(User.id, User.organization_id)
            .join(UserRole, UserRole.user_id == User.id)
            .join(Role, Role.id == UserRole.role_id)
            .where(Role.name == "administrator", User.is_active.is_(True))
        )
        .all()
    )
    for admin_id, org_id in admin_ids:
        note = Notification(
            user_id=admin_id,
            organization_id=org_id,
            category="security_alert",
            title=f"Security Alert ({evt.severity.upper()}): {evt.event_type}",
            message=evt.description,
            severity="warning" if evt.severity in {"low", "medium"} else "error",
            link="/security",
            metadata_json={"security_event_id": str(evt.id), "review_status": evt.review_status},
        )
        db.add(note)
        _schedule_ws_broadcast(
            f"user:{admin_id}",
            {
                "type": "notification",
                "notification": {
                    "title": note.title,
                    "message": note.message,
                    "category": note.category,
                    "severity": note.severity,
                    "link": note.link,
                },
            },
        )
    if commit and admin_ids:
        db.commit()


def detect_suspicious_login_pattern(
    db: Session,
    *,
    ip_address: Optional[str],
    email: str,
    user_id: Optional[uuid.UUID] = None,
    organization_id: Optional[uuid.UUID] = None,
) -> None:
    """Detect repeated failed logins from the same IP across recent 10 minutes."""
    if not ip_address:
        return
    window_start = datetime.now(timezone.utc) - timedelta(minutes=10)
    recent_failures = db.execute(
        select(func.count(SecurityEvent.id)).where(
            SecurityEvent.ip_address == ip_address,
            SecurityEvent.event_type == "login_failed",
            SecurityEvent.created_at >= window_start,
        )
    ).scalar_one()

    if recent_failures >= 5:
        record_security_event(
            db,
            event_type="suspicious_brute_force_activity",
            severity="high",
            review_status="suspicious",
            description=(
                f"Detected {recent_failures} failed login attempts from IP {ip_address} "
                f"within 10 minutes (latest target: {email}). Requires review."
            ),
            user_id=user_id,
            organization_id=organization_id,
            ip_address=ip_address,
            endpoint="/api/auth/login",
            metadata={"recent_failures": int(recent_failures), "email": email},
            notify_admins=True,
        )
