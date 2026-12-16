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
    address = Column(Text, nullable=True)
    category = Column(Text, nullable=True)  # SC/ST/OBC/Minority/General
    constitution = Column(Text, nullable=True)
    date_of_establishment = Column(Date, nullable=True)
    pan_number = Column(Text, nullable=True)
    sector = Column(Text, nullable=True)  # tailoring / dairy / fabrication / ...
    created_at = Column(DateTime(timezone=True), server_default=func.now())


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
        UUID(as_uuid=True), ForeignKey("businesses.user_id"), nullable=True
    )
    session_id = Column(UUID(as_uuid=True), nullable=True)
    scheme_code = Column(
        Text, ForeignKey("schemes.scheme_code"), nullable=True
    )
    dossier_json = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class LLMCallLog(Base):
    __tablename__ = "llm_call_log"

    call_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id = Column(UUID(as_uuid=True), nullable=True, index=True)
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
    business_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    workflow_type = Column(Text, nullable=False, server_default="msme_credit_readiness")
    status = Column(Text, nullable=False, server_default="RUNNING", index=True)
    current_stage = Column(Text, nullable=True)
    active_agent = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    ended_at = Column(DateTime(timezone=True), nullable=True)
    duration_ms = Column(Integer, nullable=True)
    error_message = Column(Text, nullable=True)
    revision = Column(Integer, nullable=False, server_default="1")


class CounterpartyAlias(Base):
    __tablename__ = "counterparty_aliases"

    alias_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True), ForeignKey("businesses.user_id"), nullable=False
    )
    raw_name = Column(Text, nullable=False)
    canonical_name = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
