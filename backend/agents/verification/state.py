"""LangGraph structured state definitions for Nidhara Verification Agent."""

from typing import Any, TypedDict


class InvestigationThreadState(TypedDict):
    """Isolated state for a single logical investigation subgraph (Section 5.3)."""

    thread_id: str
    thread_type: str
    task_id: str
    objectives: str
    target_entities: list[str]
    visited_nodes: list[str]
    visited_relationships: list[str]
    retrieved_evidence_refs: list[str]
    tool_execution_ids: list[str]
    questions_asked: list[str]
    responses_received: list[str]
    findings: list[dict[str, Any]]
    unresolved_issues: list[str]
    coverage: dict[str, Any]
    status: str
    iterations: int
    tool_calls_count: int
    messages: list[dict[str, Any]]
    pending_tool_calls: list[dict[str, Any]]
    stop_action: str | None
    clarification_requested: bool
    pending_clarification_id: str | None
    evidence_challenge_requested: bool
    pending_evidence_message_id: str | None
    escalated_for_review: bool


class VerificationWorkflowState(TypedDict):
    """Coordinator state for the Verification Agent verification LangGraph."""

    verification_id: str
    workflow_id: str
    business_id: str
    graph_version: str
    verification_package: dict[str, Any]
    business_context: dict[str, Any]
    investigation_plan: list[dict[str, Any]]
    thread_results: list[dict[str, Any]]
    conflicts: list[dict[str, Any]]
    pending_clarification_id: str | None
    pending_clarification_ids: list[str]
    pending_evidence_message_id: str | None
    resumed_clarification_context: dict[str, Any] | None
    cross_exam_rounds: int
    threads_to_recheck: list[str]
    dispatched_task_ids: list[str]
    dynamic_dispatch_rounds: int
    conflict_resolution_rounds: int
    status: str
    iterations: int
    tool_calls_count: int
    dossier_id: str | None
    error_message: str | None
    messages: list[dict[str, Any]]
    pending_tool_calls: list[dict[str, Any]]
