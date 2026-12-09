"""PostgreSQL ORM models for Evidence Agent state, traces, allocations, and handoffs."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

_JSONB = JSONB().with_variant(JSON(), "sqlite")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class IntakePackageRecord(Base):
    """Persisted validated IntakePackage keyed by workflow_id."""

    __tablename__ = "intake_packages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workflow_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    package_id: Mapped[str] = mapped_column(String(128), nullable=False)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class EvidenceRunRecord(Base):
    """Execution state of an Evidence Agent workflow run."""

    __tablename__ = "evidence_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workflow_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(64), default="PENDING", nullable=False)
    current_graph_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    iterations: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tool_calls_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    pending_clarification_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    messages_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )



class ToolExecutionTraceRecord(Base):
    """Immutable trace of every tool invocation made by the Evidence Agent."""

    __tablename__ = "tool_execution_traces"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workflow_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    iteration: Mapped[int] = mapped_column(Integer, nullable=False)
    tool_name: Mapped[str] = mapped_column(String(128), nullable=False)
    arguments_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    result_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class LLMUsageRecord(Base):
    """Token usage tracking for LLM calls."""

    __tablename__ = "llm_usage_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workflow_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    agent_name: Mapped[str] = mapped_column(
        String(64), default="unknown", server_default="unknown", index=True, nullable=False
    )
    execution_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    component: Mapped[str | None] = mapped_column(String(128), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="SUCCESS", server_default="SUCCESS", nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cached_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class ClarificationRequestRecord(Base):
    """Clarification requests routed through the Orchestrator to the Intake Agent."""

    __tablename__ = "clarification_requests"
    __table_args__ = (
        Index(
            "uq_pending_clarification_dedup",
            "dedup_key",
            unique=True,
            postgresql_where=text("status = 'PENDING' AND dedup_key IS NOT NULL"),
            sqlite_where=text("status = 'PENDING' AND dedup_key IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    clarification_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    workflow_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    verification_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    task_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    thread_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    dedup_key: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    affected_record_ids_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    ambiguity_description: Mapped[str] = mapped_column(Text, nullable=False)
    possible_interpretations_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    question_for_business_owner: Mapped[str] = mapped_column(Text, nullable=False)
    required_context: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    owner_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    provenance_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    requested_by_agent: Mapped[str] = mapped_column(String(64), default="evidence_agent", nullable=False)
    graph_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    why_it_matters: Mapped[str] = mapped_column(Text, default="", nullable=False)
    priority: Mapped[str] = mapped_column(String(32), default="MEDIUM", nullable=False)
    materiality: Mapped[str] = mapped_column(String(32), default="MEDIUM", nullable=False)
    alternative_documents_csv: Mapped[str] = mapped_column(Text, default="", nullable=False)
    execution_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    expected_response_type: Mapped[str] = mapped_column(String(64), default="TEXT_OR_VOICE", nullable=False)
    required_evidence_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    intake_session_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    presented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    routed_back_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    originating_agent_task_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("agent_tasks.task_id", ondelete="SET NULL"), index=True, nullable=True
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class VerificationPackageRecord(Base):
    """Verification packages submitted by Evidence Agent to Orchestrator."""

    __tablename__ = "verification_packages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workflow_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    graph_version: Mapped[str] = mapped_column(String(64), nullable=False)
    package_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class GraphVersionRecord(Base):
    """Graph version history and immutability tracking per business."""

    __tablename__ = "graph_versions"
    __table_args__ = (
        UniqueConstraint("business_id", "graph_version", name="uq_business_graph_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    graph_version: Mapped[str] = mapped_column(String(64), nullable=False)
    parent_graph_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    version_reason: Mapped[str] = mapped_column(Text, nullable=False)
    submitted_for_verification: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class TransactionAllocationRecord(Base):
    """Deterministic payment-to-invoice allocation ledger."""

    __tablename__ = "transaction_allocations"
    __table_args__ = (
        UniqueConstraint(
            "business_id",
            "graph_version",
            "transaction_id",
            "invoice_id",
            name="uq_tx_inv_allocation",
        ),
        CheckConstraint("allocated_amount > 0", name="ck_allocation_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    graph_version: Mapped[str] = mapped_column(String(64), nullable=False)
    transaction_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    invoice_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    allocated_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PROPOSED", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


# ---------------------------------------------------------------------------
# Nidhara Verification Agent Verification & Structured Audit Models
# ---------------------------------------------------------------------------


class VerificationRunRecord(Base):
    """Execution state and checkpoint record of a Verification Agent verification run."""

    __tablename__ = "verification_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    verification_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    workflow_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    graph_version: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(64), default="PENDING", nullable=False)
    iterations: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tool_calls_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    pending_clarification_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    pending_evidence_message_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    active_dossier_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )



class AuditEventRecord(Base):
    """Append-only structured audit event record for verification workflows."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    verification_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("verification_runs.verification_id"), index=True, nullable=False
    )
    workflow_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    actor_agent: Mapped[str] = mapped_column(String(64), nullable=False)
    target_entity_type: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    target_entity_id: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    graph_version: Mapped[str] = mapped_column(String(64), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class VerificationToolExecutionRecord(Base):
    """Append-only typed tool execution record for Verification Agent."""

    __tablename__ = "verification_tool_executions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    execution_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    verification_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("verification_runs.verification_id"), index=True, nullable=False
    )
    workflow_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    calling_agent: Mapped[str] = mapped_column(String(64), nullable=False)
    thread_id: Mapped[str] = mapped_column(String(128), default="coordinator", index=True, nullable=False)
    iteration: Mapped[int] = mapped_column(Integer, nullable=False)
    tool_name: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    target_entity_id: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    graph_version: Mapped[str] = mapped_column(String(64), nullable=False)
    input_parameters_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    structured_result_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class InvestigationTaskRecord(Base):
    """Persisted investigation task dispatched by the Audit Coordinator."""

    __tablename__ = "investigation_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    verification_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("verification_runs.verification_id"), index=True, nullable=False
    )
    workflow_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    thread_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    thread_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_entities_csv: Mapped[str] = mapped_column(Text, default="", nullable=False)
    objective: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(String(32), default="MEDIUM", nullable=False)
    dependency_task_ids_csv: Mapped[str] = mapped_column(Text, default="", nullable=False)
    graph_version: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    outcome_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )



