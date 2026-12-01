"""Core evidence classification, provenance, reconciliation, and handoff schemas."""

from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


class EvidenceClassification(str, Enum):
    """Nidhara's four operational evidence classifications plus review state."""

    T1 = "T1"  # Source-attested (AA, DigiLocker, verified registry, authenticated bank)
    T2 = "T2"  # Independently third-party confirmed
    T3 = "T3"  # Internally corroborated (distinct internal records)
    T4 = "T4"  # Self-declared (owner-provided without independent corroboration)
    REQUIRES_REVIEW = "REQUIRES_REVIEW"


class UncertaintyStatus(str, Enum):
    """Uncertainty state of a graph relationship or entity match."""

    SUPPORTED = "SUPPORTED"
    CANDIDATE = "CANDIDATE"
    UNRESOLVED = "UNRESOLVED"
    CONTRADICTED = "CONTRADICTED"


class SourceOriginType(str, Enum):
    """Origin category of a source or record."""

    ACCOUNT_AGGREGATOR = "ACCOUNT_AGGREGATOR"
    DIGILOCKER = "DIGILOCKER"
    GOVERNMENT_REGISTRY = "GOVERNMENT_REGISTRY"
    BANK_API = "BANK_API"
    THIRD_PARTY_CONFIRMED = "THIRD_PARTY_CONFIRMED"
    USER_UPLOADED_DOCUMENT = "USER_UPLOADED_DOCUMENT"
    OWNER_DECLARED = "OWNER_DECLARED"
    INTERNAL_DERIVED = "INTERNAL_DERIVED"
    UNKNOWN = "UNKNOWN"


class ConstructionStatus(str, Enum):
    """Status of the Evidence Agent's graph construction."""

    COMPLETED = "COMPLETED"
    AWAITING_CLARIFICATION = "AWAITING_CLARIFICATION"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"


class SourceReference(BaseModel):
    """Traceable reference to an original source document or record."""

    source_id: str = Field(..., min_length=1)
    record_id: str | None = None
    document_id: str | None = None
    field_path: str | None = None
    page_or_section: str | None = None
    source_origin: SourceOriginType = SourceOriginType.UNKNOWN
    is_authenticated: bool = False


class ClassificationDecision(BaseModel):
    """Deterministic classification policy output."""

    classification: EvidenceClassification
    reason: str
    policy_rule_applied: str
    requires_review: bool = False


class AllocationValidationResult(BaseModel):
    """Result of deterministic payment-to-invoice allocation validation."""

    is_valid: bool
    transaction_id: str
    invoice_id: str
    proposed_allocation_amount: Decimal
    currency_compatible: bool
    transaction_currency: str
    invoice_currency: str
    transaction_amount: Decimal
    existing_transaction_allocations: Decimal
    remaining_transaction_balance: Decimal
    invoice_amount: Decimal
    existing_invoice_allocations: Decimal
    remaining_invoice_balance: Decimal
    warnings: list[str] = Field(default_factory=list)


class VerificationPackage(BaseModel):
    """Structured graph construction package handed off to Verification Agent via Orchestrator.

    Strictly contains graph construction metadata and provenance — no financial
    claims, income summaries, or credit conclusions.
    """

    business_id: str
    workflow_id: str
    graph_version: str
    construction_status: ConstructionStatus
    entities_created: list[str] = Field(default_factory=list)
    transactions_processed: list[str] = Field(default_factory=list)
    relationships_created: list[str] = Field(default_factory=list)
    unresolved_relationships: list[dict[str, Any]] = Field(default_factory=list)
    duplicate_candidates: list[dict[str, Any]] = Field(default_factory=list)
    source_references: list[SourceReference] = Field(default_factory=list)
    construction_warnings: list[str] = Field(default_factory=list)
    submitted_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
