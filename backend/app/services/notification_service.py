from __future__ import annotations

import asyncio
import uuid
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.websocket_manager import ws_manager
from app.models import Notification


def _push_ws(room: str, payload: dict[str, Any]) -> None:
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(ws_manager.broadcast(room, payload))
    except RuntimeError:
        pass


def create_notification(
    db: Session,
    *,
    user_id: uuid.UUID,
    organization_id: Optional[uuid.UUID],
    category: str,
    title: str,
    message: str,
    severity: str = "info",
    link: Optional[str] = None,
    metadata: Optional[dict[str, Any]] = None,
    commit: bool = True,
) -> Notification:
    note = Notification(
        user_id=user_id,
        organization_id=organization_id,
        category=category,
        title=title,
        message=message,
        severity=severity,
        link=link,
        metadata_json=metadata or {},
    )
    db.add(note)
    if commit:
        db.commit()
        db.refresh(note)
    else:
        db.flush()

    _push_ws(
        f"user:{user_id}",
        {
            "type": "notification",
            "notification": {
                "id": str(note.id),
                "category": note.category,
                "title": note.title,
                "message": note.message,
                "severity": note.severity,
                "link": note.link,
                "is_read": note.is_read,
                "created_at": note.created_at.isoformat(),
            },
        },
    )
    return note


def list_user_notifications(db: Session, user_id: uuid.UUID, limit: int = 30) -> list[Notification]:
    return list(
        db.execute(
            select(Notification)
            .where(Notification.user_id == user_id)
            .order_by(Notification.created_at.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )
