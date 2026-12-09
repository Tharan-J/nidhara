"""Shared cross-agent outcome contract preserving agent-specific detailed statuses."""

from enum import Enum


class AgentOutcome(str, Enum):
    """Normalized execution outcome across Intake, Evidence, Bravest, Case, and TaskCoordinator."""

    COMPLETED = "COMPLETED"
    COMPLETED_WITH_LIMITATIONS = "COMPLETED_WITH_LIMITATIONS"
    NEEDS_OWNER_INPUT = "NEEDS_OWNER_INPUT"
    NEEDS_OTHER_AGENT = "NEEDS_OTHER_AGENT"
    RETRYABLE_FAILURE = "RETRYABLE_FAILURE"
    BLOCKED = "BLOCKED"
    PERMANENT_FAILURE = "PERMANENT_FAILURE"


_STATUS_TO_OUTCOME: dict[str, AgentOutcome] = {
    "SUCCEEDED": AgentOutcome.COMPLETED,
    "COMPLETED": AgentOutcome.COMPLETED,
    "INTERPRETED": AgentOutcome.COMPLETED,
    "SUBMITTED": AgentOutcome.COMPLETED,
    "FINAL_DOSSIER_READY": AgentOutcome.COMPLETED,
    "COMPLETED_QUALIFIED": AgentOutcome.COMPLETED_WITH_LIMITATIONS,
    "QUALIFIED_FINAL_DOSSIER_READY": AgentOutcome.COMPLETED_WITH_LIMITATIONS,
    "INITIAL_DOSSIER_READY": AgentOutcome.COMPLETED_WITH_LIMITATIONS,
    "REQUIRES_REVIEW": AgentOutcome.COMPLETED_WITH_LIMITATIONS,
    "AWAITING_CLARIFICATION": AgentOutcome.NEEDS_OWNER_INPUT,
    "AWAITING_MATERIAL_CLARIFICATION": AgentOutcome.NEEDS_OWNER_INPUT,
    "AWAITING_EVIDENCE_RESPONSE": AgentOutcome.NEEDS_OTHER_AGENT,
    "AWAITING_EVIDENCE_REWORK": AgentOutcome.NEEDS_OTHER_AGENT,
    "WAITING_DEPENDENCY": AgentOutcome.NEEDS_OTHER_AGENT,
    "REASSESSMENT_REQUIRED": AgentOutcome.NEEDS_OTHER_AGENT,
    "RETRY_WAIT": AgentOutcome.RETRYABLE_FAILURE,
    "BLOCKED": AgentOutcome.BLOCKED,
    "BLOCKED_DEPENDENCY": AgentOutcome.BLOCKED,
    "ESCALATED": AgentOutcome.BLOCKED,
    "DEAD_LETTER": AgentOutcome.PERMANENT_FAILURE,
}


def normalize_agent_outcome(*, status: str | None, retryable: bool = False) -> AgentOutcome:
    """Map an agent-specific or task-specific status into the shared AgentOutcome contract."""
    norm = str(status or "").strip().upper()
    if norm in _STATUS_TO_OUTCOME:
        return _STATUS_TO_OUTCOME[norm]
    if norm == "FAILED":
        return AgentOutcome.RETRYABLE_FAILURE if retryable else AgentOutcome.PERMANENT_FAILURE
    return AgentOutcome.COMPLETED
