"""Group A tools — Intake and source retrieval."""

from typing import Any, Literal
from pydantic import BaseModel, Field

from app.core.exceptions import BusinessScopeViolationError, ToolExecutionError
from agents.evidence.tools.registry import ToolContext, ToolPermission, ToolRegistry, ToolSpec


class GetIntakePackageInput(BaseModel):
    workflow_id: str = Field(..., description="Active workflow identifier.")


class GetDocumentDetailsInput(BaseModel):
    document_id: str = Field(..., description="Document identifier from the IntakePackage.")


class GetOriginalSourceInput(BaseModel):
    document_id: str = Field(..., description="Document identifier.")
    page_or_section: str | None = Field(
        default=None, description="Optional page or section reference to retrieve."
    )


class GetRecordDetailsInput(BaseModel):
    record_type: Literal["transaction", "invoice", "order", "receipt", "entity"] = Field(
        ..., description="Type of record to retrieve."
    )
    record_id: str = Field(..., description="Identifier of the record.")


def _get_intake_package(ctx: ToolContext, args: GetIntakePackageInput) -> dict[str, Any]:
    if args.workflow_id != ctx.workflow_id:
        raise BusinessScopeViolationError(
            f"Requested workflow_id '{args.workflow_id}' does not match active workflow '{ctx.workflow_id}'."
        )
    pkg = ctx.intake
    return {
        "metadata": pkg.metadata.model_dump(mode="json", exclude_none=True),
        "business_profile": pkg.business_profile.model_dump(mode="json", exclude_none=True),
        "extracted_documents": [
            {
                "document_id": d.document_id,
                "document_type": d.document_type,
                "source_origin": d.source_origin.value,
                "is_authenticated": d.is_authenticated,
                "original_source_ref": d.original_source_ref,
            }
            for d in pkg.extracted_documents
        ],
        "transactions_and_records": [
            r.model_dump(mode="json", exclude_none=True) for r in pkg.financial_records
        ],
        "entities": [e.model_dump(mode="json", exclude_none=True) for e in pkg.entities],
        "clarifications": [c.model_dump(mode="json", exclude_none=True) for c in pkg.clarifications],
        "unresolved_items": [u.model_dump(mode="json", exclude_none=True) for u in pkg.unresolved_items],
    }


def _get_document_details(ctx: ToolContext, args: GetDocumentDetailsInput) -> dict[str, Any]:
    for doc in ctx.intake.extracted_documents:
        if doc.document_id == args.document_id:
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
            }
    raise ToolExecutionError(f"Document '{args.document_id}' not found in IntakePackage.")


def _get_original_source(ctx: ToolContext, args: GetOriginalSourceInput) -> dict[str, Any]:
    for doc in ctx.intake.extracted_documents:
        if doc.document_id == args.document_id:
            if args.page_or_section:
                excerpt = doc.pages.get(args.page_or_section)
                if excerpt is None:
                    raise ToolExecutionError(
                        f"Section '{args.page_or_section}' not found in document '{args.document_id}'. "
                        f"Available: {list(doc.pages.keys())}"
                    )
                return {
                    "document_id": doc.document_id,
                    "original_source_ref": doc.original_source_ref,
                    "page_or_section": args.page_or_section,
                    "content": excerpt,
                }
            return {
                "document_id": doc.document_id,
                "original_source_ref": doc.original_source_ref,
                "pages": doc.pages,
            }
    raise ToolExecutionError(f"Document '{args.document_id}' not found in IntakePackage.")


def _get_record_details(ctx: ToolContext, args: GetRecordDetailsInput) -> dict[str, Any]:
    if args.record_type == "entity":
        for ent in ctx.intake.entities:
            if ent.entity_id == args.record_id:
                related_records = [
                    r.record_id
                    for r in ctx.intake.financial_records
                    if r.counterparty_entity_id == ent.entity_id
                    or (r.counterparty_name and r.counterparty_name.lower() == ent.name.lower())
                ]
                return {
                    "record_type": "entity",
                    "details": ent.model_dump(mode="json"),
                    "source_references": [s.model_dump(mode="json") for s in ent.source_references],
                    "related_record_ids": related_records,
                }
        raise ToolExecutionError(f"Entity '{args.record_id}' not found.")

    for rec in ctx.intake.financial_records:
        if rec.record_id == args.record_id and rec.record_type == args.record_type:
            related = [
                r.record_id
                for r in ctx.intake.financial_records
                if r.record_id != rec.record_id
                and (
                    (rec.invoice_number and r.invoice_number == rec.invoice_number)
                    or (rec.order_reference and r.order_reference == rec.order_reference)
                    or (rec.reference_number and r.reference_number == rec.reference_number)
                )
            ]
            return {
                "record_type": rec.record_type,
                "details": rec.model_dump(mode="json"),
                "source_references": [s.model_dump(mode="json") for s in rec.source_references],
                "related_record_ids": related,
            }

    raise ToolExecutionError(
        f"Record '{args.record_id}' of type '{args.record_type}' not found."
    )


def register_intake_tools(registry: ToolRegistry) -> None:
    """Register Group A intake and source retrieval tools."""
    registry.register(
        ToolSpec(
            name="get_intake_package",
            description="Retrieve the current business's validated IntakePackage.",
            permission=ToolPermission.READ,
            input_model=GetIntakePackageInput,
            handler=_get_intake_package,
        )
    )
    registry.register(
        ToolSpec(
            name="get_document_details",
            description="Retrieve extracted document fields, metadata, and original source reference.",
            permission=ToolPermission.READ,
            input_model=GetDocumentDetailsInput,
            handler=_get_document_details,
        )
    )
    registry.register(
        ToolSpec(
            name="get_original_source",
            description="Read-only retrieval of authorized original document content or section excerpts.",
            permission=ToolPermission.READ,
            input_model=GetOriginalSourceInput,
            handler=_get_original_source,
        )
    )
    registry.register(
        ToolSpec(
            name="get_record_details",
            description="Retrieve complete details, source references, and related records for a transaction, invoice, order, receipt, or entity.",
            permission=ToolPermission.READ,
            input_model=GetRecordDetailsInput,
            handler=_get_record_details,
        )
    )