class InvestigationFindingRecord(Base):
    """Structured financial verification finding linked to task and evidence references."""

    __tablename__ = "investigation_findings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    finding_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    verification_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("verification_runs.verification_id"), index=True, nullable=False
    )
    task_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("investigation_tasks.task_id"), index=True, nullable=False
    )
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    thread_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    claim_references_csv: Mapped[str] = mapped_column(Text, default="", nullable=False)
    supporting_evidence_refs_csv: Mapped[str] = mapped_column(Text, default="", nullable=False)
    evidence_strength: Mapped[str] = mapped_column(String(64), nullable=False)
    validity_assessment: Mapped[str] = mapped_column(Text, nullable=False)
    consistency_assessment: Mapped[str] = mapped_column(Text, nullable=False)
    integrity_assessment: Mapped[str] = mapped_column(String(64), nullable=False)
    finding_status: Mapped[str] = mapped_column(String(32), nullable=False)
    reasoning_summary: Mapped[str] = mapped_column(Text, nullable=False)
    limitations: Mapped[str] = mapped_column(Text, default="", nullable=False)
    graph_version: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )



class FindingHistoryRecord(Base):
    """Append-only history of changes to investigation findings."""

    __tablename__ = "finding_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    history_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    finding_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("investigation_findings.finding_id"), index=True, nullable=False
    )
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    previous_status: Mapped[str] = mapped_column(String(32), nullable=False)
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    change_reason: Mapped[str] = mapped_column(Text, nullable=False)
    changed_by_agent: Mapped[str] = mapped_column(String(64), nullable=False)
    graph_version: Mapped[str] = mapped_column(String(64), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class AgentMessageRecord(Base):
    """Persistent two-way communication between Verification Agent and Evidence Agent."""

    __tablename__ = "agent_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    message_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    verification_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("verification_runs.verification_id"), index=True, nullable=False
    )
    workflow_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    sender_agent: Mapped[str] = mapped_column(String(64), nullable=False)
    recipient_agent: Mapped[str] = mapped_column(String(64), nullable=False)
    message_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_ids_csv: Mapped[str] = mapped_column(Text, default="", nullable=False)
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    reason_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    required_evidence_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    response_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    supporting_evidence_refs_csv: Mapped[str] = mapped_column(Text, default="", nullable=False)
    assumptions_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    limitations_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    reassessment_outcome: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resulting_graph_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    related_finding_ids_csv: Mapped[str] = mapped_column(Text, default="", nullable=False)
    follow_up_action: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    final_disposition: Mapped[str] = mapped_column(String(64), default="OPEN", nullable=False)
    graph_version: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class OwnerResponseRecord(Base):
    """Structured owner response record linked to ClarificationRequestRecord."""

    __tablename__ = "owner_responses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    response_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    clarification_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("clarification_requests.clarification_id"), unique=True, index=True, nullable=False
    )
    workflow_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    original_statement: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_response: Mapped[str] = mapped_column(Text, nullable=False)
    responder_identity: Mapped[str] = mapped_column(String(128), nullable=False)
    attachment_refs_csv: Mapped[str] = mapped_column(Text, default="", nullable=False)
    related_claim_ids_csv: Mapped[str] = mapped_column(Text, default="", nullable=False)
    disposition: Mapped[str] = mapped_column(String(64), nullable=False)
    provenance_classification: Mapped[str] = mapped_column(String(64), default="OWNER_STATEMENT", nullable=False)
    responded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class OwnerFinancialInterpretationRecord(Base):
    """Business-context financial interpretation and its owner review lifecycle."""

    __tablename__ = "owner_financial_interpretations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    interpretation_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    verification_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("verification_runs.verification_id"), index=True, nullable=False
    )
    workflow_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    graph_version: Mapped[str] = mapped_column(String(64), nullable=False)
    related_claim_ids_csv: Mapped[str] = mapped_column(Text, default="", nullable=False)
    supporting_transaction_ids_csv: Mapped[str] = mapped_column(Text, default="", nullable=False)
    supporting_document_ids_csv: Mapped[str] = mapped_column(Text, default="", nullable=False)
    ai_interpretation_text: Mapped[str] = mapped_column(Text, nullable=False)
    is_ai_generated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    based_on_observed_records: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    based_on_owner_statements: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    owner_review_status: Mapped[str] = mapped_column(String(32), default="PENDING_REVIEW", nullable=False)
    owner_correction_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    independent_corroboration_status: Mapped[str] = mapped_column(
        Text, default="NOT_INDEPENDENTLY_CORROBORATED", nullable=False
    )
    disclosure_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )



