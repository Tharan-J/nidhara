"""Tools 14-16: Intake Agent Owner Clarification Tools for Verification Agent."""

from typing import Any
from pydantic import BaseModel, Field
from sqlalchemy import desc, select

from agents.verification.tools.registry import (
    VerificationToolContext,
    VerificationToolRegistry,
    VerificationToolSpec,
)
from agents.evidence.tools.registry import ToolPermission
from app.core.exceptions import BusinessScopeViolationError, ToolExecutionError
from app.db.models import ClarificationRequestRecord, OwnerResponseRecord


class CreateOwnerClarificationInput(BaseModel):
    business_id: str
    graph_version: str
    related_claim_and_transaction_ids: list[str] = Field(..., min_length=1)
    specific_question: str = Field(..., min_length=1)
    why_information_matters: str = Field(..., min_length=1)
    available_alternative_documents: list[str] = Field(default_factory=list)
    priority: str = Field(default="MEDIUM")
    materiality: str = Field(default="MEDIUM")


class GetClarificationStatusInput(BaseModel):
    business_id: str
    clarification_id: str = Field(..., min_length=1)


class GetOwnerResponseInput(BaseModel):
    business_id: str
    clarification_id: str = Field(..., min_length=1)


def _assert_business(ctx: VerificationToolContext, business_id: str) -> None:
    if business_id != ctx.business_id:
        raise BusinessScopeViolationError(
            f"Requested business_id '{business_id}' does not match active business '{ctx.business_id}'."
        )


