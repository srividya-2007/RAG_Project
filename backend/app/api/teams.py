from __future__ import annotations

import asyncio
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.auth.dependencies import get_current_user, require_permissions
from app.database.session import get_db
from app.models import ResearchTask, Team, TeamMember, User, UserRole
from app.schemas.team import (
    TeamCreateRequest,
    TeamMemberAddRequest,
    TeamMemberInfo,
    TeamResponse,
    TeamTaskAssignRequest,
)
from app.security.sanitization import sanitize_text
from app.services.notification_service import create_notification
from app.workflows.runner import execute_research_task_async

router = APIRouter(prefix="/teams", tags=["Team Management"])


def _team_to_response(team: Team) -> TeamResponse:
    members = []
    for m in team.members:
        if m.user:
            members.append(
                TeamMemberInfo(
                    user_id=m.user.id,
                    full_name=m.user.full_name,
                    email=m.user.email,
                    primary_role=m.user.primary_role,
                    role_in_team=m.role_in_team,
                    joined_at=m.joined_at,
                )
            )
    return TeamResponse(
        id=team.id,
        organization_id=team.organization_id,
        name=team.name,
        description=team.description,
        manager_id=team.manager_id,
        created_at=team.created_at,
        members=members,
    )


@router.get("/org-members")
def list_org_members(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    users = db.execute(
        select(User)
        .options(selectinload(User.user_roles).selectinload(UserRole.role))
        .where(User.organization_id == current_user.organization_id, User.is_active.is_(True))
        .order_by(User.full_name.asc())
    ).scalars().unique().all()
    return [
        {
            "id": str(u.id),
            "full_name": u.full_name,
            "email": u.email,
            "primary_role": u.primary_role,
        }
        for u in users
    ]


@router.get("", response_model=list[TeamResponse])
def list_teams(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TeamResponse]:
    teams = db.execute(
        select(Team)
        .options(
            selectinload(Team.members)
            .selectinload(TeamMember.user)
            .selectinload(User.user_roles)
            .selectinload(UserRole.role)
        )
        .where(Team.organization_id == current_user.organization_id)
        .order_by(Team.created_at.desc())
    ).scalars().unique().all()
    return [_team_to_response(t) for t in teams]


@router.post("", response_model=TeamResponse, status_code=status.HTTP_201_CREATED)
def create_team(
    payload: TeamCreateRequest,
    current_user: User = Depends(require_permissions("teams:manage")),
    db: Session = Depends(get_db),
) -> TeamResponse:
    team = Team(
        organization_id=current_user.organization_id,
        name=sanitize_text(payload.name, allow_newlines=False),
        description=sanitize_text(payload.description or ""),
        manager_id=current_user.id,
    )
    db.add(team)
    db.flush()
    db.add(TeamMember(team_id=team.id, user_id=current_user.id, role_in_team="manager"))
    db.commit()

    loaded = db.execute(
        select(Team)
        .options(
            selectinload(Team.members)
            .selectinload(TeamMember.user)
            .selectinload(User.user_roles)
            .selectinload(UserRole.role)
        )
        .where(Team.id == team.id)
    ).scalar_one()
    return _team_to_response(loaded)


@router.post("/{team_id}/members", response_model=TeamResponse)
def add_team_member(
    team_id: uuid.UUID,
    payload: TeamMemberAddRequest,
    current_user: User = Depends(require_permissions("teams:manage")),
    db: Session = Depends(get_db),
) -> TeamResponse:
    team = db.execute(
        select(Team).where(Team.id == team_id, Team.organization_id == current_user.organization_id)
    ).scalar_one_or_none()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found.")

    member_user = db.execute(
        select(User).where(
            User.id == payload.user_id,
            User.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not member_user:
        raise HTTPException(status_code=404, detail="User not found in organization.")

    existing = db.execute(
        select(TeamMember).where(
            TeamMember.team_id == team_id, TeamMember.user_id == payload.user_id
        )
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="User is already a member of this team.")

    db.add(
        TeamMember(
            team_id=team_id,
            user_id=payload.user_id,
            role_in_team=sanitize_text(payload.role_in_team, allow_newlines=False) or "member",
        )
    )
    db.commit()

    create_notification(
        db,
        user_id=member_user.id,
        organization_id=current_user.organization_id,
        category="team_membership",
        title="Added to Research Team",
        message=f"You have been added to team '{team.name}' by {current_user.full_name}.",
        severity="info",
        link="/teams",
    )

    loaded = db.execute(
        select(Team)
        .options(
            selectinload(Team.members)
            .selectinload(TeamMember.user)
            .selectinload(User.user_roles)
            .selectinload(UserRole.role)
        )
        .where(Team.id == team.id)
    ).scalar_one()
    return _team_to_response(loaded)


@router.delete("/{team_id}/members/{user_id}")
def remove_team_member(
    team_id: uuid.UUID,
    user_id: uuid.UUID,
    current_user: User = Depends(require_permissions("teams:manage")),
    db: Session = Depends(get_db),
) -> dict:
    membership = db.execute(
        select(TeamMember)
        .join(Team, Team.id == TeamMember.team_id)
        .where(
            TeamMember.team_id == team_id,
            TeamMember.user_id == user_id,
            Team.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not membership:
        raise HTTPException(status_code=404, detail="Team membership not found.")
    db.delete(membership)
    db.commit()
    return {"message": "Member removed from team."}


@router.post("/{team_id}/assign-task", status_code=status.HTTP_201_CREATED)
async def assign_team_task(
    team_id: uuid.UUID,
    payload: TeamTaskAssignRequest,
    run_immediately: bool = False,
    current_user: User = Depends(require_permissions("tasks:assign")),
    db: Session = Depends(get_db),
) -> dict:
    team = db.execute(
        select(Team).where(Team.id == team_id, Team.organization_id == current_user.organization_id)
    ).scalar_one_or_none()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found.")

    assignee = db.execute(
        select(User).where(
            User.id == payload.assignee_id,
            User.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not assignee:
        raise HTTPException(status_code=404, detail="Assignee not found in organization.")

    task = ResearchTask(
        user_id=assignee.id,
        organization_id=current_user.organization_id,
        assigned_by=current_user.id,
        team_id=team.id,
        title=sanitize_text(payload.title, allow_newlines=False),
        query=sanitize_text(payload.query),
        category=sanitize_text(payload.category, allow_newlines=False) or "team_assignment",
        mode=payload.mode if payload.mode in {"quick", "deep", "document", "comparative", "fact_verification"} else "deep",
        status="pending",
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    create_notification(
        db,
        user_id=assignee.id,
        organization_id=current_user.organization_id,
        category="task_assigned",
        title="New Research Task Assigned",
        message=f"{current_user.full_name} assigned '{task.title}' to you in team '{team.name}'.",
        severity="info",
        link=f"/workspace?task={task.id}",
        metadata={"task_id": str(task.id), "team_id": str(team.id)},
    )

    if run_immediately:
        asyncio.create_task(execute_research_task_async(task.id, generate_report=True))

    return {
        "task_id": str(task.id),
        "title": task.title,
        "assignee_id": str(assignee.id),
        "status": task.status,
    }
