"""Tools 1-7: Read-only, bounded Graph Investigation Tools for Verification Agent."""

from decimal import Decimal
from typing import Any
from pydantic import BaseModel, Field
from sqlalchemy import select

from agents.verification.tools.registry import (
    VerificationToolContext,
    VerificationToolRegistry,
    VerificationToolSpec,
)
from agents.evidence.tools.registry import ToolPermission
from app.core.exceptions import BusinessScopeViolationError, ToolExecutionError
from app.services.reconciliation import has_explicit_invoice_allocation_evidence
from app.db.models import GraphVersionRecord, InvestigationTaskRecord


def _assert_business(ctx: VerificationToolContext, business_id: str) -> None:
    if business_id != ctx.business_id:
        raise BusinessScopeViolationError(
            f"Requested business_id '{business_id}' does not match active business '{ctx.business_id}'."
        )


class GetGraphOverviewInput(BaseModel):
    business_id: str
    graph_version: str


class GetNodeDetailsInput(BaseModel):
    business_id: str
    graph_version: str
    node_id: str = Field(..., min_length=1)


class ExpandNodeInput(BaseModel):
    business_id: str
    graph_version: str
    node_id: str = Field(..., min_length=1)
    relationship_types: list[str] | None = None
    traversal_depth: int = Field(default=1, ge=1, le=3)
    limit: int = Field(default=25, ge=1, le=50)


class TraceRelationshipPathInput(BaseModel):
    business_id: str
    graph_version: str
    start_node_id: str = Field(..., min_length=1)
    end_node_id: str = Field(..., min_length=1)
    allowed_relationship_types: list[str] | None = None
    max_depth: int = Field(default=4, ge=1, le=5)


class InspectRelationshipInput(BaseModel):
    business_id: str
    graph_version: str
    relationship_id: str = Field(..., min_length=1)


class SearchRelatedRecordsInput(BaseModel):
    business_id: str
    entity_query: str | None = None
    min_amount: float | None = None
    max_amount: float | None = None
    date_from: str | None = None
    date_to: str | None = None
    transaction_reference: str | None = None
    counterparty: str | None = None
    order_reference: str | None = None
    document_reference: str | None = None
    record_type: str | None = None
    limit: int = Field(default=25, ge=1, le=50)


class GetGraphVersionHistoryInput(BaseModel):
    business_id: str


def _get_graph_overview(ctx: VerificationToolContext, args: GetGraphOverviewInput) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    overview = ctx.graph_reader.get_graph_overview(
        business_id=args.business_id,
        graph_version=args.graph_version,
    )
    tasks = ctx.db.scalars(
        select(InvestigationTaskRecord).where(
            InvestigationTaskRecord.verification_id == ctx.verification_id,
            InvestigationTaskRecord.business_id == ctx.business_id,
        )
    ).all()
    overview["existing_investigation_tasks"] = [
        {"task_id": t.task_id, "thread_type": t.thread_type, "status": t.status}
        for t in tasks
    ]
    return overview


def _get_node_details(ctx: VerificationToolContext, args: GetNodeDetailsInput) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    details = ctx.graph_reader.get_node_details(
        business_id=args.business_id,
        graph_version=args.graph_version,
        node_id=args.node_id,
    )
    if details is None:
        raise ToolExecutionError(
            f"Node '{args.node_id}' not found in business '{args.business_id}' version '{args.graph_version}'."
        )
    ctx.visited_nodes.add(args.node_id)
    for ref in details.get("source_references", []):
        if isinstance(ref, dict) and ref.get("source_id"):
            ctx.retrieved_evidence_refs.add(str(ref["source_id"]))
    return details


def _expand_node(ctx: VerificationToolContext, args: ExpandNodeInput) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    res = ctx.graph_reader.expand_node(
        business_id=args.business_id,
        graph_version=args.graph_version,
        node_id=args.node_id,
        relationship_types=args.relationship_types,
        depth=args.traversal_depth,
        limit=args.limit,
    )
    ctx.visited_nodes.add(args.node_id)
    for n in res.get("connected_nodes", []):
        if n.get("node_id"):
            ctx.visited_nodes.add(n["node_id"])
    for r in res.get("relationships", []):
        if r.get("relationship_id"):
            ctx.visited_relationships.add(r["relationship_id"])
    return res