def _create_owner_clarification(
    ctx: VerificationToolContext, args: CreateOwnerClarificationInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    if ctx.orchestrator is None:
        raise ToolExecutionError("VerificationOrchestratorService is not configured in context.")

    res = ctx.orchestrator.submit_verification_clarification(
        verification_id=ctx.verification_id,
        workflow_id=ctx.workflow_id,
        business_id=ctx.business_id,
        graph_version=args.graph_version,
        affected_record_ids=args.related_claim_and_transaction_ids,
        question_for_business_owner=args.specific_question,
        why_it_matters=args.why_information_matters,
        alternative_documents=args.available_alternative_documents,
        priority=args.priority,
        materiality=args.materiality,
        task_id=ctx.task_id,
        thread_id=ctx.thread_id,
        graph_reader=ctx.graph_reader,
    )
    if res.get("status") == "PENDING":
        ctx.clarification_requested = True
        ctx.pending_clarification_id = res["clarification_id"]
    return res


def _get_clarification_status(
    ctx: VerificationToolContext, args: GetClarificationStatusInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    rec = ctx.db.scalar(
        select(ClarificationRequestRecord).where(
            ClarificationRequestRecord.clarification_id == args.clarification_id
        )
    )
    if rec is None:
        raise ToolExecutionError(f"Clarification '{args.clarification_id}' not found.")
    if rec.business_id != ctx.business_id:
        raise BusinessScopeViolationError("Cross-business clarification access forbidden.")

    return {
        "clarification_id": rec.clarification_id,
        "status": rec.status,
        "requested_by_agent": rec.requested_by_agent,
        "graph_version": rec.graph_version,
        "priority": rec.priority,
        "materiality": rec.materiality,
        "created_at": rec.created_at.isoformat(),
        "responded_at": rec.responded_at.isoformat() if rec.responded_at else None,
    }


def _get_owner_response(
    ctx: VerificationToolContext, args: GetOwnerResponseInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    clar = ctx.db.scalar(
        select(ClarificationRequestRecord).where(
            ClarificationRequestRecord.clarification_id == args.clarification_id
        )
    )
    if clar is None:
        raise ToolExecutionError(f"Clarification '{args.clarification_id}' not found.")
    if clar.business_id != ctx.business_id:
        raise BusinessScopeViolationError("Cross-business clarification access forbidden.")

    structured = ctx.db.scalar(
        select(OwnerResponseRecord)
        .where(OwnerResponseRecord.clarification_id == args.clarification_id)
        .order_by(desc(OwnerResponseRecord.id))
    )
    if structured is not None:
        if structured.disposition == "OWNER_UNAVAILABLE":
            ind_note = (
                "Owner responded with OWNER_UNAVAILABLE (T4 / OWNER_STATEMENT): unable to recall or provide records. "
                "Independent corroboration is NONE; the underlying claim remains UNSUPPORTED/UNRESOLVED. "
                "Preserve the literal owner response and do not ask the same question again without new evidence."
            )
            extra = {
                "independent_corroboration": "NONE",
                "underlying_support_status": "UNSUPPORTED",
            }
        else:
            ind_note = (
                "Owner statements are T4 / OWNER_STATEMENT and do not constitute independent verification."
            )
            extra = {}
        unanswered = (clar.provenance_json or {}).get("unanswered_claims") or []
        answered = (clar.provenance_json or {}).get("answered_claims") or []
        if unanswered:
            extra["answered_claims"] = answered
            extra["unanswered_claims"] = unanswered
            ind_note = (
                f"{ind_note} Partial response: claims {unanswered} were NOT addressed in the owner's reply "
                "and must remain UNRESOLVED unless independently corroborated."
            )
        return {
            "clarification_id": clar.clarification_id,
            "status": clar.status,
            "original_owner_statement": structured.original_statement,
            "normalized_response": structured.normalized_response,
            "user_identity": structured.responder_identity,
            "timestamp": structured.responded_at.isoformat(),
            "attachment_references": [
                a for a in structured.attachment_refs_csv.split(",") if a
            ],
            "related_claims": [c for c in structured.related_claim_ids_csv.split(",") if c],
            "disposition": structured.disposition,
            "provenance_classification": structured.provenance_classification,
            "independent_verification_note": ind_note,
            **extra,
        }

    if clar.status in {"PENDING", "DELIVERED"}:
        return {
            "clarification_id": clar.clarification_id,
            "status": clar.status,
            "original_owner_statement": None,
            "normalized_response": None,
            "user_identity": None,
            "timestamp": None,
            "attachment_references": [],
            "related_claims": clar.affected_record_ids_json,
            "disposition": clar.status,
            "provenance_classification": None,
            "independent_verification_note": (
                f"Clarification is {clar.status}; no owner response has been received. "
                "Do not treat as an owner statement or evidence."
            ),
        }

    if clar.status == "EXPIRED_OR_CANCELLED":
        return {
            "clarification_id": clar.clarification_id,
            "status": clar.status,
            "original_owner_statement": None,
            "normalized_response": None,
            "user_identity": None,
            "timestamp": None,
            "attachment_references": [],
            "related_claims": clar.affected_record_ids_json,
            "disposition": clar.status,
            "provenance_classification": None,
            "independent_corroboration": "NONE",
            "underlying_support_status": "UNSUPPORTED",
            "independent_verification_note": (
                "Clarification EXPIRED_OR_CANCELLED without an owner response. "
                "Do not fabricate an OWNER_STATEMENT; the underlying claim remains UNSUPPORTED/UNRESOLVED."
            ),
        }

    if clar.status == "OWNER_UNAVAILABLE":
        return {
            "clarification_id": clar.clarification_id,
            "status": clar.status,
            "original_owner_statement": clar.owner_response,
            "normalized_response": clar.owner_response,
            "user_identity": clar.provenance_json.get("responder_identity"),
            "timestamp": clar.responded_at.isoformat() if clar.responded_at else None,
            "attachment_references": [],
            "related_claims": clar.affected_record_ids_json,
            "disposition": clar.status,
            "provenance_classification": "OWNER_STATEMENT",
            "independent_corroboration": "NONE",
            "underlying_support_status": "UNSUPPORTED",
            "independent_verification_note": (
                "Owner responded with OWNER_UNAVAILABLE (T4 / OWNER_STATEMENT): unable to recall or provide records. "
                "Independent corroboration is NONE; the underlying claim remains UNSUPPORTED/UNRESOLVED. "
                "Preserve the literal owner response and do not ask the same question again without new evidence."
            ),
        }

    return {
        "clarification_id": clar.clarification_id,
        "status": clar.status,
        "original_owner_statement": clar.owner_response,
        "normalized_response": clar.owner_response,
        "user_identity": clar.provenance_json.get("responder_identity"),
        "timestamp": clar.responded_at.isoformat() if clar.responded_at else None,
        "attachment_references": [],
        "related_claims": clar.affected_record_ids_json,
        "disposition": clar.status,
        "provenance_classification": "OWNER_STATEMENT",
        "independent_verification_note": (
            "Owner statements are T4 / OWNER_STATEMENT and do not constitute independent verification."
        ),
    }


def register_intake_comm_tools(registry: VerificationToolRegistry) -> None:
    """Register Tools 14-16: Intake Agent Owner Clarification Tools."""
    registry.register(
        VerificationToolSpec(
            name="create_owner_clarification",
            description="Submit a structured owner clarification request through the Orchestrator to the Intake Agent.",
            permission=ToolPermission.HANDOFF,
            input_model=CreateOwnerClarificationInput,
            handler=_create_owner_clarification,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="get_clarification_status",
            description="Retrieve the actual current status of an owner clarification request.",
            permission=ToolPermission.READ,
            input_model=GetClarificationStatusInput,
            handler=_get_clarification_status,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="get_owner_response",
            description="Retrieve the owner's actual response, attachments, and provenance without upgrading it to independent confirmation.",
            permission=ToolPermission.READ,
            input_model=GetOwnerResponseInput,
            handler=_get_owner_response,
        )
    )
