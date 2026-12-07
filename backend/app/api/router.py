from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.agents.llm_factory import get_runtime_ai_settings
from app.api import (
    admin,
    agents,
    analytics,
    auth,
    documents,
    notifications,
    reports,
    research,
    security,
    teams,
    users,
)
from app.auth.dependencies import get_current_user
from app.core.config import get_settings
from app.database.session import check_database_health, get_db
from app.models import User

api_router = APIRouter()

api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(documents.router)
api_router.include_router(research.router)
api_router.include_router(agents.router)
api_router.include_router(reports.router)
api_router.include_router(teams.router)
api_router.include_router(analytics.router)
api_router.include_router(security.router)
api_router.include_router(notifications.router)
api_router.include_router(admin.router)


@api_router.get("/health", tags=["System"])
def health_check() -> dict:
    db_health = check_database_health()
    return {
        "status": "ok" if db_health["status"] == "healthy" else "degraded",
        "service": "ResearchIQ API",
        "database": db_health,
    }


@api_router.get("/system/ai-status", tags=["System"])
def ai_configuration_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Safe non-secret status explaining configured providers and missing env variables."""
    settings = get_settings()
    return {
        "ai": get_runtime_ai_settings(db),
        "missing_env_vars": settings.missing_env_vars_summary(),
    }