class OwnerApprovalRecord(Base):
    """Explicit owner approval/dispute record for a business-context interpretation."""

    __tablename__ = "owner_approvals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    approval_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    interpretation_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("owner_financial_interpretations.interpretation_id"),
        index=True,
        nullable=False,
    )
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    workflow_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    owner_identity: Mapped[str] = mapped_column(String(128), nullable=False)
    approval_status: Mapped[str] = mapped_column(String(32), nullable=False)
    owner_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class InvestigationDecisionRecord(Base):
    """Append-only record of significant investigation decisions."""

    __tablename__ = "investigation_decisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    decision_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    verification_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("verification_runs.verification_id"), index=True, nullable=False
    )
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    task_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("investigation_tasks.task_id"), index=True, nullable=True
    )
    finding_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("investigation_findings.finding_id"), index=True, nullable=True
    )
    thread_id: Mapped[str] = mapped_column(String(128), default="coordinator", nullable=False)
    decision_type: Mapped[str] = mapped_column(String(64), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_refs_csv: Mapped[str] = mapped_column(Text, default="", nullable=False)
    alternatives_considered: Mapped[str] = mapped_column(Text, default="", nullable=False)
    resulting_action: Mapped[str] = mapped_column(Text, nullable=False)
    graph_version: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class CrossInvestigationConflictRecord(Base):
    """Explicit disagreement between investigation threads."""

    __tablename__ = "cross_investigation_conflicts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conflict_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    verification_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("verification_runs.verification_id"), index=True, nullable=False
    )
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    conflict_type: Mapped[str] = mapped_column(String(64), nullable=False)
    thread_a_id: Mapped[str] = mapped_column(String(128), nullable=False)
    thread_b_id: Mapped[str] = mapped_column(String(128), nullable=False)
    finding_a_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("investigation_findings.finding_id"), nullable=False
    )
    finding_b_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("investigation_findings.finding_id"), nullable=False
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    resolution_status: Mapped[str] = mapped_column(String(32), default="OPEN", nullable=False)
    resolution_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    graph_version: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )



