from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    AgentExecution,
    ApiUsage,
    Document,
    Report,
    ResearchTask,
    SecurityEvent,
    User,
    UserSession,
)


def _cutoff(days: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=days)


def _date_bucket(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d")


def get_overview_analytics(db: Session, user: User, days: int = 30) -> dict[str, Any]:
    since = _cutoff(days)
    is_admin = "administrator" in user.role_names
    is_manager = "team_manager" in user.role_names

    task_filter = [ResearchTask.created_at >= since, ResearchTask.organization_id == user.organization_id]
    doc_filter = [Document.created_at >= since, Document.organization_id == user.organization_id]
    if not (is_admin or is_manager):
        task_filter.append(ResearchTask.user_id == user.id)
        doc_filter.append(Document.uploaded_by == user.id)

    tasks = list(db.execute(select(ResearchTask).where(*task_filter)).scalars().all())
    docs = list(db.execute(select(Document).where(*doc_filter)).scalars().all())

    completed = [t for t in tasks if t.status == "completed"]
    avg_duration = (
        round(sum(t.duration_ms for t in completed) / len(completed), 1) if completed else 0.0
    )
    avg_confidence = (
        round(sum(t.confidence_score for t in completed) / len(completed) * 100.0, 1)
        if completed
        else 0.0
    )
    total_sources = sum(len(t.citations_json or []) for t in completed)

    return {
        "days": days,
        "research_tasks_total": len(tasks),
        "research_tasks_completed": len(completed),
        "research_tasks_pending": sum(1 for t in tasks if t.status in {"pending", "running"}),
        "avg_duration_ms": avg_duration,
        "avg_confidence_percent": avg_confidence,
        "sources_retrieved": total_sources,
        "documents_uploaded": len(docs),
        "total_tokens_consumed": sum(t.total_tokens for t in tasks),
    }


def get_research_analytics(db: Session, user: User, days: int = 30) -> dict[str, Any]:
    since = _cutoff(days)
    is_admin = "administrator" in user.role_names
    is_manager = "team_manager" in user.role_names

    task_stmt = select(ResearchTask).where(
        ResearchTask.created_at >= since,
        ResearchTask.organization_id == user.organization_id,
    )
    doc_stmt = select(Document).where(
        Document.created_at >= since,
        Document.organization_id == user.organization_id,
    )
    if not (is_admin or is_manager):
        task_stmt = task_stmt.where(ResearchTask.user_id == user.id)
        doc_stmt = doc_stmt.where(Document.uploaded_by == user.id)

    tasks = list(db.execute(task_stmt.order_by(ResearchTask.created_at.asc())).scalars().all())
    docs = list(db.execute(doc_stmt.order_by(Document.access_count.desc())).scalars().all())

    daily_map: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"date": "", "queries": 0, "completed": 0, "confidence_sum": 0.0, "confidence_count": 0}
    )
    category_counts: dict[str, int] = defaultdict(int)
    verification_counts: dict[str, int] = defaultdict(int)

    for t in tasks:
        day = _date_bucket(t.created_at)
        daily_map[day]["date"] = day
        daily_map[day]["queries"] += 1
        if t.status == "completed":
            daily_map[day]["completed"] += 1
            daily_map[day]["confidence_sum"] += float(t.confidence_score or 0.0)
            daily_map[day]["confidence_count"] += 1
        category_counts[t.category or "general"] += 1
        verification_counts[t.verification_status or "pending"] += 1

    activity_series = []
    for day in sorted(daily_map.keys()):
        entry = daily_map[day]
        avg_conf = (
            round((entry["confidence_sum"] / entry["confidence_count"]) * 100.0, 1)
            if entry["confidence_count"] > 0
            else 0.0
        )
        activity_series.append(
            {
                "date": day,
                "queries": entry["queries"],
                "completed": entry["completed"],
                "avg_confidence": avg_conf,
            }
        )

    doc_type_counts: dict[str, int] = defaultdict(int)
    doc_daily_counts: dict[str, int] = defaultdict(int)
    for d in docs:
        doc_type_counts[d.file_type.upper()] += 1
        doc_daily_counts[_date_bucket(d.created_at)] += 1

    return {
        "activity_series": activity_series,
        "categories": [{"name": k, "value": v} for k, v in category_counts.items()],
        "verification_statuses": [
            {"status": k, "count": v} for k, v in verification_counts.items()
        ],
        "document_stats": {
            "total": len(docs),
            "by_type": [{"type": k, "count": v} for k, v in doc_type_counts.items()],
            "daily_uploads": [
                {"date": k, "uploads": v} for k, v in sorted(doc_daily_counts.items())
            ],
            "top_accessed": [
                {
                    "id": str(d.id),
                    "title": d.title,
                    "file_type": d.file_type,
                    "access_count": d.access_count,
                    "chunk_count": d.chunk_count,
                }
                for d in docs[:6]
            ],
        },
    }


