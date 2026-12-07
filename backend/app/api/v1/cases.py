"""FastAPI v1 endpoints for Nidhara Case Agent assessments, dossiers, and Q&A."""

import uuid
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from agents.case.runtime import CaseAgentRuntime
from app.core.auth import RequestIdentity, authorize_business_access, get_request_identity
from app.core.exceptions import CaseAssessmentError
from app.db.models import (
    CaseAssessmentJobRecord,
    CaseAssessmentRecord,
    CaseAssessmentVersionRecord,
    CaseBravestReassessmentRecord,
    CaseDossierVersionRecord,
    CaseExecutionRecord,
    GraphVersionRecord,
    VerificationRunRecord,
)
from app.db.session import get_db
from app.graph.client import Neo4jClient
from app.graph.read_only import ReadOnlyEvidenceGraphReader
from app.services.lender_report import build_lender_report_model, render_lender_report_pdf
from app.services.lender_report.narrative_generator import NarrativeGenerationError
from app.orchestrator.case_orchestrator import CaseOrchestrator
from app.schemas.appraisal import (
    CaseDossierResponse,
    CaseExecutionResult,
    CaseStatusResponse,
    ReassessCaseRequest,
    StartCaseRequest,
)

router = APIRouter(prefix="/cases", tags=["cases"])


def _get_neo4j_client(request: Request) -> Neo4jClient | None:
    return getattr(request.app.state, "neo4j_client", None)


class CaseQuestionRequest(BaseModel):
    question: str = Field(..., min_length=1)
    version_id: str | None = None


@router.post("", response_model=CaseExecutionResult | CaseStatusResponse, status_code=status.HTTP_201_CREATED)
def start_initial_case_assessment(
    payload: StartCaseRequest,
    db: Session = Depends(get_db),
    neo4j_client: Neo4jClient = Depends(_get_neo4j_client),
    identity: RequestIdentity = Depends(get_request_identity),
) -> CaseExecutionResult | CaseStatusResponse:
    """Create a CaseAssessment and execute Stage 1 synchronously through CaseOrchestrator (or enqueue if async_mode=True)."""
    authorize_business_access(payload.business_id, identity)

    idem_key = payload.idempotency_key or f"init:{payload.business_id}:{payload.workflow_id}:{payload.graph_version}"

    if payload.async_mode:
        existing_job = db.scalar(
            select(CaseAssessmentJobRecord).where(CaseAssessmentJobRecord.idempotency_key == idem_key)
        )
        if existing_job is not None:
            existing_case = db.scalar(
                select(CaseAssessmentRecord).where(CaseAssessmentRecord.case_id == existing_job.case_id)
            )
            if existing_case:
                return _build_case_status(db, existing_case)
    else:
        existing_exec = db.scalar(
            select(CaseExecutionRecord).where(CaseExecutionRecord.idempotency_key == idem_key)
        )
        if existing_exec is not None:
            if existing_exec.overall_status == "RUNNING":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="An initial assessment with this idempotency_key is already running.",
                )
            return CaseOrchestrator(
                db,
                graph_reader=ReadOnlyEvidenceGraphReader(neo4j_client) if neo4j_client else None,  # type: ignore[arg-type]
                neo4j_client=neo4j_client,
            )._build_result(existing_exec)

    gv = db.scalar(
        select(GraphVersionRecord).where(
            GraphVersionRecord.business_id == payload.business_id,
            GraphVersionRecord.graph_version == payload.graph_version,
        )
    )
    if gv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Graph version '{payload.graph_version}' not found for business '{payload.business_id}'.",
        )

    case_id = f"case_{uuid.uuid4().hex[:12]}"
    case = CaseAssessmentRecord(
        case_id=case_id,
        business_id=payload.business_id,
        workflow_id=payload.workflow_id,
        loan_purpose=payload.loan_purpose,
        requested_amount=payload.requested_amount,
        requested_tenure_months=payload.requested_tenure_months,
        proposed_interest_rate_pct=payload.proposed_interest_rate_pct,
        status="PENDING",
    )
    db.add(case)

    if payload.async_mode:
        job = CaseAssessmentJobRecord(
            job_id=f"cjob_{uuid.uuid4().hex[:12]}",
            case_id=case_id,
            business_id=payload.business_id,
            job_type="INITIAL",
            target_graph_version=payload.graph_version,
            applicable_channels_json=payload.applicable_channels,
            idempotency_key=idem_key,
            status="PENDING",
        )
        db.flush()
        db.add(job)
        db.commit()
        return _build_case_status(db, case)

    db.commit()
    if neo4j_client is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Neo4j client is not initialized.",
        )
    orchestrator = CaseOrchestrator(
        db,
        graph_reader=ReadOnlyEvidenceGraphReader(neo4j_client),
        neo4j_client=neo4j_client,
    )
    return orchestrator.execute_initial_assessment(
        case=case,
        graph_version=payload.graph_version,
        applicable_channels=payload.applicable_channels,
        idempotency_key=idem_key,
    )


