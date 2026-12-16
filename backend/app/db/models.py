import uuid
from datetime import datetime, date
from sqlalchemy import (
    Column,
    String,
    Text,
    Date,
    DateTime,
    Numeric,
    Integer,
    ForeignKey,
    func,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class Business(Base):
    __tablename__ = "businesses"

    user_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(Text, nullable=True)
    owner_name = Column(Text, nullable=True)
    owner_gender = Column(Text, nullable=True)
    preferred_language = Column(Text, nullable=True, server_default="en")
    phone = Column(Text, nullable=True)
    address = Column(Text, nullable=True)
    category = Column(Text, nullable=True)  # SC/ST/OBC/Minority/General
    constitution = Column(Text, nullable=True)
    date_of_establishment = Column(Date, nullable=True)
    pan_number = Column(Text, nullable=True)
    udyam_number = Column(Text, nullable=True)
    annual_turnover_inr = Column(Numeric, nullable=True)
    sector = Column(Text, nullable=True)  # tailoring / dairy / fabrication / ...
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class EvidenceGraph(Base):
    __tablename__ = "evidence_graph"

    user_id = Column(
        UUID(as_uuid=True), ForeignKey("businesses.user_id"), primary_key=True
    )
    graph_json = Column(JSONB, nullable=False)
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Clarification(Base):
    __tablename__ = "clarifications"

    exchange_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id = Column(UUID(as_uuid=True), nullable=True)
    user_id = Column(
        UUID(as_uuid=True), ForeignKey("businesses.user_id"), nullable=True
    )
    raised_by = Column(Text, nullable=True)
    question = Column(Text, nullable=True)
    related_node_id = Column(Text, nullable=True)
    owner_response = Column(Text, nullable=True)
    resolution = Column(Text, nullable=True)
    timestamp_asked = Column(DateTime(timezone=True), nullable=True)
    timestamp_answered = Column(DateTime(timezone=True), nullable=True)


class Receivable(Base):
    __tablename__ = "receivables"

    receivable_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True), ForeignKey("businesses.user_id"), nullable=True
    )
    node_id = Column(Text, nullable=True)
    amount = Column(Numeric, nullable=True)
    counterparty = Column(Text, nullable=True)
    direction_class = Column(Text, nullable=True)  # "A_individual" | "B_institutional"
    due_date = Column(Date, nullable=True)
    flagged_overdue_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(
        Text, nullable=True
    )  # "flagged" | "reminder_sent" | "samadhaan_filed" | "resolved"
    samadhaan_prefill_json = Column(JSONB, nullable=True)


class Scheme(Base):
    __tablename__ = "schemes"

    scheme_code = Column(Text, primary_key=True)
    scheme_name = Column(Text, nullable=True)
    government_level = Column(Text, nullable=True)
    implementing_agency = Column(Text, nullable=True)
    scheme_type = Column(Text, nullable=True)
    geography = Column(Text, nullable=True)
    eligible_sectors = Column(Text, nullable=True)
    business_stage = Column(Text, nullable=True)
    beneficiary_type = Column(Text, nullable=True)
    project_cost_min_inr = Column(Numeric, nullable=True)
    project_cost_max_inr = Column(Numeric, nullable=True)
    credit_facility_max_inr = Column(Numeric, nullable=True)
    subsidy_rate_pct = Column(Numeric, nullable=True)
    subsidy_cap_inr = Column(Numeric, nullable=True)
    interest_subvention_pct = Column(Numeric, nullable=True)
    collateral_rule = Column(Text, nullable=True)
    who_applies = Column(Text, nullable=True)
    eligibility_rules_json = Column(JSONB, nullable=False)
    official_source_url = Column(Text, nullable=True)
    review_required = Column(Text, nullable=True)
    catalogue_version = Column(Text, nullable=True)


