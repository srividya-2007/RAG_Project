from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.hashing import hash_password, verify_password
from app.database.session import get_db
from app.models import SecurityEvent, User, UserSession
from app.schemas.auth import ChangePasswordRequest, UpdateProfileRequest, UserPublicResponse
from app.security.audit import record_audit_log
from app.security.sanitization import sanitize_text
from app.services.auth_service import user_to_public_response

router = APIRouter(prefix="/users", tags=["Users & Security Settings"])


@router.get("/me", response_model=UserPublicResponse)
def get_profile(current_user: User = Depends(get_current_user)) -> UserPublicResponse:
    return user_to_public_response(current_user)


@router.put("/me", response_model=UserPublicResponse)
def update_profile(
    payload: UpdateProfileRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserPublicResponse:
    if payload.full_name is not None:
        current_user.full_name = sanitize_text(payload.full_name, allow_newlines=False)
    if payload.memory_consent is not None:
        current_user.memory_consent = payload.memory_consent
    db.commit()
    db.refresh(current_user)
    record_audit_log(
        db,
        action="profile_updated",
        resource_type="user",
        resource_id=str(current_user.id),
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        ip_address=request.client.host if request.client else None,
    )
    return user_to_public_response(current_user)


@router.post("/me/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    current_user.password_hash = hash_password(payload.new_password)
    db.commit()
    record_audit_log(
        db,
        action="password_changed",
        resource_type="user",
        resource_id=str(current_user.id),
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        ip_address=request.client.host if request.client else None,
    )
    return {"message": "Password updated successfully."}


@router.get("/me/sessions")
def list_my_sessions(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    current_sid = getattr(request.state, "session_id", None)
    sessions = db.execute(
        select(UserSession)
        .where(UserSession.user_id == current_user.id)
        .order_by(UserSession.created_at.desc())
        .limit(25)
    ).scalars().all()
    return [
        {
            "id": str(s.id),
            "ip_address": s.ip_address,
            "user_agent": s.user_agent,
            "is_active": s.is_active,
            "is_current": s.id == current_sid,
            "revoked_reason": s.revoked_reason,
            "last_used_at": s.last_used_at.isoformat(),
            "expires_at": s.expires_at.isoformat(),
            "created_at": s.created_at.isoformat(),
        }
        for s in sessions
    ]


@router.delete("/me/sessions/{session_id}")
def revoke_my_session(
    session_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    session = db.execute(
        select(UserSession).where(
            UserSession.id == session_id, UserSession.user_id == current_user.id
        )
    ).scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    session.is_active = False
    session.revoked_reason = "revoked_by_user"
    db.commit()
    record_audit_log(
        db,
        action="session_revoked",
        resource_type="session",
        resource_id=str(session_id),
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        ip_address=request.client.host if request.client else None,
    )
    return {"message": "Session revoked."}


@router.get("/me/login-history")
def my_login_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    events = db.execute(
        select(SecurityEvent)
        .where(
            SecurityEvent.user_id == current_user.id,
            SecurityEvent.event_type.in_(
                ["login_success", "login_failed", "account_locked", "login_blocked_locked_account"]
            ),
        )
        .order_by(SecurityEvent.created_at.desc())
        .limit(30)
    ).scalars().all()
    return [
        {
            "id": str(e.id),
            "event_type": e.event_type,
            "severity": e.severity,
            "description": e.description,
            "ip_address": e.ip_address,
            "created_at": e.created_at.isoformat(),
        }
        for e in events
    ]
