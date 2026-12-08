from __future__ import annotations

import logging
import smtplib
import uuid
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.auth.hashing import generate_secure_token, hash_password, hash_token, verify_password
from app.auth.jwt import (
    TokenError,
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
)
from app.core.config import get_settings
from app.database.seed import seed_roles_and_permissions
from app.models import Organization, Role, RolePermission, User, UserRole, UserSession
from app.schemas.auth import (
    AuthTokenResponse,
    SignupRequest,
    SignupResponse,
    UserPublicResponse,
)
from app.security.audit import (
    detect_suspicious_login_pattern,
    record_audit_log,
    record_security_event,
)
from app.security.csrf import generate_csrf_token
from app.security.sanitization import sanitize_text

logger = logging.getLogger(__name__)

PUBLIC_ALLOWED_ROLES = {"research_analyst", "researcher", "team_manager"}


def user_to_public_response(user: User) -> UserPublicResponse:
    return UserPublicResponse(
        id=user.id,
        organization_id=user.organization_id,
        organization_name=user.organization.name if user.organization else None,
        full_name=user.full_name,
        email=user.email,
        is_active=user.is_active,
        is_verified=user.is_verified,
        memory_consent=user.memory_consent,
        roles=user.role_names,
        primary_role=user.primary_role,
        permissions=user.permission_codes,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


def _load_full_user(db: Session, user_id: uuid.UUID) -> User:
    stmt = (
        select(User)
        .options(
            selectinload(User.organization),
            selectinload(User.user_roles)
            .selectinload(UserRole.role)
            .selectinload(Role.role_permissions)
            .selectinload(RolePermission.permission),
        )
        .where(User.id == user_id)
    )
    return db.execute(stmt).scalar_one()


def _send_email_if_configured(
    to_email: str, subject: str, body: str, html_body: Optional[str] = None
) -> bool:
    settings = get_settings()
    if not settings.is_smtp_configured():
        logger.info(
            "SMTP not fully configured (host=%r, user=%r, password_set=%s); email to %s (%s) was not dispatched.",
            settings.smtp_host,
            settings.smtp_user,
            bool(settings.smtp_password.strip()),
            to_email,
            subject,
        )
        return False

    sender_email = (settings.smtp_from_email or settings.smtp_user or "noreply@researchiq.org").strip()
    msg = EmailMessage()
    msg["From"] = f"ResearchIQ <{sender_email}>"
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    try:
        if settings.smtp_port == 465:
            with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15) as server:
                if settings.smtp_user and settings.smtp_password:
                    server.login(settings.smtp_user, settings.smtp_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                if settings.smtp_user and settings.smtp_password:
                    server.login(settings.smtp_user, settings.smtp_password)
                server.send_message(msg)
        logger.info("Sent email (%s) from %s to %s", subject, sender_email, to_email)
        return True
    except Exception as exc:
        logger.warning("SMTP dispatch failed for %s: %s", to_email, exc)
        return False


def send_verification_email(to_email: str, full_name: str, raw_token: str) -> bool:
    settings = get_settings()
    verify_url = f"{settings.frontend_url}/verify-email?token={raw_token}"
    plain = (
        f"Hello {full_name},\n\n"
        f"Verify your ResearchIQ email address by opening:\n{verify_url}\n\n"
        "This link expires in 24 hours."
    )
    html = (
        f"<div style='font-family:Inter,Arial,sans-serif;max-width:540px;margin:0 auto;padding:24px;"
        f"border:1px solid #e2e8f0;border-radius:12px;background:#ffffff;'>"
        f"<h2 style='color:#14532D;margin-top:0;'>Verify your ResearchIQ account</h2>"
        f"<p style='color:#334155;font-size:14px;'>Hello {full_name},</p>"
        f"<p style='color:#334155;font-size:14px;'>Confirm your email address to activate your ResearchIQ workspace:</p>"
        f"<p style='margin:24px 0;'><a href='{verify_url}' style='background:#16A34A;color:#ffffff;"
        f"text-decoration:none;padding:12px 20px;border-radius:8px;font-weight:600;display:inline-block;'>"
        f"Verify Email Address</a></p>"
        f"<p style='color:#64748b;font-size:12px;'>Or copy this link: {verify_url}</p>"
        f"</div>"
    )
    return _send_email_if_configured(to_email, "Verify your ResearchIQ account", plain, html_body=html)


def signup_user(
    db: Session,
    payload: SignupRequest,
    ip_address: Optional[str],
    user_agent: Optional[str],
) -> SignupResponse:
    settings = get_settings()
    seed_roles_and_permissions(db)

    normalized_role = payload.role.strip().lower().replace(" ", "_")
    if normalized_role in {"administrator", "admin", "superadmin"}:
        record_security_event(
            db,
            event_type="blocked_admin_self_registration",
            severity="high",
            review_status="suspicious",
            description=f"Public signup attempted to register Administrator role for {payload.email}.",
            ip_address=ip_address,
            endpoint="/api/auth/signup",
            metadata={"attempted_email": payload.email, "attempted_role": payload.role},
            notify_admins=True,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Administrator accounts cannot be created through public registration. "
                "Please select Research Analyst, Researcher, or Team Manager, or use the "
                "secure administrator provisioning process."
            ),
        )

    if normalized_role not in PUBLIC_ALLOWED_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role selection '{payload.role}'.",
        )

    normalized_email = payload.email.strip().lower()
    existing = db.execute(select(User).where(User.email == normalized_email)).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    org_name = sanitize_text(payload.organization_name or "", allow_newlines=False)
    if org_name:
        slug = (
            "".join(ch.lower() if ch.isalnum() else "-" for ch in org_name).strip("-")
            or f"org-{uuid.uuid4().hex[:8]}"
        )
        org = db.execute(select(Organization).where(Organization.slug == slug)).scalar_one_or_none()
        if not org:
            org = Organization(name=org_name, slug=slug)
            db.add(org)
            db.flush()
    else:
        org = db.execute(
            select(Organization).where(Organization.slug == "default-workspace")
        ).scalar_one()

    role = db.execute(select(Role).where(Role.name == normalized_role)).scalar_one()
    raw_verify_token = generate_secure_token(32)
    verify_expires = datetime.now(timezone.utc) + timedelta(hours=24)

    user = User(
        organization_id=org.id,
        full_name=sanitize_text(payload.full_name, allow_newlines=False),
        email=normalized_email,
        password_hash=hash_password(payload.password),
        is_active=True,
        is_verified=False,
        verification_token_hash=hash_token(raw_verify_token),
        verification_token_expires_at=verify_expires,
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    db.commit()

    sent = send_verification_email(normalized_email, user.full_name, raw_verify_token)

    record_audit_log(
        db,
        action="user_signup",
        resource_type="user",
        resource_id=str(user.id),
        user_id=user.id,
        organization_id=org.id,
        details={"role": normalized_role, "organization": org.name},
        ip_address=ip_address,
        user_agent=user_agent,
        status_code=201,
    )

    full_user = _load_full_user(db, user.id)
    dev_token = (
        raw_verify_token
        if (not sent and settings.environment == "development" and settings.dev_show_auth_tokens)
        else None
    )
    return SignupResponse(
        message="Account created. Please verify your email address before full collaboration.",
        user=user_to_public_response(full_user),
        verification_required=True,
        dev_verification_token=dev_token,
    )


def login_user(
    db: Session,
    *,
    email: str,
    password: str,
    ip_address: Optional[str],
    user_agent: Optional[str],
) -> AuthTokenResponse:
    settings = get_settings()
    normalized_email = email.strip().lower()
    user = db.execute(select(User).where(User.email == normalized_email)).scalar_one_or_none()

    if not user:
        record_security_event(
            db,
            event_type="login_failed",
            severity="low",
            review_status="requires_review",
            description=f"Failed login attempt for unknown email {normalized_email}.",
            ip_address=ip_address,
            endpoint="/api/auth/login",
            metadata={"email": normalized_email, "reason": "unknown_email"},
        )
        detect_suspicious_login_pattern(db, ip_address=ip_address, email=normalized_email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    now = datetime.now(timezone.utc)
    if user.locked_until:
        locked_until = (
            user.locked_until.replace(tzinfo=timezone.utc)
            if user.locked_until.tzinfo is None
            else user.locked_until
        )
        if locked_until > now:
            record_security_event(
                db,
                event_type="login_blocked_locked_account",
                severity="medium",
                review_status="requires_review",
                description=f"Login attempted on locked account {normalized_email}.",
                user_id=user.id,
                organization_id=user.organization_id,
                ip_address=ip_address,
                endpoint="/api/auth/login",
            )
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail="Account is temporarily locked due to repeated failed login attempts. Try again later.",
            )

    if not user.is_active:
        record_security_event(
            db,
            event_type="login_blocked_inactive_account",
            severity="medium",
            review_status="requires_review",
            description=f"Login attempted on deactivated account {normalized_email}.",
            user_id=user.id,
            organization_id=user.organization_id,
            ip_address=ip_address,
            endpoint="/api/auth/login",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated by an administrator.",
        )

    if not verify_password(password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.password_lockout_threshold:
            user.locked_until = now + timedelta(minutes=settings.password_lockout_minutes)
            record_security_event(
                db,
                event_type="account_locked",
                severity="high",
                review_status="suspicious",
                description=(
                    f"Account {normalized_email} locked for {settings.password_lockout_minutes} minutes "
                    f"after {user.failed_login_attempts} consecutive failed attempts."
                ),
                user_id=user.id,
                organization_id=user.organization_id,
                ip_address=ip_address,
                endpoint="/api/auth/login",
                notify_admins=True,
                commit=False,
            )
        db.commit()

        record_security_event(
            db,
            event_type="login_failed",
            severity="low",
            review_status="requires_review",
            description=f"Invalid password supplied for {normalized_email} (attempt #{user.failed_login_attempts}).",
            user_id=user.id,
            organization_id=user.organization_id,
            ip_address=ip_address,
            endpoint="/api/auth/login",
            metadata={"failed_attempts": user.failed_login_attempts},
        )
        detect_suspicious_login_pattern(
            db,
            ip_address=ip_address,
            email=normalized_email,
            user_id=user.id,
            organization_id=user.organization_id,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    # Successful login
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    db.flush()

    full_user = _load_full_user(db, user.id)
    session_id = uuid.uuid4()
    refresh_token, refresh_jti, refresh_exp = create_refresh_token(user.id, session_id)
    session = UserSession(
        id=session_id,
        user_id=user.id,
        refresh_token_jti=refresh_jti,
        refresh_token_hash=hash_token(refresh_token),
        ip_address=ip_address,
        user_agent=(user_agent or "")[:500] if user_agent else None,
        is_active=True,
        expires_at=refresh_exp,
        last_used_at=now,
    )
    db.add(session)
    db.commit()

    access_token = create_access_token(
        user_id=full_user.id,
        organization_id=full_user.organization_id,
        session_id=session.id,
        roles=full_user.role_names,
        permissions=full_user.permission_codes,
    )

    record_security_event(
        db,
        event_type="login_success",
        severity="low",
        review_status="confirmed_benign",
        description=f"Successful authentication for {full_user.email}.",
        user_id=full_user.id,
        organization_id=full_user.organization_id,
        ip_address=ip_address,
        endpoint="/api/auth/login",
    )
    record_audit_log(
        db,
        action="user_login",
        resource_type="session",
        resource_id=str(session.id),
        user_id=full_user.id,
        organization_id=full_user.organization_id,
        ip_address=ip_address,
        user_agent=user_agent,
    )

    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in_minutes=settings.access_token_expire_minutes,
        csrf_token=generate_csrf_token(),
        user=user_to_public_response(full_user),
    )


def rotate_refresh_token(
    db: Session,
    *,
    raw_refresh_token: str,
    ip_address: Optional[str],
    user_agent: Optional[str],
) -> AuthTokenResponse:
    settings = get_settings()
    try:
        payload = decode_refresh_token(raw_refresh_token)
        user_id = uuid.UUID(payload["sub"])
        session_id = uuid.UUID(payload["sid"])
        token_jti = payload["jti"]
    except (TokenError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        ) from exc

    session = db.execute(select(UserSession).where(UserSession.id == session_id)).scalar_one_or_none()
    if not session or not session.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is inactive or has been revoked.",
        )

    now = datetime.now(timezone.utc)
    exp = (
        session.expires_at.replace(tzinfo=timezone.utc)
        if session.expires_at.tzinfo is None
        else session.expires_at
    )
    if exp <= now:
        session.is_active = False
        session.revoked_reason = "expired"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token expired. Please log in again.",
        )

    # Detect refresh token reuse (possible token theft)
    if session.refresh_token_jti != token_jti or session.refresh_token_hash != hash_token(
        raw_refresh_token
    ):
        active_sessions = db.execute(
            select(UserSession).where(
                UserSession.user_id == user_id, UserSession.is_active.is_(True)
            )
        ).scalars().all()
        for active in active_sessions:
            active.is_active = False
            active.revoked_reason = "refresh_token_reuse_detected"
        db.commit()

        record_security_event(
            db,
            event_type="refresh_token_reuse_suspected",
            severity="critical",
            review_status="suspicious",
            description="Previously rotated refresh token was replayed; all active user sessions revoked.",
            user_id=user_id,
            ip_address=ip_address,
            endpoint="/api/auth/refresh",
            notify_admins=True,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected. All sessions revoked for safety.",
        )

    full_user = _load_full_user(db, user_id)
    if not full_user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account inactive.")

    new_refresh, new_jti, new_exp = create_refresh_token(user_id, session.id)
    session.refresh_token_jti = new_jti
    session.refresh_token_hash = hash_token(new_refresh)
    session.expires_at = new_exp
    session.last_used_at = now
    session.ip_address = ip_address or session.ip_address
    session.user_agent = (user_agent or session.user_agent or "")[:500] or None
    db.commit()

    new_access = create_access_token(
        user_id=full_user.id,
        organization_id=full_user.organization_id,
        session_id=session.id,
        roles=full_user.role_names,
        permissions=full_user.permission_codes,
    )

    return AuthTokenResponse(
        access_token=new_access,
        refresh_token=new_refresh,
        expires_in_minutes=settings.access_token_expire_minutes,
        csrf_token=generate_csrf_token(),
        user=user_to_public_response(full_user),
    )


