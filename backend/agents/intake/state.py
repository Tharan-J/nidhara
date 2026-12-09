"""LangGraph structured state for the Nidhara Intake Agent."""

from typing import Any, TypedDict


class IntakeAgentState(TypedDict):
    """Serializable state passed between LangGraph nodes during an Intake turn."""

    session_id: str
    workflow_id: str
    business_id: str
    preferred_language: str
    turn_id: str
    input_modality: str  # VOICE | TEXT | DOCUMENT
    user_text: str
    messages: list[dict[str, Any]]
    profile_snapshot: list[dict[str, Any]]
    completeness_summary: dict[str, Any]
    readiness_evaluation: dict[str, Any]
    pending_clarifications: list[dict[str, Any]]
    recent_documents: list[dict[str, Any]]
    pending_tool_calls: list[dict[str, Any]]
    iterations: int
    tool_calls_count: int
    reply_text: str
    requested_documents: list[dict[str, Any]]
    updated_fact_ids: list[str]
    status: str
    error_message: str | None
