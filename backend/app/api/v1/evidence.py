"""FastAPI v1 endpoints for Evidence Agent execution, graph inspection, and Orchestrator handoffs."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, select, text
from sqlalchemy.orm import Session

from app.core.auth import RequestIdentity, authorize_business_access, get_request_identity, require_internal_or_admin

from app.core.exceptions import (
    AgentExecutionLimitError,
    ConfigurationError,
    IntakeValidationError,
    LLMProviderError,
    OrchestratorHandoffError,
)
from app.db.models import (
    EvidenceRunRecord,
    GraphVersionRecord,
    ToolExecutionTraceRecord,
    VerificationPackageRecord,
)
from app.db.session import get_db
from app.graph.client import Neo4jClient
from app.graph.repository import EvidenceGraphRepository
from app.llm.usage_tracker import LLMUsageTracker
from app.schemas.api import (
    EvidenceRunStatusResponse,
    GraphConstructionResponse,
    GraphVersionsResponse,
    HealthResponse,
    ResumeClarificationRequest,
    SubmitIntakeRequest,
    UnresolvedRelationshipsResponse,
)
from agents.evidence.runtime import EvidenceAgentRuntime

router = APIRouter(tags=["evidence"])


def get_neo4j_client(request: Request) -> Neo4jClient:
    return request.app.state.neo4j_client


def _build_run_response(
    db: Session, run: EvidenceRunRecord
) -> EvidenceRunStatusResponse:
    traces = db.scalars(
        select(ToolExecutionTraceRecord)
        .where(ToolExecutionTraceRecord.workflow_id == run.workflow_id)
        .order_by(ToolExecutionTraceRecord.id)
    ).all()
    vp = db.scalar(
        select(VerificationPackageRecord)
        .where(VerificationPackageRecord.workflow_id == run.workflow_id)
        .order_by(desc(VerificationPackageRecord.id))
    )
    usage = LLMUsageTracker(db).get_workflow_totals(run.workflow_id, agent_name="evidence_agent")
    return EvidenceRunStatusResponse(
        workflow_id=run.workflow_id,
        business_id=run.business_id,
        status=run.status,
        graph_version=run.current_graph_version,
        iterations=run.iterations,
        tool_calls_count=run.tool_calls_count,
        pending_clarification_id=run.pending_clarification_id,
        error_message=run.error_message,
        verification_package=vp.package_json if vp else None,
        tool_traces=[
            {
                "iteration": t.iteration,
                "tool_name": t.tool_name,
                "arguments": t.arguments_json,
                "result": t.result_json,
                "status": t.status,
                "error_message": t.error_message,
                "duration_ms": t.duration_ms,
                "created_at": t.created_at.isoformat(),
            }
            for t in traces
        ],
        token_usage=usage,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


def _resolve_graph_version(
    db: Session, business_id: str, requested_version: str | None
) -> str | None:
    if requested_version:
        return requested_version
    latest = db.scalar(
        select(GraphVersionRecord)
        .where(GraphVersionRecord.business_id == business_id)
        .order_by(desc(GraphVersionRecord.id))
    )
    return latest.graph_version if latest else None


@router.get("/health", response_model=HealthResponse)
def health_check(
    db: Session = Depends(get_db),
    neo4j_client: Neo4jClient = Depends(get_neo4j_client),
) -> HealthResponse:
    pg_status = "ok"
    neo_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        pg_status = f"error: {exc}"
    try:
        neo4j_client.verify_connectivity()
    except Exception as exc:
        neo_status = f"error: {exc}"

    overall = "ok" if pg_status == "ok" and neo_status == "ok" else "degraded"
    return HealthResponse(status=overall, postgres=pg_status, neo4j=neo_status)


@router.post(
    "/evidence/runs",
    response_model=EvidenceRunStatusResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_intake_package(
    payload: SubmitIntakeRequest,
    db: Session = Depends(get_db),
    neo4j_client: Neo4jClient = Depends(get_neo4j_client),
    identity: RequestIdentity = Depends(get_request_identity),
) -> EvidenceRunStatusResponse:
    """Submit a validated IntakePackage for Evidence Agent processing."""
    require_internal_or_admin(identity, action="evidence:submit_intake_package")
    authorize_business_access(payload.intake_package.metadata.business_id, identity)
    runtime = EvidenceAgentRuntime(db=db, neo4j_client=neo4j_client)
    try:
        run = runtime.start(payload.intake_package)
        return _build_run_response(db, run)
    except IntakeValidationError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except (LLMProviderError, AgentExecutionLimitError) as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.get("/evidence/runs/{workflow_id}", response_model=EvidenceRunStatusResponse)
def get_evidence_run_status(
    workflow_id: str,
    db: Session = Depends(get_db),
    identity: RequestIdentity = Depends(get_request_identity),
) -> EvidenceRunStatusResponse:
    """Retrieve Evidence Agent execution status, traces, and token usage."""
    run = db.scalar(
        select(EvidenceRunRecord).where(EvidenceRunRecord.workflow_id == workflow_id)
    )
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow '{workflow_id}' not found.",
        )
    authorize_business_access(run.business_id, identity)
    return _build_run_response(db, run)


@router.post(
    "/evidence/runs/{workflow_id}/clarifications/{clarification_id}/resume",
    response_model=EvidenceRunStatusResponse,
)
def resume_with_clarification(
    workflow_id: str,
    clarification_id: str,
    payload: ResumeClarificationRequest,
    db: Session = Depends(get_db),
    neo4j_client: Neo4jClient = Depends(get_neo4j_client),
    identity: RequestIdentity = Depends(get_request_identity),
) -> EvidenceRunStatusResponse:
    """Resume Evidence Agent execution with an owner clarification returned via Orchestrator."""
    require_internal_or_admin(identity, action="evidence:resume_with_clarification")
    run_row = db.scalar(select(EvidenceRunRecord).where(EvidenceRunRecord.workflow_id == workflow_id))
    if run_row is not None:
        authorize_business_access(run_row.business_id, identity)
    runtime = EvidenceAgentRuntime(db=db, neo4j_client=neo4j_client)
    try:
        run = runtime.resume_with_clarification(
            workflow_id=workflow_id,
            clarification_id=clarification_id,
            owner_response=payload.owner_response,
            responded_at=payload.responded_at,
            provenance=payload.provenance,
        )
        return _build_run_response(db, run)
    except OrchestratorHandoffError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except (LLMProviderError, AgentExecutionLimitError) as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.get(
    "/evidence/businesses/{business_id}/graph",
    response_model=GraphConstructionResponse,
)
def get_business_evidence_graph(
    business_id: str,
    graph_version: str | None = Query(default=None),
    db: Session = Depends(get_db),
    neo4j_client: Neo4jClient = Depends(get_neo4j_client),
    identity: RequestIdentity = Depends(get_request_identity),
) -> GraphConstructionResponse:
    """Retrieve constructed Business Transaction Evidence Graph for a business."""
    authorize_business_access(business_id, identity)
    version = _resolve_graph_version(db, business_id, graph_version)
    if version is None:
        return GraphConstructionResponse(business_id=business_id, graph_version=None)
    repo = EvidenceGraphRepository(neo4j_client)
    data = repo.get_full_graph(business_id=business_id, graph_version=version)
    return GraphConstructionResponse(
        business_id=business_id,
        graph_version=version,
        nodes=data["nodes"],
        relationships=data["relationships"],
    )


@router.get(
    "/evidence/businesses/{business_id}/unresolved",
    response_model=UnresolvedRelationshipsResponse,
)
def get_unresolved_relationships(
    business_id: str,
    graph_version: str | None = Query(default=None),
    db: Session = Depends(get_db),
    neo4j_client: Neo4jClient = Depends(get_neo4j_client),
    identity: RequestIdentity = Depends(get_request_identity),
) -> UnresolvedRelationshipsResponse:
    """Retrieve unresolved, candidate, or contradicted relationships for a business."""
    authorize_business_access(business_id, identity)
    version = _resolve_graph_version(db, business_id, graph_version)
    if version is None:
        return UnresolvedRelationshipsResponse(business_id=business_id, graph_version=None)
    repo = EvidenceGraphRepository(neo4j_client)
    unresolved = repo.get_unresolved_relationships(
        business_id=business_id, graph_version=version
    )
    return UnresolvedRelationshipsResponse(
        business_id=business_id,
        graph_version=version,
        unresolved_relationships=unresolved,
    )


@router.get(
    "/evidence/businesses/{business_id}/versions",
    response_model=GraphVersionsResponse,
)
def get_graph_versions(
    business_id: str,
    db: Session = Depends(get_db),
    identity: RequestIdentity = Depends(get_request_identity),
) -> GraphVersionsResponse:
    """Retrieve graph version history for a business."""
    authorize_business_access(business_id, identity)
    rows = db.scalars(
        select(GraphVersionRecord)
        .where(GraphVersionRecord.business_id == business_id)
        .order_by(GraphVersionRecord.id)
    ).all()
    return GraphVersionsResponse(
        business_id=business_id,
        versions=[
            {
                "graph_version": r.graph_version,
                "parent_graph_version": r.parent_graph_version,
                "version_reason": r.version_reason,
                "submitted_for_verification": r.submitted_for_verification,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    )
