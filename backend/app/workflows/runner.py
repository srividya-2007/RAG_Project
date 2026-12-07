from __future__ import annotations

import asyncio
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select

from app.agents.graph import research_graph
from app.agents.llm_factory import get_runtime_ai_settings
from app.agents.nodes import (
    ConfigurationRequiredException,
    TaskCancelledException,
    cancellation_registry,
)
from app.core.config import get_settings
from app.core.websocket_manager import ws_manager
from app.database.session import SessionLocal
from app.models import ApiUsage, Message, Report, ReportSource, ResearchTask
from app.services.notification_service import create_notification

logger = logging.getLogger(__name__)


def _dedupe_citations(citations: list[dict]) -> list[dict]:
    seen: set[tuple] = set()
    unique: list[dict] = []
    for c in citations:
        key = (c.get("source_type"), c.get("document_id"), c.get("url"), c.get("page_or_section"))
        if key not in seen:
            seen.add(key)
            unique.append(c)
    return unique


async def execute_research_task_async(task_id: uuid.UUID, generate_report: bool = False) -> None:
    """Execute a ResearchTask through LangGraph in a worker thread with live WebSocket broadcasts."""
    settings = get_settings()
    start_t = time.perf_counter()

    db = SessionLocal()
    try:
        task = db.execute(select(ResearchTask).where(ResearchTask.id == task_id)).scalar_one_or_none()
        if not task:
            return

        if cancellation_registry.is_cancelled(str(task_id)):
            task.status = "cancelled"
            task.completed_at = datetime.now(timezone.utc)
            db.commit()
            return

        ai_cfg = get_runtime_ai_settings(db)
        task.status = "running"
        task.progress_percent = 5
        task.execution_mode = "llm" if ai_cfg["llm_configured"] else "development_extractive"
        db.commit()

        await ws_manager.broadcast(
            f"task:{task_id}",
            {
                "type": "task_started",
                "task_id": str(task_id),
                "mode": task.mode,
                "execution_mode": task.execution_mode,
            },
        )

        initial_state = {
            "task_id": str(task.id),
            "user_id": str(task.user_id),
            "organization_id": str(task.organization_id),
            "conversation_id": str(task.conversation_id) if task.conversation_id else None,
            "query": task.query,
            "mode": task.mode,
            "category": task.category,
            "document_ids": [str(d) for d in (task.attached_document_ids or [])],
            "use_memory": True,
            "generate_report": generate_report,
            "llm_provider": ai_cfg["llm_provider"],
            "llm_model": ai_cfg["llm_model"],
            "web_search_provider": ai_cfg["web_search_provider"],
            "llm_configured": ai_cfg["llm_configured"],
            "web_search_configured": ai_cfg["web_search_configured"],
            "allow_dev_extractive_mode": ai_cfg["allow_dev_extractive_mode"],
            "citations": [],
            "errors": [],
            "total_tokens": 0,
        }
    finally:
        db.close()

    try:
        final_state = await asyncio.to_thread(
            research_graph.invoke,
            initial_state,
            {"recursion_limit": settings.max_graph_steps},
        )
    except TaskCancelledException:
        db = SessionLocal()
        try:
            task = db.execute(select(ResearchTask).where(ResearchTask.id == task_id)).scalar_one_or_none()
            if task:
                task.status = "cancelled"
                task.completed_at = datetime.now(timezone.utc)
                task.duration_ms = int((time.perf_counter() - start_t) * 1000)
                db.commit()
            await ws_manager.broadcast(
                f"task:{task_id}", {"type": "task_cancelled", "task_id": str(task_id)}
            )
        finally:
            db.close()
        cancellation_registry.clear(str(task_id))
        return
    except ConfigurationRequiredException as exc:
        db = SessionLocal()
        try:
            task = db.execute(select(ResearchTask).where(ResearchTask.id == task_id)).scalar_one_or_none()
            if task:
                task.status = "failed"
                task.error_message = str(exc)
                task.completed_at = datetime.now(timezone.utc)
                task.duration_ms = int((time.perf_counter() - start_t) * 1000)
                db.commit()
                create_notification(
                    db,
                    user_id=task.user_id,
                    organization_id=task.organization_id,
                    category="agent_failure",
                    title="Configuration Required",
                    message=str(exc),
                    severity="warning",
                    link="/configuration",
                )
            await ws_manager.broadcast(
                f"task:{task_id}",
                {"type": "task_failed", "task_id": str(task_id), "error": str(exc)},
            )
        finally:
            db.close()
        return
    except Exception as exc:
        logger.exception("Research workflow failed for task %s", task_id)
        db = SessionLocal()
        try:
            task = db.execute(select(ResearchTask).where(ResearchTask.id == task_id)).scalar_one_or_none()
            if task:
                task.status = "failed"
                task.error_message = str(exc)
                task.completed_at = datetime.now(timezone.utc)
                task.duration_ms = int((time.perf_counter() - start_t) * 1000)
                db.commit()
                create_notification(
                    db,
                    user_id=task.user_id,
                    organization_id=task.organization_id,
                    category="agent_failure",
                    title="Research Workflow Failed",
                    message=f"Task '{task.title}' encountered an error: {exc}",
                    severity="error",
                    link="/workspace",
                )
            await ws_manager.broadcast(
                f"task:{task_id}",
                {"type": "task_failed", "task_id": str(task_id), "error": str(exc)},
            )
        finally:
            db.close()
        return

    elapsed_ms = int((time.perf_counter() - start_t) * 1000)
    db = SessionLocal()
    try:
        task = db.execute(select(ResearchTask).where(ResearchTask.id == task_id)).scalar_one_or_none()
        if not task:
            return

        citations = _dedupe_citations(final_state.get("citations", []))
        fc = final_state.get("fact_checks", {})
        final_answer = final_state.get("final_answer", "")
        draft = final_state.get("report_draft", {})
        total_tokens = int(final_state.get("total_tokens", 0))

        task.status = "completed"
        task.progress_percent = 100
        task.execution_mode = final_state.get("execution_mode", task.execution_mode)
        task.total_tokens = total_tokens
        task.duration_ms = elapsed_ms
        task.confidence_score = float(fc.get("confidence_score", 0.0))
        task.verification_status = str(fc.get("overall_status", "pending"))
        task.verification_summary_json = fc
        task.result_summary = final_answer
        task.citations_json = citations
        task.completed_at = datetime.now(timezone.utc)

        if task.conversation_id:
            db.add(
                Message(
                    conversation_id=task.conversation_id,
                    task_id=task.id,
                    role="assistant",
                    content=final_answer,
                    citations_json=citations,
                    verification_json=fc,
                )
            )

        if total_tokens > 0:
            db.add(
                ApiUsage(
                    user_id=task.user_id,
                    organization_id=task.organization_id,
                    endpoint="/api/research/query",
                    method="LLM",
                    status_code=200,
                    response_time_ms=float(elapsed_ms),
                    tokens_consumed=total_tokens,
                    model_name=initial_state["llm_model"],
                    provider=initial_state["llm_provider"],
                )
            )

        created_report_id: Optional[str] = None
        if generate_report or task.mode == "deep":
            report = Report(
                user_id=task.user_id,
                organization_id=task.organization_id,
                team_id=task.team_id,
                research_task_id=task.id,
                title=draft.get("title") or task.title,
                executive_summary=draft.get("executive_summary", ""),
                research_question=task.query,
                methodology=draft.get("methodology", ""),
                key_findings_json=draft.get("key_findings", []),
                analysis_text=final_state.get("analysis", {}).get("analytical_insights", ""),
                verified_claims_json=fc.get("claims", []),
                limitations=draft.get("limitations", ""),
                conclusion=draft.get("conclusion", ""),
                status="draft",
                quality_score=round(float(fc.get("confidence_score", 0.0)) * 100.0, 1),
            )
            db.add(report)
            db.flush()
            for cit in citations:
                doc_uuid = uuid.UUID(cit["document_id"]) if cit.get("document_id") else None
                db.add(
                    ReportSource(
                        report_id=report.id,
                        source_type=cit.get("source_type", "document"),
                        document_id=doc_uuid,
                        title=cit.get("title", "Source"),
                        url=cit.get("url"),
                        page_or_section=cit.get("page_or_section"),
                        excerpt=cit.get("excerpt", ""),
                        relevance_score=float(cit.get("relevance_score", 0.0)),
                        publication_date=cit.get("publication_date"),
                        verification_status=cit.get("verification_status", "cited"),
                    )
                )
            created_report_id = str(report.id)

        db.commit()

        create_notification(
            db,
            user_id=task.user_id,
            organization_id=task.organization_id,
            category="research_completed",
            title="Research Workflow Completed",
            message=f"'{task.title}' finished in {elapsed_ms} ms with {len(citations)} cited source(s).",
            severity="success",
            link=f"/workspace?task={task.id}",
            metadata={"task_id": str(task.id), "report_id": created_report_id},
        )

        await ws_manager.broadcast(
            f"task:{task_id}",
            {
                "type": "task_completed",
                "task_id": str(task_id),
                "status": "completed",
                "duration_ms": elapsed_ms,
                "citations_count": len(citations),
                "verification_status": task.verification_status,
                "report_id": created_report_id,
            },
        )
        await ws_manager.broadcast(
            f"org:{task.organization_id}:analytics",
            {"type": "analytics_refresh", "source": "research_completed", "task_id": str(task_id)},
        )
    finally:
        cancellation_registry.clear(str(task_id))
        db.close()
