"""Tools 17-24: Structured Investigation Persistence & Dossier Tools for Verification Agent."""

from typing import Any
from pydantic import BaseModel, Field

from agents.verification.tools.registry import (
    VerificationToolContext,
    VerificationToolRegistry,
    VerificationToolSpec,
)
from agents.evidence.tools.registry import ToolPermission
from app.core.exceptions import BusinessScopeViolationError, ToolExecutionError
from app.schemas.verification import (
    ConflictResolutionStatus,
    ConflictType,
    EvidenceStrength,
    FindingStatus,
    IntegrityAssessment,
    InvestigationAction,
)
from app.services.dossier import DossierGeneratorService


def _assert_business(ctx: VerificationToolContext, business_id: str) -> None:
    if business_id != ctx.business_id:
        raise BusinessScopeViolationError(
            f"Requested business_id '{business_id}' does not match active business '{ctx.business_id}'."
        )


class CreateInvestigationTaskInput(BaseModel):
    business_id: str
    graph_version: str
    investigation_thread: str = Field(..., min_length=1)
    target_entities: list[str] = Field(default_factory=list)
    objective: str = Field(..., min_length=1)
    reason: str = Field(..., min_length=1)
    priority: str = Field(default="MEDIUM")
    dependencies: list[str] = Field(default_factory=list)


class UpdateInvestigationStatusInput(BaseModel):
    business_id: str
    task_id: str = Field(..., min_length=1)
    status: str = Field(..., min_length=1)
    outcome_summary: str = ""


class RecordInvestigationFindingInput(BaseModel):
    business_id: str
    graph_version: str
    investigation_task_id: str = Field(..., min_length=1)
    claim_references: list[str] = Field(
        default_factory=list,
        description="Business claim, order, or invoice identifiers evaluated by this finding.",
    )
    supporting_evidence_references: list[str] = Field(
        ...,
        min_length=1,
        description=(
            "Required non-empty list of valid evidence graph node_id or relationship_id "
            "references that directly support this finding."
        ),
    )
    evidence_strength: EvidenceStrength
    validity_assessment: str = Field(..., min_length=1)
    consistency_assessment: str = Field(..., min_length=1)
    integrity_assessment: IntegrityAssessment = IntegrityAssessment.NONE
    finding_status: FindingStatus
    reasoning_summary: str = Field(..., min_length=1)
    limitations: str = ""


class RecordInvestigationDecisionInput(BaseModel):
    business_id: str
    graph_version: str
    decision_type: InvestigationAction
    rationale: str = Field(..., min_length=1)
    evidence_references: list[str] = Field(default_factory=list)
    alternatives_considered: str = ""
    resulting_action: str = Field(..., min_length=1)
    task_id: str | None = None
    finding_id: str | None = None


class CreateCrossInvestigationConflictInput(BaseModel):
    business_id: str
    graph_version: str
    conflict_type: ConflictType
    thread_a_id: str = Field(..., min_length=1)
    thread_b_id: str = Field(..., min_length=1)
    finding_a_id: str = Field(..., min_length=1)
    finding_b_id: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)


class UpdateConflictResolutionInput(BaseModel):
    business_id: str
    conflict_id: str = Field(..., min_length=1)
    resolution_status: ConflictResolutionStatus
    resolution_notes: str = Field(..., min_length=1)
    resolved_by: str = Field(default="verification_agent_coordinator")


class RecordOwnerInterpretationInput(BaseModel):
    business_id: str
    graph_version: str
    related_claims: list[str] = Field(default_factory=list)
    supporting_transactions: list[str] = Field(default_factory=list)
    supporting_documents: list[str] = Field(default_factory=list)
    ai_interpretation_text: str = Field(..., min_length=1)
    based_on_observed_records: bool = True
    based_on_owner_statements: bool = False
    independent_corroboration_status: str = "NOT_INDEPENDENTLY_CORROBORATED"


class GenerateVerifiedEvidenceDossierInput(BaseModel):
    business_id: str
    graph_version: str


