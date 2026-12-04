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

    decision = ctx.classification_policy.evaluate(
        source_references=args.source_references,
        proposed_classification=args.evidence_classification,
        is_relationship=False,
    )

    node = ctx.graph_repo.create_node(
        business_id=ctx.business_id,
        graph_version=args.graph_version,
        node_type=args.node_type,
        stable_node_id=args.stable_node_id,
        properties=args.properties,
        source_references=[s.model_dump(mode="json") for s in args.source_references],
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
