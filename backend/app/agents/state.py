from __future__ import annotations

import operator
from typing import Annotated, Any, Dict, List, Optional, TypedDict

from pydantic import BaseModel, Field


class SupervisorPlan(BaseModel):
    intent: str = Field(description="Detected research intent")
    category: str = Field(description="Research domain category")
    subtasks: List[str] = Field(description="Ordered subtasks derived from the user request")
    use_web_research: bool = Field(description="Whether external web search should execute")
    use_document_retrieval: bool = Field(description="Whether internal ChromaDB retrieval should execute")
    use_fact_checking: bool = Field(description="Whether claim verification should execute")


class AnalysisOutput(BaseModel):
    patterns: List[str] = Field(default_factory=list)
    comparisons: List[str] = Field(default_factory=list)
    contradictions: List[str] = Field(default_factory=list)
    analytical_insights: str = ""


class ClaimVerificationItem(BaseModel):
    claim: str
    status: str  # verified | partially_verified | unsupported | conflicting
    supporting_sources: List[str] = Field(default_factory=list)
    notes: str = ""


class FactCheckOutput(BaseModel):
    overall_status: str  # verified | partially_verified | insufficient_evidence | conflicting
    confidence_score: float = Field(ge=0.0, le=1.0)
    claims: List[ClaimVerificationItem] = Field(default_factory=list)


class ReportDraftOutput(BaseModel):
    title: str
    executive_summary: str
    methodology: str
    key_findings: List[str]
    limitations: str
    conclusion: str
    final_answer: str


class ResearchState(TypedDict, total=False):
    task_id: str
    user_id: str
    organization_id: str
    conversation_id: Optional[str]
    query: str
    mode: str
    category: str
    document_ids: List[str]
    use_memory: bool
    generate_report: bool
    llm_provider: str
    llm_model: str
    web_search_provider: str
    llm_configured: bool
    web_search_configured: bool
    allow_dev_extractive_mode: bool

    # Agent outputs
    memory_context: List[Dict[str, Any]]
    plan: Dict[str, Any]
    web_results: List[Dict[str, Any]]
    web_status_message: str
    doc_results: List[Dict[str, Any]]
    retrieval_metrics: Dict[str, Any]
    analysis: Dict[str, Any]
    fact_checks: Dict[str, Any]
    report_draft: Dict[str, Any]
    final_answer: str
    execution_mode: str

    # Reducers for parallel branch merging
    citations: Annotated[List[Dict[str, Any]], operator.add]
    errors: Annotated[List[str], operator.add]
    total_tokens: Annotated[int, operator.add]
