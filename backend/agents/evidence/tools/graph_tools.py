"""Group D tools — Evidence graph construction."""

from typing import Any
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.exceptions import (
    BusinessScopeViolationError,
    GraphVersionImmutableError,
    ToolExecutionError,
)
from app.db.models import EvidenceRunRecord, GraphVersionRecord
from app.graph.schema import RelationshipType
from app.schemas.evidence import (
    EvidenceClassification,
    SourceOriginType,
    SourceReference,
    UncertaintyStatus,
)
from app.services.reconciliation import has_explicit_invoice_allocation_evidence
from agents.evidence.tools.registry import ToolContext, ToolPermission, ToolRegistry, ToolSpec


class CreateGraphVersionInput(BaseModel):
    business_id: str
    parent_graph_version: str | None = None
    version_reason: str = Field(..., min_length=1)


class CreateGraphNodeInput(BaseModel):
    node_type: str = Field(
        ...,
        description="One of: Business, Person, Counterparty, Transaction, Document, Invoice, Order, Receipt, EvidenceSource, GraphVersion.",
    )
    stable_node_id: str = Field(..., min_length=1)
    properties: dict[str, Any] = Field(default_factory=dict)
    source_references: list[SourceReference] = Field(default_factory=list)
    evidence_classification: EvidenceClassification = EvidenceClassification.REQUIRES_REVIEW
    graph_version: str = Field(..., min_length=1)


class CreateGraphRelationshipInput(BaseModel):
    source_node_id: str = Field(..., min_length=1)
    target_node_id: str = Field(..., min_length=1)
    relationship_type: str = Field(
        ...,
        description="One of: ISSUED, PLACED, PAYS, SETTLES, INVOLVES, SUPPORTED_BY, CONTRADICTED_BY, ASSOCIATED_WITH, BELONGS_TO, REFERENCES, DERIVED_FROM.",
    )
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    rationale: str = Field(..., min_length=1)
    evidence_classification: EvidenceClassification = EvidenceClassification.REQUIRES_REVIEW
    uncertainty_status: UncertaintyStatus
    graph_version: str = Field(..., min_length=1)


class UpdateGraphRecordInput(BaseModel):
    record_id: str = Field(..., min_length=1)
    permitted_updates: dict[str, Any]
    graph_version: str = Field(..., min_length=1)


class QueryEvidenceGraphInput(BaseModel):
    node_id: str = Field(..., min_length=1)
    relationship_types: list[str] | None = None
    traversal_depth: int = Field(default=1, ge=1, le=3)
    graph_version: str = Field(..., min_length=1)


class MaterializeIntakeRecordsInput(BaseModel):
    graph_version: str = Field(..., min_length=1)


class BatchCreateGraphRelationshipsInput(BaseModel):
    relationships: list[CreateGraphRelationshipInput] = Field(..., min_length=1, max_length=300)


def _assert_version_mutable(ctx: ToolContext, graph_version: str) -> GraphVersionRecord:
    gv = ctx.db.scalar(
        select(GraphVersionRecord).where(
            GraphVersionRecord.business_id == ctx.business_id,
            GraphVersionRecord.graph_version == graph_version,
        )
    )
    if gv is None:
        raise ToolExecutionError(
            f"Graph version '{graph_version}' does not exist for business '{ctx.business_id}'. "
            "Call create_graph_version first."
        )
    if gv.submitted_for_verification:
        raise GraphVersionImmutableError(
            f"Graph version '{graph_version}' has already been submitted for verification and is immutable. "
            "Create a new graph version with create_graph_version."
        )
    return gv


