from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, List, Literal, Optional

from pydantic import BaseModel, Field


class ReportSourceInput(BaseModel):
    source_type: Literal["document", "web"] = "document"
    document_id: Optional[uuid.UUID] = None
    title: str = Field(min_length=1, max_length=255)
    url: Optional[str] = None
    page_or_section: Optional[str] = None
    excerpt: str = ""
    relevance_score: float = 0.0
    publication_date: Optional[str] = None
    verification_status: str = "cited"


class ReportSourceResponse(ReportSourceInput):
    id: uuid.UUID
    report_id: uuid.UUID
    created_at: datetime


class ReportCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    research_task_id: Optional[uuid.UUID] = None
    team_id: Optional[uuid.UUID] = None
    executive_summary: str = ""
    research_question: str = ""
    methodology: str = ""
    key_findings: List[str] = Field(default_factory=list)
    analysis_text: str = ""
    verified_claims: List[dict[str, Any]] = Field(default_factory=list)
    limitations: str = ""
    conclusion: str = ""
    sources: List[ReportSourceInput] = Field(default_factory=list)


class ReportUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=255)
    executive_summary: Optional[str] = None
    methodology: Optional[str] = None
    key_findings: Optional[List[str]] = None
    analysis_text: Optional[str] = None
    limitations: Optional[str] = None
    conclusion: Optional[str] = None
    status: Optional[Literal["draft", "pending_review"]] = None


class ReportShareRequest(BaseModel):
    shared_with_user_id: Optional[uuid.UUID] = None
    shared_with_team_id: Optional[uuid.UUID] = None
    permission: Literal["view", "edit"] = "view"


class ReportReviewRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    review_notes: Optional[str] = Field(default=None, max_length=2000)
    quality_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)


class ReportResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    organization_id: uuid.UUID
    team_id: Optional[uuid.UUID] = None
    research_task_id: Optional[uuid.UUID] = None
    title: str
    executive_summary: str
    research_question: str
    methodology: str
    key_findings_json: List[Any] = []
    analysis_text: str
    verified_claims_json: List[Any] = []
    limitations: str
    conclusion: str
    status: str
    quality_score: float
    reviewed_by: Optional[uuid.UUID] = None
    review_notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    sources: List[ReportSourceResponse] = []
