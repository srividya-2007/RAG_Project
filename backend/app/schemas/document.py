from __future__ import annotations

import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class DocumentResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    uploaded_by: uuid.UUID
    team_id: Optional[uuid.UUID] = None
    title: str
    original_filename: str
    file_type: str
    file_size_bytes: int
    page_count: int
    chunk_count: int
    access_count: int
    status: str
    access_scope: str
    summary: Optional[str] = None
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class DocumentChunkResponse(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    chunk_index: int
    page_number: Optional[int] = None
    section_title: Optional[str] = None
    content_preview: str
    full_content: str
    token_count: int


class DocumentDetailResponse(DocumentResponse):
    chunks: List[DocumentChunkResponse] = []


class DocumentSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    top_k: int = Field(default=6, ge=1, le=25)
    document_ids: Optional[List[uuid.UUID]] = None
    file_type: Optional[str] = None
    use_hybrid: bool = True
    answer_question: bool = False


class DocumentSearchHit(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    filename: str
    page_number: Optional[int] = None
    section_title: Optional[str] = None
    excerpt: str
    relevance_score: float
    vector_score: float
    lexical_score: float


class DocumentSearchResponse(BaseModel):
    query: str
    hits: List[DocumentSearchHit]
    grounded_answer: Optional[str] = None
    answer_mode: str = "retrieval_only"
    sufficient_evidence: bool = True
    retrieval_metrics: dict