def logout_session(
    db: Session,
    *,
    session_id: uuid.UUID,
    user_id: uuid.UUID,
    organization_id: uuid.UUID,
    ip_address: Optional[str],
) -> None:
    session = db.execute(select(UserSession).where(UserSession.id == session_id)).scalar_one_or_none()
    if session and session.user_id == user_id:
        session.is_active = False
        session.revoked_reason = "user_logout"
        db.commit()
    record_audit_log(
        db,
        action="user_logout",
        resource_type="session",
        resource_id=str(session_id),
        user_id=user_id,
        organization_id=organization_id,
        ip_address=ip_address,
    )


def verify_email_token(db: Session, raw_token: str) -> User:
    token_hash = hash_token(raw_token)
    user = db.execute(
        select(User).where(User.verification_token_hash == token_hash)
    ).scalar_one_or_none()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid email verification token.",
        )

    now = datetime.now(timezone.utc)
    if user.verification_token_expires_at:
        exp = (
            user.verification_token_expires_at.replace(tzinfo=timezone.utc)
            if user.verification_token_expires_at.tzinfo is None
            else user.verification_token_expires_at
        )
        if exp < now:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Verification token has expired. Request a new one.",
            )

    user.is_verified = True
    user.verification_token_hash = None
    user.verification_token_expires_at = None
    db.commit()
    record_audit_log(
        db,
        action="email_verified",
        resource_type="user",
        resource_id=str(user.id),
        user_id=user.id,
        organization_id=user.organization_id,
    )
    return user