class ConflictResolutionHistoryRecord(Base):
    """Append-only history of cross-investigation conflict resolutions."""

    __tablename__ = "conflict_resolution_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    history_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    conflict_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("cross_investigation_conflicts.conflict_id"), index=True, nullable=False
    )
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    previous_status: Mapped[str] = mapped_column(String(32), nullable=False)
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    resolution_notes: Mapped[str] = mapped_column(Text, nullable=False)
    resolved_by: Mapped[str] = mapped_column(String(64), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class DossierVersionRecord(Base):
    """Versioned Verified Financial Evidence Dossier with explicit 8-section storage."""

    __tablename__ = "dossier_versions"
    __table_args__ = (
        UniqueConstraint("verification_id", "dossier_version", name="uq_verification_dossier_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dossier_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    verification_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("verification_runs.verification_id"), index=True, nullable=False
    )
    workflow_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    dossier_version: Mapped[str] = mapped_column(String(64), nullable=False)
    graph_version: Mapped[str] = mapped_column(String(64), nullable=False)
    section_1_business_financial_overview: Mapped[str] = mapped_column(Text, nullable=False)
    section_2_verified_evidence: Mapped[str] = mapped_column(Text, nullable=False)
    section_3_qualified_evidence: Mapped[str] = mapped_column(Text, nullable=False)
    section_4_business_context_interpretation: Mapped[str] = mapped_column(Text, nullable=False)
    section_5_discrepancies_and_integrity: Mapped[str] = mapped_column(Text, nullable=False)
    section_6_evidence_gaps_and_limitations: Mapped[str] = mapped_column(Text, nullable=False)
    section_7_recommendations: Mapped[str] = mapped_column(Text, nullable=False)
    section_8_audit_traceability: Mapped[str] = mapped_column(Text, nullable=False)
    disclosure_included: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


# ---------------------------------------------------------------------------
# Nidhara Case Agent Assessment, Scheme, Dossier & Durable Job Models
# ---------------------------------------------------------------------------


class CaseAssessmentRecord(Base):
    """Top-level business credit appraisal case keyed by case_id."""

    __tablename__ = "case_assessments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    workflow_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    latest_version_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    loan_purpose: Mapped[str] = mapped_column(Text, default="", nullable=False)
    requested_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    requested_tenure_months: Mapped[int] = mapped_column(Integer, nullable=False)
    proposed_interest_rate_pct: Mapped[Decimal] = mapped_column(Numeric(6, 4), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    stale_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    profile_version_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )



class CaseAssessmentVersionRecord(Base):
    """Immutable versioned Case Assessment snapshot (INITIAL or UPDATED)."""

    __tablename__ = "case_assessment_versions"
    __table_args__ = (
        UniqueConstraint("case_id", "version_number", name="uq_case_assessment_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    case_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("case_assessments.case_id"), index=True, nullable=False
    )
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    assessment_stage: Mapped[str] = mapped_column(String(32), nullable=False)  # INITIAL | UPDATED
    graph_version: Mapped[str] = mapped_column(String(64), nullable=False)
    verification_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("verification_runs.verification_id"), index=True, nullable=True
    )
    supersedes_version_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    methodology_version: Mapped[str] = mapped_column(String(32), default="1.3.0", nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), default="1.0.0", nullable=False)
    assessment_period_start: Mapped[str | None] = mapped_column(String(32), nullable=True)
    assessment_period_end: Mapped[str | None] = mapped_column(String(32), nullable=True)
    consistency_tier: Mapped[str] = mapped_column(String(64), default="INSUFFICIENT_DATA", nullable=False)
    business_profile_json: Mapped[dict[str, Any]] = mapped_column(_JSONB, default=dict, nullable=False)
    exploration_manifest_json: Mapped[dict[str, Any]] = mapped_column(_JSONB, default=dict, nullable=False)
    assessment_dimensions_json: Mapped[dict[str, Any]] = mapped_column(_JSONB, default=dict, nullable=False)
    limitations_summary_json: Mapped[list[str]] = mapped_column(_JSONB, default=list, nullable=False)
    is_locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    profile_version_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class CaseMetricResultRecord(Base):
    """Deterministic financial metric result scoped to a CaseAssessmentVersion."""

    __tablename__ = "case_metric_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    metric_result_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    version_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("case_assessment_versions.version_id"), index=True, nullable=False
    )
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    metric_code: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    metric_name: Mapped[str] = mapped_column(String(128), nullable=False)
    value_numeric: Mapped[Decimal | None] = mapped_column(Numeric(20, 6), nullable=True)
    value_json: Mapped[dict[str, Any]] = mapped_column(_JSONB, default=dict, nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    assessment_period: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    calculation_status: Mapped[str] = mapped_column(String(32), nullable=False)
    formula_applied: Mapped[str] = mapped_column(Text, default="", nullable=False)
    limitations_json: Mapped[list[str]] = mapped_column(_JSONB, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class CaseMetricEvidenceRefRecord(Base):
    """Normalized evidence provenance link for a CaseMetricResult."""

    __tablename__ = "case_metric_evidence_refs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ref_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    metric_result_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("case_metric_results.metric_result_id"), index=True, nullable=False
    )
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    neo4j_node_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    neo4j_relationship_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    source_document_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    evidence_classification: Mapped[str] = mapped_column(String(32), default="REQUIRES_REVIEW", nullable=False)
    uncertainty_status: Mapped[str] = mapped_column(String(32), default="SUPPORTED", nullable=False)
    verification_state: Mapped[str] = mapped_column(String(32), default="UNVERIFIED", nullable=False)
    role_in_metric: Mapped[str] = mapped_column(String(64), nullable=False)


class CaseDomainCoverageRecord(Base):
    """Domain-based evidence sufficiency tracking (completeness separate from provenance)."""

    __tablename__ = "case_domain_coverages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    coverage_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    version_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("case_assessment_versions.version_id"), index=True, nullable=False
    )
    domain_name: Mapped[str] = mapped_column(String(64), nullable=False)
    completeness_status: Mapped[str] = mapped_column(String(32), nullable=False)  # COMPLETE | PARTIAL | MISSING
    missing_facts_json: Mapped[list[str]] = mapped_column(_JSONB, default=list, nullable=False)
    provenance_breakdown_json: Mapped[dict[str, Any]] = mapped_column(_JSONB, default=dict, nullable=False)


class CaseRevenuePeriodCoverageRecord(Base):
    """Per-month 4-channel revenue coverage ledger."""

    __tablename__ = "case_revenue_period_coverages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    period_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    version_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("case_assessment_versions.version_id"), index=True, nullable=False
    )
    year_month: Mapped[str] = mapped_column(String(7), nullable=False)  # YYYY-MM
    bank_statements_status: Mapped[str] = mapped_column(String(32), nullable=False)
    upi_pos_status: Mapped[str] = mapped_column(String(32), nullable=False)
    invoices_orders_status: Mapped[str] = mapped_column(String(32), nullable=False)
    cash_sales_status: Mapped[str] = mapped_column(String(32), nullable=False)
    applicable_channels_json: Mapped[list[str]] = mapped_column(_JSONB, default=list, nullable=False)
    month_classification: Mapped[str] = mapped_column(String(32), nullable=False)
    observed_revenue: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"), nullable=False)


