"""Group E tools — Clarification and verification handoff via Orchestrator."""

from typing import Any
from pydantic import BaseModel, Field

from app.core.exceptions import BusinessScopeViolationError, ToolExecutionError, ToolExecutionError
from app.db.models import GraphVersionRecord
from app.schemas.evidence import ConstructionStatus, SourceReference, VerificationPackage
from agents.evidence.tools.reconciliation_tools import find_reconciliation_candidates_for_intake
from agents.evidence.tools.registry import ToolContext, ToolPermission, ToolRegistry, ToolSpec


class SubmitClarificationRequestInput(BaseModel):
    workflow_id: str
    affected_record_ids: list[str] = Field(default_factory=list)
    ambiguity_description: str = Field(..., min_length=1)
    possible_interpretations: list[str] = Field(..., min_length=1)
    question_for_business_owner: str = Field(..., min_length=1)
    required_context: str = ""


class RetrieveClarificationResponseInput(BaseModel):
    clarification_id: str = Field(..., min_length=1)


class SubmitVerificationPackageInput(BaseModel):
    business_id: str
    graph_version: str
    construction_status: ConstructionStatus
    entities_created: list[str] = Field(default_factory=list)
    transactions_processed: list[str] = Field(default_factory=list)
    relationships_created: list[str] = Field(default_factory=list)
    unresolved_relationships: list[dict[str, Any]] = Field(default_factory=list)
    duplicate_candidates: list[dict[str, Any]] = Field(default_factory=list)
    source_references: list[SourceReference] = Field(default_factory=list)
    construction_warnings: list[str] = Field(default_factory=list)


class SubmitCrossExaminationResponseInput(BaseModel):
    message_id: str = Field(..., min_length=1)
    business_id: str = Field(..., min_length=1)
    workflow_id: str = Field(..., min_length=1)
    original_graph_version: str = Field(..., min_length=1)
    relevant_source_ids: list[str] = Field(default_factory=list)
    relevant_graph_ids: list[str] = Field(default_factory=list)
    findings: str = Field(..., min_length=1)
    limitations: str = Field(default="")
    assumptions: str = Field(default="")
    recommended_corrections: str = Field(default="")
    reassessment_outcome: str = Field(
        ...,
        description="One of: EXPLANATION_PROVIDED, GRAPH_CORRECTED_NEW_VERSION, INSUFFICIENT_EVIDENCE, OWNER_CLARIFICATION_REQUIRED",
    )
    new_graph_version: str | None = None


def _submit_clarification_request(
    ctx: ToolContext, args: SubmitClarificationRequestInput
) -> dict[str, Any]:
    if args.workflow_id != ctx.workflow_id:
        raise BusinessScopeViolationError(
            f"workflow_id '{args.workflow_id}' does not match active workflow '{ctx.workflow_id}'."
        )
    res = ctx.orchestrator.submit_clarification_request(
        workflow_id=ctx.workflow_id,
        business_id=ctx.business_id,
        affected_record_ids=args.affected_record_ids,
        ambiguity_description=args.ambiguity_description,
        possible_interpretations=args.possible_interpretations,
        question_for_business_owner=args.question_for_business_owner,
        required_context=args.required_context,
    )
    ctx.clarification_requested = True
    ctx.pending_clarification_id = res["clarification_id"]
    return res


def _retrieve_clarification_response(
    ctx: ToolContext, args: RetrieveClarificationResponseInput
) -> dict[str, Any]:
    return ctx.orchestrator.retrieve_clarification_response(
        clarification_id=args.clarification_id,
        business_id=ctx.business_id,
    )