def _resolve_source_refs_for_ids(
    ctx: ToolContext, evidence_ids: list[str]
) -> list[SourceReference]:
    """Look up SourceReferences from IntakePackage records/documents for policy validation."""
    refs: list[SourceReference] = []
    doc_map = {d.document_id: d for d in ctx.intake.extracted_documents}
    rec_map = {r.record_id: r for r in ctx.intake.financial_records}
    ent_map = {e.entity_id: e for e in ctx.intake.entities}
    clar_map = {c.clarification_id: c for c in ctx.intake.clarifications}

    for eid in evidence_ids:
        if eid in doc_map:
            d = doc_map[eid]
            refs.append(
                SourceReference(
                    source_id=d.original_source_ref,
                    document_id=d.document_id,
                    source_origin=d.source_origin,
                    is_authenticated=d.is_authenticated,
                )
            )
        elif eid in rec_map:
            r = rec_map[eid]
            if r.source_references:
                refs.extend(r.source_references)
            else:
                refs.append(
                    SourceReference(
                        source_id=r.record_id,
                        record_id=r.record_id,
                        document_id=r.document_id,
                        source_origin=r.source_origin,
                        is_authenticated=r.is_authenticated,
                    )
                )
        elif eid in ent_map:
            e = ent_map[eid]
            if e.source_references:
                refs.extend(e.source_references)
            else:
                refs.append(
                    SourceReference(
                        source_id=e.entity_id,
                        record_id=e.entity_id,
                        source_origin=e.source_origin,
                    )
                )
        elif eid in clar_map:
            refs.append(
                SourceReference(
                    source_id=eid,
                    record_id=eid,
                    source_origin=SourceOriginType.OWNER_DECLARED,
                    is_authenticated=False,
                )
            )
    return refs


def _create_graph_version(ctx: ToolContext, args: CreateGraphVersionInput) -> dict[str, Any]:
    if args.business_id != ctx.business_id:
        raise BusinessScopeViolationError(
            f"Cannot create graph version for business '{args.business_id}' from '{ctx.business_id}'."
        )

    existing = ctx.db.scalars(
        select(GraphVersionRecord).where(
            GraphVersionRecord.business_id == ctx.business_id
        )
    ).all()
    next_num = len(existing) + 1
    new_version = f"v{next_num}"

    gv = GraphVersionRecord(
        business_id=ctx.business_id,
        graph_version=new_version,
        parent_graph_version=args.parent_graph_version,
        version_reason=args.version_reason,
        submitted_for_verification=False,
    )
    ctx.db.add(gv)

    run = ctx.db.scalar(
        select(EvidenceRunRecord).where(EvidenceRunRecord.workflow_id == ctx.workflow_id)
    )
    if run:
        run.current_graph_version = new_version

    ctx.db.flush()
    ctx.current_graph_version = new_version

    ctx.graph_repo.create_node(
        business_id=ctx.business_id,
        graph_version=new_version,
        node_type="GraphVersion",
        stable_node_id=f"gv_{new_version}",
        properties={
            "graph_version": new_version,
            "parent_graph_version": args.parent_graph_version or "",
            "version_reason": args.version_reason,
        },
        source_references=[],
        evidence_classification=EvidenceClassification.T3,
    )

    return {
        "business_id": ctx.business_id,
        "graph_version": new_version,
        "parent_graph_version": args.parent_graph_version,
        "version_reason": args.version_reason,
    }


def _create_graph_node(ctx: ToolContext, args: CreateGraphNodeInput) -> dict[str, Any]:
    _assert_version_mutable(ctx, args.graph_version)

    node_props = dict(args.properties)
    source_refs = list(args.source_references)
    if args.node_type == "Business":
        bp = ctx.intake.business_profile
        if bp.registration_numbers and "registration_numbers" not in node_props:
            node_props["registration_numbers"] = bp.registration_numbers
        if bp.declared_attributes and "declared_attributes" not in node_props:
            node_props["declared_attributes"] = bp.declared_attributes
        if not source_refs and bp.source_references:
            source_refs = list(bp.source_references)

    decision = ctx.classification_policy.evaluate(
        source_references=source_refs,
        proposed_classification=args.evidence_classification,
        is_relationship=False,
    )

    node = ctx.graph_repo.create_node(
        business_id=ctx.business_id,
        graph_version=args.graph_version,
        node_type=args.node_type,
        stable_node_id=args.stable_node_id,
        properties=node_props,
        source_references=[s.model_dump(mode="json") for s in source_refs],
        evidence_classification=decision.classification,
    )
    return {
        "node": node,
        "classification_decision": decision.model_dump(mode="json"),
    }


