from __future__ import annotations

import time
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.agents.llm_factory import get_chat_model, get_runtime_ai_settings
from app.agents.web_search import perform_web_search
from app.auth.dependencies import get_current_user, require_roles
from app.auth.hashing import hash_password
from app.core.config import get_settings
from app.core.redis_client import redis_coordinator
from app.core.websocket_manager import ws_manager
from app.database.session import check_database_health, get_db
from app.models import AuditLog, Organization, Role, SystemConfig, User, UserRole
from app.rag.embeddings import embedding_service
from app.rag.vector_store import vector_store
from app.schemas.admin import (
    AdminUserRoleUpdate,
    AdminUserStatusUpdate,
    ProvisionAdminRequest,
    SystemConfigUpdateRequest,
)
from app.schemas.auth import UserPublicResponse
from app.security.audit import record_audit_log
from app.security.sanitization import sanitize_text
from app.services.auth_service import user_to_public_response

APP_START_TIME = time.time()

router = APIRouter(prefix="/admin", tags=["Platform Administration"])


@router.get("/users", response_model=list[UserPublicResponse])
def list_all_users(
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> list[UserPublicResponse]:
    users = db.execute(
        select(User)
        .options(
            selectinload(User.organization),
            selectinload(User.user_roles).selectinload(UserRole.role),
        )
        .order_by(User.created_at.desc())
    ).scalars().unique().all()
    return [user_to_public_response(u) for u in users]


@router.put("/users/{user_id}/status", response_model=UserPublicResponse)
def update_user_status(
    user_id: uuid.UUID,
    payload: AdminUserStatusUpdate,
    request: Request,
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> UserPublicResponse:
    if user_id == current_user.id and not payload.is_active:
        raise HTTPException(status_code=400, detail="Administrators cannot deactivate their own account.")

    user = db.execute(
        select(User)
        .options(selectinload(User.organization), selectinload(User.user_roles).selectinload(UserRole.role))
        .where(User.id == user_id)
    ).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    user.is_active = payload.is_active
    db.commit()
    record_audit_log(
        db,
        action="admin_user_status_updated",
        resource_type="user",
        resource_id=str(user_id),
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        details={"is_active": payload.is_active},
        ip_address=request.client.host if request.client else None,
    )
    return user_to_public_response(user)


@router.put("/users/{user_id}/role", response_model=UserPublicResponse)
def update_user_role(
    user_id: uuid.UUID,
    payload: AdminUserRoleUpdate,
    request: Request,
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> UserPublicResponse:
    user = db.execute(
        select(User)
        .options(selectinload(User.organization), selectinload(User.user_roles).selectinload(UserRole.role))
        .where(User.id == user_id)
    ).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    role = db.execute(select(Role).where(Role.name == payload.role_name)).scalar_one_or_none()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found.")

    for existing_ur in list(user.user_roles):
        db.delete(existing_ur)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id, assigned_by=current_user.id))
    db.commit()

    refreshed = db.execute(
        select(User)
        .options(selectinload(User.organization), selectinload(User.user_roles).selectinload(UserRole.role))
        .where(User.id == user_id)
    ).scalar_one()
    record_audit_log(
        db,
        action="admin_user_role_updated",
        resource_type="user",
        resource_id=str(user_id),
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        details={"new_role": payload.role_name},
        ip_address=request.client.host if request.client else None,
    )
    return user_to_public_response(refreshed)


@router.post("/users/provision-admin", response_model=UserPublicResponse, status_code=status.HTTP_201_CREATED)
def provision_admin_by_admin(
    payload: ProvisionAdminRequest,
    request: Request,
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> UserPublicResponse:
    normalized_email = payload.email.strip().lower()
    if db.execute(select(User).where(User.email == normalized_email)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Email already registered.")

    org_id = current_user.organization_id
    if payload.organization_name:
        org_name = sanitize_text(payload.organization_name, allow_newlines=False)
        slug = "".join(c.lower() if c.isalnum() else "-" for c in org_name).strip("-") or "org"
        org = db.execute(select(Organization).where(Organization.slug == slug)).scalar_one_or_none()
        if not org:
            org = Organization(name=org_name, slug=slug)
            db.add(org)
            db.flush()
        org_id = org.id

    admin_role = db.execute(select(Role).where(Role.name == "administrator")).scalar_one()
    new_admin = User(
        organization_id=org_id,
        full_name=sanitize_text(payload.full_name, allow_newlines=False),
        email=normalized_email,
        password_hash=hash_password(payload.password),
        is_active=True,
        is_verified=True,
    )
    db.add(new_admin)
    db.flush()
    db.add(UserRole(user_id=new_admin.id, role_id=admin_role.id, assigned_by=current_user.id))
    db.commit()

    loaded = db.execute(
        select(User)
        .options(selectinload(User.organization), selectinload(User.user_roles).selectinload(UserRole.role))
        .where(User.id == new_admin.id)
    ).scalar_one()

    record_audit_log(
        db,
        action="admin_provisioned_by_admin",
        resource_type="user",
        resource_id=str(new_admin.id),
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        ip_address=request.client.host if request.client else None,
        status_code=201,
    )
    return user_to_public_response(loaded)


@router.get("/audit-logs")
def get_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    action: Optional[str] = Query(default=None),
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> list[dict]:
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"%{action}%"))
    logs = db.execute(stmt.order_by(AuditLog.created_at.desc()).limit(limit)).scalars().all()
    return [
        {
            "id": str(l.id),
            "user_id": str(l.user_id) if l.user_id else None,
            "action": l.action,
            "resource_type": l.resource_type,
            "resource_id": l.resource_id,
            "details_json": l.details_json,
            "ip_address": l.ip_address,
            "status_code": l.status_code,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]


@router.get("/system-health")
def system_health(
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict:
    settings = get_settings()
    return {
        "uptime_seconds": int(time.time() - APP_START_TIME),
        "environment": settings.environment,
        "database": check_database_health(),
        "redis": redis_coordinator.health(),
        "vector_store": vector_store.stats(),
        "embeddings": embedding_service.status(),
        "websocket_connections": ws_manager.active_connections_count(),
        "ai_status": get_runtime_ai_settings(db),
        "missing_env_vars": settings.missing_env_vars_summary(),
    }


@router.get("/config")
def get_system_config(
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict:
    settings = get_settings()
    rag_row = db.execute(select(SystemConfig).where(SystemConfig.key == "rag_settings")).scalar_one_or_none()
    rag_cfg = rag_row.value_json if rag_row else {"chunk_size": 750, "chunk_overlap": 120, "default_top_k": 6}
    return {
        "ai": get_runtime_ai_settings(db),
        "rag": rag_cfg,
        "missing_env_vars": settings.missing_env_vars_summary(),
        "env_var_reference": {
            "openai": "OPENAI_API_KEY",
            "gemini": "GEMINI_API_KEY",
            "anthropic": "ANTHROPIC_API_KEY",
            "openai_compatible": "OPENAI_COMPATIBLE_API_KEY + OPENAI_COMPATIBLE_BASE_URL",
            "tavily": "TAVILY_API_KEY",
            "serper": "SERPER_API_KEY",
            "brave": "BRAVE_SEARCH_API_KEY",
        },
    }


@router.put("/config")
def update_system_config(
    payload: SystemConfigUpdateRequest,
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict:
    ai_row = db.execute(select(SystemConfig).where(SystemConfig.key == "ai_settings")).scalar_one_or_none()
    ai_val = dict(ai_row.value_json) if ai_row else {}
    for field in ("llm_provider", "llm_model", "web_search_provider", "allow_dev_extractive_mode"):
        val = getattr(payload, field)
        if val is not None:
            ai_val[field] = val
    if ai_row:
        ai_row.value_json = ai_val
        ai_row.updated_by = current_user.id
    else:
        db.add(SystemConfig(key="ai_settings", value_json=ai_val, updated_by=current_user.id))

    rag_row = db.execute(select(SystemConfig).where(SystemConfig.key == "rag_settings")).scalar_one_or_none()
    rag_val = dict(rag_row.value_json) if rag_row else {"chunk_size": 750, "chunk_overlap": 120, "default_top_k": 6}
    for field in ("chunk_size", "chunk_overlap", "default_top_k"):
        val = getattr(payload, field)
        if val is not None:
            rag_val[field] = val
    if rag_row:
        rag_row.value_json = rag_val
        rag_row.updated_by = current_user.id
    else:
        db.add(SystemConfig(key="rag_settings", value_json=rag_val, updated_by=current_user.id))

    db.commit()
    record_audit_log(
        db,
        action="system_config_updated",
        resource_type="system_config",
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        details={"ai": ai_val, "rag": rag_val},
    )
    return get_system_config(current_user=current_user, db=db)


@router.post("/config/test-llm")
def test_llm_connection(
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict:
    ai = get_runtime_ai_settings(db)
    if not ai["llm_configured"]:
        return {
            "ok": False,
            "provider": ai["llm_provider"],
            "error": "Required API key environment variable is not set.",
        }
    try:
        model = get_chat_model(ai["llm_provider"], ai["llm_model"])
        resp = model.invoke("Reply with the single word: OK")
        return {"ok": True, "provider": ai["llm_provider"], "model": ai["llm_model"], "reply": str(resp.content)[:80]}
    except Exception as exc:
        return {"ok": False, "provider": ai["llm_provider"], "error": str(exc)}


@router.post("/config/test-search")
def test_search_connection(
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict:
    ai = get_runtime_ai_settings(db)
    res = perform_web_search("LangGraph multi agent systems", provider_override=ai["web_search_provider"], max_results=2)
    return {
        "ok": bool(res.get("configured") and not res.get("error")),
        "provider": ai["web_search_provider"],
        "results_count": len(res.get("results", [])),
        "error": res.get("error") or res.get("message"),
    }