@router.get("/{case_id}", response_model=CaseStatusResponse)
def get_case_status(
    case_id: str,
    db: Session = Depends(get_db),
    identity: RequestIdentity = Depends(get_request_identity),
) -> CaseStatusResponse:
    """Retrieve current case status, active job, and latest assessment version."""
    case = db.scalar(select(CaseAssessmentRecord).where(CaseAssessmentRecord.case_id == case_id))
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Case '{case_id}' not found.")
    authorize_business_access(case.business_id, identity)
    return _build_case_status(db, case)


@router.get("/{case_id}/dossier", response_model=CaseDossierResponse)
def get_case_dossier(
    case_id: str,
    stage: str | None = Query(default=None, pattern="^(INITIAL|UPDATED)$"),
    db: Session = Depends(get_db),
    identity: RequestIdentity = Depends(get_request_identity),
) -> CaseDossierResponse:
    """Retrieve the initial, updated, or latest 16-section Case Dossier."""
    case = db.scalar(select(CaseAssessmentRecord).where(CaseAssessmentRecord.case_id == case_id))
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Case '{case_id}' not found.")
    authorize_business_access(case.business_id, identity)

    stmt = select(CaseDossierVersionRecord).where(CaseDossierVersionRecord.case_id == case_id)
    if stage:
        stmt = stmt.where(CaseDossierVersionRecord.assessment_stage == stage)
    dossier = db.scalar(stmt.order_by(desc(CaseDossierVersionRecord.generated_at)).limit(1))
    if dossier is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case dossier not yet generated.")

    return CaseDossierResponse(
        dossier_id=dossier.dossier_id,
        case_id=dossier.case_id,
        version_id=dossier.version_id,
        business_id=dossier.business_id,
        assessment_stage=dossier.assessment_stage,
        graph_version=dossier.graph_version,
        sections=dossier.sections_json,
        comparison_summary=dossier.comparison_summary_json,
        rendered_markdown=dossier.rendered_markdown,
        generated_at=dossier.generated_at,
    )


@router.get("/{case_id}/lender-report.pdf")
def get_lender_report_pdf(
    case_id: str,
    version_id: str | None = Query(default=None),
    language: str = Query(default="en", pattern="^(en|ta|ml|hi|kn|te)$"),
    allow_fallback: bool = Query(default=True),
    db: Session = Depends(get_db),
    identity: RequestIdentity = Depends(get_request_identity),
) -> Response:
    """Generate and return the 9-section lender-facing MSME Financial Assessment Report PDF."""
    case = db.scalar(select(CaseAssessmentRecord).where(CaseAssessmentRecord.case_id == case_id))
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Case '{case_id}' not found.")
    authorize_business_access(case.business_id, identity)

    try:
        model = build_lender_report_model(
            db,
            case_id=case_id,
            version_id=version_id,
            language=language,
            allow_narrative_fallback=allow_fallback,
        )
    except CaseAssessmentError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except NarrativeGenerationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    pdf_bytes = render_lender_report_pdf(model)
    filename = f"nidhara_lender_report_{case_id}_v{model.version_number}.pdf"
    meta = model.metadata_internal or {}
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Nidhara-Narrative-Method": str(meta.get("narrative_generation_method") or "unknown"),
            "X-Nidhara-Fallback-Used": "true" if meta.get("narrative_fallback_used") else "false",
            "X-Nidhara-Report-Language": model.language,
            "X-Nidhara-Localization-Status": str(meta.get("localization_status") or "fully_localized"),
            "X-Nidhara-Partially-Localized": "true" if meta.get("partially_localized") else "false",
            "X-Nidhara-Untranslated-Fields-Count": str(meta.get("untranslated_source_fields_count") or 0),
            "X-Nidhara-Untranslated-Fields": ",".join(meta.get("untranslated_source_fields") or []),
        },
    )