def _create_graph_relationship(
    ctx: ToolContext, args: CreateGraphRelationshipInput
) -> dict[str, Any]:
    _assert_version_mutable(ctx, args.graph_version)

    resolved_refs = _resolve_source_refs_for_ids(ctx, args.supporting_evidence_ids)
    decision = ctx.classification_policy.evaluate(
        source_references=resolved_refs,
        proposed_classification=args.evidence_classification,
        is_relationship=True,
    )

    uncertainty_status = args.uncertainty_status
    allocation_warning: str | None = None
    if (
        args.relationship_type == RelationshipType.SETTLES
        and uncertainty_status == UncertaintyStatus.SUPPORTED
    ):
        rec_map = {r.record_id: r for r in ctx.intake.financial_records}
        tx_rec = rec_map.get(args.source_node_id)
        inv_rec = rec_map.get(args.target_node_id)
        if tx_rec is None or inv_rec is None:
            for eid in args.supporting_evidence_ids:
                r = rec_map.get(eid)
                if r is None:
                    continue
                if r.record_type in {"transaction", "receipt"} and tx_rec is None:
                    tx_rec = r
                elif r.record_type in {"invoice", "order"} and inv_rec is None:
                    inv_rec = r

        if tx_rec is not None and inv_rec is not None:
            if inv_rec.record_type == "order":
                pass
            elif not has_explicit_invoice_allocation_evidence(ctx.intake, tx_rec, inv_rec):
                uncertainty_status = UncertaintyStatus.CANDIDATE
                allocation_warning = (
                    f"Downgraded SETTLES relationship '{args.source_node_id}->{args.target_node_id}' "
                    f"from SUPPORTED to CANDIDATE: transaction '{tx_rec.record_id}' lacks explicit "
                    f"invoice allocation evidence for '{inv_rec.invoice_number or inv_rec.record_id}'."
                )
        else:
            uncertainty_status = UncertaintyStatus.CANDIDATE
            allocation_warning = (
                f"Downgraded SETTLES relationship '{args.source_node_id}->{args.target_node_id}' "
                "from SUPPORTED to CANDIDATE: unable to resolve both transaction and target "
                "invoice/order source records for provenance verification."
            )

    rel = ctx.graph_repo.create_relationship(
        business_id=ctx.business_id,
        graph_version=args.graph_version,
        source_node_id=args.source_node_id,
        target_node_id=args.target_node_id,
        relationship_type=args.relationship_type,
        supporting_evidence_ids=args.supporting_evidence_ids,
        rationale=args.rationale,
        evidence_classification=decision.classification,
        uncertainty_status=uncertainty_status,
    )
    out: dict[str, Any] = {
        "relationship": rel,
        "classification_decision": decision.model_dump(mode="json"),
    }
    if allocation_warning:
        out["allocation_provenance_warning"] = allocation_warning
    return out


def _update_graph_record(ctx: ToolContext, args: UpdateGraphRecordInput) -> dict[str, Any]:
    _assert_version_mutable(ctx, args.graph_version)
    return ctx.graph_repo.update_record_metadata(
        business_id=ctx.business_id,
        graph_version=args.graph_version,
        record_id=args.record_id,
        permitted_updates=args.permitted_updates,
    )


def _query_evidence_graph(ctx: ToolContext, args: QueryEvidenceGraphInput) -> dict[str, Any]:
    return ctx.graph_repo.query_neighborhood(
        business_id=ctx.business_id,
        graph_version=args.graph_version,
        node_id=args.node_id,
        relationship_types=args.relationship_types,
        traversal_depth=args.traversal_depth,
    )


