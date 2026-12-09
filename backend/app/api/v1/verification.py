"""FastAPI v1 endpoints for Nidhara's Verification Agent."""

from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from agents.verification.runtime import VerificationAgentRuntime
from app.core.auth import RequestIdentity, authorize_business_access, get_request_identity, require_internal_or_admin
from app.core.exceptions import (
    ConfigurationError,
    LLMProviderError,
    OrchestratorHandoffError,
    VerificationWorkflowError,
)
from app.db.models import (
    AgentMessageRecord,
    ClarificationRequestRecord,
    CrossInvestigationConflictRecord,
    DossierVersionRecord,
    InvestigationDecisionRecord,
    InvestigationFindingRecord,
    InvestigationTaskRecord,
    VerificationRunRecord,
)
from app.db.session import SessionLocal, get_db
from app.graph.client import Neo4jClient
from app.llm.usage_tracker import LLMUsageTracker
from app.orchestrator.verification_orchestrator import get_pending_clarification_ids
from app.schemas.verification import (
    OwnerInterpretationApprovalRequest,
    StartVerificationRequest,
    SupplyOwnerClarificationRequest,
    VerificationRunResponse,
    VerifiedEvidenceDossierResponse,
)

router = APIRouter(prefix="/verification", tags=["verification"])


def get_neo4j_client(request: Request) -> Neo4jClient:
    return request.app.state.neo4j_client


