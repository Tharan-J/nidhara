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


class AgentFlowState(TypedDict):
    session_id: str
    user_id: str
    raw_input: dict[str, Any]
    pending_clarifications: list[dict[str, Any]]  # serialized ClarificationExchange dicts
    purpose_classification: Optional[str]
    prudence_decision: Optional[
        Literal["proceed_to_eligibility", "recommend_collect_first", "not_yet_needs_more_history"]
    ]
    prudence_details: Optional[dict[str, Any]]
    eligibility_result: Optional[dict[str, Any]]
    dossier_draft: Optional[dict[str, Any]]
    intake_response: Optional[dict[str, Any]]
    last_created_node_id: Optional[str]
    agent_trace: list[dict[str, Any]]
