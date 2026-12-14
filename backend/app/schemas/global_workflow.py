"""Global multi-agent workflow contracts and LangGraph-compatible state definitions."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, TypedDict
from pydantic import BaseModel, Field


class GlobalWorkflowType(str, Enum):
    NEW_EVIDENCE_PROCESSING = "NEW_EVIDENCE_PROCESSING"
    EVIDENCE_CORRECTION = "EVIDENCE_CORRECTION"
    CREDIT_READINESS_ASSESSMENT = "CREDIT_READINESS_ASSESSMENT"
    SCHEME_ELIGIBILITY = "SCHEME_ELIGIBILITY"
    WHAT_IF_ANALYSIS = "WHAT_IF_ANALYSIS"
    CONVERSATIONAL_ASSISTANCE = "CONVERSATIONAL_ASSISTANCE"
    OWNER_CLARIFICATION = "OWNER_CLARIFICATION"
    SCHEME_INVESTIGATION = "SCHEME_INVESTIGATION"
    SCHEME_ADMIN_REVIEW = "SCHEME_ADMIN_REVIEW"
    SCHEME_IMPACT_REASSESSMENT = "SCHEME_IMPACT_REASSESSMENT"


class GlobalWorkflowStatus(str, Enum):
    CREATED = "CREATED"
    RUNNING = "RUNNING"
    REWORK_REQUIRED = "REWORK_REQUIRED"
    WAITING_FOR_OWNER = "WAITING_FOR_OWNER"
    WAITING_FOR_ADMIN = "WAITING_FOR_ADMIN"
    RETRY_PENDING = "RETRY_PENDING"
    COMPLETED = "COMPLETED"
    PARTIALLY_COMPLETED = "PARTIALLY_COMPLETED"
    FAILED = "FAILED"
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
    CANCELLED = "CANCELLED"


class GlobalWorkflowContract(BaseModel):
    global_workflow_id: str
    request_id: str
    business_id: str | None = None
    initiating_actor: str
    workflow_type: GlobalWorkflowType
    current_stage: str = "INIT"
    status: GlobalWorkflowStatus = GlobalWorkflowStatus.CREATED
    active_agent: str | None = None

    # Upstream/downstream references
    evidence_workflow_id: str | None = None
    verification_id: str | None = None
    case_workflow_id: str | None = None
    evidence_graph_version: str | None = None
    verification_package_id: str | None = None
    dossier_id: str | None = None
    case_assessment_id: str | None = None

    # Human intervention references (owner vs admin kept separate)
    pending_clarification_ids: list[str] = Field(default_factory=list)
    admin_review_id: str | None = None
    pause_reason: str | None = None
    resume_token: str | None = None

    # Resource limits & counters
    token_budget_limit: int = 100000
    tokens_used: int = 0
    execution_count: int = 0
    revision: int = 1
    idempotency_key: str | None = None
    failure_info: dict[str, Any] | None = None

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: datetime | None = None


class GlobalOrchestratorState(TypedDict, total=False):
    global_workflow_id: str
    request_id: str
    business_id: str | None
    workflow_type: str
    current_stage: str
    status: str
    active_agent: str | None
    evidence_workflow_id: str | None
    verification_id: str | None
    case_workflow_id: str | None
    pending_clarification_ids: list[str]
    admin_review_id: str | None
    revision: int
    tokens_used: int
    token_budget_limit: int
    failure_info: dict[str, Any] | None
