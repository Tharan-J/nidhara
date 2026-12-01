"""Tools 11-13: Evidence Agent Cross-Examination Tools for Verification Agent."""

from typing import Any
from pydantic import BaseModel, Field

from agents.verification.tools.registry import (
    VerificationToolContext,
    VerificationToolRegistry,
    VerificationToolSpec,
)
from agents.evidence.tools.registry import ToolPermission
from app.core.exceptions import BusinessScopeViolationError, ToolExecutionError


class QuestionEvidenceAgentInput(BaseModel):
    business_id: str
    graph_version: str
    target_ids: list[str] = Field(..., min_length=1)
    investigation_question: str = Field(..., min_length=1)
    reason_for_question: str = Field(..., min_length=1)
    required_supporting_evidence: str = Field(..., min_length=1)
    related_finding_ids: list[str] = Field(default_factory=list)


class RequestEvidenceReassessmentInput(BaseModel):
    business_id: str
    graph_version: str
    reassessment_type: str = Field(
        ...,
        description="E.g., recheck_transaction_classification, reconstruct_payment_order_link, examine_alternative_counterparties, reassess_duplicate_mapping, reexamine_source_provenance, correct_unsupported_relationship.",
    )
    target_ids: list[str] = Field(..., min_length=1)
    investigation_question: str = Field(..., min_length=1)
    reason_for_reassessment: str = Field(..., min_length=1)
    required_supporting_evidence: str = Field(..., min_length=1)
    related_finding_ids: list[str] = Field(default_factory=list)


class GetAgentResponseInput(BaseModel):
    business_id: str
    message_id: str = Field(..., min_length=1)


def _assert_business(ctx: VerificationToolContext, business_id: str) -> None:
    if business_id != ctx.business_id:
        raise BusinessScopeViolationError(
            f"Requested business_id '{business_id}' does not match active business '{ctx.business_id}'."
        )


def _question_evidence_agent(
    ctx: VerificationToolContext, args: QuestionEvidenceAgentInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    if ctx.orchestrator is None:
        raise ToolExecutionError("VerificationOrchestratorService is not configured in context.")

    res = ctx.orchestrator.submit_evidence_question(
        verification_id=ctx.verification_id,
        workflow_id=ctx.workflow_id,
        business_id=ctx.business_id,
        graph_version=args.graph_version,
        target_ids=args.target_ids,
        question_text=args.investigation_question,
        reason_text=args.reason_for_question,
        required_evidence_text=args.required_supporting_evidence,
        related_finding_ids=args.related_finding_ids,
    )
    ctx.evidence_challenge_requested = True
    ctx.pending_evidence_message_id = res["message_id"]
    return res


def _request_evidence_reassessment(
    ctx: VerificationToolContext, args: RequestEvidenceReassessmentInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    if ctx.orchestrator is None:
        raise ToolExecutionError("VerificationOrchestratorService is not configured in context.")

    res = ctx.orchestrator.submit_evidence_reassessment(
        verification_id=ctx.verification_id,
        workflow_id=ctx.workflow_id,
        business_id=ctx.business_id,
        graph_version=args.graph_version,
        reassessment_type=args.reassessment_type,
        target_ids=args.target_ids,
        question_text=args.investigation_question,
        reason_text=args.reason_for_reassessment,
        required_evidence_text=args.required_supporting_evidence,
        related_finding_ids=args.related_finding_ids,
    )
    ctx.evidence_challenge_requested = True
    ctx.pending_evidence_message_id = res["message_id"]
    return res


def _get_agent_response(
    ctx: VerificationToolContext, args: GetAgentResponseInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    msg = ctx.audit_service.get_agent_message(
        message_id=args.message_id, business_id=ctx.business_id
    )
    return {
        "message_id": msg.message_id,
        "message_type": msg.message_type,
        "status": msg.status,
        "original_question": msg.question_text,
        "evidence_agent_response": msg.response_text,
        "supporting_evidence_refs": [
            s for s in msg.supporting_evidence_refs_csv.split(",") if s
        ],
        "assumptions": msg.assumptions_text,
        "limitations": msg.limitations_text,
        "reassessment_outcome": msg.reassessment_outcome,
        "new_graph_version": msg.resulting_graph_version,
        "responded_at": msg.responded_at.isoformat() if msg.responded_at else None,
    }


def register_evidence_comm_tools(registry: VerificationToolRegistry) -> None:
    """Register Tools 11-13: Evidence Agent Cross-Examination Tools."""
    registry.register(
        VerificationToolSpec(
            name="question_evidence_agent",
            description="Challenge or question the Evidence Agent on a claim, relationship, or graph construction via the Orchestrator.",
            permission=ToolPermission.HANDOFF,
            input_model=QuestionEvidenceAgentInput,
            handler=_question_evidence_agent,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="request_evidence_reassessment",
            description="Request targeted re-examination or authorized graph reconstruction from the Evidence Agent (creates a new graph version if corrected).",
            permission=ToolPermission.HANDOFF,
            input_model=RequestEvidenceReassessmentInput,
            handler=_request_evidence_reassessment,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="get_agent_response",
            description="Retrieve the Evidence Agent's actual structured response to a previous cross-examination or reassessment request.",
            permission=ToolPermission.READ,
            input_model=GetAgentResponseInput,
            handler=_get_agent_response,
        )
    )
