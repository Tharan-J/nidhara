"""LangGraph structured state for the Evidence Agent."""

from typing import Any, TypedDict


class EvidenceAgentState(TypedDict):
    """State passed between LangGraph nodes during Evidence Agent execution."""

    workflow_id: str
    business_id: str
    messages: list[dict[str, Any]]
    pending_tool_calls: list[dict[str, Any]]
    iterations: int
    tool_calls_count: int
    status: str
    graph_version: str | None
    clarification_requested: bool
    pending_clarification_id: str | None
    verification_submitted: bool
    cross_exam_submitted: bool
    error_message: str | None
