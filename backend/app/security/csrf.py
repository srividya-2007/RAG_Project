from __future__ import annotations

import secrets
from urllib.parse import urlparse

from fastapi import HTTPException, Request, status

from app.core.config import get_settings

CSRF_COOKIE_NAME = "researchiq_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(24)


def verify_csrf_protection(request: Request) -> None:
    """
    Validate Origin/Referer against allowed CORS origins and verify double-submit CSRF token
    when a refresh cookie is used from a browser client.
    """
    settings = get_settings()
    origin = request.headers.get("origin")
    if origin:
        allowed = set(settings.cors_origins_list)
        if origin not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-site request origin rejected by CSRF policy.",
            )

    cookie_csrf = request.cookies.get(CSRF_COOKIE_NAME)
    header_csrf = request.headers.get(CSRF_HEADER_NAME)
    if cookie_csrf:
        if not header_csrf or not secrets.compare_digest(cookie_csrf, header_csrf):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid or missing CSRF token.",
            )
    else:
        referer = request.headers.get("referer")
        if referer:
            parsed = urlparse(referer)
            ref_origin = f"{parsed.scheme}://{parsed.netloc}"
            if ref_origin not in set(settings.cors_origins_list):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Untrusted referer rejected by CSRF policy.",
                )
