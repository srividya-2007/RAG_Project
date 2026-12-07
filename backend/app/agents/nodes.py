from __future__ import annotations

import asyncio
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.llm_factory import get_chat_model
from app.agents.state import (
    AnalysisOutput,
    ClaimVerificationItem,
    FactCheckOutput,
    ReportDraftOutput,
    ResearchState,
    SupervisorPlan,
)
from app.agents.web_search import perform_web_search
from app.core.config import get_settings
from app.core.websocket_manager import ws_manager
from app.database.session import SessionLocal
from app.models import AgentExecution, MemoryRecord, ResearchTask, User
from app.rag.pipeline import hybrid_retrieve

logger = logging.getLogger(__name__)


class TaskCancelledException(Exception):
    """Raised when a user cancels an active multi-agent task."""


class ConfigurationRequiredException(Exception):
    """Raised when an external API key is absent and dev extractive mode is disabled."""


class CancellationRegistry:
    """Thread/async-safe cancellation tracker for running research tasks."""

    def __init__(self) -> None:
        self._cancelled_ids: set[str] = set()

    def request_cancel(self, task_id: str) -> None:
        self._cancelled_ids.add(str(task_id))

    def is_cancelled(self, task_id: str) -> bool:
        return str(task_id) in self._cancelled_ids

    def clear(self, task_id: str) -> None:
        self._cancelled_ids.discard(str(task_id))


cancellation_registry = CancellationRegistry()


def _emit_ws_sync(room: str, payload: dict[str, Any]) -> None:
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(ws_manager.broadcast(room, payload))
    except RuntimeError:
        pass


def _update_agent_step_db(
    *,
    task_id: uuid.UUID,
    user_id: uuid.UUID,
    org_id: uuid.UUID,
    agent_name: str,
    step_order: int,
    status: str,
    retry_count: int = 0,
    input_summary: str = "",
    output_summary: str = "",
    structured_output: Optional[dict[str, Any]] = None,
    tokens_used: int = 0,
    duration_ms: int = 0,
    error_message: Optional[str] = None,
    progress_percent: int = 0,
) -> None:
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        row = db.execute(
            select(AgentExecution).where(
                AgentExecution.task_id == task_id,
                AgentExecution.agent_name == agent_name,
            )
        ).scalar_one_or_none()
        if not row:
            row = AgentExecution(
                task_id=task_id,
                user_id=user_id,
                organization_id=org_id,
                agent_name=agent_name,
                step_order=step_order,
                started_at=now,
            )
            db.add(row)

        row.status = status
        row.retry_count = retry_count
        if input_summary:
            row.input_summary = input_summary[:2000]
        if output_summary:
            row.output_summary = output_summary[:2000]
        if structured_output is not None:
            row.structured_output_json = structured_output
        row.tokens_used = tokens_used
        row.duration_ms = duration_ms
        row.error_message = error_message
        if status in {"completed", "failed", "skipped", "cancelled"}:
            row.completed_at = now

        task = db.execute(select(ResearchTask).where(ResearchTask.id == task_id)).scalar_one_or_none()
        if task:
            task.current_agent = agent_name
            if progress_percent > task.progress_percent:
                task.progress_percent = progress_percent

        db.commit()

        _emit_ws_sync(
            f"task:{task_id}",
            {
                "type": "agent_execution_update",
                "task_id": str(task_id),
                "agent_name": agent_name,
                "step_order": step_order,
                "status": status,
                "retry_count": retry_count,
                "output_summary": output_summary[:400],
                "tokens_used": tokens_used,
                "duration_ms": duration_ms,
                "error_message": error_message,
                "progress_percent": progress_percent,
                "timestamp": now.isoformat(),
            },
        )
    finally:
        db.close()