def _create_investigation_task(
    ctx: VerificationToolContext, args: CreateInvestigationTaskInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    norm_key = ctx.audit_service._normalize_thread_key(args.investigation_thread)
    target_thread_id = f"{norm_key.lower()}_thread" if norm_key else ctx.thread_id
    target_thread_type = norm_key or args.investigation_thread
    task = ctx.audit_service.create_task(
        verification_id=ctx.verification_id,
        workflow_id=ctx.workflow_id,
        business_id=ctx.business_id,
        thread_id=target_thread_id,
        thread_type=target_thread_type,
        target_entities=args.target_entities,
        objective=args.objective,
        reason=args.reason,
        priority=args.priority,
        dependencies=args.dependencies,
        graph_version=args.graph_version,
    )
    return {
        "task_id": task.task_id,
        "thread_type": task.thread_type,
        "status": task.status,
        "graph_version": task.graph_version,
    }


def _update_investigation_status(
    ctx: VerificationToolContext, args: UpdateInvestigationStatusInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    task = ctx.audit_service.update_task_status(
        business_id=ctx.business_id,
        task_id=args.task_id,
        status=args.status,
        outcome_summary=args.outcome_summary,
    )
    return {
        "task_id": task.task_id,
        "status": task.status,
        "outcome_summary": task.outcome_summary,
    }


def _record_investigation_finding(
    ctx: VerificationToolContext, args: RecordInvestigationFindingInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    cleaned_refs = list(
        dict.fromkeys(r.strip() for r in args.supporting_evidence_references if r and r.strip())
    )
    if not cleaned_refs:
        raise ToolExecutionError(
            "supporting_evidence_references must contain at least one valid evidence graph node_id or relationship_id."
        )

    if hasattr(ctx.graph_reader, "verify_reference_ids"):
        valid_refs = ctx.graph_reader.verify_reference_ids(
            business_id=ctx.business_id,
            graph_version=ctx.graph_version,
            reference_ids=cleaned_refs,
        )
    else:
        valid_refs = set()
        for ref_id in cleaned_refs:
            if ref_id in ctx.visited_nodes or ref_id in ctx.visited_relationships:
                valid_refs.add(ref_id)
                continue
            try:
                ctx.graph_reader.get_node_details(
                    business_id=ctx.business_id,
                    graph_version=ctx.graph_version,
                    node_id=ref_id,
                )
                valid_refs.add(ref_id)
            except Exception:
                pass

    invalid_refs = [r for r in cleaned_refs if r not in valid_refs]
    if invalid_refs:
        raise ToolExecutionError(
            f"Invalid supporting_evidence_references not found in evidence graph '{ctx.graph_version}': {invalid_refs}"
        )

    finding = ctx.audit_service.record_finding(
        verification_id=ctx.verification_id,
        workflow_id=ctx.workflow_id,
        business_id=ctx.business_id,
        task_id=args.investigation_task_id,
        thread_id=ctx.thread_id,
        claim_references=args.claim_references,
        supporting_evidence_refs=cleaned_refs,
        evidence_strength=args.evidence_strength.value,
        validity_assessment=args.validity_assessment,
        consistency_assessment=args.consistency_assessment,
        integrity_assessment=args.integrity_assessment.value,
        finding_status=args.finding_status.value,
        reasoning_summary=args.reasoning_summary,
        limitations=args.limitations,
        graph_version=args.graph_version,
    )
    return {
        "finding_id": finding.finding_id,
        "task_id": finding.task_id,
        "supporting_evidence_refs_csv": finding.supporting_evidence_refs_csv,
        "finding_status": finding.finding_status,
        "evidence_strength": finding.evidence_strength,
        "integrity_assessment": finding.integrity_assessment,
    }


def _record_investigation_decision(
    ctx: VerificationToolContext, args: RecordInvestigationDecisionInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    dec = ctx.audit_service.record_decision(
        verification_id=ctx.verification_id,
        workflow_id=ctx.workflow_id,
        business_id=ctx.business_id,
        thread_id=ctx.thread_id,
        decision_type=args.decision_type.value,
        rationale=args.rationale,
        evidence_refs=args.evidence_references,
        alternatives_considered=args.alternatives_considered,
        resulting_action=args.resulting_action,
        graph_version=args.graph_version,
        task_id=args.task_id,
        finding_id=args.finding_id,
    )
    if args.decision_type == InvestigationAction.ESCALATE_REVIEW:
        ctx.escalated_for_review = True
    ctx.stop_action = args.decision_type.value
    return {
        "decision_id": dec.decision_id,
        "decision_type": dec.decision_type,
        "resulting_action": dec.resulting_action,
    }


def _create_cross_investigation_conflict(
    ctx: VerificationToolContext, args: CreateCrossInvestigationConflictInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    conflict = ctx.audit_service.create_conflict(
        verification_id=ctx.verification_id,
        workflow_id=ctx.workflow_id,
        business_id=ctx.business_id,
        conflict_type=args.conflict_type.value,
        thread_a_id=args.thread_a_id,
        thread_b_id=args.thread_b_id,
        finding_a_id=args.finding_a_id,
        finding_b_id=args.finding_b_id,
        description=args.description,
        graph_version=args.graph_version,
    )
    return {
        "conflict_id": conflict.conflict_id,
        "resolution_status": conflict.resolution_status,
    }


def _update_conflict_resolution(
    ctx: VerificationToolContext, args: UpdateConflictResolutionInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    conflict = ctx.audit_service.update_conflict_resolution(
        business_id=ctx.business_id,
        conflict_id=args.conflict_id,
        new_status=args.resolution_status.value,
        resolution_notes=args.resolution_notes,
        resolved_by=args.resolved_by,
    )
    return {
        "conflict_id": conflict.conflict_id,
        "resolution_status": conflict.resolution_status,
    }


def _record_owner_interpretation(
    ctx: VerificationToolContext, args: RecordOwnerInterpretationInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    interp = ctx.audit_service.record_owner_interpretation(
        verification_id=ctx.verification_id,
        workflow_id=ctx.workflow_id,
        business_id=ctx.business_id,
        graph_version=args.graph_version,
        related_claims=args.related_claims,
        supporting_transactions=args.supporting_transactions,
        supporting_documents=args.supporting_documents,
        ai_interpretation_text=args.ai_interpretation_text,
        based_on_observed_records=args.based_on_observed_records,
        based_on_owner_statements=args.based_on_owner_statements,
        independent_corroboration_status=args.independent_corroboration_status,
    )
    return {
        "interpretation_id": interp.interpretation_id,
        "owner_review_status": interp.owner_review_status,
        "independent_corroboration_status": interp.independent_corroboration_status,
    }


def _generate_verified_evidence_dossier(
    ctx: VerificationToolContext, args: GenerateVerifiedEvidenceDossierInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    generator = DossierGeneratorService(ctx.db)
    dossier = generator.generate_and_persist(
        verification_id=ctx.verification_id,
        graph_version=args.graph_version,
        intake=ctx.intake,
    )
    return {
        "dossier_id": dossier.dossier_id,
        "dossier_version": dossier.dossier_version,
        "graph_version": dossier.graph_version,
        "disclosure_included": dossier.disclosure_included,
        "generated_at": dossier.generated_at.isoformat(),
    }


def register_persistence_tools(registry: VerificationToolRegistry) -> None:
    """Register Tools 17-24: Structured Investigation Persistence & Dossier Tools."""
    registry.register(
        VerificationToolSpec(
            name="create_investigation_task",
            description="Persist a new investigation task with explicit objective, reason, priority, dependencies, and graph version.",
            permission=ToolPermission.HANDOFF,
            input_model=CreateInvestigationTaskInput,
            handler=_create_investigation_task,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="update_investigation_status",
            description="Persist progress and outcome of an investigation task.",
            permission=ToolPermission.HANDOFF,
            input_model=UpdateInvestigationStatusInput,
            handler=_update_investigation_status,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="record_investigation_finding",
            description=(
                "Record a structured verification finding with required valid supporting_evidence_references "
                "(existing graph node_id/relationship_id values), claim_references, evidence strength, "
                "validity, consistency, integrity assessments, and limitations."
            ),
            permission=ToolPermission.HANDOFF,
            input_model=RecordInvestigationFindingInput,
            handler=_record_investigation_finding,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="record_investigation_decision",
            description="Persist a significant investigation decision (CONTINUE, STOP_QUALIFIED, CHALLENGE_EVIDENCE_AGENT, REQUEST_OWNER_INPUT, ESCALATE_REVIEW).",
            permission=ToolPermission.HANDOFF,
            input_model=RecordInvestigationDecisionInput,
            handler=_record_investigation_decision,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="create_cross_investigation_conflict",
            description="Record an explicit disagreement between two investigation threads while preserving original findings.",
            permission=ToolPermission.HANDOFF,
            input_model=CreateCrossInvestigationConflictInput,
            handler=_create_cross_investigation_conflict,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="update_conflict_resolution",
            description="Record the resolution or unresolved status of an existing cross-investigation conflict.",
            permission=ToolPermission.HANDOFF,
            input_model=UpdateConflictResolutionInput,
            handler=_update_conflict_resolution,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="record_owner_interpretation",
            description="Persist a business-context financial interpretation and its owner review/approval lifecycle.",
            permission=ToolPermission.HANDOFF,
            input_model=RecordOwnerInterpretationInput,
            handler=_record_owner_interpretation,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="generate_verified_evidence_dossier",
            description="Generate the final 8-section versioned Verified Financial Evidence Dossier from persisted records.",
            permission=ToolPermission.HANDOFF,
            input_model=GenerateVerifiedEvidenceDossierInput,
            handler=_generate_verified_evidence_dossier,
        )
    )