def get_agent_analytics(db: Session, user: User, days: int = 30) -> dict[str, Any]:
    since = _cutoff(days)
    stmt = select(AgentExecution).where(
        AgentExecution.started_at >= since,
        AgentExecution.organization_id == user.organization_id,
    )
    if "administrator" not in user.role_names and "team_manager" not in user.role_names:
        stmt = stmt.where(AgentExecution.user_id == user.id)

    execs = list(db.execute(stmt).scalars().all())
    by_agent: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "agent_name": "",
            "executions": 0,
            "completed": 0,
            "failed": 0,
            "total_duration_ms": 0,
            "total_tokens": 0,
        }
    )

    for e in execs:
        bucket = by_agent[e.agent_name]
        bucket["agent_name"] = e.agent_name
        bucket["executions"] += 1
        if e.status == "completed":
            bucket["completed"] += 1
        elif e.status == "failed":
            bucket["failed"] += 1
        bucket["total_duration_ms"] += int(e.duration_ms or 0)
        bucket["total_tokens"] += int(e.tokens_used or 0)

    comparison = []
    for name, b in by_agent.items():
        avg_ms = round(b["total_duration_ms"] / b["executions"], 1) if b["executions"] else 0.0
        comparison.append(
            {
                "agent_name": name,
                "executions": b["executions"],
                "completed": b["completed"],
                "failed": b["failed"],
                "avg_duration_ms": avg_ms,
                "total_tokens": b["total_tokens"],
            }
        )

    return {
        "total_executions": len(execs),
        "agent_comparison": comparison,
    }


def get_team_analytics(db: Session, user: User, days: int = 30) -> dict[str, Any]:
    since = _cutoff(days)
    tasks = list(
        db.execute(
            select(ResearchTask).where(
                ResearchTask.created_at >= since,
                ResearchTask.organization_id == user.organization_id,
            )
        )
        .scalars()
        .all()
    )
    reports = list(
        db.execute(
            select(Report).where(
                Report.created_at >= since,
                Report.organization_id == user.organization_id,
            )
        )
        .scalars()
        .all()
    )
    org_users = {
        u.id: u
        for u in db.execute(
            select(User).where(User.organization_id == user.organization_id)
        )
        .scalars()
        .all()
    }

    per_user: dict[str, dict[str, Any]] = {}
    for uid, u in org_users.items():
        per_user[str(uid)] = {
            "user_id": str(uid),
            "full_name": u.full_name,
            "tasks_completed": 0,
            "tasks_pending": 0,
            "reports_count": 0,
        }

    for t in tasks:
        uid = str(t.user_id)
        if uid in per_user:
            if t.status == "completed":
                per_user[uid]["tasks_completed"] += 1
            elif t.status in {"pending", "running"}:
                per_user[uid]["tasks_pending"] += 1

    quality_by_day: dict[str, list[float]] = defaultdict(list)
    for r in reports:
        uid = str(r.user_id)
        if uid in per_user:
            per_user[uid]["reports_count"] += 1
        quality_by_day[_date_bucket(r.created_at)].append(float(r.quality_score or 0.0))

    return {
        "tasks_completed": sum(1 for t in tasks if t.status == "completed"),
        "tasks_pending": sum(1 for t in tasks if t.status in {"pending", "running"}),
        "tasks_failed": sum(1 for t in tasks if t.status == "failed"),
        "member_activity": list(per_user.values()),
        "report_quality_trends": [
            {
                "date": day,
                "avg_quality": round(sum(vals) / len(vals), 1),
                "reports": len(vals),
            }
            for day, vals in sorted(quality_by_day.items())
        ],
    }