def _run_with_guardrails(
    state: ResearchState,
    *,
    agent_name: str,
    step_order: int,
    progress_percent: int,
    input_summary: str,
    fn: Callable[[], Dict[str, Any]],
) -> Dict[str, Any]:
    task_id_str = state["task_id"]
    task_id = uuid.UUID(task_id_str)
    user_id = uuid.UUID(state["user_id"])
    org_id = uuid.UUID(state["organization_id"])
    settings = get_settings()

    if cancellation_registry.is_cancelled(task_id_str):
        _update_agent_step_db(
            task_id=task_id,
            user_id=user_id,
            org_id=org_id,
            agent_name=agent_name,
            step_order=step_order,
            status="cancelled",
            input_summary=input_summary,
            output_summary="Cancelled prior to execution.",
            progress_percent=progress_percent,
        )
        raise TaskCancelledException("Research task cancelled by user.")

    start = time.perf_counter()
    last_err: Optional[Exception] = None

    for attempt in range(settings.max_agent_retries + 1):
        _update_agent_step_db(
            task_id=task_id,
            user_id=user_id,
            org_id=org_id,
            agent_name=agent_name,
            step_order=step_order,
            status="retrying" if attempt > 0 else "running",
            retry_count=attempt,
            input_summary=input_summary,
            progress_percent=max(progress_percent - 5, 5),
        )
        try:
            result = fn()
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            _update_agent_step_db(
                task_id=task_id,
                user_id=user_id,
                org_id=org_id,
                agent_name=agent_name,
                step_order=step_order,
                status=result.get("_step_status", "completed"),
                retry_count=attempt,
                input_summary=input_summary,
                output_summary=result.get("_output_summary", "Completed"),
                structured_output=result.get("_structured_output", {}),
                tokens_used=int(result.get("_step_tokens", 0)),
                duration_ms=elapsed_ms,
                progress_percent=progress_percent,
            )
            cleaned = {k: v for k, v in result.items() if not k.startswith("_")}
            return cleaned
        except (TaskCancelledException, ConfigurationRequiredException):
            raise
        except Exception as exc:
            last_err = exc
            logger.warning("Agent %s attempt %d failed: %s", agent_name, attempt + 1, exc)
            if attempt < settings.max_agent_retries:
                time.sleep(0.5 * (attempt + 1))

    elapsed_ms = int((time.perf_counter() - start) * 1000)
    _update_agent_step_db(
        task_id=task_id,
        user_id=user_id,
        org_id=org_id,
        agent_name=agent_name,
        step_order=step_order,
        status="failed",
        retry_count=settings.max_agent_retries,
        input_summary=input_summary,
        error_message=str(last_err),
        duration_ms=elapsed_ms,
        progress_percent=progress_percent,
    )
    return {"errors": [f"{agent_name} failed: {last_err}"]}


# ---------------------------------------------------------------------------
# 1. SUPERVISOR AGENT
# ---------------------------------------------------------------------------
def supervisor_agent_node(state: ResearchState) -> Dict[str, Any]:
    def _exec() -> Dict[str, Any]:
        query = state["query"]
        mode = state.get("mode", "quick")
        category = state.get("category", "general")
        llm_configured = state.get("llm_configured", False)
        allow_dev = state.get("allow_dev_extractive_mode", True)

        if not llm_configured and not allow_dev:
            raise ConfigurationRequiredException(
                f"LLM provider '{state.get('llm_provider')}' requires an API key in environment variables."
            )

        use_web = mode in {"deep", "comparative", "fact_verification", "quick"}
        if mode == "document":
            use_web = False

        if llm_configured:
            llm = get_chat_model(state.get("llm_provider"), state.get("llm_model"))
            structured = llm.with_structured_output(SupervisorPlan)
            plan_obj: SupervisorPlan = structured.invoke(
                f"Analyze this research request in '{mode}' mode and create a concise multi-agent plan.\n"
                f"Query: {query}\nCategory: {category}"
            )
            plan_dict = plan_obj.model_dump()
            if mode == "document":
                plan_dict["use_web_research"] = False
            tokens = max(120, len(query.split()) * 4)
            exec_mode = "llm"
        else:
            plan_dict = {
                "intent": f"Investigate '{query[:80]}' using {mode} workflow",
                "category": category,
                "subtasks": [
                    "Retrieve isolated conversation memory context",
                    "Query ChromaDB hybrid RAG index for relevant evidence",
                    "Check external web search API availability" if use_web else "Restrict scope to indexed documents",
                    "Synthesize evidence comparisons and verify claims against retrieved sources",
                ],
                "use_web_research": use_web,
                "use_document_retrieval": True,
                "use_fact_checking": True,
            }
            tokens = 0
            exec_mode = "development_extractive"

        return {
            "plan": plan_dict,
            "execution_mode": exec_mode,
            "total_tokens": tokens,
            "_step_tokens": tokens,
            "_output_summary": f"Planned {len(plan_dict['subtasks'])} subtasks ({mode}, {exec_mode}).",
            "_structured_output": plan_dict,
        }

    return _run_with_guardrails(
        state,
        agent_name="Supervisor Agent",
        step_order=1,
        progress_percent=15,
        input_summary=f"Mode={state.get('mode')} | Query={state['query'][:160]}",
        fn=_exec,
    )


