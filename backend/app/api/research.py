from __future__ import annotations

import asyncio
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.agents.llm_factory import get_runtime_ai_settings
from app.auth.dependencies import get_current_user, require_permissions
from app.database.session import get_db
from app.models import (
    Conversation,
    MemoryRecord,
    Message,
    ResearchNote,
    ResearchTask,
    User,
)
from app.schemas.research import (
    AgentExecutionResponse,
    ConversationResponse,
    MemoryRecordResponse,
    MessageResponse,
    ResearchNoteCreate,
    ResearchNoteResponse,
    ResearchQueryRequest,
    ResearchTaskResponse,
)
from app.security.audit import record_audit_log
from app.security.sanitization import sanitize_text
from app.workflows.runner import execute_research_task_async

router = APIRouter(prefix="/research", tags=["AI Research Workspace"])


def task_to_response(task: ResearchTask) -> ResearchTaskResponse:
    return ResearchTaskResponse(
        id=task.id,
        user_id=task.user_id,
        organization_id=task.organization_id,
        conversation_id=task.conversation_id,
        assigned_by=task.assigned_by,
        team_id=task.team_id,
        title=task.title,
        query=task.query,
        category=task.category,
        mode=task.mode,
        status=task.status,
        execution_mode=task.execution_mode,
        current_agent=task.current_agent,
        progress_percent=task.progress_percent,
        total_tokens=task.total_tokens,
        duration_ms=task.duration_ms,
        confidence_score=task.confidence_score,
        verification_status=task.verification_status,
        verification_summary_json=task.verification_summary_json,
        result_summary=task.result_summary,
        citations_json=task.citations_json,
        attached_document_ids=task.attached_document_ids,
        error_message=task.error_message,
        created_at=task.created_at,
        completed_at=task.completed_at,
        agent_executions=[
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
            for e in sorted(task.agent_executions, key=lambda x: x.step_order)
        ],
    )


async def create_and_launch_research_task(
    db: Session,
    *,
    user: User,
    payload: ResearchQueryRequest,
    wait: bool = False,
    ip_address: Optional[str] = None,
) -> ResearchTaskResponse:
    cleaned_query = sanitize_text(payload.query)
    if len(cleaned_query) < 3:
        raise HTTPException(status_code=400, detail="Research query is too short.")

    conv: Optional[Conversation] = None
    if payload.conversation_id:
        conv = db.execute(
            select(Conversation).where(
                Conversation.id == payload.conversation_id,
                Conversation.user_id == user.id,
                Conversation.organization_id == user.organization_id,
            )
        ).scalar_one_or_none()
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found.")
    else:
        conv = Conversation(
            user_id=user.id,
            organization_id=user.organization_id,
            title=cleaned_query[:120],
            mode=payload.mode,
            memory_enabled=payload.use_memory,
        )
        db.add(conv)
        db.flush()

    ai_cfg = get_runtime_ai_settings(db)
    task = ResearchTask(
        user_id=user.id,
        organization_id=user.organization_id,
        conversation_id=conv.id,
        title=cleaned_query[:140],
        query=cleaned_query,
        category=sanitize_text(payload.category, allow_newlines=False) or "general",
        mode=payload.mode,
        status="pending",
        execution_mode="llm" if ai_cfg["llm_configured"] else "development_extractive",
        attached_document_ids=[str(d) for d in payload.document_ids],
    )
    db.add(task)
    db.flush()

    db.add(
        Message(
            conversation_id=conv.id,
            task_id=task.id,
            role="user",
            content=cleaned_query,
        )
    )
    db.commit()

    record_audit_log(
        db,
        action="research_query_submitted",
        resource_type="research_task",
        resource_id=str(task.id),
        user_id=user.id,
        organization_id=user.organization_id,
        details={"mode": payload.mode, "category": task.category},
        ip_address=ip_address,
        status_code=201,
    )

    if wait:
        await execute_research_task_async(task.id, generate_report=payload.generate_report)
        db.expire_all()
    else:
        asyncio.create_task(
            execute_research_task_async(task.id, generate_report=payload.generate_report)
        )

    refreshed = db.execute(
        select(ResearchTask)
        .options(selectinload(ResearchTask.agent_executions))
        .where(ResearchTask.id == task.id)
    ).scalar_one()
    return task_to_response(refreshed)


@router.post("/query", response_model=ResearchTaskResponse, status_code=status.HTTP_201_CREATED)
async def submit_research_query(
    payload: ResearchQueryRequest,
    request: Request,
    wait: bool = Query(default=False, description="Wait for workflow completion before returning"),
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


@router.get("/history", response_model=list[ResearchTaskResponse])
def get_research_history(
    mode: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=40, ge=1, le=200),
    current_user: User = Depends(require_permissions("research:view")),
    db: Session = Depends(get_db),
) -> list[ResearchTaskResponse]:
    stmt = (
        select(ResearchTask)
        .options(selectinload(ResearchTask.agent_executions))
        .where(ResearchTask.organization_id == current_user.organization_id)
    )
    if "administrator" not in current_user.role_names and "team_manager" not in current_user.role_names:
        stmt = stmt.where(ResearchTask.user_id == current_user.id)
    if mode:
        stmt = stmt.where(ResearchTask.mode == mode)
    if status_filter:
        stmt = stmt.where(ResearchTask.status == status_filter)

    tasks = db.execute(stmt.order_by(ResearchTask.created_at.desc()).limit(limit)).scalars().unique().all()
    return [task_to_response(t) for t in tasks]