def _build_verification_response(
    db: Session, run: VerificationRunRecord
) -> VerificationRunResponse:
    tasks = db.scalars(
        select(InvestigationTaskRecord).where(
            InvestigationTaskRecord.verification_id == run.verification_id
        )
    ).all()
    findings = db.scalars(
        select(InvestigationFindingRecord).where(
            InvestigationFindingRecord.verification_id == run.verification_id
        )
    ).all()
    conflicts = db.scalars(
        select(CrossInvestigationConflictRecord).where(
            CrossInvestigationConflictRecord.verification_id == run.verification_id
        )
    ).all()
    decisions = db.scalars(
        select(InvestigationDecisionRecord).where(
            InvestigationDecisionRecord.verification_id == run.verification_id
        )
    ).all()
    messages = db.scalars(
        select(AgentMessageRecord).where(
            AgentMessageRecord.verification_id == run.verification_id
        )
    ).all()
    usage = LLMUsageTracker(db).get_workflow_totals(run.workflow_id, agent_name="verification_agent")

    pending_clar_ids = get_pending_clarification_ids(
        db,
        verification_id=run.verification_id,
        workflow_id=run.workflow_id,
    )
    primary_clar_id = run.pending_clarification_id or (pending_clar_ids[0] if pending_clar_ids else None)

    return VerificationRunResponse(
        verification_id=run.verification_id,
        workflow_id=run.workflow_id,
        business_id=run.business_id,
        graph_version=run.graph_version,
        status=run.status,
        iterations=run.iterations,
        tool_calls_count=run.tool_calls_count,
        pending_clarification_id=primary_clar_id,
        pending_clarification_ids=pending_clar_ids,
        dossier_version=run.active_dossier_version,
        error_message=run.error_message,
        tasks_count=len(tasks),
        findings_count=len(findings),
        conflicts_count=len(conflicts),
        decisions_count=len(decisions),
        agent_messages_count=len(messages),
        token_usage=usage,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


@router.post(
    "/runs",
    response_model=VerificationRunResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_verification_run(
    payload: StartVerificationRequest,
    db: Session = Depends(get_db),
    neo4j_client: Neo4jClient = Depends(get_neo4j_client),
    identity: RequestIdentity = Depends(get_request_identity),
) -> VerificationRunResponse:
    """Start a Verification Agent verification investigation for a submitted Evidence VerificationPackage."""
    require_internal_or_admin(identity, action="verification:start_run")
    runtime = VerificationAgentRuntime(db=db, neo4j_client=neo4j_client)
    try:
        run = runtime.start(
            workflow_id=payload.workflow_id,
            graph_version=payload.graph_version,
            session_factory=SessionLocal,
        )
        return _build_verification_response(db, run)
    except VerificationWorkflowError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except LLMProviderError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.get("/runs/{verification_id}", response_model=VerificationRunResponse)
def get_verification_run(
    verification_id: str,
    db: Session = Depends(get_db),
    identity: RequestIdentity = Depends(get_request_identity),
) -> VerificationRunResponse:
    """Retrieve Verification Agent verification run status and structured counts."""
    run = db.scalar(
        select(VerificationRunRecord).where(
            VerificationRunRecord.verification_id == verification_id
        )
    )
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Verification '{verification_id}' not found.",
        )
    authorize_business_access(run.business_id, identity)
    return _build_verification_response(db, run)


@router.post(
    "/runs/{verification_id}/clarifications/{clarification_id}/resume",
    response_model=VerificationRunResponse,
)
def resume_verification_with_clarification(
    verification_id: str,
    clarification_id: str,
    payload: SupplyOwnerClarificationRequest,
    db: Session = Depends(get_db),
    neo4j_client: Neo4jClient = Depends(get_neo4j_client),
    identity: RequestIdentity = Depends(get_request_identity),
) -> VerificationRunResponse:
    """Resume Verification Agent after Orchestrator/Intake supplies an actual owner clarification."""
    require_internal_or_admin(identity, action="verification:resume_with_clarification")
    run_row = db.scalar(
        select(VerificationRunRecord).where(VerificationRunRecord.verification_id == verification_id)
    )
    if run_row is not None:
        authorize_business_access(run_row.business_id, identity)
    runtime = VerificationAgentRuntime(db=db, neo4j_client=neo4j_client)
    try:
        run = runtime.resume_with_clarification(
            verification_id=verification_id,
            clarification_id=clarification_id,
            owner_response=payload.owner_response,
            responder_identity=payload.responder_identity,
            disposition=payload.disposition,
            attachment_refs=payload.attachment_refs,
            responded_at=payload.responded_at,
            provenance=payload.provenance,
        )
        return _build_verification_response(db, run)
    except OrchestratorHandoffError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/runs/{verification_id}/interpretations/{interpretation_id}/approval")
def approve_owner_interpretation(
    verification_id: str,
    interpretation_id: str,
    payload: OwnerInterpretationApprovalRequest,
    db: Session = Depends(get_db),
    neo4j_client: Neo4jClient = Depends(get_neo4j_client),
    identity: RequestIdentity = Depends(get_request_identity),
) -> dict[str, Any]:
    """Record explicit business-owner approval or correction for a financial interpretation."""
    require_internal_or_admin(identity, action="verification:approve_owner_interpretation")
    run_row = db.scalar(
        select(VerificationRunRecord).where(VerificationRunRecord.verification_id == verification_id)
    )
    if run_row is not None:
        authorize_business_access(run_row.business_id, identity)
    runtime = VerificationAgentRuntime(db=db, neo4j_client=neo4j_client)
    try:
        approval, dossier_version = runtime.record_owner_interpretation_approval(
            verification_id=verification_id,
            interpretation_id=interpretation_id,
            owner_identity=payload.owner_identity,
            approval_status=payload.approval_status,
            owner_notes=payload.owner_notes,
            owner_correction_text=payload.owner_correction_text,
            approved_at=payload.approved_at,
        )
        return {
            "approval_id": approval.approval_id,
            "interpretation_id": approval.interpretation_id,
            "approval_status": approval.approval_status,
            "new_dossier_version": dossier_version,
            "note": "Owner approval confirms owner acceptance; it does not constitute independent verification.",
        }
    except VerificationWorkflowError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/runs/{verification_id}/dossier",
    response_model=VerifiedEvidenceDossierResponse,
)
def get_verification_dossier(
    verification_id: str,
    db: Session = Depends(get_db),
    identity: RequestIdentity = Depends(get_request_identity),
) -> VerifiedEvidenceDossierResponse:
    """Retrieve the latest 8-section Verified Financial Evidence Dossier."""
    run_row = db.scalar(
        select(VerificationRunRecord).where(VerificationRunRecord.verification_id == verification_id)
    )
    if run_row is not None:
        authorize_business_access(run_row.business_id, identity)
    dossier = db.scalar(
        select(DossierVersionRecord)
        .where(DossierVersionRecord.verification_id == verification_id)
        .order_by(desc(DossierVersionRecord.id))
    )
    if dossier is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No dossier generated yet for verification '{verification_id}'.",
        )
    return VerifiedEvidenceDossierResponse(
        dossier_id=dossier.dossier_id,
        verification_id=dossier.verification_id,
        business_id=dossier.business_id,
        workflow_id=dossier.workflow_id,
        dossier_version=dossier.dossier_version,
        graph_version=dossier.graph_version,
        section_1_business_financial_overview=dossier.section_1_business_financial_overview,
        section_2_verified_evidence=dossier.section_2_verified_evidence,
        section_3_qualified_evidence=dossier.section_3_qualified_evidence,
        section_4_business_context_interpretation=dossier.section_4_business_context_interpretation,
        section_5_discrepancies_and_integrity=dossier.section_5_discrepancies_and_integrity,
        section_6_evidence_gaps_and_limitations=dossier.section_6_evidence_gaps_and_limitations,
        section_7_recommendations=dossier.section_7_recommendations,
        section_8_audit_traceability=dossier.section_8_audit_traceability,
        disclosure_included=dossier.disclosure_included,
        generated_at=dossier.generated_at,
    )


