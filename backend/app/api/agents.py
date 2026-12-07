from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.agents.nodes import cancellation_registry
from app.api.research import create_and_launch_research_task, task_to_response
from app.auth.dependencies import require_permissions
from app.database.session import get_db
from app.models import AgentExecution, ResearchTask, User
from app.schemas.research import AgentExecutionResponse, ResearchQueryRequest, ResearchTaskResponse

router = APIRouter(prefix="/agents", tags=["Multi-Agent Workflows"])


@router.post("/execute", response_model=ResearchTaskResponse, status_code=status.HTTP_201_CREATED)
async def execute_agent_workflow(
    payload: ResearchQueryRequest,
    request: Request,
    wait: bool = Query(default=False),
    current_user: User = Depends(require_permissions("research:run")),
    db: Session = Depends(get_db),
) -> ResearchTaskResponse:
    return await create_and_launch_research_task(
        db,
        user=current_user,
        payload=payload,
        wait=wait,
        ip_address=request.client.host if request.client else None,
    )


@router.get("/status/{task_id}", response_model=ResearchTaskResponse)
def get_agent_workflow_status(
    task_id: uuid.UUID,
    current_user: User = Depends(require_permissions("research:view")),
    db: Session = Depends(get_db),
) -> ResearchTaskResponse:
    task = db.execute(
        select(ResearchTask)
        .options(selectinload(ResearchTask.agent_executions))
        .where(
            ResearchTask.id == task_id,
            ResearchTask.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Agent workflow task not found.")
    if (
        task.user_id != current_user.id
        and "administrator" not in current_user.role_names
        and "team_manager" not in current_user.role_names
    ):
        raise HTTPException(status_code=403, detail="Access denied.")
    return task_to_response(task)


@router.get("/executions", response_model=list[AgentExecutionResponse])
def list_agent_executions(
    limit: int = Query(default=60, ge=1, le=300),
    current_user: User = Depends(require_permissions("research:view")),
    db: Session = Depends(get_db),
) -> list[AgentExecutionResponse]:
    stmt = select(AgentExecution).where(
        AgentExecution.organization_id == current_user.organization_id
    )
    if "administrator" not in current_user.role_names and "team_manager" not in current_user.role_names:
        stmt = stmt.where(AgentExecution.user_id == current_user.id)
    rows = db.execute(
        stmt.order_by(AgentExecution.started_at.desc().nullslast()).limit(limit)
    ).scalars().all()
    return [
        AgentExecutionResponse(
            id=e.id,
            task_id=e.task_id,
            agent_name=e.agent_name,
            step_order=e.step_order,
            status=e.status,
            retry_count=e.retry_count,
            input_summary=e.input_summary,
            output_summary=e.output_summary,
            structured_output_json=e.structured_output_json,
            tokens_used=e.tokens_used,
            duration_ms=e.duration_ms,
            error_message=e.error_message,
            started_at=e.started_at,
            completed_at=e.completed_at,
        )
        for e in rows
    ]


@router.post("/cancel/{task_id}")
def cancel_agent_workflow(
    task_id: uuid.UUID,
    current_user: User = Depends(require_permissions("research:run")),
    db: Session = Depends(get_db),
) -> dict:
    task = db.execute(
        select(ResearchTask).where(
            ResearchTask.id == task_id,
            ResearchTask.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    if task.user_id != current_user.id and "administrator" not in current_user.role_names:
        raise HTTPException(status_code=403, detail="Cannot cancel another user's task.")

    cancellation_registry.request_cancel(str(task_id))
    if task.status in {"pending", "running"}:
        task.status = "cancelled"
        db.commit()
    return {"message": "Cancellation requested.", "task_id": str(task_id), "status": task.status}
