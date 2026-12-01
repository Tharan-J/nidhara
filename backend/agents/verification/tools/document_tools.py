"""Tools 8-10: Source and Document Investigation Tools for Verification Agent."""

from typing import Any
from pydantic import BaseModel, Field

from agents.verification.tools.registry import (
    VerificationToolContext,
    VerificationToolRegistry,
    VerificationToolSpec,
)
from agents.evidence.tools.registry import ToolPermission
from app.core.exceptions import BusinessScopeViolationError, ToolExecutionError
from app.schemas.evidence import SourceOriginType


class GetSourceProvenanceInput(BaseModel):
    business_id: str
    record_or_document_id: str = Field(..., min_length=1)


class GetDocumentDetailsInput(BaseModel):
    business_id: str
    document_id: str = Field(..., min_length=1)


class CompareFinancialRecordsInput(BaseModel):
    business_id: str
    record_id_a: str = Field(..., min_length=1)
    record_id_b: str = Field(..., min_length=1)


def _assert_business(ctx: VerificationToolContext, business_id: str) -> None:
    if business_id != ctx.business_id:
        raise BusinessScopeViolationError(
            f"Requested business_id '{business_id}' does not match active business '{ctx.business_id}'."
        )


def _known_limitations_for_origin(origin: SourceOriginType, is_authenticated: bool) -> list[str]:
    limitations: list[str] = []
    if not is_authenticated:
        limitations.append("Source is not cryptographically or API-authenticated.")
    if origin in {SourceOriginType.USER_UPLOADED_DOCUMENT, SourceOriginType.OWNER_DECLARED}:
        limitations.append(
            "Self-supplied or owner-declared record; does not constitute independent third-party verification."
        )
    if origin == SourceOriginType.UNKNOWN:
        limitations.append("Source origin is unknown; requires review.")
    return limitations


