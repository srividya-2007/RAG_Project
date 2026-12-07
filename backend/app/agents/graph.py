from __future__ import annotations

from typing import List

from langgraph.graph import END, START, StateGraph

from app.agents.nodes import (
    analysis_node,
    document_retrieval_node,
    fact_checking_node,
    memory_retrieve_node,
    memory_save_node,
    report_generation_node,
    supervisor_agent_node,
    web_research_node,
)
from app.agents.state import ResearchState


def _route_after_memory(state: ResearchState) -> List[str]:
    """
    Conditional routing + parallel fan-out:
    - 'document' mode routes solely to Document Retrieval Agent.
    - Modes requiring external web + internal docs fan out to BOTH agents in parallel.
    """
    plan = state.get("plan", {})
    mode = state.get("mode", "quick")
    if mode == "document" or not plan.get("use_web_research", True):
        return ["document_retrieval"]
    return ["web_research", "document_retrieval"]


def build_research_graph():
    """Compile the 7-agent LangGraph research workflow with conditional & parallel execution."""
    builder = StateGraph(ResearchState)

    builder.add_node("supervisor", supervisor_agent_node)
    builder.add_node("memory_retrieve", memory_retrieve_node)
    builder.add_node("web_research", web_research_node)
    builder.add_node("document_retrieval", document_retrieval_node)
    builder.add_node("analysis", analysis_node)
    builder.add_node("fact_checking", fact_checking_node)
    builder.add_node("report_generation", report_generation_node)
    builder.add_node("memory_save", memory_save_node)

    builder.add_edge(START, "supervisor")
    builder.add_edge("supervisor", "memory_retrieve")
    builder.add_conditional_edges(
        "memory_retrieve",
        _route_after_memory,
        ["web_research", "document_retrieval"],
    )
    builder.add_edge("web_research", "analysis")
    builder.add_edge("document_retrieval", "analysis")
    builder.add_edge("analysis", "fact_checking")
    builder.add_edge("fact_checking", "report_generation")
    builder.add_edge("report_generation", "memory_save")
    builder.add_edge("memory_save", END)

    return builder.compile()


research_graph = build_research_graph()