@router.post("/{case_id}/reassess", response_model=CaseExecutionResult | CaseStatusResponse)
def start_reassessment_after_verification(
    case_id: str,
    payload: ReassessCaseRequest,
    db: Session = Depends(get_db),
    neo4j_client: Neo4jClient = Depends(_get_neo4j_client),
    identity: RequestIdentity = Depends(get_request_identity),
) -> CaseExecutionResult | CaseStatusResponse:
    """Execute Stage 2/3 reassessment synchronously through CaseOrchestrator (or enqueue if async_mode=True)."""
    case = db.scalar(
        select(CaseAssessmentRecord).where(CaseAssessmentRecord.case_id == case_id).with_for_update()
    )
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Case '{case_id}' not found.")
    authorize_business_access(case.business_id, identity)

    if payload.async_mode:
        if not payload.verification_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="verification_id required for async_mode.")
        vrun = db.scalar(
            select(VerificationRunRecord).where(VerificationRunRecord.verification_id == payload.verification_id)
        )
        if vrun is None or vrun.business_id != case.business_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verification run not found.")
        target_gv = payload.target_graph_version or vrun.graph_version
        idem_key = payload.idempotency_key or f"upd:{case_id}:{payload.verification_id}:{target_gv}"
        existing_job = db.scalar(
            select(CaseAssessmentJobRecord).where(CaseAssessmentJobRecord.idempotency_key == idem_key)
        )
        if existing_job is not None:
            return _build_case_status(db, case)
        job = CaseAssessmentJobRecord(
            job_id=f"cjob_{uuid.uuid4().hex[:12]}",
            case_id=case_id,
            business_id=case.business_id,
            job_type="UPDATED",
            target_graph_version=target_gv,
            verification_id=payload.verification_id,
            applicable_channels_json=payload.applicable_channels or ["bank_statements", "upi_pos", "invoices_orders"],
            idempotency_key=idem_key,
            status="PENDING",
        )
        try:
            db.add(job)
            case.status = "PENDING"
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An active reassessment job is already queued or running for this case.",
            ) from exc
        return _build_case_status(db, case)

    prior_ver = (
        db.scalar(
            select(CaseAssessmentVersionRecord).where(
                CaseAssessmentVersionRecord.version_id == case.latest_version_id
            )
        )
        if case.latest_version_id
        else None
    )
    vrun_for_default = (
        db.scalar(
            select(VerificationRunRecord).where(VerificationRunRecord.verification_id == payload.verification_id)
        )
        if payload.verification_id
        else None
    )
    target_gv = payload.target_graph_version or (
        vrun_for_default.graph_version if vrun_for_default else (prior_ver.graph_version if prior_ver else "v1")
    )
    idem_key = payload.idempotency_key or f"upd:{case_id}:{payload.verification_id or 'bravest'}:{target_gv}"
    existing_exec = db.scalar(
        select(CaseExecutionRecord).where(CaseExecutionRecord.idempotency_key == idem_key)
    )
    if existing_exec is not None:
        if existing_exec.overall_status == "RUNNING":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Reassessment with this idempotency_key is already running.",
            )
        return CaseOrchestrator(
            db,
            graph_reader=ReadOnlyEvidenceGraphReader(neo4j_client) if neo4j_client else None,  # type: ignore[arg-type]
            neo4j_client=neo4j_client,
        )._build_result(existing_exec)

    if neo4j_client is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Neo4j client is not initialized.",
        )
    orchestrator = CaseOrchestrator(
        db,
        graph_reader=ReadOnlyEvidenceGraphReader(neo4j_client),
        neo4j_client=neo4j_client,
    )
    try:
        return orchestrator.execute_reassessment(
            case=case,
            verification_id=payload.verification_id,
            run_bravest=payload.run_bravest,
            target_graph_version=payload.target_graph_version,
            applicable_channels=payload.applicable_channels,
            idempotency_key=idem_key,
        )
    except CaseAssessmentError as exc:
        if "already running" in str(exc).lower() or "concurrent" in str(exc).lower():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/{case_id}/history")
