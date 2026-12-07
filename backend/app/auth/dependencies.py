from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Callable, Iterable

from fastapi import Depends, HTTPException, Request, WebSocket, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.auth.jwt import TokenError, decode_access_token
from app.database.session import get_db
from app.models import Role, RolePermission, User, UserRole, UserSession
from app.security.audit import record_security_event

bearer_scheme = HTTPBearer(auto_error=False)


def _load_user_with_roles(db: Session, user_id: uuid.UUID) -> User | None:
    stmt = (
        select(User)
        .options(
            selectinload(User.user_roles)
            .selectinload(UserRole.role)
            .selectinload(Role.role_permissions)
            .selectinload(RolePermission.permission),
            selectinload(User.organization),
        )
        .where(User.id == user_id)
    )
    return db.execute(stmt).scalar_one_or_none()


def _validate_user_and_session(
    db: Session, payload: dict
) -> tuple[User, uuid.UUID]:
    try:
        user_id = uuid.UUID(payload["sub"])
        session_id = uuid.UUID(payload["sid"])
    except (KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication payload",
        ) from exc

    session_row = db.execute(
        select(UserSession).where(UserSession.id == session_id)
    ).scalar_one_or_none()
    if not session_row or not session_row.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been revoked or expired. Please log in again.",
        )

    user = _load_user_with_roles(db, user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact an administrator.",
        )
    now = datetime.now(timezone.utc)
    if user.locked_until and user.locked_until.replace(tzinfo=timezone.utc) > now:
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Account is temporarily locked due to failed login attempts.",
        )
    return user, session_id


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_access_token(credentials.credentials)
    except TokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user, session_id = _validate_user_and_session(db, payload)
    request.state.user_id = user.id
    request.state.organization_id = user.organization_id
    request.state.session_id = session_id
    return user


def get_current_user_ws(token: str | None, db: Session) -> User | None:
    if not token:
        return None
    try:
        payload = decode_access_token(token)
        user, _ = _validate_user_and_session(db, payload)
        return user
    except Exception:
        return None


def require_roles(*allowed_roles: str) -> Callable[[Request, User, Session], User]:
    allowed = set(allowed_roles)

    def _dependency(
        request: Request,
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        user_roles = set(current_user.role_names)
        if not user_roles.intersection(allowed):
            record_security_event(
                db,
                event_type="unauthorized_access_attempt",
                severity="medium",
                review_status="requires_review",
                description=(
                    f"User {current_user.email} with roles {sorted(user_roles)} attempted to access "
                    f"endpoint requiring one of {sorted(allowed)}."
                ),
                user_id=current_user.id,
                organization_id=current_user.organization_id,
                ip_address=request.client.host if request.client else None,
                endpoint=request.url.path,
                metadata={"required_roles": sorted(allowed), "user_roles": sorted(user_roles)},
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role privileges to access this resource.",
            )
        return current_user

    return _dependency


def require_permissions(*required_perms: str) -> Callable[[Request, User, Session], User]:
    needed = set(required_perms)

    def _dependency(
        request: Request,
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        user_perms = set(current_user.permission_codes)
        if not needed.issubset(user_perms):
            missing = sorted(needed - user_perms)
            record_security_event(
                db,
                event_type="unauthorized_permission_attempt",
                severity="medium",
                review_status="requires_review",
                description=(
                    f"User {current_user.email} lacked permissions {missing} for {request.url.path}."
                ),
                user_id=current_user.id,
                organization_id=current_user.organization_id,
                ip_address=request.client.host if request.client else None,
                endpoint=request.url.path,
                metadata={"missing_permissions": missing},
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permissions: {', '.join(missing)}",
            )
        return current_user

    return _dependency