def _trace_relationship_path(
    ctx: VerificationToolContext, args: TraceRelationshipPathInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    res = ctx.graph_reader.trace_relationship_path(
        business_id=args.business_id,
        graph_version=args.graph_version,
        start_node_id=args.start_node_id,
        end_node_id=args.end_node_id,
        allowed_relationship_types=args.allowed_relationship_types,
        max_depth=args.max_depth,
    )
    ctx.visited_nodes.add(args.start_node_id)
    ctx.visited_nodes.add(args.end_node_id)
    for p in res.get("paths", []):
        for r in p.get("relationships", []):
            if r.get("relationship_id"):
                ctx.visited_relationships.add(r["relationship_id"])
    return res


def _inspect_relationship(
    ctx: VerificationToolContext, args: InspectRelationshipInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    res = ctx.graph_reader.inspect_relationship(
        business_id=args.business_id,
        graph_version=args.graph_version,
        relationship_id=args.relationship_id,
    )
    if res is None:
        raise ToolExecutionError(
            f"Relationship '{args.relationship_id}' not found in business '{args.business_id}' version '{args.graph_version}'."
        )
    ctx.visited_relationships.add(args.relationship_id)
    for eid in res.get("supporting_source_records", []):
        ctx.retrieved_evidence_refs.add(str(eid))

    if res.get("relationship_type") == "SETTLES" and ctx.intake is not None:
        rec_map = {r.record_id: r for r in ctx.intake.financial_records}
        tx_rec = rec_map.get(res.get("source_node_id", ""))
        inv_rec = rec_map.get(res.get("target_node_id", ""))
        if tx_rec is None or inv_rec is None:
            for eid in res.get("supporting_source_records", []):
                r = rec_map.get(str(eid))
                if r is None:
                    continue
                if r.record_type in {"transaction", "receipt"} and tx_rec is None:
                    tx_rec = r
                elif r.record_type in {"invoice", "order"} and inv_rec is None:
                    inv_rec = r

        if tx_rec is not None and inv_rec is not None:
            if inv_rec.record_type == "order":
                established = True
            else:
                established = has_explicit_invoice_allocation_evidence(ctx.intake, tx_rec, inv_rec)
            check: dict[str, Any] = {
                "explicit_invoice_allocation_established": established,
                "transaction_id": tx_rec.record_id,
                "invoice_id": inv_rec.record_id,
            }
            if not established:
                check["warning"] = (
                    "Order reference or compatible amount alone does not establish invoice "
                    "settlement; treat allocation as unresolved/qualified."
                )
                if res.get("uncertainty_status") == "SUPPORTED":
                    check["provenance_override_warning"] = (
                        "Evidence graph marked SUPPORTED, but transaction lacks explicit invoice allocation evidence."
                    )
            res["settlement_provenance_check"] = check
        else:
            check = {
                "explicit_invoice_allocation_established": False,
                "transaction_id": tx_rec.record_id if tx_rec else None,
                "invoice_id": inv_rec.record_id if inv_rec else None,
                "warning": (
                    "Unresolved settlement provenance: unable to resolve both transaction and "
                    "invoice/order source records; do not accept as independently verified."
                ),
            }
            if res.get("uncertainty_status") == "SUPPORTED":
                check["provenance_override_warning"] = (
                    "Evidence graph marked SUPPORTED, but source records for settlement provenance could not be resolved."
                )
            res["settlement_provenance_check"] = check

    return res


def _search_related_records(
    ctx: VerificationToolContext, args: SearchRelatedRecordsInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    if ctx.intake is None:
        return {"business_id": args.business_id, "matches": [], "total_matches": 0}

    matches: list[dict[str, Any]] = []
    q_lower = args.entity_query.lower() if args.entity_query else None
    cp_lower = args.counterparty.lower() if args.counterparty else None

    for rec in ctx.intake.financial_records:
        if args.record_type and rec.record_type != args.record_type:
            continue
        if args.min_amount is not None and rec.amount < Decimal(str(args.min_amount)):
            continue
        if args.max_amount is not None and rec.amount > Decimal(str(args.max_amount)):
            continue
        if args.date_from and rec.transaction_date and rec.transaction_date.isoformat() < args.date_from:
            continue
        if args.date_to and rec.transaction_date and rec.transaction_date.isoformat() > args.date_to:
            continue
        if args.transaction_reference and rec.reference_number != args.transaction_reference:
            continue
        if args.order_reference and rec.order_reference != args.order_reference:
            continue
        if args.document_reference and rec.document_id != args.document_reference:
            continue
        if cp_lower and not (
            (rec.counterparty_name and cp_lower in rec.counterparty_name.lower())
            or (rec.counterparty_entity_id and cp_lower == rec.counterparty_entity_id.lower())
        ):
            continue
        if q_lower:
            haystack = " ".join(
                filter(
                    None,
                    [
                        rec.record_id,
                        rec.counterparty_name,
                        rec.description,
                        rec.reference_number,
                        rec.invoice_number,
                        rec.order_reference,
                    ],
                )
            ).lower()
            if q_lower not in haystack:
                continue

        ctx.retrieved_evidence_refs.add(rec.record_id)
        matches.append(rec.model_dump(mode="json", exclude_none=True))
        if len(matches) >= args.limit:
            break

    return {
        "business_id": args.business_id,
        "matches_returned": len(matches),
        "matches": matches,
    }


def _get_graph_version_history(
    ctx: VerificationToolContext, args: GetGraphVersionHistoryInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    rows = ctx.db.scalars(
        select(GraphVersionRecord)
        .where(GraphVersionRecord.business_id == args.business_id)
        .order_by(GraphVersionRecord.id)
    ).all()
    return {
        "business_id": args.business_id,
        "versions": [
            {
                "graph_version": r.graph_version,
                "parent_graph_version": r.parent_graph_version,
                "version_reason": r.version_reason,
                "submitted_for_verification": r.submitted_for_verification,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }


def register_graph_investigation_tools(registry: VerificationToolRegistry) -> None:
    """Register Tools 1-7: Read-only Graph Investigation Tools."""
    registry.register(
        VerificationToolSpec(
            name="get_graph_overview",
            description="Retrieve a bounded overview of the business's Evidence Graph (node/relationship counts, uncertainty breakdown, coverage).",
            permission=ToolPermission.READ,
            input_model=GetGraphOverviewInput,
            handler=_get_graph_overview,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="get_node_details",
            description="Retrieve a specific graph node, its properties, source references, provenance, and connected relationship inventory.",
            permission=ToolPermission.READ,
            input_model=GetNodeDetailsInput,
            handler=_get_node_details,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="expand_node",
            description="Explore bounded relationships around a selected node (depth 1-3, bounded limit).",
            permission=ToolPermission.READ,
            input_model=ExpandNodeInput,
            handler=_expand_node,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="trace_relationship_path",
            description="Investigate how two financial entities are connected, distinguishing direct vs inferred or conflicting paths.",
            permission=ToolPermission.READ,
            input_model=TraceRelationshipPathInput,
            handler=_trace_relationship_path,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="inspect_relationship",
            description="Examine a specific graph relationship, its source/target nodes, supporting source records, and creation provenance.",
            permission=ToolPermission.READ,
            input_model=InspectRelationshipInput,
            handler=_inspect_relationship,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="search_related_records",
            description="Search tenant-scoped transactions, documents, orders, customers, and suppliers by entity, amount, date range, or reference.",
            permission=ToolPermission.READ,
            input_model=SearchRelatedRecordsInput,
            handler=_search_related_records,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="get_graph_version_history",
            description="Retrieve previous graph versions and reasons for changes without mixing versions.",
            permission=ToolPermission.READ,
            input_model=GetGraphVersionHistoryInput,
            handler=_get_graph_version_history,
        )
    )
