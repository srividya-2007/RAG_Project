from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, List, Literal, Optional

from pydantic import BaseModel, Field

ResearchMode = Literal["quick", "deep", "document", "comparative", "fact_verification"]


class ResearchQueryRequest(BaseModel):
    query: str = Field(min_length=3, max_length=4000)
    mode: ResearchMode = "quick"
    category: str = Field(default="general", max_length=64)
    conversation_id: Optional[uuid.UUID] = None
    document_ids: List[uuid.UUID] = Field(default_factory=list)
    use_memory: bool = True
    generate_report: bool = False


class AgentExecutionResponse(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    agent_name: str
    step_order: int
    status: str
    retry_count: int
    input_summary: Optional[str] = None
    output_summary: Optional[str] = None
    structured_output_json: dict[str, Any] = {}
    tokens_used: int
    duration_ms: int
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class CitationItem(BaseModel):
    source_type: str
    document_id: Optional[str] = None
    title: str
    url: Optional[str] = None
    page_or_section: Optional[str] = None
    excerpt: str
    relevance_score: float = 0.0
    publication_date: Optional[str] = None
    verification_status: str = "cited"


class ResearchTaskResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    organization_id: uuid.UUID
    conversation_id: Optional[uuid.UUID] = None
    assigned_by: Optional[uuid.UUID] = None
    team_id: Optional[uuid.UUID] = None
    title: str
    query: str
    category: str
    mode: str
    status: str
    execution_mode: str
    current_agent: Optional[str] = None
    progress_percent: int
    total_tokens: int
    duration_ms: int
    confidence_score: float
    verification_status: str
    verification_summary_json: dict[str, Any] = {}
    result_summary: Optional[str] = None
    citations_json: List[dict[str, Any]] = []
    attached_document_ids: List[str] = []
    error_message: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None
    agent_executions: List[AgentExecutionResponse] = []


class MessageResponse(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    task_id: Optional[uuid.UUID] = None
    role: str
    content: str
    citations_json: List[dict[str, Any]] = []
    verification_json: dict[str, Any] = {}
    created_at: datetime


class ConversationResponse(BaseModel):
    id: uuid.UUID
    title: str
    mode: str
    memory_enabled: bool
    is_saved: bool
    created_at: datetime
    updated_at: datetime
    messages: List[MessageResponse] = []


class MemoryRecordResponse(BaseModel):
    id: uuid.UUID
    category: str
    key_topic: str
    summary_content: str
    user_consented: bool
    created_at: datetime


class ResearchNoteCreate(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    content: str = Field(min_length=1, max_length=20000)
    document_id: Optional[uuid.UUID] = None
    tags: List[str] = Field(default_factory=list)


class ResearchNoteResponse(BaseModel):
    id: uuid.UUID
    document_id: Optional[uuid.UUID] = None
    title: str
    content: str
    tags_json: List[str] = []
    created_at: datetime
    updated_at: datetime