# ---------------------------------------------------------------------------
# 2. MEMORY RETRIEVAL AGENT
# ---------------------------------------------------------------------------
def memory_retrieve_node(state: ResearchState) -> Dict[str, Any]:
    def _exec() -> Dict[str, Any]:
        if not state.get("use_memory", True):
            return {
                "memory_context": [],
                "_step_status": "skipped",
                "_output_summary": "Memory disabled for this query.",
            }

        db = SessionLocal()
        try:
            user_id = uuid.UUID(state["user_id"])
            org_id = uuid.UUID(state["organization_id"])
            user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
            if not user or not user.memory_consent:
                return {
                    "memory_context": [],
                    "_step_status": "skipped",
                    "_output_summary": "User memory consent disabled; skipping persistent memory.",
                }

            rows = (
                db.execute(
                    select(MemoryRecord)
                    .where(
                        MemoryRecord.user_id == user_id,
                        MemoryRecord.organization_id == org_id,
                        MemoryRecord.user_consented.is_(True),
                    )
                    .order_by(MemoryRecord.created_at.desc())
                    .limit(5)
                )
                .scalars()
                .all()
            )
            memories = [
                {
                    "id": str(m.id),
                    "topic": m.key_topic,
                    "summary": m.summary_content,
                    "created_at": m.created_at.isoformat(),
                }
                for m in rows
            ]
            return {
                "memory_context": memories,
                "_output_summary": f"Loaded {len(memories)} isolated user memory record(s).",
                "_structured_output": {"records_count": len(memories)},
            }
        finally:
            db.close()

    return _run_with_guardrails(
        state,
        agent_name="Memory Agent (Retrieve)",
        step_order=2,
        progress_percent=25,
        input_summary="Loading user-isolated memory records",
        fn=_exec,
    )


# ---------------------------------------------------------------------------
# 3. WEB RESEARCH AGENT
# ---------------------------------------------------------------------------
def web_research_node(state: ResearchState) -> Dict[str, Any]:
    def _exec() -> Dict[str, Any]:
        plan = state.get("plan", {})
        if not plan.get("use_web_research", False):
            return {
                "web_results": [],
                "web_status_message": "Skipped for document-only research mode.",
                "_step_status": "skipped",
                "_output_summary": "Skipped (document-only mode).",
            }

        search_res = perform_web_search(
            state["query"],
            provider_override=state.get("web_search_provider"),
            max_results=5,
        )
        if not search_res.get("configured"):
            msg = search_res.get("message", "Web Search API key not configured.")
            return {
                "web_results": [],
                "web_status_message": msg,
                "_step_status": "skipped",
                "_output_summary": msg,
                "_structured_output": {"configured": False, "required_env_var": search_res.get("required_env_var")},
            }

        results = search_res.get("results", [])
        citations = [
            {
                "source_type": "web",
                "document_id": None,
                "title": r["title"],
                "url": r["url"],
                "page_or_section": r.get("publication_date") or "Web",
                "excerpt": r.get("snippet", "")[:400],
                "relevance_score": r.get("score", 0.7),
                "publication_date": r.get("publication_date"),
                "verification_status": "cited",
            }
            for r in results
        ]
        return {
            "web_results": results,
            "web_status_message": f"Retrieved {len(results)} web sources via {search_res.get('provider')}.",
            "citations": citations,
            "_output_summary": f"Retrieved {len(results)} external sources via {search_res.get('provider')}.",
            "_structured_output": {"provider": search_res.get("provider"), "results_count": len(results)},
        }

    return _run_with_guardrails(
        state,
        agent_name="Web Research Agent",
        step_order=3,
        progress_percent=42,
        input_summary=f"Querying {state.get('web_search_provider', 'tavily')} search API",
        fn=_exec,
    )


