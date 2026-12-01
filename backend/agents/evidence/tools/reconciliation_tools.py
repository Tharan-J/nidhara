"""Group C tools — Transaction reconciliation."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from pydantic import BaseModel, Field

from app.core.exceptions import ToolExecutionError
from app.schemas.evidence import UncertaintyStatus
from agents.evidence.tools.registry import ToolContext, ToolPermission, ToolRegistry, ToolSpec


class SearchTransactionsInput(BaseModel):
    date_from: str | None = Field(default=None, description="ISO date lower bound.")
    date_to: str | None = Field(default=None, description="ISO date upper bound.")
    min_amount: float | None = None
    max_amount: float | None = None
    direction: Literal["credit", "debit", "unknown"] | None = None
    counterparty: str | None = None
    reference_number: str | None = None


class SearchInvoicesAndOrdersInput(BaseModel):
    invoice_number: str | None = None
    order_reference: str | None = None
    customer: str | None = None
    date_from: str | None = None
    date_to: str | None = None
    min_amount: float | None = None
    max_amount: float | None = None


class GetTransactionDetailsInput(BaseModel):
    transaction_id: str


class ValidatePaymentAllocationInput(BaseModel):
    transaction_id: str
    invoice_id: str
    proposed_allocation_amount: float = Field(..., gt=0)


class ProposeTransactionRelationshipInput(BaseModel):
    source_record_id: str
    target_record_id: str
    relationship_type: str
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    rationale: str = Field(..., min_length=1)
    uncertainty_status: UncertaintyStatus
    allocation_amount: float | None = Field(
        default=None,
        description="Optional monetary allocation amount if proposing a payment settlement.",
    )


class GetReconciliationStatusInput(BaseModel):
    record_id: str


def _parse_iso(dt_str: str | None) -> datetime | None:
    if not dt_str:
        return None
    return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))


def _search_transactions(ctx: ToolContext, args: SearchTransactionsInput) -> dict[str, Any]:
    d_from = _parse_iso(args.date_from)
    d_to = _parse_iso(args.date_to)
    matches = []

    for rec in ctx.intake.financial_records:
        if rec.record_type not in {"transaction", "receipt"}:
            continue
        if args.direction and rec.direction != args.direction:
            continue
        if args.min_amount is not None and rec.amount < Decimal(str(args.min_amount)):
            continue
        if args.max_amount is not None and rec.amount > Decimal(str(args.max_amount)):
            continue
        if d_from and rec.transaction_date and rec.transaction_date < d_from:
            continue
        if d_to and rec.transaction_date and rec.transaction_date > d_to:
            continue
        if args.counterparty:
            cp = (rec.counterparty_name or "").lower()
            if args.counterparty.lower() not in cp:
                continue
        if args.reference_number:
            ref = (rec.reference_number or "").lower()
            if args.reference_number.lower() not in ref:
                continue
        matches.append(rec.model_dump(mode="json"))

    return {"count": len(matches), "transactions": matches}


def _search_invoices_and_orders(
    ctx: ToolContext, args: SearchInvoicesAndOrdersInput
) -> dict[str, Any]:
    d_from = _parse_iso(args.date_from)
    d_to = _parse_iso(args.date_to)
    matches = []

    for rec in ctx.intake.financial_records:
        if rec.record_type not in {"invoice", "order"}:
            continue
        if args.invoice_number and (rec.invoice_number or "").lower() != args.invoice_number.lower():
            continue
        if args.order_reference and (rec.order_reference or "").lower() != args.order_reference.lower():
            continue
        if args.customer:
            cp = (rec.counterparty_name or "").lower()
            if args.customer.lower() not in cp:
                continue
        if args.min_amount is not None and rec.amount < Decimal(str(args.min_amount)):
            continue
        if args.max_amount is not None and rec.amount > Decimal(str(args.max_amount)):
            continue
        if d_from and rec.transaction_date and rec.transaction_date < d_from:
            continue
        if d_to and rec.transaction_date and rec.transaction_date > d_to:
            continue
        matches.append(rec.model_dump(mode="json"))

    return {"count": len(matches), "invoices_and_orders": matches}


def _get_transaction_details(
    ctx: ToolContext, args: GetTransactionDetailsInput
) -> dict[str, Any]:
    for rec in ctx.intake.financial_records:
        if rec.record_id == args.transaction_id:
            return {
                "transaction": rec.model_dump(mode="json"),
                "source_references": [s.model_dump(mode="json") for s in rec.source_references],
            }
    raise ToolExecutionError(f"Transaction '{args.transaction_id}' not found.")


def _validate_payment_allocation(
    ctx: ToolContext, args: ValidatePaymentAllocationInput
) -> dict[str, Any]:
    if not ctx.current_graph_version:
        raise ToolExecutionError(
            "No active graph_version. Call create_graph_version first."
        )
    result = ctx.reconciliation_service.validate_allocation(
        intake=ctx.intake,
        graph_version=ctx.current_graph_version,
        transaction_id=args.transaction_id,
        invoice_id=args.invoice_id,
        proposed_allocation_amount=Decimal(str(args.proposed_allocation_amount)),
    )
    return result.model_dump(mode="json")


def _propose_transaction_relationship(
    ctx: ToolContext, args: ProposeTransactionRelationshipInput
) -> dict[str, Any]:
    rec_ids = {r.record_id for r in ctx.intake.financial_records}
    if args.source_record_id not in rec_ids:
        raise ToolExecutionError(f"Source record '{args.source_record_id}' not found.")
    if args.target_record_id not in rec_ids:
        raise ToolExecutionError(f"Target record '{args.target_record_id}' not found.")

    if args.allocation_amount is not None and args.relationship_type in {"SETTLES", "PAYS"}:
        if not ctx.current_graph_version:
            raise ToolExecutionError(
                "No active graph_version. Call create_graph_version first."
            )
        amount = Decimal(str(args.allocation_amount))
        validation = ctx.reconciliation_service.validate_allocation(
            intake=ctx.intake,
            graph_version=ctx.current_graph_version,
            transaction_id=args.source_record_id,
            invoice_id=args.target_record_id,
            proposed_allocation_amount=amount,
        )
        if not validation.is_valid:
            raise ToolExecutionError(
                f"Allocation validation failed: {'; '.join(validation.warnings)}"
            )
        ctx.reconciliation_service.record_allocation(
            business_id=ctx.business_id,
            graph_version=ctx.current_graph_version,
            transaction_id=args.source_record_id,
            invoice_id=args.target_record_id,
            amount=amount,
            currency=validation.transaction_currency,
            status=args.uncertainty_status.value,
        )

    proposal = {
        "source_record_id": args.source_record_id,
        "target_record_id": args.target_record_id,
        "relationship_type": args.relationship_type,
        "supporting_evidence_ids": args.supporting_evidence_ids,
        "rationale": args.rationale,
        "uncertainty_status": args.uncertainty_status.value,
        "allocation_amount": args.allocation_amount,
    }
    ctx.proposed_transaction_relationships.append(proposal)
    return {"status": "RECORDED_PROPOSAL", "proposal": proposal}


def _get_reconciliation_status(
    ctx: ToolContext, args: GetReconciliationStatusInput
) -> dict[str, Any]:
    if not ctx.current_graph_version:
        raise ToolExecutionError(
            "No active graph_version. Call create_graph_version first."
        )
    return ctx.reconciliation_service.get_reconciliation_status(
        intake=ctx.intake,
        graph_version=ctx.current_graph_version,
        record_id=args.record_id,
    )


def register_reconciliation_tools(registry: ToolRegistry) -> None:
    """Register Group C transaction reconciliation tools."""
    registry.register(
        ToolSpec(
            name="search_transactions",
            description="Search financial transactions and receipts by date, amount, direction, counterparty, or reference number.",
            permission=ToolPermission.READ,
            input_model=SearchTransactionsInput,
            handler=_search_transactions,
        )
    )
    registry.register(
        ToolSpec(
            name="search_invoices_and_orders",
            description="Search invoices and orders by number, reference, customer, date, or amount.",
            permission=ToolPermission.READ,
            input_model=SearchInvoicesAndOrdersInput,
            handler=_search_invoices_and_orders,
        )
    )
    registry.register(
        ToolSpec(
            name="get_transaction_details",
            description="Retrieve complete transaction information and source provenance.",
            permission=ToolPermission.READ,
            input_model=GetTransactionDetailsInput,
            handler=_get_transaction_details,
        )
    )
    registry.register(
        ToolSpec(
            name="validate_payment_allocation",
            description="Deterministically validate currency compatibility, remaining balances, and monetary constraints for a payment-to-invoice allocation.",
            permission=ToolPermission.READ,
            input_model=ValidatePaymentAllocationInput,
            handler=_validate_payment_allocation,
        )
    )
    registry.register(
        ToolSpec(
            name="propose_transaction_relationship",
            description="Record a proposed relationship between financial records and optionally persist a validated payment allocation.",
            permission=ToolPermission.WRITE,
            input_model=ProposeTransactionRelationshipInput,
            handler=_propose_transaction_relationship,
        )
    )
    registry.register(
        ToolSpec(
            name="get_reconciliation_status",
            description="Retrieve existing allocations, related invoices/transactions, remaining balances, and reconciliation state.",
            permission=ToolPermission.READ,
            input_model=GetReconciliationStatusInput,
            handler=_get_reconciliation_status,
        )
    )
