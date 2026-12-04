"""Typed Pydantic schemas and enums for Nidhara's Verification Agent."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


OWNER_INTERPRETATION_DISCLOSURE = (
    "The financial interpretations presented in this section are derived from the "
    "business's transaction records, operational context, and information or "
    "explanations provided by the business owner. The owner has reviewed and "
    "approved the business-context interpretation. Owner approval confirms the "
    "owner's acceptance of the explanation; it does not independently establish "
    "the authenticity, accuracy or completeness of the underlying financial "
    "information. Each claim retains its separate evidence and verification status."
)


class EvidenceStrength(str, Enum):
    """Granular evidence provenance strength (Section 3.4)."""

    SOURCE_ATTESTED = "SOURCE_ATTESTED"
    INDEPENDENTLY_CONFIRMED = "INDEPENDENTLY_CONFIRMED"
    THIRD_PARTY_CORROBORATED = "THIRD_PARTY_CORROBORATED"
    INTERNALLY_CORROBORATED = "INTERNALLY_CORROBORATED"
    OWNER_STATEMENT = "OWNER_STATEMENT"
    AGENT_INFERENCE = "AGENT_INFERENCE"
    UNSUPPORTED = "UNSUPPORTED"


class IntegrityAssessment(str, Enum):
    """Separated integrity/fraud assessment category (Section 3.6)."""

    NONE = "NONE"
    DOCUMENTATION_GAP = "DOCUMENTATION_GAP"
    UNRESOLVED_AMBIGUITY = "UNRESOLVED_AMBIGUITY"
    FINANCIAL_INCONSISTENCY = "FINANCIAL_INCONSISTENCY"
    UNUSUAL_ACTIVITY = "UNUSUAL_ACTIVITY"
    POTENTIAL_MANIPULATION_INDICATOR = "POTENTIAL_MANIPULATION_INDICATOR"
    CONFIRMED_DISCREPANCY = "CONFIRMED_DISCREPANCY"


class FindingStatus(str, Enum):
    """Lifecycle status of an investigation finding."""

    VERIFIED = "VERIFIED"
    QUALIFIED = "QUALIFIED"
    DISPUTED = "DISPUTED"
    UNRESOLVED = "UNRESOLVED"
    ESCALATED = "ESCALATED"


class InvestigationAction(str, Enum):
    """Adaptive stopping/routing action at each iteration (Section 5.5)."""

    CONTINUE = "CONTINUE"
    STOP_QUALIFIED = "STOP_QUALIFIED"
    CHALLENGE_EVIDENCE_AGENT = "CHALLENGE_EVIDENCE_AGENT"
    REQUEST_OWNER_INPUT = "REQUEST_OWNER_INPUT"
    ESCALATE_REVIEW = "ESCALATE_REVIEW"


class ThreadType(str, Enum):
    """Logical investigation thread perspectives (Section 5.3)."""

    REVENUE = "REVENUE"
    EXPENSES = "EXPENSES"
    TRANSACTIONS = "TRANSACTIONS"
    ORDERS = "ORDERS"
    COUNTERPARTIES = "COUNTERPARTIES"
    DYNAMIC = "DYNAMIC"


class ConflictType(str, Enum):
    """Cross-investigation conflict categories (Section 5.7)."""

    FACTUAL = "FACTUAL"
    RELATIONSHIP = "RELATIONSHIP"
    INTERPRETATION = "INTERPRETATION"
    EVIDENCE_PROVENANCE = "EVIDENCE_PROVENANCE"
    FINANCIAL_INTERPRETATION = "FINANCIAL_INTERPRETATION"
    SOURCE_AUTHENTICITY = "SOURCE_AUTHENTICITY"


class ConflictResolutionStatus(str, Enum):
    """Resolution outcomes for cross-investigation conflicts (Section 5.7)."""

    OPEN = "OPEN"
    RESOLVED = "RESOLVED"
    PARTIALLY_RESOLVED = "PARTIALLY_RESOLVED"
    MULTIPLE_EXPLANATIONS = "MULTIPLE_EXPLANATIONS"
    UNRESOLVED = "UNRESOLVED"
    ESCALATED = "ESCALATED"


class ClarificationStatus(str, Enum):
    """Clarification lifecycle statuses (Tool 15)."""

    PENDING = "PENDING"
    DELIVERED = "DELIVERED"
    OWNER_RESPONDED = "OWNER_RESPONDED"
    DOCUMENT_RECEIVED = "DOCUMENT_RECEIVED"
    OWNER_CORRECTED = "OWNER_CORRECTED"
    OWNER_DISPUTED = "OWNER_DISPUTED"
    OWNER_UNAVAILABLE = "OWNER_UNAVAILABLE"
    EXPIRED_OR_CANCELLED = "EXPIRED_OR_CANCELLED"


class OwnerReviewStatus(str, Enum):
    """Business-owner review and approval status for financial interpretations."""

    PENDING_REVIEW = "PENDING_REVIEW"
    REVIEWED = "REVIEWED"
    APPROVED = "APPROVED"
    CORRECTED = "CORRECTED"
    DISPUTED = "DISPUTED"


class StartVerificationRequest(BaseModel):
    """Request to start a Verification Agent verification run for a completed Evidence workflow."""

    workflow_id: str = Field(..., min_length=1)
    graph_version: str | None = None


class SupplyOwnerClarificationRequest(BaseModel):
    """Payload from Orchestrator/Intake Agent supplying an actual owner response."""

    owner_response: str = Field(..., min_length=1)
    responder_identity: str = Field(..., min_length=1)
    disposition: ClarificationStatus = ClarificationStatus.OWNER_RESPONDED
    attachment_refs: list[str] = Field(default_factory=list)
    responded_at: datetime | None = None
    provenance: dict[str, Any] = Field(default_factory=dict)


class OwnerInterpretationApprovalRequest(BaseModel):
    """Payload recording an authorized owner's review/approval of an interpretation."""

    owner_identity: str = Field(..., min_length=1)
    approval_status: OwnerReviewStatus
    owner_notes: str = ""
    owner_correction_text: str | None = None
    approved_at: datetime | None = None


class VerificationRunResponse(BaseModel):
    """Status and structured summary of a Verification Agent verification run."""

    verification_id: str
    workflow_id: str
    business_id: str
    graph_version: str
    status: str
    iterations: int
    tool_calls_count: int
    pending_clarification_id: str | None = None
    pending_clarification_ids: list[str] = Field(default_factory=list)
    dossier_version: str | None = None
    error_message: str | None = None
    tasks_count: int = 0
    findings_count: int = 0
    conflicts_count: int = 0
    decisions_count: int = 0
    agent_messages_count: int = 0
    token_usage: dict[str, int] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class VerifiedEvidenceDossierResponse(BaseModel):
    """Structured 8-section Verified Financial Evidence Dossier (Part 7)."""

    dossier_id: str
    verification_id: str
    business_id: str
    workflow_id: str
    dossier_version: str
    graph_version: str
    section_1_business_financial_overview: str
    section_2_verified_evidence: str
    section_3_qualified_evidence: str
    section_4_business_context_interpretation: str
    section_5_discrepancies_and_integrity: str
    section_6_evidence_gaps_and_limitations: str
    section_7_recommendations: str
    section_8_audit_traceability: str
    disclosure_included: bool = True
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