@router.get("/conversations/list", response_model=list[ConversationResponse])
def list_conversations(
    saved_only: bool = Query(default=False),
    current_user: User = Depends(require_permissions("research:view")),
    db: Session = Depends(get_db),
) -> list[ConversationResponse]:
    stmt = (
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(
            Conversation.user_id == current_user.id,
            Conversation.organization_id == current_user.organization_id,
        )
    )
    if saved_only:
        stmt = stmt.where(Conversation.is_saved.is_(True))
    convs = db.execute(stmt.order_by(Conversation.updated_at.desc()).limit(50)).scalars().unique().all()
    return [
        ConversationResponse(
            id=c.id,
            title=c.title,
            mode=c.mode,
            memory_enabled=c.memory_enabled,
            is_saved=c.is_saved,
            created_at=c.created_at,
            updated_at=c.updated_at,
            messages=[
                MessageResponse(
                    id=m.id,
                    conversation_id=m.conversation_id,
                    task_id=m.task_id,
                    role=m.role,
                    content=m.content,
                    citations_json=m.citations_json,
                    verification_json=m.verification_json,
                    created_at=m.created_at,
                )
                for m in c.messages
            ],
        )
        for c in convs
    ]


@router.put("/conversations/{conversation_id}/save")
def toggle_save_conversation(
    conversation_id: uuid.UUID,
    is_saved: bool = Query(default=True),
    current_user: User = Depends(require_permissions("research:view")),
    db: Session = Depends(get_db),
) -> dict:
    conv = db.execute(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
        )
    ).scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    conv.is_saved = is_saved
    db.commit()
    return {"id": str(conv.id), "is_saved": conv.is_saved}


@router.get("/memory/list", response_model=list[MemoryRecordResponse])
def list_memories(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MemoryRecordResponse]:
    rows = db.execute(
        select(MemoryRecord)
        .where(
            MemoryRecord.user_id == current_user.id,
            MemoryRecord.organization_id == current_user.organization_id,
        )
        .order_by(MemoryRecord.created_at.desc())
        .limit(50)
    ).scalars().all()
    return [
        MemoryRecordResponse(
            id=r.id,
            category=r.category,
            key_topic=r.key_topic,
            summary_content=r.summary_content,
            user_consented=r.user_consented,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.delete("/memory/{memory_id}")
def delete_memory(
    memory_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    row = db.execute(
        select(MemoryRecord).where(
            MemoryRecord.id == memory_id,
            MemoryRecord.user_id == current_user.id,
        )
    ).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Memory record not found.")
    db.delete(row)
    db.commit()
    return {"message": "Memory record deleted."}


@router.get("/notes/list", response_model=list[ResearchNoteResponse])
def list_notes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ResearchNoteResponse]:
    notes = db.execute(
        select(ResearchNote)
        .where(
            ResearchNote.user_id == current_user.id,
            ResearchNote.organization_id == current_user.organization_id,
        )
        .order_by(ResearchNote.updated_at.desc())
    ).scalars().all()
    return [
        ResearchNoteResponse(
            id=n.id,
            document_id=n.document_id,
            title=n.title,
            content=n.content,
            tags_json=n.tags_json,
            created_at=n.created_at,
            updated_at=n.updated_at,
        )
        for n in notes
    ]


@router.post("/notes", response_model=ResearchNoteResponse, status_code=status.HTTP_201_CREATED)
def create_note(
    payload: ResearchNoteCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResearchNoteResponse:
    note = ResearchNote(
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        document_id=payload.document_id,
        title=sanitize_text(payload.title, allow_newlines=False),
        content=sanitize_text(payload.content),
        tags_json=[sanitize_text(t, allow_newlines=False) for t in payload.tags if t.strip()],
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return ResearchNoteResponse(
        id=note.id,
        document_id=note.document_id,
        title=note.title,
        content=note.content,
        tags_json=note.tags_json,
        created_at=note.created_at,
        updated_at=note.updated_at,
    )


@router.delete("/notes/{note_id}")
def delete_note(
    note_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    note = db.execute(
        select(ResearchNote).where(
            ResearchNote.id == note_id,
            ResearchNote.user_id == current_user.id,
        )
    ).scalar_one_or_none()
    if not note:
        raise HTTPException(status_code=404, detail="Note not found.")
    db.delete(note)
    db.commit()
    return {"message": "Note deleted."}


@router.get("/{task_id}", response_model=ResearchTaskResponse)
def get_research_task(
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
        raise HTTPException(status_code=404, detail="Research task not found.")
    if (
        task.user_id != current_user.id
        and "administrator" not in current_user.role_names
        and "team_manager" not in current_user.role_names
    ):
        raise HTTPException(status_code=403, detail="Access denied to this research task.")
    return task_to_response(task)


@router.delete("/{task_id}")
def delete_research_task(
    task_id: uuid.UUID,
    current_user: User = Depends(require_permissions("research:view")),
    db: Session = Depends(get_db),
) -> dict:
    task = db.execute(
        select(ResearchTask).where(
            ResearchTask.id == task_id,
            ResearchTask.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Research task not found.")
    if task.user_id != current_user.id and "administrator" not in current_user.role_names:
        raise HTTPException(status_code=403, detail="Cannot delete another user's research task.")
    db.delete(task)
    db.commit()
    return {"message": "Research task deleted."}