class Dossier(Base):
    __tablename__ = "dossiers"

    dossier_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True), ForeignKey("businesses.user_id"), nullable=True, index=True
    )
    business_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    session_id = Column(UUID(as_uuid=True), nullable=True)
    workflow_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    scheme_code = Column(
        Text, ForeignKey("schemes.scheme_code"), nullable=True
    )
    dossier_json = Column(JSONB, nullable=False)
    explicit_requested_at = Column(DateTime(timezone=True), nullable=True)
    generated_at = Column(DateTime(timezone=True), nullable=True)
    generation_status = Column(
        Text, nullable=False, server_default="completed", index=True
    )  # pending | generating | completed | failed
    pdf_storage_path = Column(Text, nullable=True)
    pdf_file_size = Column(Integer, nullable=True)
    version = Column(Integer, nullable=False, server_default="1")
    data_snapshot_at = Column(DateTime(timezone=True), nullable=True)
    input_hash = Column(Text, nullable=True, index=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class LLMCallLog(Base):
    __tablename__ = "llm_call_log"

    call_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    conversation_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    turn_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    execution_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    workflow_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    agent_name = Column(Text, nullable=True, index=True)
    provider = Column(Text, nullable=True, index=True)
    model = Column(Text, nullable=True, index=True)
    prompt_tokens = Column(Integer, nullable=True)
    completion_tokens = Column(Integer, nullable=True)
    total_tokens = Column(Integer, nullable=True)
    input_cost_usd = Column(Numeric, nullable=True)
    output_cost_usd = Column(Numeric, nullable=True)
    cost_usd = Column(Numeric, nullable=True)
    currency = Column(Text, nullable=False, server_default="USD")
    pricing_source = Column(Text, nullable=True)
    latency_ms = Column(Integer, nullable=True)
    status = Column(Text, nullable=False, server_default="SUCCESS", index=True)
    error_category = Column(Text, nullable=True)
    retry_count = Column(Integer, nullable=False, server_default="0")
    timeout_ms = Column(Integer, nullable=True)
    request_timestamp = Column(DateTime(timezone=True), nullable=True)
    response_timestamp = Column(DateTime(timezone=True), nullable=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class AgentTrace(Base):
    __tablename__ = "agent_trace"

    event_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    conversation_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    turn_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    workflow_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    business_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    parent_execution_id = Column(UUID(as_uuid=True), nullable=True)
    agent_name = Column(Text, nullable=True, index=True)
    task_type = Column(Text, nullable=True)
    status = Column(Text, nullable=False, server_default="COMPLETED", index=True)
    node_entered_at = Column(DateTime(timezone=True), nullable=True, index=True)
    node_exited_at = Column(DateTime(timezone=True), nullable=True)
    duration_ms = Column(Integer, nullable=True)
    input_summary = Column(Text, nullable=True)
    output_summary = Column(Text, nullable=True)
    decision_taken = Column(Text, nullable=True)
    next_node = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)


class WorkflowExecution(Base):
    __tablename__ = "workflow_executions"

    workflow_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    turn_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    business_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    workflow_type = Column(Text, nullable=False, server_default="msme_credit_readiness")
    status = Column(Text, nullable=False, server_default="RUNNING", index=True)
    current_stage = Column(Text, nullable=True)
    active_agent = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    ended_at = Column(DateTime(timezone=True), nullable=True)
    duration_ms = Column(Integer, nullable=True)
    error_message = Column(Text, nullable=True)
    completed_nodes_json = Column(JSONB, nullable=False, server_default="[]")
    pending_clarification_json = Column(JSONB, nullable=True)
    retry_count = Column(Integer, nullable=False, server_default="0")
    revision = Column(Integer, nullable=False, server_default="1")


class ConversationSession(Base):
    __tablename__ = "conversation_sessions"

    conversation_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True), ForeignKey("businesses.user_id"), nullable=False, index=True
    )
    status = Column(Text, nullable=False, server_default="active", index=True)
    current_intent = Column(Text, nullable=True)
    collected_context_json = Column(JSONB, nullable=False, server_default="{}")
    missing_fields_json = Column(JSONB, nullable=False, server_default="[]")
    pending_questions_json = Column(JSONB, nullable=False, server_default="[]")
    evidence_candidates_json = Column(JSONB, nullable=False, server_default="[]")
    agent_findings_json = Column(JSONB, nullable=False, server_default="{}")
    clarification_count = Column(Integer, nullable=False, server_default="0")
    active_workflow_id = Column(UUID(as_uuid=True), nullable=True)
    version = Column(Integer, nullable=False, server_default="1")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ConversationTurn(Base):
    __tablename__ = "conversation_turns"

    turn_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id = Column(
        UUID(as_uuid=True),
        ForeignKey("conversation_sessions.conversation_id"),
        nullable=False,
        index=True,
    )
    turn_index = Column(Integer, nullable=False)
    idempotency_key = Column(Text, nullable=True)
    role = Column(Text, nullable=False)  # "user" | "assistant"
    content = Column(Text, nullable=False)
    language_code = Column(Text, nullable=False, server_default="en")
    intent = Column(Text, nullable=True)
    workflow_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    response_payload_json = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class CounterpartyAlias(Base):
    __tablename__ = "counterparty_aliases"

    alias_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True), ForeignKey("businesses.user_id"), nullable=False
    )
    raw_name = Column(Text, nullable=False)
    canonical_name = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class CollectionSession(Base):
    __tablename__ = "collection_sessions"

    collection_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True), ForeignKey("businesses.user_id"), nullable=False, index=True
    )
    status = Column(
        Text, nullable=False, server_default="collecting", index=True
    )  # collecting | ready_for_processing | processing | awaiting_clarification | completed | failed
    checklist_json = Column(JSONB, nullable=False, server_default="{}")
    missing_fields_json = Column(JSONB, nullable=False, server_default="[]")
    completion_pct = Column(Integer, nullable=False, server_default="0")
    workflow_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    processing_error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    completed_at = Column(DateTime(timezone=True), nullable=True)


class UploadedDocument(Base):
    __tablename__ = "uploaded_documents"

    document_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True), ForeignKey("businesses.user_id"), nullable=False, index=True
    )
    collection_id = Column(
        UUID(as_uuid=True),
        ForeignKey("collection_sessions.collection_id"),
        nullable=True,
        index=True,
    )
    original_filename = Column(Text, nullable=False)
    mime_type = Column(Text, nullable=False)
    file_size_bytes = Column(Integer, nullable=False)
    storage_path = Column(Text, nullable=False)
    media_url = Column(Text, nullable=False)
    document_category = Column(
        Text, nullable=True, index=True
    )  # bank_statement | sales_invoice | purchase_invoice | receipt | handwritten_ledger | other_supporting | unsupported
    classification_confidence = Column(Text, nullable=True)
    processing_status = Column(
        Text, nullable=False, server_default="uploaded", index=True
    )  # uploaded | classified | extracted | failed | unsupported | committed_to_bteg
    extracted_data_json = Column(JSONB, nullable=True)
    evidence_node_ids_json = Column(JSONB, nullable=False, server_default="[]")
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
