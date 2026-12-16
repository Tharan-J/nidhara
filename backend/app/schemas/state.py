from typing import TypedDict, Literal, Optional, Any
from pydantic import BaseModel, Field
import datetime as dt


class EvidenceNode(BaseModel):
    node_id: str
    tier: Literal["T1_source_attested", "T2_owner_documentary", "T3_self_declared"]
    category: Literal["revenue", "expense", "receivable", "payable", "asset", "photo"]
    amount: Optional[float] = None
    date: Optional[dt.date] = None
    counterparty_raw: Optional[str] = None
    counterparty_normalized: Optional[str] = None
    direction: Optional[Literal["in", "out"]] = None
    description: str = ""
    source_type: str  # "bank_integration" | "invoice_photo" | "receipt_photo" |
                      # "handwritten_ledger_photo" | "voice_note" | "manual_text" | "shop_photo"
    media_url: Optional[str] = None
    normalization_flags: list[str] = Field(default_factory=list)
    created_at: dt.datetime
    last_modified_by: str  # "evidence_agent" | "owner_clarification"


class ClarificationExchange(BaseModel):
    exchange_id: str
    session_id: str
    raised_by: Literal["readiness_coach", "normalization_plausibility_check"]
    question: str
    related_node_id: str
    owner_response: Optional[str] = None
    resolution: Optional[
        Literal["tier_upgraded", "tier_unchanged", "value_corrected", "node_flagged_unresolved"]
    ] = None
    proposed_update: Optional[dict[str, Any]] = None
    timestamp_asked: dt.datetime
    timestamp_answered: Optional[dt.datetime] = None


class ConversationalClaim(BaseModel):
    """Unverified claim extracted from user speech/text; NOT persisted as confirmed evidence until processed."""

    claim_id: str
    item: Optional[str] = None
    category: Optional[Literal["revenue", "expense", "receivable", "payable", "asset", "photo"]] = None
    amount: Optional[float] = None
    date_text: Optional[str] = None
    counterparty: Optional[str] = None
    payment_status: Optional[Literal["paid_cash", "paid_upi_bank", "credit_receivable", "credit_payable", "unknown"]] = None
    due_date_text: Optional[str] = None
    stated_purpose: Optional[str] = None
    requested_amount: Optional[float] = None
    source_turn_id: Optional[str] = None


class EvidenceCandidate(BaseModel):
    """Structured candidate ready for Evidence Agent processing (from complete claim or uploaded media)."""

    candidate_id: str
    source_type: str
    text: Optional[str] = None
    transcript: Optional[str] = None
    media_url: Optional[str] = None
    image_base64: Optional[str] = None
    mime_type: Optional[str] = None
    claim: Optional[ConversationalClaim] = None
    source_turn_id: Optional[str] = None
    processed: bool = False


class CompletenessAssessment(BaseModel):
    """Explicit separation of conversation, transaction, and evidence completeness."""

    conversation_complete: bool = False
    transaction_complete: bool = False
    evidence_complete: bool = False
    missing_transaction_fields: list[str] = Field(default_factory=list)
    missing_evidence_requirements: list[str] = Field(default_factory=list)


class ClarificationRequirement(BaseModel):
    exchange_id: Optional[str] = None
    raised_by: str
    question: str
    related_node_id: Optional[str] = None
    missing_fields: list[str] = Field(default_factory=list)


class OrchestratorRequest(BaseModel):
    conversation_id: str
    turn_id: str
    workflow_id: str
    user_id: str
    intent: str
    collected_context: dict[str, Any] = Field(default_factory=dict)
    evidence_candidates: list[dict[str, Any]] = Field(default_factory=list)
    has_media: bool = False
    clarification_answer: Optional[dict[str, Any]] = None


class OrchestratorFindings(BaseModel):
    workflow_id: str
    status: Literal["completed", "clarification_required", "partial", "failed"]
    agents_executed: list[str] = Field(default_factory=list)
    evidence_node_ids: list[str] = Field(default_factory=list)
    evidence_summary: Optional[dict[str, Any]] = None
    clarification_requirements: list[ClarificationRequirement] = Field(default_factory=list)
    receivables_flagged: list[dict[str, Any]] = Field(default_factory=list)
    lsp_summary: Optional[dict[str, Any]] = None
    errors: list[str] = Field(default_factory=list)


class AgentExecutionContract(BaseModel):
    """Standardized input/output contract metadata for specialist agent executions."""

    agent_name: str
    workflow_id: str
    user_id: str
    session_id: Optional[str] = None
    input_ref: Optional[str] = None
    output_result: dict[str, Any] = Field(default_factory=dict)
    status: Literal["RUNNING", "COMPLETED", "FAILED", "AWAITING_REVIEW"] = "COMPLETED"
    error_message: Optional[str] = None
    started_at: Optional[dt.datetime] = None
    completed_at: Optional[dt.datetime] = None


class AgentFlowState(TypedDict, total=False):
    session_id: str
    workflow_id: str
    workflow_type: Literal[
        "collection_processing",
        "business_intelligence",
        "loan_assessment",
        "transaction_ingest",
        "receivables_analysis",
        "clarification_resume",
        "msme_credit_readiness",
    ]
    conversation_id: Optional[str]
    turn_id: Optional[str]
    user_id: str
    raw_input: dict[str, Any]
    batch_items: list[dict[str, Any]]
    pending_clarifications: list[dict[str, Any]]  # serialized ClarificationExchange dicts
    completed_nodes: list[str]
    current_node: Optional[str]
    error_state: Optional[str]
    retry_count: int
    explicit_dossier_request: bool
    bi_query: Optional[str]
    bi_result: Optional[dict[str, Any]]
    receivables_result: Optional[list[dict[str, Any]]]
    purpose_classification: Optional[str]
    prudence_decision: Optional[
        Literal["proceed_to_eligibility", "recommend_collect_first", "not_yet_needs_more_history"]
    ]
    prudence_details: Optional[dict[str, Any]]
    eligibility_result: Optional[dict[str, Any]]
    dossier_draft: Optional[dict[str, Any]]
    intake_response: Optional[dict[str, Any]]
    last_created_node_id: Optional[str]
    created_node_ids: list[str]
    agent_trace: list[dict[str, Any]]