def get_case_history(
    case_id: str,
    db: Session = Depends(get_db),
    identity: RequestIdentity = Depends(get_request_identity),
) -> dict[str, Any]:
    """Retrieve all immutable assessment versions and Bravest reassessment links."""
    case = db.scalar(select(CaseAssessmentRecord).where(CaseAssessmentRecord.case_id == case_id))
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Case '{case_id}' not found.")
    authorize_business_access(case.business_id, identity)

    versions = list(
        db.scalars(
            select(CaseAssessmentVersionRecord)
            .where(CaseAssessmentVersionRecord.case_id == case_id)
            .order_by(CaseAssessmentVersionRecord.version_number.asc())
        )
    )
    reassessments = list(
        db.scalars(
            select(CaseBravestReassessmentRecord)
            .where(CaseBravestReassessmentRecord.case_id == case_id)
            .order_by(CaseBravestReassessmentRecord.created_at.asc())
        )
    )
    return {
        "case_id": case_id,
        "business_id": case.business_id,
        "versions": [
            {
                "version_id": v.version_id,
                "version_number": v.version_number,
                "assessment_stage": v.assessment_stage,
                "graph_version": v.graph_version,
                "verification_id": v.verification_id,
                "supersedes_version_id": v.supersedes_version_id,
                "methodology_version": v.methodology_version,
                "consistency_tier": v.consistency_tier,
                "is_locked": v.is_locked,
                "calculated_at": v.calculated_at,
            }
            for v in versions
        ],
        "bravest_reassessments": [
            {
                "reassessment_id": r.reassessment_id,
                "prior_version_id": r.prior_version_id,
                "updated_version_id": r.updated_version_id,
                "verification_id": r.verification_id,
                "post_verification_unverified_node_ids": r.post_verification_unverified_node_ids_json,
                "created_at": r.created_at,
            }
            for r in reassessments
        ],
    }


@router.post("/{case_id}/questions")
def ask_case_question(
    case_id: str,
    payload: CaseQuestionRequest,
    db: Session = Depends(get_db),
    neo4j_client: Neo4jClient = Depends(_get_neo4j_client),
    identity: RequestIdentity = Depends(get_request_identity),
) -> dict[str, Any]:
    """Ask an evidence-grounded follow-up question to the Case Agent."""
    case = db.scalar(select(CaseAssessmentRecord).where(CaseAssessmentRecord.case_id == case_id))
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Case '{case_id}' not found.")
    authorize_business_access(case.business_id, identity)

    version_id = payload.version_id or case.latest_version_id
    if not version_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="No completed assessment version yet.")

    runtime = CaseAgentRuntime(db, ReadOnlyEvidenceGraphReader(neo4j_client))
    try:
        return runtime.answer_question(case_id=case_id, version_id=version_id, question=payload.question)
    except CaseAssessmentError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


def _build_case_status(db: Session, case: CaseAssessmentRecord) -> CaseStatusResponse:
    latest_ver = (
        db.scalar(
            select(CaseAssessmentVersionRecord).where(
                CaseAssessmentVersionRecord.version_id == case.latest_version_id
            )
        )
        if case.latest_version_id
        else None
    )
    active_job = db.scalar(
        select(CaseAssessmentJobRecord)
        .where(CaseAssessmentJobRecord.case_id == case.case_id)
        .order_by(desc(CaseAssessmentJobRecord.created_at))
        .limit(1)
    )
    return CaseStatusResponse(
        case_id=case.case_id,
        business_id=case.business_id,
        workflow_id=case.workflow_id,
        status=case.status,
        latest_version_id=latest_ver.version_id if latest_ver else None,
        latest_version_number=latest_ver.version_number if latest_ver else None,
        latest_stage=latest_ver.assessment_stage if latest_ver else None,
        latest_graph_version=latest_ver.graph_version if latest_ver else None,
        active_job_id=active_job.job_id if active_job else None,
        active_job_status=active_job.status if active_job else None,
        error_message=case.error_message,
        created_at=case.created_at,
        updated_at=case.updated_at,
    )
