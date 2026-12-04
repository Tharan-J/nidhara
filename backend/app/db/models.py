"""PostgreSQL ORM models for Evidence Agent state, traces, allocations, and handoffs."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, Numeric, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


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
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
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