def _materialize_intake_records(
    ctx: ToolContext, args: MaterializeIntakeRecordsInput
) -> dict[str, Any]:
    """Deterministically materialize Document and financial record nodes from ctx.intake without creating relationships."""
    _assert_version_mutable(ctx, args.graph_version)

    type_map = {
        "transaction": "Transaction",
        "invoice": "Invoice",
        "order": "Order",
        "receipt": "Receipt",
    }
    counts_by_type: dict[str, int] = {}
    errors: list[dict[str, str]] = []
    docs_materialized = 0
    records_materialized = 0

    # Ensure Business and Owner Person nodes are always materialized on this graph_version
    bp = ctx.intake.business_profile
    bp_refs = [r.model_dump(mode="json") for r in (bp.source_references or [])]
    ctx.graph_repo.create_node(
        business_id=ctx.business_id,
        graph_version=args.graph_version,
        node_type="Business",
        stable_node_id=bp.business_id,
        properties={
            "trade_name": bp.trade_name,
            "legal_name": bp.legal_name,
            "owner_name": bp.owner_name,
            "business_type": bp.business_type,
            "industry": bp.industry,
            "location": bp.location,
            "registration_numbers": bp.registration_numbers,
            "declared_attributes": bp.declared_attributes,
        },
        source_references=bp_refs,
        evidence_classification=EvidenceClassification.T4,
        construction_provenance="evidence_agent_materializer",
    )
    counts_by_type["Business"] = 1

    for ent in ctx.intake.entities:
        if ent.entity_type == "Person":
            ctx.graph_repo.create_node(
                business_id=ctx.business_id,
                graph_version=args.graph_version,
                node_type="Person",
                stable_node_id=ent.entity_id,
                properties={
                    "name": ent.name,
                    "role": ent.role or "OWNER",
                    "phone": ent.phone,
                    "email": ent.email,
                },
                source_references=[r.model_dump(mode="json") for r in (ent.source_references or [])],
                evidence_classification=EvidenceClassification.T4,
                construction_provenance="evidence_agent_materializer",
            )
            counts_by_type["Person"] = counts_by_type.get("Person", 0) + 1

    for doc in ctx.intake.extracted_documents:
        try:
            ref = SourceReference(
                source_id=doc.document_id,
                document_id=doc.document_id,
                source_origin=doc.source_origin,
                is_authenticated=doc.is_authenticated,
            )
            proposed = EvidenceClassification.T3 if doc.is_authenticated else EvidenceClassification.T4
            decision = ctx.classification_policy.evaluate(
                source_references=[ref],
                proposed_classification=proposed,
                is_relationship=False,
            )
            props = {
                "document_id": doc.document_id,
                "document_type": doc.document_type,
                "original_source_ref": doc.original_source_ref,
                "is_authenticated": doc.is_authenticated,
                "extracted_fields": doc.extracted_fields,
                "extraction_metadata": doc.extraction_metadata,
            }
            ctx.graph_repo.create_node(
                business_id=ctx.business_id,
                graph_version=args.graph_version,
                node_type="Document",
                stable_node_id=doc.document_id,
                properties=props,
                source_references=[ref.model_dump(mode="json")],
                evidence_classification=decision.classification,
                construction_provenance="evidence_agent_materializer",
            )
            docs_materialized += 1
            counts_by_type["Document"] = counts_by_type.get("Document", 0) + 1
            ef = doc.extracted_fields or {}
            if str(doc.document_type or "").upper() == "BANK_STATEMENT":
                bank_node_id = f"bank_{doc.document_id}"
                ctx.graph_repo.create_node(
                    business_id=ctx.business_id,
                    graph_version=args.graph_version,
                    node_type="BankAccount",
                    stable_node_id=bank_node_id,
                    properties={
                        "bank_name": ef.get("bank_name") or "Primary Business Bank Account",
                        "account_holder": ef.get("account_holder") or ctx.intake.business_profile.owner_name,
                        "statement_period": ef.get("statement_period"),
                        "opening_balance": ef.get("opening_balance"),
                        "closing_balance": ef.get("closing_balance"),
                        "document_id": doc.document_id,
                    },
                    source_references=[ref.model_dump(mode="json")],
                    evidence_classification=decision.classification,
                    construction_provenance="evidence_agent_materializer",
                )
                counts_by_type["BankAccount"] = counts_by_type.get("BankAccount", 0) + 1
                ctx.graph_repo.create_relationship(
                    business_id=ctx.business_id,
                    graph_version=args.graph_version,
                    relationship_type=RelationshipType.SUPPORTED_BY,
                    source_node_id=bank_node_id,
                    source_node_type=NodeType.BANK_ACCOUNT,
                    target_node_id=doc.document_id,
                    target_node_type=NodeType.DOCUMENT,
                    supporting_evidence_ids=[doc.document_id],
                    rationale=f"Bank account materialized from bank statement {doc.document_id}.",
                    evidence_classification=decision.classification,
                    uncertainty_status="SUPPORTED",
                    construction_provenance="evidence_agent_materializer",
                )
        except Exception as exc:
            errors.append({"id": doc.document_id, "error": str(exc)})

    for rec in ctx.intake.financial_records:
        mapped_type = type_map.get(rec.record_type)
        if not mapped_type:
            errors.append({"id": rec.record_id, "error": f"Unsupported record_type '{rec.record_type}'"})
            continue
        if rec.amount is None or rec.amount < 0:
            errors.append({"id": rec.record_id, "error": f"Invalid amount '{rec.amount}'"})
            continue

        try:
            refs = _resolve_source_refs_for_ids(ctx, [rec.record_id])
            proposed = EvidenceClassification.T3 if rec.is_authenticated else EvidenceClassification.T4
            decision = ctx.classification_policy.evaluate(
                source_references=refs,
                proposed_classification=proposed,
                is_relationship=False,
            )
            props: dict[str, Any] = {
                "record_id": rec.record_id,
                "record_type": rec.record_type,
                "direction": rec.direction,
                "amount": str(rec.amount),
                "currency": rec.currency,
                "transaction_date": rec.transaction_date.isoformat() if rec.transaction_date else None,
                "counterparty_name": rec.counterparty_name,
                "counterparty_entity_id": rec.counterparty_entity_id,
                "reference_number": rec.reference_number,
                "invoice_number": rec.invoice_number,
                "order_reference": rec.order_reference,
                "payment_method": rec.payment_method,
                "description": rec.description,
                "document_id": rec.document_id,
                "raw_fields": rec.raw_fields,
            }
            ctx.graph_repo.create_node(
                business_id=ctx.business_id,
                graph_version=args.graph_version,
                node_type=mapped_type,
                stable_node_id=rec.record_id,
                properties=props,
                source_references=[r.model_dump(mode="json") for r in refs],
                evidence_classification=decision.classification,
                construction_provenance="evidence_agent_materializer",
            )
            records_materialized += 1
            counts_by_type[mapped_type] = counts_by_type.get(mapped_type, 0) + 1
            if mapped_type == "Invoice" and rec.direction == "debit":
                raw_f = rec.raw_fields or {}
                line_items = raw_f.get("line_items") or []
                is_machinery = any(
                    any(kw in str(li.get("description") or "").lower() for kw in ("machine", "welding", "cutting", "drill", "equipment", "lathe", "motor"))
                    for li in line_items
                    if isinstance(li, dict)
                ) or any(
                    kw in str(rec.description or "").lower()
                    for kw in ("machine", "welding", "cutting", "drill", "equipment", "lathe", "motor")
                )
                if is_machinery:
                    asset_node_id = f"asset_{rec.record_id}"
                    ctx.graph_repo.create_node(
                        business_id=ctx.business_id,
                        graph_version=args.graph_version,
                        node_type="Asset",
                        stable_node_id=asset_node_id,
                        properties={
                            "asset_category": "MACHINERY",
                            "amount": str(rec.amount),
                            "currency": rec.currency,
                            "supplier_name": rec.counterparty_name,
                            "invoice_id": rec.record_id,
                            "document_id": rec.document_id,
                            "items": [li.get("description") for li in line_items if isinstance(li, dict) and li.get("description")],
                            "line_items": line_items,
                        },
                        source_references=[r.model_dump(mode="json") for r in refs],
                        evidence_classification=decision.classification,
                        construction_provenance="evidence_agent_materializer",
                    )
                    counts_by_type["Asset"] = counts_by_type.get("Asset", 0) + 1
                    ctx.graph_repo.create_relationship(
                        business_id=ctx.business_id,
                        graph_version=args.graph_version,
                        relationship_type=RelationshipType.SUPPORTED_BY,
                        source_node_id=asset_node_id,
                        source_node_type=NodeType.ASSET,
                        target_node_id=rec.record_id,
                        target_node_type=NodeType.INVOICE,
                        supporting_evidence_ids=[rec.document_id or rec.record_id],
                        rationale=f"Machinery asset substantiated by purchase invoice {rec.record_id}.",
                        evidence_classification=decision.classification,
                        uncertainty_status="SUPPORTED",
                        construction_provenance="evidence_agent_materializer",
                    )
            if mapped_type == "Transaction" and rec.document_id:
                bank_node_id = f"bank_{rec.document_id}"
                if f"BankAccount" in counts_by_type:
                    ctx.graph_repo.create_relationship(
                        business_id=ctx.business_id,
                        graph_version=args.graph_version,
                        relationship_type=RelationshipType.BELONGS_TO,
                        source_node_id=rec.record_id,
                        source_node_type=NodeType.TRANSACTION,
                        target_node_id=bank_node_id,
                        target_node_type=NodeType.BANK_ACCOUNT,
                        supporting_evidence_ids=[rec.document_id],
                        rationale=f"Bank transaction {rec.record_id} belongs to bank account {bank_node_id}.",
                        evidence_classification=decision.classification,
                        uncertainty_status="SUPPORTED",
                        construction_provenance="evidence_agent_materializer",
                    )
        except Exception as exc:
            errors.append({"id": rec.record_id, "error": str(exc)})

    if errors:
        return {
            "status": "partial_with_errors",
            "graph_version": args.graph_version,
            "documents_materialized": docs_materialized,
            "records_materialized": records_materialized,
            "counts_by_type": counts_by_type,
            "errors": errors,
            "message": (
                f"Materialization encountered {len(errors)} error(s). "
                "Retry materialize_intake_records(graph_version) to complete missing nodes."
            ),
        }

    return {
        "status": "complete",
        "graph_version": args.graph_version,
        "documents_materialized": docs_materialized,
        "records_materialized": records_materialized,
        "counts_by_type": counts_by_type,
        "errors": errors,
        "message": (
            "All Document and financial record nodes are already materialized in Neo4j for this graph_version. "
            "Do NOT call create_graph_node for Document, Transaction, Invoice, Order, or Receipt nodes; "
            "proceed directly to Business/Person/Counterparty node creation, reconciliation, and relationship construction."
        ),
    }