class CaseCalculationAssumptionRecord(Base):
    """Explicit calculation assumption or limitation attached to an assessment version."""

    __tablename__ = "case_calculation_assumptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    assumption_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    version_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("case_assessment_versions.version_id"), index=True, nullable=False
    )
    metric_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    assumption_key: Mapped[str] = mapped_column(String(128), nullable=False)
    assumption_value: Mapped[str] = mapped_column(Text, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_limitation: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class CaseStressScenarioRecord(Base):
    """Deterministic financial stress-test scenario result."""

    __tablename__ = "case_stress_scenarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    version_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("case_assessment_versions.version_id"), index=True, nullable=False
    )
    scenario_name: Mapped[str] = mapped_column(String(128), nullable=False)
    parameters_json: Mapped[dict[str, Any]] = mapped_column(_JSONB, default=dict, nullable=False)
    results_json: Mapped[dict[str, Any]] = mapped_column(_JSONB, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class CaseAssessmentFindingRecord(Base):
    """Structured, auditable Case Agent finding (replaces hidden chain-of-thought)."""

    __tablename__ = "case_assessment_findings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    finding_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    version_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("case_assessment_versions.version_id"), index=True, nullable=False
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_refs_json: Mapped[list[str]] = mapped_column(_JSONB, default=list, nullable=False)
    calculation_refs_json: Mapped[list[str]] = mapped_column(_JSONB, default=list, nullable=False)
    graph_version: Mapped[str] = mapped_column(String(64), nullable=False)
    assumptions_json: Mapped[list[str]] = mapped_column(_JSONB, default=list, nullable=False)
    assessment_status: Mapped[str] = mapped_column(String(32), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    limitations_json: Mapped[list[str]] = mapped_column(_JSONB, default=list, nullable=False)
    recommended_next_action: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class CaseSchemeEvaluationRecord(Base):
    """Rules-based Central & Tamil Nadu scheme eligibility evaluation."""

    __tablename__ = "case_scheme_evaluations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evaluation_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    version_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("case_assessment_versions.version_id"), index=True, nullable=False
    )
    scheme_code: Mapped[str] = mapped_column(String(64), nullable=False)
    scheme_name: Mapped[str] = mapped_column(String(256), nullable=False)
    jurisdiction: Mapped[str] = mapped_column(String(32), nullable=False)  # CENTRAL | TAMIL_NADU
    rule_version: Mapped[str] = mapped_column(String(32), nullable=False)
    source_reference: Mapped[str] = mapped_column(Text, nullable=False)
    last_verified_date: Mapped[str] = mapped_column(String(32), nullable=False)
    applicant_eligibility_status: Mapped[str] = mapped_column(String(32), nullable=False)
    facility_eligibility_status: Mapped[str] = mapped_column(String(32), nullable=False)
    benefit_eligibility_status: Mapped[str] = mapped_column(String(32), nullable=False)
    overall_status: Mapped[str] = mapped_column(String(32), nullable=False)
    matched_conditions_json: Mapped[list[str]] = mapped_column(_JSONB, default=list, nullable=False)
    unmet_conditions_json: Mapped[list[str]] = mapped_column(_JSONB, default=list, nullable=False)
    missing_conditions_json: Mapped[list[str]] = mapped_column(_JSONB, default=list, nullable=False)
    required_documents_json: Mapped[list[str]] = mapped_column(_JSONB, default=list, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class CaseDossierVersionRecord(Base):
    """16-section lender-ready Case Dossier persisted per CaseAssessmentVersion."""

    __tablename__ = "case_dossier_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dossier_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    case_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("case_assessments.case_id"), index=True, nullable=False
    )
    version_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("case_assessment_versions.version_id"), unique=True, index=True, nullable=False
    )
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    assessment_stage: Mapped[str] = mapped_column(String(32), nullable=False)
    graph_version: Mapped[str] = mapped_column(String(64), nullable=False)
    sections_json: Mapped[dict[str, Any]] = mapped_column(_JSONB, nullable=False)
    comparison_summary_json: Mapped[dict[str, Any] | None] = mapped_column(_JSONB, nullable=True)
    rendered_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class CaseBravestReassessmentRecord(Base):
    """Audit link between an INITIAL version, Bravest verification run, and UPDATED version."""

    __tablename__ = "case_bravest_reassessments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reassessment_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    case_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("case_assessments.case_id"), index=True, nullable=False
    )
    prior_version_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("case_assessment_versions.version_id"), nullable=False
    )
    updated_version_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("case_assessment_versions.version_id"), nullable=False
    )
    verification_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("verification_runs.verification_id"), index=True, nullable=False
    )
    post_verification_unverified_node_ids_json: Mapped[list[str]] = mapped_column(
        _JSONB, default=list, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class CaseBravestReassessmentItemRecord(Base):
    """Normalized per-metric delta record for a Bravest-triggered reassessment."""

    __tablename__ = "case_bravest_reassessment_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    item_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    reassessment_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("case_bravest_reassessments.reassessment_id"), index=True, nullable=False
    )
    bravest_finding_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    affected_metric_code: Mapped[str] = mapped_column(String(64), nullable=False)
    recomputed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    delta_json: Mapped[dict[str, Any]] = mapped_column(_JSONB, default=dict, nullable=False)


