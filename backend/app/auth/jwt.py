from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

import jwt
from jwt import InvalidTokenError

from app.core.config import get_settings


class TokenError(Exception):
    """Raised when JWT validation fails."""


def create_access_token(
    user_id: uuid.UUID,
    organization_id: uuid.UUID,
    session_id: uuid.UUID,
    roles: List[str],
    permissions: List[str],
) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=settings.access_token_expire_minutes)
    payload: Dict[str, Any] = {
        "sub": str(user_id),
        "org": str(organization_id),
        "sid": str(session_id),
        "roles": roles,
        "permissions": permissions,
        "type": "access",
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_refresh_token(user_id: uuid.UUID, session_id: uuid.UUID) -> tuple[str, str, datetime]:
    """Return (encoded_jwt, jti, expires_at)."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    exp = now + timedelta(days=settings.refresh_token_expire_days)
    jti = uuid.uuid4().hex
    payload: Dict[str, Any] = {
        "sub": str(user_id),
        "sid": str(session_id),
        "type": "refresh",
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_refresh_secret_key, algorithm=settings.jwt_algorithm)
    return token, jti, exp


def decode_access_token(token: str) -> Dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "type", "sid"]},
        )
    except InvalidTokenError as exc:
        raise TokenError(f"Invalid or expired access token: {exc}") from exc

    if payload.get("type") != "access":
        raise TokenError("Token is not an access token")
    return payload


def decode_refresh_token(token: str) -> Dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_refresh_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "type", "jti", "sid"]},
        )
    except InvalidTokenError as exc:
        raise TokenError(f"Invalid or expired refresh token: {exc}") from exc

    if payload.get("type") != "refresh":
        raise TokenError("Token is not a refresh token")
    return payload