@router.get("/runs/{verification_id}/clarifications")
def list_verification_clarifications(
    verification_id: str,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List clarification requests scoped to this verification run and business."""
    run = db.scalar(
        select(VerificationRunRecord).where(
            VerificationRunRecord.verification_id == verification_id
        )
    )
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Verification '{verification_id}' not found.",
        )
    rows = db.scalars(
        select(ClarificationRequestRecord)
        .where(
            ClarificationRequestRecord.workflow_id == run.workflow_id,
            ClarificationRequestRecord.business_id == run.business_id,
            or_(
                ClarificationRequestRecord.verification_id == verification_id,
                ClarificationRequestRecord.verification_id.is_(None),
            ),
        )
        .order_by(ClarificationRequestRecord.id)
    ).all()
    return {
        "verification_id": verification_id,
        "business_id": run.business_id,
        "clarifications": [
            {
                "clarification_id": c.clarification_id,
                "status": c.status,
                "requested_by_agent": c.requested_by_agent,
                "task_id": c.task_id,
                "thread_id": c.thread_id,
                "affected_record_ids": c.affected_record_ids_json,
                "question_for_business_owner": c.question_for_business_owner,
                "responded_at": c.responded_at.isoformat() if c.responded_at else None,
            }
            for c in rows
        ],
    }


@router.get("/runs/{verification_id}/audit-trail")
def get_verification_audit_trail(
    verification_id: str,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Retrieve structured relational audit records for a verification run."""
    run = db.scalar(
        select(VerificationRunRecord).where(
            VerificationRunRecord.verification_id == verification_id
        )
    )
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Verification '{verification_id}' not found.",
        )

    tasks = db.scalars(
        select(InvestigationTaskRecord)
        .where(InvestigationTaskRecord.verification_id == verification_id)
        .order_by(InvestigationTaskRecord.id)
    ).all()
    findings = db.scalars(
        select(InvestigationFindingRecord)
        .where(InvestigationFindingRecord.verification_id == verification_id)
        .order_by(InvestigationFindingRecord.id)
    ).all()
    conflicts = db.scalars(
        select(CrossInvestigationConflictRecord)
        .where(CrossInvestigationConflictRecord.verification_id == verification_id)
        .order_by(CrossInvestigationConflictRecord.id)
    ).all()
    decisions = db.scalars(
        select(InvestigationDecisionRecord)
        .where(InvestigationDecisionRecord.verification_id == verification_id)
        .order_by(InvestigationDecisionRecord.id)
    ).all()
    messages = db.scalars(
        select(AgentMessageRecord)
        .where(AgentMessageRecord.verification_id == verification_id)
        .order_by(AgentMessageRecord.id)
    ).all()

    return {
        "verification_id": verification_id,
        "business_id": run.business_id,
        "graph_version": run.graph_version,
        "tasks": [
            {"task_id": t.task_id, "thread_type": t.thread_type, "status": t.status, "objective": t.objective}
            for t in tasks
        ],
        "findings": [
            {
                "finding_id": f.finding_id,
                "task_id": f.task_id,
                "thread_id": f.thread_id,
                "status": f.finding_status,
                "evidence_strength": f.evidence_strength,
                "integrity_assessment": f.integrity_assessment,
                "reasoning_summary": f.reasoning_summary,
            }
            for f in findings
        ],
        "conflicts": [
            {
                "conflict_id": c.conflict_id,
                "conflict_type": c.conflict_type,
                "resolution_status": c.resolution_status,
                "description": c.description,
            }
            for c in conflicts
        ],
        "decisions": [
            {
                "decision_id": d.decision_id,
                "decision_type": d.decision_type,
                "resulting_action": d.resulting_action,
                "rationale": d.rationale,
            }
            for d in decisions
        ],
        "agent_messages": [
            {
                "message_id": m.message_id,
                "message_type": m.message_type,
                "status": m.status,
                "question_text": m.question_text,
                "response_text": m.response_text,
            }
            for m in messages
        ],
    }