class CaseAssessmentJobRecord(Base):
    """Durable PostgreSQL-backed background job queue for Case Agent assessments."""

    __tablename__ = "case_assessment_jobs"
    __table_args__ = (
        Index(
            "uq_active_case_job",
            "case_id",
            "job_type",
            unique=True,
            postgresql_where=text("status IN ('PENDING', 'CLAIMED', 'RUNNING', 'RETRY_WAIT')"),
            sqlite_where=text("status IN ('PENDING', 'CLAIMED', 'RUNNING', 'RETRY_WAIT')"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    case_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("case_assessments.case_id"), index=True, nullable=False
    )
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    job_type: Mapped[str] = mapped_column(String(32), nullable=False)  # INITIAL | UPDATED
    target_graph_version: Mapped[str] = mapped_column(String(64), nullable=False)
    verification_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    applicable_channels_json: Mapped[list[str]] = mapped_column(_JSONB, default=list, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True, nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    next_run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    locked_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class SchemeCatalogueRecord(Base):
    """Government scheme catalogue imported from CSV and evaluated by SchemeIntelligenceEngine."""

    __tablename__ = "scheme_catalogue"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scheme_code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    scheme_name: Mapped[str] = mapped_column(String(256), nullable=False)
    government_level: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    implementing_agency: Mapped[str] = mapped_column(Text, nullable=False)
    scheme_type: Mapped[str] = mapped_column(String(128), nullable=False)
    geography: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    eligible_sectors: Mapped[str] = mapped_column(Text, nullable=False)
    business_stage: Mapped[str] = mapped_column(String(128), nullable=False)
    beneficiary_type: Mapped[str] = mapped_column(Text, nullable=False)
    project_cost_min_inr: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    project_cost_max_inr: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    credit_facility_max_inr: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    credit_facility_max_raw: Mapped[str | None] = mapped_column(Text, nullable=True)
    subsidy_rate_min_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    subsidy_rate_max_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    subsidy_rate_raw: Mapped[str | None] = mapped_column(Text, nullable=True)
    subsidy_cap_inr: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    interest_subvention_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    interest_subvention_raw: Mapped[str | None] = mapped_column(Text, nullable=True)
    collateral_rule: Mapped[str] = mapped_column(Text, nullable=False)
    who_applies: Mapped[str] = mapped_column(Text, nullable=False)
    application_procedure: Mapped[str] = mapped_column(Text, default="", nullable=False)
    eligibility_rules_json: Mapped[list[dict[str, Any]]] = mapped_column(_JSONB, default=list, nullable=False)
    project_cost_limits_json: Mapped[dict[str, Any]] = mapped_column(_JSONB, default=dict, nullable=False)
    required_documents_json: Mapped[list[str]] = mapped_column(_JSONB, default=list, nullable=False)
    official_source_url: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_status: Mapped[str] = mapped_column(String(64), nullable=False)
    review_required: Mapped[str] = mapped_column(Text, default="", nullable=False)
    researched_on: Mapped[str] = mapped_column(String(32), nullable=False)
    catalogue_version: Mapped[str] = mapped_column(String(32), nullable=False)
    rule_version: Mapped[str] = mapped_column(String(32), default="1.0", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class CaseExecutionRecord(Base):
    """Synchronous Case Orchestrator execution record tracking stage statuses and outputs."""

    __tablename__ = "case_executions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    execution_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, index=True, nullable=True)
    case_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("case_assessments.case_id"), index=True, nullable=False
    )
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    graph_version: Mapped[str] = mapped_column(String(64), nullable=False)
    verification_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    overall_status: Mapped[str] = mapped_column(String(32), default="RUNNING", nullable=False)
    business_understanding_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    investigation_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    financial_appraisal_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    scheme_evaluation_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    bravest_verification_status: Mapped[str] = mapped_column(String(32), default="NOT_REQUESTED", nullable=False)
    initial_version_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    updated_version_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    initial_dossier_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    updated_dossier_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    clarification_ids_json: Mapped[list[str]] = mapped_column(_JSONB, default=list, nullable=False)
    errors_json: Mapped[list[str]] = mapped_column(_JSONB, default=list, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# ---------------------------------------------------------------------------
# Nidhara Intake Agent Models (Sessions, Progressive Profile, Docs, Notifications)
# ---------------------------------------------------------------------------


class IntakeSessionRecord(Base):
    """Persistent conversational Intake Agent session scoped to business_id & workflow_id."""

    __tablename__ = "intake_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    workflow_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    owner_subject_id: Mapped[str] = mapped_column(String(128), default="local-dev", nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(16), default="ta-IN", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", index=True, nullable=False)
    current_domain: Mapped[str] = mapped_column(String(64), default="owner_identity", nullable=False)
    iterations: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tool_calls_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    messages_json: Mapped[list[dict[str, Any]]] = mapped_column(_JSONB, default=list, nullable=False)
    completeness_json: Mapped[dict[str, Any]] = mapped_column(_JSONB, default=dict, nullable=False)
    submitted_package_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class IntakeConversationTurnRecord(Base):
    """Immutable turn-by-turn log of voice/text interactions within an Intake session."""

    __tablename__ = "intake_conversation_turns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    turn_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    session_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("intake_sessions.session_id"), index=True, nullable=False
    )
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    turn_index: Mapped[int] = mapped_column(Integer, nullable=False)
    speaker: Mapped[str] = mapped_column(String(32), nullable=False)  # OWNER | AGENT | SYSTEM
    input_modality: Mapped[str] = mapped_column(String(16), nullable=False)  # VOICE | TEXT | DOCUMENT
    original_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    transcript_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    language_code: Mapped[str] = mapped_column(String(16), default="ta-IN", nullable=False)
    audio_storage_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    tts_audio_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(_JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class BusinessProfileFactRecord(Base):
    """Append-only versioned business profile fact preserving provenance and correction history."""

    __tablename__ = "business_profile_facts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fact_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    session_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("intake_sessions.session_id"), index=True, nullable=False
    )
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    domain: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    field_path: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    value_json: Mapped[Any] = mapped_column(_JSONB, nullable=True)
    availability_status: Mapped[str] = mapped_column(
        String(32), default="KNOWN", nullable=False
    )  # KNOWN | UNKNOWN | NOT_APPLICABLE | NOT_YET_COLLECTED | CONFLICTING_INFORMATION
    source_type: Mapped[str] = mapped_column(
        String(64), default="OWNER_DECLARED", nullable=False
    )  # OWNER_DECLARED | USER_UPLOADED_DOCUMENT
    source_ref_id: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    extraction_method: Mapped[str] = mapped_column(String(64), default="CONVERSATION_LLM", nullable=False)
    extraction_confidence: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True)
    owner_confirmation_status: Mapped[str] = mapped_column(
        String(32), default="UNCONFIRMED", nullable=False
    )  # CONFIRMED | UNCONFIRMED | CORRECTED | DISPUTED
    independent_verification_status: Mapped[str] = mapped_column(
        String(32), default="UNVERIFIED", nullable=False
    )  # Always UNVERIFIED at Intake
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    supersedes_fact_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    corrected_by_subject_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    correction_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    affected_record_ids_json: Mapped[list[str]] = mapped_column(_JSONB, default=list, nullable=False)
    conflict_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class IntakeDocumentRecord(Base):
    """Uploaded business document metadata, storage reference, and OCR extraction state."""

    __tablename__ = "intake_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    session_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("intake_sessions.session_id"), index=True, nullable=False
    )
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    document_category: Mapped[str] = mapped_column(String(64), default="OTHER", nullable=False)
    upload_source: Mapped[str] = mapped_column(
        String(32), default="INDEPENDENT_LIBRARY", nullable=False
    )  # GUIDED_REQUEST | INDEPENDENT_LIBRARY
    guidance_request_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    original_filename: Mapped[str] = mapped_column(String(256), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    storage_uri: Mapped[str] = mapped_column(Text, nullable=False)
    ocr_status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True, nullable=False)
    sarvam_job_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    sarvam_job_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    sarvam_operation_type: Mapped[str | None] = mapped_column(String(32), nullable=True)  # PARSE | EXTRACT
    extraction_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    extraction_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    raw_ocr_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_understanding_json: Mapped[dict[str, Any] | None] = mapped_column(_JSONB, nullable=True)
    interpretation_status: Mapped[str] = mapped_column(
        String(32), default="PENDING", index=True, nullable=False
    )  # PENDING | INTERPRETED | REQUIRES_REVIEW | FAILED
    extracted_fields_json: Mapped[dict[str, Any]] = mapped_column(_JSONB, default=dict, nullable=False)
    field_confidences_json: Mapped[dict[str, Any]] = mapped_column(_JSONB, default=dict, nullable=False)
    pages_json: Mapped[dict[str, str]] = mapped_column(_JSONB, default=dict, nullable=False)
    extraction_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    extracted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class IntakeDocumentJobRecord(Base):
    """Durable PostgreSQL-backed background job queue for Sarvam Vision OCR extraction."""

    __tablename__ = "intake_document_jobs"
    __table_args__ = (
        Index(
            "uq_active_intake_doc_job",
            "document_id",
            unique=True,
            postgresql_where=text("status IN ('PENDING', 'CLAIMED', 'RUNNING', 'RETRY_WAIT')"),
            sqlite_where=text("status IN ('PENDING', 'CLAIMED', 'RUNNING', 'RETRY_WAIT')"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    document_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("intake_documents.document_id"), index=True, nullable=False
    )
    session_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True, nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    next_run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    locked_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class IntakeNotificationPreferenceRecord(Base):
    """Explicit owner opt-in preference for proactive notifications (defaults to opted_in=False)."""

    __tablename__ = "intake_notification_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    opted_in: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    preferred_channel: Mapped[str] = mapped_column(String(32), default="IN_APP_VOICE", nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(16), default="ta-IN", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class IntakeNotificationEventRecord(Base):
    """Append-only lifecycle log for dossier availability and user notifications."""

    __tablename__ = "intake_notification_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    workflow_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    case_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    dossier_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    clarification_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("clarification_requests.clarification_id", ondelete="SET NULL"), index=True, nullable=True
    )
    event_type: Mapped[str] = mapped_column(
        String(64), index=True, nullable=False
    )  # DOSSIER_GENERATED | DOSSIER_READY | NOTIFICATION_ELIGIBLE | USER_NOTIFIED | EXPLANATION_REQUESTED | USER_ACKNOWLEDGED | DOSSIER_ACCESSED
    eligible: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    delivered: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_retries: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    message_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(_JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class ExternalAIUsageRecord(Base):
    """Measurable consumption tracking for non-LLM AI services (Sarvam STT, TTS, Document AI)."""

    __tablename__ = "external_ai_usage_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    usage_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    workflow_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    session_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    agent_name: Mapped[str] = mapped_column(String(64), default="intake_agent", index=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(64), default="sarvam", index=True, nullable=False)
    service_type: Mapped[str] = mapped_column(
        String(32), index=True, nullable=False
    )  # STT | TTS | VISION_PARSE | VISION_EXTRACT
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    request_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    audio_duration_seconds: Mapped[float | None] = mapped_column(Numeric(12, 3), nullable=True)
    character_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    operation_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="SUCCESS", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True, nullable=False)


class BusinessWorkflowRecord(Base):
    """Authoritative, row-lockable workflow lifecycle state per workflow_id."""

    __tablename__ = "business_workflows"
    __table_args__ = (
        Index(
            "uq_active_business_workflow",
            "business_id",
            unique=True,
            postgresql_where=text("is_active IS TRUE"),
            sqlite_where=text("is_active = 1"),
        ),
        CheckConstraint(
            "business_id <> '__ORPHANED_LEGACY__' OR is_active = false",
            name="ck_orphan_workflow_inactive",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workflow_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    workflow_mode: Mapped[str] = mapped_column(String(32), default="FIRST_TIME", nullable=False)
    overall_status: Mapped[str] = mapped_column(String(48), default="INTAKE_IN_PROGRESS", index=True, nullable=False)
    evidence_stage_status: Mapped[str] = mapped_column(String(32), default="NOT_STARTED", nullable=False)
    initial_case_stage_status: Mapped[str] = mapped_column(String(32), default="NOT_STARTED", nullable=False)
    verification_stage_status: Mapped[str] = mapped_column(String(32), default="NOT_STARTED", nullable=False)
    final_case_stage_status: Mapped[str] = mapped_column(String(32), default="NOT_STARTED", nullable=False)
    active_graph_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    active_verification_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    active_case_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    superseded_by_workflow_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("business_workflows.workflow_id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class AgentTaskRecord(Base):
    """Unified transactional outbox & durable inter-agent task queue."""

    __tablename__ = "agent_tasks"
    __table_args__ = (
        Index(
            "uq_active_agent_task",
            "idempotency_key",
            unique=True,
            postgresql_where=text("status IN ('WAITING_DEPENDENCY', 'PENDING', 'CLAIMED', 'RUNNING', 'RETRY_WAIT')"),
            sqlite_where=text("status IN ('WAITING_DEPENDENCY', 'PENDING', 'CLAIMED', 'RUNNING', 'RETRY_WAIT')"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    parent_task_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("agent_tasks.task_id", ondelete="SET NULL"), index=True, nullable=True
    )
    business_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    workflow_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    workflow_stage: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    originating_agent: Mapped[str] = mapped_column(String(64), nullable=False)
    receiving_agent: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    task_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    related_record_ids_json: Mapped[list[str]] = mapped_column(_JSONB, default=list, nullable=False)
    correlation_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    package_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(192), index=True, nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(_JSONB, default=dict, nullable=False)
    result_json: Mapped[dict[str, Any] | None] = mapped_column(_JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True, nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    next_run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    locked_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class AgentTaskDependencyRecord(Base):
    """Normalized DAG dependency edge between AgentTaskRecords."""

    __tablename__ = "agent_task_dependencies"
    __table_args__ = (
        UniqueConstraint("dependent_task_id", "prerequisite_task_id", name="uq_task_dependency_edge"),
        CheckConstraint("dependent_task_id <> prerequisite_task_id", name="ck_no_self_task_dependency"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dependent_task_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("agent_tasks.task_id", ondelete="CASCADE"), index=True, nullable=False
    )
    prerequisite_task_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("agent_tasks.task_id", ondelete="CASCADE"), index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