def _batch_create_graph_relationships(
    ctx: ToolContext, args: BatchCreateGraphRelationshipsInput
) -> dict[str, Any]:
    """Batch-create validated, provenance-preserving relationships in Neo4j."""
    created: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for rel_input in args.relationships:
        try:
            res = _create_graph_relationship(ctx, rel_input)
            created.append(res["relationship"])
        except Exception as exc:
            errors.append(
                {
                    "source_node_id": rel_input.source_record_id if hasattr(rel_input, "source_record_id") else rel_input.source_node_id,
                    "target_node_id": rel_input.target_node_id,
                    "relationship_type": rel_input.relationship_type,
                    "error": str(exc),
                }
            )
    return {
        "created_count": len(created),
        "error_count": len(errors),
        "created_relationships": created,
        "errors": errors,
    }


def register_graph_tools(registry: ToolRegistry) -> None:
    """Register Group D evidence graph construction tools."""
    registry.register(
        ToolSpec(
            name="create_graph_version",
            description="Create and persist a new immutable-once-submitted graph version for the business.",
            permission=ToolPermission.WRITE,
            input_model=CreateGraphVersionInput,
            handler=_create_graph_version,
        )
    )
    registry.register(
        ToolSpec(
            name="create_graph_node",
            description="Create a provenance-preserving node in the Business Transaction Evidence Graph.",
            permission=ToolPermission.WRITE,
            input_model=CreateGraphNodeInput,
            handler=_create_graph_node,
        )
    )
    registry.register(
        ToolSpec(
            name="create_graph_relationship",
            description="Create a validated, evidence-classified relationship between existing graph nodes.",
            permission=ToolPermission.WRITE,
            input_model=CreateGraphRelationshipInput,
            handler=_create_graph_relationship,
        )
    )
    registry.register(
        ToolSpec(
            name="update_graph_record",
            description="Update permitted graph metadata (uncertainty_status, evidence_classification, rationale) without altering original source information.",
            permission=ToolPermission.WRITE,
            input_model=UpdateGraphRecordInput,
            handler=_update_graph_record,
        )
    )
    registry.register(
        ToolSpec(
            name="query_evidence_graph",
            description="Retrieve connected graph nodes and relationships within the active business and graph version.",
            permission=ToolPermission.READ,
            input_model=QueryEvidenceGraphInput,
            handler=_query_evidence_graph,
        )
    )
    registry.register(
        ToolSpec(
            name="materialize_intake_records",
            description="Deterministically materialize all Document, Transaction, Invoice, Order, and Receipt nodes from the IntakePackage into Neo4j without creating relationships.",
            permission=ToolPermission.WRITE,
            input_model=MaterializeIntakeRecordsInput,
            handler=_materialize_intake_records,
        )
    )
    registry.register(
        ToolSpec(
            name="batch_create_graph_relationships",
            description="Batch-create validated, evidence-classified relationships between existing graph nodes.",
            permission=ToolPermission.WRITE,
            input_model=BatchCreateGraphRelationshipsInput,
            handler=_batch_create_graph_relationships,
        )
    )
