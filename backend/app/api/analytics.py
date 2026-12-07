from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.analytics.service import (
    get_agent_analytics,
    get_overview_analytics,
    get_platform_analytics,
    get_research_analytics,
    get_security_analytics,
    get_team_analytics,
)
from app.auth.dependencies import get_current_user, require_roles
from app.database.session import get_db
from app.models import User

router = APIRouter(prefix="/analytics", tags=["Real-Time Analytics"])


@router.get("/overview")
def overview_analytics(
    days: int = Query(default=30, ge=1, le=365),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return get_overview_analytics(db, current_user, days=days)


@router.get("/research")
def research_analytics(
    days: int = Query(default=30, ge=1, le=365),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return get_research_analytics(db, current_user, days=days)


@router.get("/agents")
def agent_analytics(
    days: int = Query(default=30, ge=1, le=365),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return get_agent_analytics(db, current_user, days=days)


@router.get("/team")
def team_analytics(
    days: int = Query(default=30, ge=1, le=365),
    current_user: User = Depends(require_roles("team_manager", "administrator")),
    db: Session = Depends(get_db),
) -> dict:
    return get_team_analytics(db, current_user, days=days)


@router.get("/security")
def security_analytics(
    days: int = Query(default=30, ge=1, le=365),
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict:
    return get_security_analytics(db, days=days)


@router.get("/platform")
def platform_analytics(
    days: int = Query(default=30, ge=1, le=365),
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict:
    return get_platform_analytics(db, days=days)
