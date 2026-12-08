from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.hashing import generate_secure_token, hash_token
from app.core.config import get_settings
from app.database.session import get_db
from app.models import User
from app.schemas.auth import (
    AuthTokenResponse,
    ForgotPasswordRequest,
    LoginRequest,
    RefreshRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    SignupRequest,
    SignupResponse,
    UserPublicResponse,
    VerifyEmailRequest,
)
from app.security.csrf import CSRF_COOKIE_NAME, verify_csrf_protection
from app.services.auth_service import (
    login_user,
    logout_session,
    request_password_reset,
    reset_password_with_token,
    rotate_refresh_token,
    send_verification_email,
    signup_user,
    user_to_public_response,
    verify_email_token,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

REFRESH_COOKIE_NAME = "researchiq_refresh_token"


def _set_auth_cookies(response: Response, refresh_token: str, csrf_token: str) -> None:
    settings = get_settings()
    secure = settings.environment == "production"
    max_age = settings.refresh_token_expire_days * 86400
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=secure,
        samesite="lax",
        max_age=max_age,
        path="/api/auth",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=secure,
        samesite="lax",
        max_age=max_age,
        path="/",
    )


@router.post("/signup", response_model=SignupResponse, status_code=status.HTTP_201_CREATED)
def signup(
    payload: SignupRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> SignupResponse:
    return signup_user(
        db=db,
        payload=payload,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )


@router.post("/login", response_model=AuthTokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    result = login_user(
        db=db,
        email=payload.email,
        password=payload.password,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    _set_auth_cookies(response, result.refresh_token, result.csrf_token)
    return result


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh_tokens(
    request: Request,
    response: Response,
    payload: Optional[RefreshRequest] = None,
    cookie_refresh: Optional[str] = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    raw_token = (payload.refresh_token if payload and payload.refresh_token else None) or cookie_refresh
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token missing.",
        )
    if cookie_refresh and not (payload and payload.refresh_token):
        verify_csrf_protection(request)

    result = rotate_refresh_token(
        db=db,
        raw_refresh_token=raw_token,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    _set_auth_cookies(response, result.refresh_token, result.csrf_token)
    return result


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    session_id = getattr(request.state, "session_id", None)
    if session_id:
        logout_session(
            db,
            session_id=session_id,
            user_id=current_user.id,
            organization_id=current_user.organization_id,
            ip_address=request.client.host if request.client else None,
        )
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/api/auth")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")
    return {"message": "Logged out securely."}


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    return request_password_reset(
        db,
        email=payload.email,
        ip_address=request.client.host if request.client else None,
    )


@router.post("/reset-password")
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    reset_password_with_token(
        db,
        raw_token=payload.token,
        new_password=payload.new_password,
        ip_address=request.client.host if request.client else None,
    )
    return {"message": "Password reset successfully. Please sign in with your new password."}


@router.post("/verify-email")
def verify_email(
    payload: VerifyEmailRequest,
    db: Session = Depends(get_db),
) -> dict:
    user = verify_email_token(db, payload.token)
    return {"message": "Email verified successfully.", "email": user.email}


@router.post("/resend-verification")
def resend_verification(
    payload: ResendVerificationRequest,
    db: Session = Depends(get_db),
) -> dict:
    settings = get_settings()
    user = db.execute(select(User).where(User.email == payload.email.strip().lower())).scalar_one_or_none()
    dev_token = None
    if user and not user.is_verified:
        raw_token = generate_secure_token(32)
        user.verification_token_hash = hash_token(raw_token)
        user.verification_token_expires_at = datetime.now(timezone.utc) + timedelta(hours=24)
        db.commit()
        sent = send_verification_email(user.email, user.full_name, raw_token)
        if not sent and settings.environment == "development" and settings.dev_show_auth_tokens:
            dev_token = raw_token
    resp: dict = {"message": "If the account exists and is unverified, a verification token was generated."}
    if dev_token:
        resp["dev_verification_token"] = dev_token
    return resp


@router.get("/me", response_model=UserPublicResponse)
def get_me(current_user: User = Depends(get_current_user)) -> UserPublicResponse:
    return user_to_public_response(current_user)
