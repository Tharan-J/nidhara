"""LangGraph state definition for Nidhara Case Agent."""

from typing import Any, TypedDict


class CaseAgentState(TypedDict):
    case_id: str
    execution_id: str
    business_id: str
    workflow_id: str
    graph_version: str
    version_id: str
    component: str
    messages: list[dict[str, Any]]
    pending_tool_calls: list[dict[str, Any]]
    iterations: int
    max_iterations: int
    tool_calls_count: int
    explored_node_ids: list[str]
    business_understanding: dict[str, Any]
    investigation_findings: list[dict[str, Any]]
    clarification_ids: list[str]
    clarification_required: bool
    investigation_completed: bool
    answer: str
    error_message: str | None