# ---------------------------------------------------------------------------
# 4. DOCUMENT RETRIEVAL AGENT (ChromaDB + Hybrid RAG)
# ---------------------------------------------------------------------------
def document_retrieval_node(state: ResearchState) -> Dict[str, Any]:
    def _exec() -> Dict[str, Any]:
        db = SessionLocal()
        try:
            user = db.execute(select(User).where(User.id == uuid.UUID(state["user_id"]))).scalar_one()
            doc_uuids = [uuid.UUID(d) for d in state.get("document_ids", []) if d]
            top_k = 8 if state.get("mode") in {"deep", "comparative"} else 5
            hits, metrics = hybrid_retrieve(
                db,
                user=user,
                query=state["query"],
                top_k=top_k,
                document_ids=doc_uuids or None,
                use_hybrid=True,
            )

            doc_results = [h.model_dump(mode="json") for h in hits]
            citations = [
                {
                    "source_type": "document",
                    "document_id": str(h.document_id),
                    "title": h.document_title,
                    "url": None,
                    "page_or_section": (
                        f"Page {h.page_number}" if h.page_number else (h.section_title or "Chunk")
                    ),
                    "excerpt": h.excerpt[:450],
                    "relevance_score": h.relevance_score,
                    "publication_date": None,
                    "verification_status": "cited",
                }
                for h in hits
            ]
            return {
                "doc_results": doc_results,
                "retrieval_metrics": metrics,
                "citations": citations,
                "_output_summary": (
                    f"Retrieved {len(hits)} chunks across {metrics['accessible_documents']} accessible document(s) "
                    f"(max relevance={metrics['max_relevance']:.2f})."
                ),
                "_structured_output": metrics,
            }
        finally:
            db.close()

    return _run_with_guardrails(
        state,
        agent_name="Document Retrieval Agent",
        step_order=4,
        progress_percent=55,
        input_summary="Running hybrid semantic + BM25 ChromaDB retrieval",
        fn=_exec,
    )


