"""Scoped Intake Agent tools for progressive profile, documents, clarifications, and status."""

from typing import Any, Literal
from pydantic import BaseModel, Field

from agents.intake.tools.registry import IntakeToolContext, IntakeToolRegistry, IntakeToolSpec


class EmptyInput(BaseModel):
    pass


class UpdateProfileFactInput(BaseModel):
    domain: str = Field(..., description="One of the 13 profile domains.")
    field_path: str = Field(..., description="Dot-separated field path, e.g. 'business_identity.trade_name'.")
    value: Any = Field(..., description="Extracted value.")
    availability_status: Literal[
        "KNOWN", "UNKNOWN", "NOT_APPLICABLE", "NOT_YET_COLLECTED", "CONFLICTING_INFORMATION"
    ] = "KNOWN"
    extraction_confidence: float | None = Field(default=0.9, ge=0.0, le=1.0)
    owner_confirmation_status: Literal["CONFIRMED", "UNCONFIRMED", "CORRECTED", "DISPUTED"] = "CONFIRMED"


class CorrectProfileFactInput(BaseModel):
    fact_id: str = Field(..., description="Existing fact_id to supersede with owner correction.")
    new_value: Any = Field(..., description="Corrected value.")
    reason: str = Field(default="Owner correction")


class RequestDocumentInput(BaseModel):
    document_category: Literal[
        "INVOICE", "HANDWRITTEN_BILL", "BANK_STATEMENT", "IDENTITY", "BUSINESS_LICENCE", "MACHINERY_PHOTO", "OTHER"
    ]
    reason: str = Field(..., description="Why this document helps the application.")
    optional: bool = Field(default=True, description="Whether the owner can proceed without uploading immediately.")


class PresentClarificationInput(BaseModel):
    clarification_id: str


class SubmitOwnerResponseInput(BaseModel):
    clarification_id: str
    owner_response: str
    attachment_refs: list[str] = Field(default_factory=list)


class RetrieveDossierStatusInput(BaseModel):
    explain: bool = Field(default=False)


def _retrieve_business_profile(ctx: IntakeToolContext, _args: EmptyInput) -> dict[str, Any]:
    facts = ctx.profile_service.get_current_facts(session_id=ctx.session_id, business_id=ctx.business_id)
    completeness = ctx.profile_service.get_completeness_summary(
        session_id=ctx.session_id, business_id=ctx.business_id
    )
    return {
        "facts": [
            {
                "fact_id": f.fact_id,
                "domain": f.domain,
                "field_path": f.field_path,
                "value": f.value_json,
                "availability_status": f.availability_status,
                "source_type": f.source_type,
                "independent_verification_status": f.independent_verification_status,
            }
            for f in facts
        ],
        "completeness": completeness,
    }


def _update_profile_fact(ctx: IntakeToolContext, args: UpdateProfileFactInput) -> dict[str, Any]:
    fact = ctx.profile_service.upsert_fact(
        session_id=ctx.session_id,
        business_id=ctx.business_id,
        domain=args.domain,
        field_path=args.field_path,
        value=args.value,
        source_type="OWNER_DECLARED",
        source_ref_id=ctx.turn_id,
        extraction_method="CONVERSATION_LLM",
        extraction_confidence=args.extraction_confidence,
        availability_status=args.availability_status,
        owner_confirmation_status=args.owner_confirmation_status,
    )
    ctx.updated_fact_ids.append(fact.fact_id)
    return {
        "fact_id": fact.fact_id,
        "field_path": fact.field_path,
        "availability_status": fact.availability_status,
        "supersedes_fact_id": fact.supersedes_fact_id,
        "conflict_note": fact.conflict_note,
    }


def _correct_profile_fact(ctx: IntakeToolContext, args: CorrectProfileFactInput) -> dict[str, Any]:
    fact = ctx.profile_service.correct_fact(
        session_id=ctx.session_id,
        business_id=ctx.business_id,
        fact_id=args.fact_id,
        new_value=args.new_value,
        source_ref_id=ctx.turn_id,
        reason=args.reason,
    )
    ctx.updated_fact_ids.append(fact.fact_id)
    return {
        "fact_id": fact.fact_id,
        "field_path": fact.field_path,
        "supersedes_fact_id": fact.supersedes_fact_id,
        "status": "CORRECTED",
    }


def _request_document(ctx: IntakeToolContext, args: RequestDocumentInput) -> dict[str, Any]:
    req = {
        "document_category": args.document_category,
        "reason": args.reason,
        "optional": args.optional,
    }
    ctx.requested_documents.append(req)
    return {"queued_document_request": req}