def request_password_reset(db: Session, email: str, ip_address: Optional[str]) -> dict:
    settings = get_settings()
    normalized = email.strip().lower()
    user = db.execute(select(User).where(User.email == normalized)).scalar_one_or_none()
    dev_token: Optional[str] = None

    if user and user.is_active:
        raw_token = generate_secure_token(32)
        user.reset_token_hash = hash_token(raw_token)
        user.reset_token_expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
        db.commit()
        reset_url = f"{settings.frontend_url}/reset-password?token={raw_token}"
        sent = _send_email_if_configured(
            normalized,
            "ResearchIQ Password Reset",
            f"Reset your password using this link (valid 1 hour): {reset_url}",
        )
        record_audit_log(
            db,
            action="password_reset_requested",
            resource_type="user",
            resource_id=str(user.id),
            user_id=user.id,
            organization_id=user.organization_id,
            ip_address=ip_address,
        )
        if not sent and settings.environment == "development" and settings.dev_show_auth_tokens:
            dev_token = raw_token

    resp = {
        "message": "If an account exists for that email, password reset instructions have been issued."
    }
    if dev_token:
        resp["dev_reset_token"] = dev_token
    return resp


def reset_password_with_token(
    db: Session, raw_token: str, new_password: str, ip_address: Optional[str]
) -> None:
    token_hash = hash_token(raw_token)
    user = db.execute(select(User).where(User.reset_token_hash == token_hash)).scalar_one_or_none()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid password reset token.",
        )

    now = datetime.now(timezone.utc)
    if user.reset_token_expires_at:
        exp = (
            user.reset_token_expires_at.replace(tzinfo=timezone.utc)
            if user.reset_token_expires_at.tzinfo is None
            else user.reset_token_expires_at
        )
        if exp < now:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password reset token has expired.",
            )

    user.password_hash = hash_password(new_password)
    user.reset_token_hash = None
    user.reset_token_expires_at = None
    user.failed_login_attempts = 0
    user.locked_until = None

    # Revoke active sessions upon password reset
    sessions = db.execute(
        select(UserSession).where(UserSession.user_id == user.id, UserSession.is_active.is_(True))
    ).scalars().all()
    for sess in sessions:
        sess.is_active = False
        sess.revoked_reason = "password_reset"
    db.commit()

    record_audit_log(
        db,
        action="password_reset_completed",
        resource_type="user",
        resource_id=str(user.id),
        user_id=user.id,
        organization_id=user.organization_id,
        ip_address=ip_address,
    )