def _submit_verification_package(
    ctx: ToolContext, args: SubmitVerificationPackageInput
) -> dict[str, Any]:
    if args.business_id != ctx.business_id:
        raise BusinessScopeViolationError(
            f"business_id '{args.business_id}' does not match active business '{ctx.business_id}'."
        )

    # Completeness guard: verify all IntakePackage documents and financial records exist in Neo4j
    graph_snapshot = ctx.graph_repo.get_full_graph(
        business_id=ctx.business_id,
        graph_version=args.graph_version,
    )
    existing_nodes = graph_snapshot.get("nodes", [])
    doc_node_ids = {
        str(n.get("node_id"))
        for n in existing_nodes
        if n.get("node_type") == "Document" and n.get("node_id")
    }
    fin_node_ids = {
        str(n.get("node_id"))
        for n in existing_nodes
        if n.get("node_type") in {"Transaction", "Invoice", "Order", "Receipt"} and n.get("node_id")
    }
    missing_docs = [d.document_id for d in ctx.intake.extracted_documents if d.document_id not in doc_node_ids]
    missing_recs = [r.record_id for r in ctx.intake.financial_records if r.record_id not in fin_node_ids]
    if missing_docs or missing_recs:
        raise ToolExecutionError(
            "Cannot submit verification package: Evidence Graph is incomplete. "
            f"Missing {len(missing_docs)} Document node(s) (sample: {missing_docs[:10]}) and "
            f"{len(missing_recs)} financial record node(s) (sample: {missing_recs[:15]}). "
            "Create all Document, Transaction, Invoice, Order, and Receipt nodes in Neo4j before handoff."
        )

    # Reconciliation & provenance relationship guard (never requires every node to have an edge)
    existing_rels = graph_snapshot.get("relationships", [])
    rel_pairs_by_type = {
        (str(r.get("source_node_id")), str(r.get("relationship_type")), str(r.get("target_node_id")))
        for r in existing_rels
    }
    supported_by_count = sum(1 for r in existing_rels if r.get("relationship_type") == "SUPPORTED_BY")
    if any(r.document_id for r in ctx.intake.financial_records) and supported_by_count == 0:
        raise ToolExecutionError(
            "Cannot submit verification package: records have document_id references, but 0 SUPPORTED_BY "
            "relationships exist in Neo4j. Link financial records to their supporting Document nodes first."
        )

    candidates = find_reconciliation_candidates_for_intake(ctx.intake)
    missing_exact_settlements = []
    for m in candidates["exact_reference_matches"]:
        tx_id = m["transaction_id"]
        inv_id = m["invoice_id"]
        has_edge = (
            (tx_id, "SETTLES", inv_id) in rel_pairs_by_type
            or (tx_id, "PAYS", inv_id) in rel_pairs_by_type
        )
        if not has_edge:
            missing_exact_settlements.append(f"{tx_id}->{inv_id} (ref {m['reference_number']})")
    if missing_exact_settlements:
        raise ToolExecutionError(
            "Cannot submit verification package: exact reference-matched settlements have not been persisted: "
            f"{missing_exact_settlements[:10]}. Validate and persist supported SETTLES/PAYS relationships."
        )

    pkg = VerificationPackage(
        business_id=args.business_id,
        workflow_id=ctx.workflow_id,
        graph_version=args.graph_version,
        construction_status=args.construction_status,
        entities_created=args.entities_created,
        transactions_processed=args.transactions_processed,
        relationships_created=args.relationships_created,
        unresolved_relationships=args.unresolved_relationships,
        duplicate_candidates=args.duplicate_candidates,
        source_references=args.source_references,
        construction_warnings=args.construction_warnings,
    )
    res = ctx.orchestrator.submit_verification_package(pkg)
    ctx.verification_submitted = True
    ctx.verification_package = pkg.model_dump(mode="json")
    return res


def _submit_cross_examination_response(
    ctx: ToolContext, args: SubmitCrossExaminationResponseInput
) -> dict[str, Any]:
    if args.business_id != ctx.business_id:
        raise BusinessScopeViolationError(
            f"business_id '{args.business_id}' does not match active business '{ctx.business_id}'."
        )
    if args.workflow_id != ctx.workflow_id:
        raise BusinessScopeViolationError(
            f"workflow_id '{args.workflow_id}' does not match active workflow '{ctx.workflow_id}'."
        )
    if args.new_graph_version:
        gv = ctx.db.query(GraphVersionRecord).filter(
            GraphVersionRecord.business_id == ctx.business_id,
            GraphVersionRecord.graph_version == args.new_graph_version,
        ).first()
        if gv is None:
            raise ToolExecutionError(
                f"Reported new_graph_version '{args.new_graph_version}' does not exist in GraphVersionRecord."
            )

    payload = args.model_dump(mode="json")
    ctx.cross_examination_response = payload
    return {"status": "CROSS_EXAMINATION_RESPONSE_RECORDED", **payload}


def register_handoff_tools(registry: ToolRegistry) -> None:
    """Register Group E Orchestrator handoff tools."""
    registry.register(
        ToolSpec(
            name="submit_clarification_request",
            description="Submit a clarification request through the Orchestrator to the Intake Agent (never contact owner directly).",
            permission=ToolPermission.HANDOFF,
            input_model=SubmitClarificationRequestInput,
            handler=_submit_clarification_request,
        )
    )
    registry.register(
        ToolSpec(
            name="retrieve_clarification_response",
            description="Retrieve an owner clarification response returned by the Intake Agent through the Orchestrator.",
            permission=ToolPermission.READ,
            input_model=RetrieveClarificationResponseInput,
            handler=_retrieve_clarification_response,
        )
    )
    registry.register(
        ToolSpec(
            name="submit_verification_package",
            description="Submit the completed Business Transaction Evidence Graph construction package through the Orchestrator to the Verification Agent.",
            permission=ToolPermission.HANDOFF,
            input_model=SubmitVerificationPackageInput,
            handler=_submit_verification_package,
        )
    )
    registry.register(
        ToolSpec(
            name="submit_cross_examination_response",
            description="Submit a structured, source-backed response to a Verification Agent cross-examination question or reassessment request.",
            permission=ToolPermission.HANDOFF,
            input_model=SubmitCrossExaminationResponseInput,
            handler=_submit_cross_examination_response,
        )
    )