# ---------------------------------------------------------------------------
# 5. ANALYSIS AGENT
# ---------------------------------------------------------------------------
def analysis_node(state: ResearchState) -> Dict[str, Any]:
    def _exec() -> Dict[str, Any]:
        docs = state.get("doc_results", [])
        webs = state.get("web_results", [])
        memories = state.get("memory_context", [])
        llm_configured = state.get("llm_configured", False)

        if not docs and not webs:
            empty_analysis = AnalysisOutput(
                patterns=["No internal document passages or external web sources matched the query."],
                comparisons=[],
                contradictions=[],
                analytical_insights=(
                    "Insufficient source material retrieved. Upload relevant documents or configure a Web Search API key."
                ),
            ).model_dump()
            return {
                "analysis": empty_analysis,
                "_output_summary": "No source evidence available for comparative analysis.",
                "_structured_output": empty_analysis,
            }

        if llm_configured:
            llm = get_chat_model(state.get("llm_provider"), state.get("llm_model"))
            structured = llm.with_structured_output(AnalysisOutput)
            evidence_text = "\n\n".join(
                [f"[DOC: {d['filename']} ({d.get('page_or_section') or d.get('section_title')})] {d['excerpt']}" for d in docs]
                + [f"[WEB: {w['title']} ({w['url']})] {w['snippet']}" for w in webs]
            )
            mem_text = "\n".join(f"- {m['topic']}: {m['summary']}" for m in memories)
            out: AnalysisOutput = structured.invoke(
                f"Analyze the evidence below for query: {state['query']}\n"
                f"Prior Context:\n{mem_text or 'None'}\n\n"
                f"Retrieved Evidence:\n{evidence_text}\n\n"
                "Identify patterns, compare sources, flag any contradictions, and write concise analytical insights."
            )
            analysis_dict = out.model_dump()
            tokens = max(250, len(evidence_text.split()) // 2)
            return {
                "analysis": analysis_dict,
                "total_tokens": tokens,
                "_step_tokens": tokens,
                "_output_summary": f"Synthesized {len(out.patterns)} patterns and {len(out.contradictions)} potential contradictions.",
                "_structured_output": analysis_dict,
            }

        # Deterministic extractive analysis when LLM key is unconfigured
        doc_names = sorted({d["filename"] for d in docs})
        patterns = [
            f"Identified {len(docs)} relevant document chunks across {len(doc_names)} file(s): {', '.join(doc_names)}."
        ] if docs else []
        if webs:
            patterns.append(f"Retrieved {len(webs)} external web references.")
        insights = (
            f"Extractive diagnostic across {len(docs)} document chunk(s) and {len(webs)} web result(s). "
            "Configure an LLM API key to enable deep cross-document semantic reasoning."
        )
        analysis_dict = AnalysisOutput(
            patterns=patterns,
            comparisons=[f"Document coverage score: {state.get('retrieval_metrics', {}).get('mean_relevance', 0.0):.2f}"],
            contradictions=[],
            analytical_insights=insights,
        ).model_dump()
        return {
            "analysis": analysis_dict,
            "_output_summary": "Completed extractive evidence structuring (LLM unconfigured).",
            "_structured_output": analysis_dict,
        }

    return _run_with_guardrails(
        state,
        agent_name="Analysis Agent",
        step_order=5,
        progress_percent=70,
        input_summary=f"Analyzing {len(state.get('doc_results', []))} doc chunks and {len(state.get('web_results', []))} web results",
        fn=_exec,
    )


# ---------------------------------------------------------------------------
# 6. FACT-CHECKING AGENT
# ---------------------------------------------------------------------------
def fact_checking_node(state: ResearchState) -> Dict[str, Any]:
    def _exec() -> Dict[str, Any]:
        docs = state.get("doc_results", [])
        webs = state.get("web_results", [])
        analysis = state.get("analysis", {})
        llm_configured = state.get("llm_configured", False)

        if not docs and not webs:
            fc = FactCheckOutput(
                overall_status="insufficient_evidence",
                confidence_score=0.0,
                claims=[
                    ClaimVerificationItem(
                        claim=state["query"],
                        status="unsupported",
                        supporting_sources=[],
                        notes="No retrieved evidence passages or web sources substantiate this query.",
                    )
                ],
            ).model_dump()
            return {
                "fact_checks": fc,
                "_output_summary": "Flagged insufficient evidence (0 supporting sources).",
                "_structured_output": fc,
            }

        if llm_configured:
            llm = get_chat_model(state.get("llm_provider"), state.get("llm_model"))
            structured = llm.with_structured_output(FactCheckOutput)
            evidence_text = "\n".join(
                [f"- {d['filename']} (score={d['relevance_score']}): {d['excerpt'][:300]}" for d in docs]
                + [f"- {w['title']} ({w['url']}): {w['snippet'][:300]}" for w in webs]
            )
            fc_obj: FactCheckOutput = structured.invoke(
                "Verify key analytical claims strictly against the retrieved evidence below. "
                "Never invent citations. Assign status: verified, partially_verified, unsupported, or conflicting.\n\n"
                f"Analysis Insights:\n{analysis.get('analytical_insights', '')}\n\n"
                f"Evidence:\n{evidence_text}"
            )
            fc_dict = fc_obj.model_dump()
            tokens = max(200, len(evidence_text.split()) // 3)
            return {
                "fact_checks": fc_dict,
                "total_tokens": tokens,
                "_step_tokens": tokens,
                "_output_summary": f"Verification status: {fc_obj.overall_status} (confidence={fc_obj.confidence_score:.2f}).",
                "_structured_output": fc_dict,
            }

        max_rel = float(state.get("retrieval_metrics", {}).get("max_relevance", 0.0))
        status_label = "verified" if max_rel >= 0.55 else ("partially_verified" if max_rel >= 0.25 else "insufficient_evidence")
        claims = [
            ClaimVerificationItem(
                claim=f"Evidence match in {d['filename']} ({'p.' + str(d['page_number']) if d.get('page_number') else (d.get('section_title') or 'section')})",
                status="verified" if d["relevance_score"] >= 0.4 else "partially_verified",
                supporting_sources=[d["filename"]],
                notes=f"Hybrid retrieval relevance score: {d['relevance_score']:.2f}",
            )
            for d in docs[:3]
        ]
        fc_dict = FactCheckOutput(
            overall_status=status_label,
            confidence_score=round(min(0.95, max_rel), 2),
            claims=claims,
        ).model_dump()
        return {
            "fact_checks": fc_dict,
            "_output_summary": f"Evidence verification: {status_label} (score={fc_dict['confidence_score']:.2f}).",
            "_structured_output": fc_dict,
        }

    return _run_with_guardrails(
        state,
        agent_name="Fact-Checking Agent",
        step_order=6,
        progress_percent=84,
        input_summary="Verifying claims against retrieved evidence",
        fn=_exec,
    )


# ---------------------------------------------------------------------------
# 7. REPORT GENERATION AGENT
# ---------------------------------------------------------------------------
def report_generation_node(state: ResearchState) -> Dict[str, Any]:
    def _exec() -> Dict[str, Any]:
        docs = state.get("doc_results", [])
        webs = state.get("web_results", [])
        analysis = state.get("analysis", {})
        fc = state.get("fact_checks", {})
        llm_configured = state.get("llm_configured", False)

        if not docs and not webs:
            draft = ReportDraftOutput(
                title=f"Research Brief: {state['query'][:80]}",
                executive_summary="The available documents and configured search sources do not contain enough information to answer this research query.",
                methodology=f"Multi-agent {state.get('mode', 'quick')} workflow via LangGraph.",
                key_findings=["No matching passages were found in the accessible document corpus."],
                limitations=state.get("web_status_message", "No external search results retrieved."),
                conclusion="Upload relevant source documents or configure an external search API key and re-run.",
                final_answer=(
                    "The available documents do not contain enough information to answer this question. "
                    + (state.get("web_status_message") or "")
                ).strip(),
            ).model_dump()
            return {
                "report_draft": draft,
                "final_answer": draft["final_answer"],
                "_output_summary": "Reported insufficient evidence clearly without fabricating findings.",
                "_structured_output": draft,
            }

        if llm_configured:
            llm = get_chat_model(state.get("llm_provider"), state.get("llm_model"))
            structured = llm.with_structured_output(ReportDraftOutput)
            evidence_text = "\n".join(
                [f"[DOC {i+1}: {d['filename']} ({d.get('page_number') or d.get('section_title')})] {d['excerpt']}" for i, d in enumerate(docs)]
                + [f"[WEB {i+1}: {w['title']} - {w['url']}] {w['snippet']}" for i, w in enumerate(webs)]
            )
            draft_obj: ReportDraftOutput = structured.invoke(
                f"Generate a structured, citation-grounded research report and direct answer for:\n"
                f"Query: {state['query']}\n"
                f"Analysis: {analysis}\n"
                f"Fact Check Summary: {fc}\n\n"
                f"Sources:\n{evidence_text}\n\n"
                "Include executive summary, methodology, key findings, limitations, conclusion, and comprehensive final_answer."
            )
            draft_dict = draft_obj.model_dump()
            tokens = max(350, len(draft_obj.final_answer.split()) * 2)
            return {
                "report_draft": draft_dict,
                "final_answer": draft_obj.final_answer,
                "total_tokens": tokens,
                "_step_tokens": tokens,
                "_output_summary": f"Generated structured report '{draft_obj.title}' with {len(draft_obj.key_findings)} findings.",
                "_structured_output": {"title": draft_obj.title, "findings_count": len(draft_obj.key_findings)},
            }

        # Honest Development Extractive Mode summary
        passages = []
        for idx, d in enumerate(docs[:5], start=1):
            loc = f"Page {d['page_number']}" if d.get("page_number") else (d.get("section_title") or "Section")
            passages.append(
                f"[{idx}] **{d['filename']}** ({loc}, relevance {d['relevance_score']:.2f}):\n> {d['excerpt'][:380].strip()}"
            )
        for idx, w in enumerate(webs[:3], start=len(passages) + 1):
            passages.append(f"[{idx}] **{w['title']}** ({w['url']}):\n> {w['snippet'][:300].strip()}")

        final_answer = (
            "**Development Extractive Mode** (No external LLM API key is configured; "
            "displaying genuine retrieved evidence from ChromaDB and configured tools without synthetic LLM text):\n\n"
            + "\n\n".join(passages)
        )
        if state.get("web_status_message") and not webs:
            final_answer += f"\n\n*Note:* {state['web_status_message']}"

        draft = ReportDraftOutput(
            title=f"Research Brief: {state['query'][:80]}",
            executive_summary=(
                f"Retrieved {len(docs)} relevant document passage(s) and {len(webs)} web result(s) "
                f"(overall evidence status: {fc.get('overall_status', 'pending')})."
            ),
            methodology=f"LangGraph {state.get('mode', 'quick')} workflow using hybrid ChromaDB + BM25 retrieval.",
            key_findings=[
                f"{d['filename']} ({'p.' + str(d['page_number']) if d.get('page_number') else (d.get('section_title') or 'chunk')}): {d['excerpt'][:180].strip()}..."
                for d in docs[:4]
            ],
            limitations="External LLM API key not configured; findings reflect direct extractive evidence.",
            conclusion="Evidence passages and citations are preserved above. Configure an LLM API key for abstractive synthesis.",
            final_answer=final_answer,
        ).model_dump()
        return {
            "report_draft": draft,
            "final_answer": final_answer,
            "_output_summary": "Compiled extractive evidence report without fabricating LLM synthesis.",
            "_structured_output": {"title": draft["title"], "mode": "development_extractive"},
        }

    return _run_with_guardrails(
        state,
        agent_name="Report Generation Agent",
        step_order=7,
        progress_percent=94,
        input_summary="Compiling structured findings and citations",
        fn=_exec,
    )


# ---------------------------------------------------------------------------
# 8. MEMORY SAVE AGENT
# ---------------------------------------------------------------------------
def memory_save_node(state: ResearchState) -> Dict[str, Any]:
    def _exec() -> Dict[str, Any]:
        if not state.get("use_memory", True):
            return {"_step_status": "skipped", "_output_summary": "Memory saving skipped."}

        db = SessionLocal()
        try:
            user_id = uuid.UUID(state["user_id"])
            org_id = uuid.UUID(state["organization_id"])
            user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
            if not user or not user.memory_consent:
                return {"_step_status": "skipped", "_output_summary": "User memory consent disabled."}

            summary = (state.get("report_draft", {}).get("executive_summary") or state.get("final_answer") or "")[:900]
            if not summary:
                return {"_step_status": "skipped", "_output_summary": "No summary content to persist."}

            rec = MemoryRecord(
                user_id=user_id,
                organization_id=org_id,
                conversation_id=uuid.UUID(state["conversation_id"]) if state.get("conversation_id") else None,
                source_task_id=uuid.UUID(state["task_id"]),
                category=state.get("category", "research_context"),
                key_topic=state["query"][:250],
                summary_content=summary,
                user_consented=True,
            )
            db.add(rec)
            db.commit()
            return {
                "_output_summary": "Persisted isolated research memory record to PostgreSQL.",
                "_structured_output": {"memory_id": str(rec.id)},
            }
        finally:
            db.close()

    return _run_with_guardrails(
        state,
        agent_name="Memory Agent (Persist)",
        step_order=8,
        progress_percent=100,
        input_summary="Saving research context to user memory",
        fn=_exec,
    )