def _get_pending_clarifications(ctx: IntakeToolContext, _args: EmptyInput) -> dict[str, Any]:
    rows = ctx.clarification_handler.list_pending_for_business(
        business_id=ctx.business_id, workflow_id=ctx.workflow_id
    )
    return {
        "pending_clarifications": [
            {
                "clarification_id": c.clarification_id,
                "requesting_agent": c.requested_by_agent,
                "original_question": c.question_for_business_owner,
                "why_it_matters": c.why_it_matters or c.ambiguity_description,
                "priority": c.priority,
                "status": c.status,
            }
            for c in rows
        ]
    }


def _present_clarification(ctx: IntakeToolContext, args: PresentClarificationInput) -> dict[str, Any]:
    rec = ctx.clarification_handler.mark_presented(
        clarification_id=args.clarification_id,
        business_id=ctx.business_id,
        session_id=ctx.session_id,
    )
    return {"clarification_id": rec.clarification_id, "status": rec.status}


def _submit_owner_response(ctx: IntakeToolContext, args: SubmitOwnerResponseInput) -> dict[str, Any]:
    return ctx.clarification_handler.submit_owner_response(
        clarification_id=args.clarification_id,
        business_id=ctx.business_id,
        session_id=ctx.session_id,
        owner_response=args.owner_response,
        responder_identity=ctx.responder_identity,
        language_code=ctx.preferred_language,
        transcript_text=ctx.turn_id if ctx.input_modality == "VOICE" else None,
        attachment_refs=args.attachment_refs,
        input_modality=ctx.input_modality,
    )


def _retrieve_agent_status(ctx: IntakeToolContext, _args: EmptyInput) -> dict[str, Any]:
    return ctx.orchestrator_bridge.get_internal_agent_statuses(
        business_id=ctx.business_id, workflow_id=ctx.workflow_id
    )


def _retrieve_dossier_status(ctx: IntakeToolContext, args: RetrieveDossierStatusInput) -> dict[str, Any]:
    return ctx.event_handler.get_dossier_for_owner(
        business_id=ctx.business_id, workflow_id=ctx.workflow_id, explain=args.explain
    )


def build_intake_tool_registry() -> IntakeToolRegistry:
    """Create and populate the Intake Agent ToolRegistry."""
    reg = IntakeToolRegistry()
    reg.register(
        IntakeToolSpec(
            name="retrieve_business_profile",
            description="Retrieve current progressive business profile facts and missing domains.",
            input_model=EmptyInput,
            handler=_retrieve_business_profile,
        )
    )
    reg.register(
        IntakeToolSpec(
            name="update_profile_fact",
            description="Record or update a structured business profile fact with provenance.",
            input_model=UpdateProfileFactInput,
            handler=_update_profile_fact,
        )
    )
    reg.register(
        IntakeToolSpec(
            name="correct_profile_fact",
            description="Record an explicit owner correction superseding a prior fact_id.",
            input_model=CorrectProfileFactInput,
            handler=_correct_profile_fact,
        )
    )
    reg.register(
        IntakeToolSpec(
            name="request_document",
            description="Guide the owner to upload a supporting document (camera/gallery/PDF).",
            input_model=RequestDocumentInput,
            handler=_request_document,
        )
    )
    reg.register(
        IntakeToolSpec(
            name="get_pending_clarifications",
            description="Retrieve pending clarification requests from Evidence, Bravest, or Case Agent.",
            input_model=EmptyInput,
            handler=_get_pending_clarifications,
        )
    )
    reg.register(
        IntakeToolSpec(
            name="present_clarification",
            description="Mark a pending clarification as presented to the owner.",
            input_model=PresentClarificationInput,
            handler=_present_clarification,
        )
    )
    reg.register(
        IntakeToolSpec(
            name="submit_owner_response",
            description="Submit the owner's actual answer to a pending clarification back through the orchestrator.",
            input_model=SubmitOwnerResponseInput,
            handler=_submit_owner_response,
        )
    )
    reg.register(
        IntakeToolSpec(
            name="retrieve_agent_status",
            description="Check internal Evidence, Verification, and Case Agent statuses.",
            input_model=EmptyInput,
            handler=_retrieve_agent_status,
        )
    )
    reg.register(
        IntakeToolSpec(
            name="retrieve_dossier_status",
            description="Retrieve Case Agent dossier availability and approved summary.",
            input_model=RetrieveDossierStatusInput,
            handler=_retrieve_dossier_status,
        )
    )
    return reg