def get_security_analytics(db: Session, days: int = 30) -> dict[str, Any]:
    since = _cutoff(days)
    events = list(
        db.execute(
            select(SecurityEvent)
            .where(SecurityEvent.created_at >= since)
            .order_by(SecurityEvent.created_at.asc())
        )
        .scalars()
        .all()
    )

    timeline: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"date": "", "successful_logins": 0, "failed_logins": 0, "suspicious": 0, "blocked": 0}
    )
    for e in events:
        day = _date_bucket(e.created_at)
        timeline[day]["date"] = day
        if e.event_type == "login_success":
            timeline[day]["successful_logins"] += 1
        elif e.event_type == "login_failed":
            timeline[day]["failed_logins"] += 1
        if e.review_status in {"suspicious", "requires_review"} and e.event_type != "login_success":
            timeline[day]["suspicious"] += 1
        if e.event_type in {"rate_limit_exceeded", "blocked_admin_self_registration", "unauthorized_access_attempt"}:
            timeline[day]["blocked"] += 1

    return {"timeline": [timeline[k] for k in sorted(timeline.keys())]}


def get_platform_analytics(db: Session, days: int = 30) -> dict[str, Any]:
    since = _cutoff(days)
    total_users = db.execute(select(func.count(User.id))).scalar_one()
    active_users = db.execute(select(func.count(User.id)).where(User.is_active.is_(True))).scalar_one()
    total_queries = db.execute(select(func.count(ResearchTask.id))).scalar_one()
    total_docs = db.execute(select(func.count(Document.id))).scalar_one()
    total_agent_execs = db.execute(select(func.count(AgentExecution.id))).scalar_one()
    active_sessions = db.execute(
        select(func.count(UserSession.id)).where(UserSession.is_active.is_(True))
    ).scalar_one()

    usage_rows = list(
        db.execute(
            select(ApiUsage).where(ApiUsage.created_at >= since).order_by(ApiUsage.created_at.asc())
        )
        .scalars()
        .all()
    )

    daily: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"date": "", "requests": 0, "failed_requests": 0, "tokens": 0, "latency_sum": 0.0}
    )
    for row in usage_rows:
        day = _date_bucket(row.created_at)
        daily[day]["date"] = day
        daily[day]["requests"] += 1
        if row.status_code >= 400:
            daily[day]["failed_requests"] += 1
        daily[day]["tokens"] += int(row.tokens_consumed or 0)
        daily[day]["latency_sum"] += float(row.response_time_ms or 0.0)

    series = []
    for day in sorted(daily.keys()):
        b = daily[day]
        avg_lat = round(b["latency_sum"] / b["requests"], 2) if b["requests"] else 0.0
        series.append(
            {
                "date": day,
                "requests": b["requests"],
                "failed_requests": b["failed_requests"],
                "tokens": b["tokens"],
                "avg_response_time_ms": avg_lat,
            }
        )

    total_reqs = len(usage_rows)
    failed_reqs = sum(1 for r in usage_rows if r.status_code >= 400)
    avg_resp = (
        round(sum(r.response_time_ms for r in usage_rows) / total_reqs, 2) if total_reqs else 0.0
    )

    return {
        "kpis": {
            "total_users": int(total_users),
            "active_users": int(active_users),
            "active_sessions": int(active_sessions),
            "total_research_queries": int(total_queries),
            "total_documents": int(total_docs),
            "total_agent_executions": int(total_agent_execs),
            "total_api_requests": total_reqs,
            "failed_api_requests": failed_reqs,
            "total_tokens_consumed": sum(int(r.tokens_consumed or 0) for r in usage_rows),
            "avg_response_time_ms": avg_resp,
        },
        "series": series,
    }
