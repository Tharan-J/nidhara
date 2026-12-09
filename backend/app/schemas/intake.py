"""Strict Pydantic contract for the IntakePackage received from the Intake Agent."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from pydantic import BaseModel, Field, model_validator

from app.schemas.evidence import SourceOriginType, SourceReference


class PackageMetadata(BaseModel):
    """Metadata identifying the intake workflow and package version."""

    workflow_id: str = Field(..., min_length=1)
    package_id: str = Field(..., min_length=1)
    business_id: str = Field(..., min_length=1)
    schema_version: str = Field(default="1.0.0")
    created_at: datetime
    intake_agent_version: str = Field(default="1.0.0")


class BusinessProfile(BaseModel):
    """Core business profile collected during intake."""

    business_id: str = Field(..., min_length=1)
    legal_name: str | None = None
    trade_name: str = Field(..., min_length=1)
    owner_name: str = Field(..., min_length=1)
    business_type: str | None = None
    industry: str | None = None
    location: str | None = None
    registration_numbers: dict[str, str] = Field(default_factory=dict)
    declared_attributes: dict[str, Any] = Field(default_factory=dict)
    source_references: list[SourceReference] = Field(default_factory=list)


class ExtractedDocument(BaseModel):
    """Document metadata and extracted fields produced by the Intake Agent."""

    document_id: str = Field(..., min_length=1)
    document_type: str = Field(..., min_length=1)
    source_origin: SourceOriginType = SourceOriginType.USER_UPLOADED_DOCUMENT
    is_authenticated: bool = False
    authentication_provider: str | None = None
    extracted_fields: dict[str, Any] = Field(default_factory=dict)
    extraction_metadata: dict[str, Any] = Field(default_factory=dict)
    original_source_ref: str = Field(..., min_length=1)
    pages: dict[str, str] = Field(
        default_factory=dict,
        description="Read-only page/section text excerpts keyed by page or section identifier.",
    )
    raw_understanding_summary: dict[str, Any] = Field(default_factory=dict)
    document_segments: list[dict[str, Any]] = Field(default_factory=list)


class ExtractedFinancialRecord(BaseModel):
    """Financial record (transaction, invoice, order, or receipt) extracted during intake."""

    record_id: str = Field(..., min_length=1)
    record_type: Literal["transaction", "invoice", "order", "receipt"]
    direction: Literal["credit", "debit", "unknown"] = "unknown"
    amount: Decimal = Field(..., ge=Decimal("0"))
    currency: str = Field(default="INR", min_length=3, max_length=3)
    transaction_date: datetime | None = None
    counterparty_name: str | None = None
    counterparty_entity_id: str | None = None
    reference_number: str | None = None
    invoice_number: str | None = None
    order_reference: str | None = None
    payment_method: str | None = None
    description: str | None = None
    document_id: str | None = None
    source_origin: SourceOriginType = SourceOriginType.UNKNOWN
    is_authenticated: bool = False
    source_references: list[SourceReference] = Field(default_factory=list)
    raw_fields: dict[str, Any] = Field(default_factory=dict)
    original_text: str | None = None
    extraction_confidence: float | None = None
    source_page_number: int | None = None
    source_segment_ref: str | None = None
    unresolved_ambiguity: str | None = None


class IntakeEntity(BaseModel):
    """Person, Counterparty, or Business entity identified during intake."""

    entity_id: str = Field(..., min_length=1)
    entity_type: Literal["Person", "Counterparty", "Business"]
    name: str = Field(..., min_length=1)
    aliases: list[str] = Field(default_factory=list)
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    tax_id: str | None = None
    upi_id: str | None = None
    bank_account_hint: str | None = None
    role: str | None = None
    source_origin: SourceOriginType = SourceOriginType.UNKNOWN
    source_references: list[SourceReference] = Field(default_factory=list)


class OwnerClarification(BaseModel):
    """Owner clarification collected by Intake Agent via Orchestrator."""

    clarification_id: str = Field(..., min_length=1)
    question: str = Field(..., min_length=1)
    owner_response: str | None = None
    responded_at: datetime | None = None
    affected_record_ids: list[str] = Field(default_factory=list)
    provenance: dict[str, Any] = Field(default_factory=dict)


class UnresolvedIntakeItem(BaseModel):
    """Item flagged as unresolved by the Intake Agent."""

    item_id: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    affected_record_ids: list[str] = Field(default_factory=list)
    reason: str | None = None


class IntakePackage(BaseModel):
    """Validated IntakePackage handed off to the Evidence Agent."""

    metadata: PackageMetadata
    business_profile: BusinessProfile
    extracted_documents: list[ExtractedDocument] = Field(default_factory=list)
    financial_records: list[ExtractedFinancialRecord] = Field(default_factory=list)
    entities: list[IntakeEntity] = Field(default_factory=list)
    clarifications: list[OwnerClarification] = Field(default_factory=list)
    unresolved_items: list[UnresolvedIntakeItem] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_internal_references(self) -> "IntakePackage":
        """Ensure business_id consistency, unique IDs, and valid document/entity references."""
        if self.business_profile.business_id != self.metadata.business_id:
            raise ValueError(
                "business_profile.business_id must match metadata.business_id"
            )

        doc_ids = [d.document_id for d in self.extracted_documents]
        if len(doc_ids) != len(set(doc_ids)):
            raise ValueError("Duplicate document_id detected in extracted_documents")
        doc_id_set = set(doc_ids)

        rec_ids = [r.record_id for r in self.financial_records]
        if len(rec_ids) != len(set(rec_ids)):
            raise ValueError("Duplicate record_id detected in financial_records")

        ent_ids = [e.entity_id for e in self.entities]
        if len(ent_ids) != len(set(ent_ids)):
            raise ValueError("Duplicate entity_id detected in entities")
        ent_id_set = set(ent_ids)

        for rec in self.financial_records:
            if rec.document_id and rec.document_id not in doc_id_set:
                raise ValueError(
                    f"Financial record {rec.record_id} references unknown document_id {rec.document_id}"
                )
            if rec.counterparty_entity_id and rec.counterparty_entity_id not in ent_id_set:
                raise ValueError(
                    f"Financial record {rec.record_id} references unknown counterparty_entity_id {rec.counterparty_entity_id}"
                )

        return self