def _get_source_provenance(
    ctx: VerificationToolContext, args: GetSourceProvenanceInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    if ctx.intake is None:
        raise ToolExecutionError("IntakePackage is not available in verification context.")

    target_id = args.record_or_document_id
    for doc in ctx.intake.extracted_documents:
        if doc.document_id == target_id:
            ctx.retrieved_evidence_refs.add(doc.document_id)
            return {
                "target_id": doc.document_id,
                "target_kind": "document",
                "original_source_reference": doc.original_source_ref,
                "source_type": doc.source_origin.value,
                "extraction_reference": doc.extraction_metadata,
                "timestamps": {"package_created_at": ctx.intake.metadata.created_at.isoformat()},
                "processing_history": [
                    f"Extracted by Intake Agent v{ctx.intake.metadata.intake_agent_version}"
                ],
                "authenticity_information": {
                    "is_authenticated": doc.is_authenticated,
                    "authentication_provider": doc.authentication_provider,
                },
                "known_limitations": _known_limitations_for_origin(
                    doc.source_origin, doc.is_authenticated
                ),
            }

    for rec in ctx.intake.financial_records:
        if rec.record_id == target_id:
            ctx.retrieved_evidence_refs.add(rec.record_id)
            return {
                "target_id": rec.record_id,
                "target_kind": rec.record_type,
                "original_source_reference": rec.document_id or rec.reference_number or rec.record_id,
                "source_type": rec.source_origin.value,
                "extraction_reference": [
                    s.model_dump(mode="json") for s in rec.source_references
                ],
                "timestamps": {
                    "transaction_date": rec.transaction_date.isoformat()
                    if rec.transaction_date
                    else None,
                    "package_created_at": ctx.intake.metadata.created_at.isoformat(),
                },
                "processing_history": [
                    f"Extracted by Intake Agent v{ctx.intake.metadata.intake_agent_version}"
                ],
                "authenticity_information": {
                    "is_authenticated": rec.is_authenticated,
                },
                "known_limitations": _known_limitations_for_origin(
                    rec.source_origin, rec.is_authenticated
                ),
            }

    raise ToolExecutionError(f"Record or document '{target_id}' not found.")


def _get_document_details(
    ctx: VerificationToolContext, args: GetDocumentDetailsInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    if ctx.intake is None:
        raise ToolExecutionError("IntakePackage is not available in verification context.")

    for doc in ctx.intake.extracted_documents:
        if doc.document_id == args.document_id:
            ctx.retrieved_evidence_refs.add(doc.document_id)
            return {
                "document_id": doc.document_id,
                "document_type": doc.document_type,
                "source_origin": doc.source_origin.value,
                "is_authenticated": doc.is_authenticated,
                "authentication_provider": doc.authentication_provider,
                "extracted_fields": doc.extracted_fields,
                "extraction_metadata": doc.extraction_metadata,
                "original_source_reference": doc.original_source_ref,
                "available_pages_or_sections": list(doc.pages.keys()),
                "pages": doc.pages,
            }
    raise ToolExecutionError(f"Document '{args.document_id}' not found.")


def _compare_financial_records(
    ctx: VerificationToolContext, args: CompareFinancialRecordsInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    if ctx.intake is None:
        raise ToolExecutionError("IntakePackage is not available in verification context.")

    rec_map = {r.record_id: r for r in ctx.intake.financial_records}
    a = rec_map.get(args.record_id_a)
    b = rec_map.get(args.record_id_b)
    if a is None:
        raise ToolExecutionError(f"Record '{args.record_id_a}' not found.")
    if b is None:
        raise ToolExecutionError(f"Record '{args.record_id_b}' not found.")

    ctx.retrieved_evidence_refs.add(a.record_id)
    ctx.retrieved_evidence_refs.add(b.record_id)

    differences: dict[str, Any] = {}
    if a.amount != b.amount or a.currency != b.currency:
        differences["amount_or_currency"] = {
            "record_a": {"amount": str(a.amount), "currency": a.currency},
            "record_b": {"amount": str(b.amount), "currency": b.currency},
            "absolute_difference": str(abs(a.amount - b.amount)) if a.currency == b.currency else "CURRENCY_MISMATCH",
        }
    if a.transaction_date != b.transaction_date:
        differences["date"] = {
            "record_a": a.transaction_date.isoformat() if a.transaction_date else None,
            "record_b": b.transaction_date.isoformat() if b.transaction_date else None,
        }
    if (a.counterparty_name or "").lower() != (b.counterparty_name or "").lower():
        differences["counterparty"] = {
            "record_a": a.counterparty_name,
            "record_b": b.counterparty_name,
        }
    if (a.reference_number or "") != (b.reference_number or "") or (a.invoice_number or "") != (b.invoice_number or ""):
        differences["references"] = {
            "record_a": {"reference_number": a.reference_number, "invoice_number": a.invoice_number, "order_reference": a.order_reference},
            "record_b": {"reference_number": b.reference_number, "invoice_number": b.invoice_number, "order_reference": b.order_reference},
        }
    if (a.description or "").strip() != (b.description or "").strip():
        differences["description"] = {
            "record_a": a.description,
            "record_b": b.description,
        }

    is_potential_duplicate = (
        a.amount == b.amount
        and a.currency == b.currency
        and a.transaction_date == b.transaction_date
        and (a.counterparty_name or "").lower() == (b.counterparty_name or "").lower()
    )

    return {
        "record_id_a": a.record_id,
        "record_id_b": b.record_id,
        "differences": differences,
        "differences_count": len(differences),
        "is_potential_duplicate": is_potential_duplicate,
        "supporting_references": {
            "record_a_document_id": a.document_id,
            "record_b_document_id": b.document_id,
        },
    }


def register_document_tools(registry: VerificationToolRegistry) -> None:
    """Register Tools 8-10: Source and Document Investigation Tools."""
    registry.register(
        VerificationToolSpec(
            name="get_source_provenance",
            description="Examine the origin, extraction reference, timestamps, authenticity status, and limitations of a financial record or document.",
            permission=ToolPermission.READ,
            input_model=GetSourceProvenanceInput,
            handler=_get_source_provenance,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="get_document_details",
            description="Retrieve document metadata, extracted fields, and page/section excerpts without fabricating authenticity.",
            permission=ToolPermission.READ,
            input_model=GetDocumentDetailsInput,
            handler=_get_document_details,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="compare_financial_records",
            description="Compare two financial records for amount, date, counterparty, reference, description differences, and duplicate indicators.",
            permission=ToolPermission.READ,
            input_model=CompareFinancialRecordsInput,
            handler=_compare_financial_records,
        )
    )
