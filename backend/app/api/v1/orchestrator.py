"""FastAPI routes for the Nidhara Global Multi-Agent Orchestrator (/api/v1/orchestrator)."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.api.v1.case_agent import (
    _assert_business_ownership,
    require_admin_context,
    require_business_context,
)
from app.core.config import get_settings
from app.db.global_workflow_models import GlobalWorkflowORM
from app.db.models import AuditEventRecord
from app.orchestrator.global_orchestrator import GlobalOrchestrator
from app.orchestrator.global_state_manager import OwnershipError, StaleRevisionError
from app.schemas.global_workflow import GlobalWorkflowType

router = APIRouter(prefix="/orchestrator", tags=["Global Orchestrator"])


@contextmanager
def _managed_orchestrator() -> Iterator[GlobalOrchestrator]:
    settings = get_settings()
    if not settings.database_url:
        raise HTTPException(status_code=503, detail="PostgreSQL database_url not configured")
    engine = create_engine(settings.database_url)
    with Session(engine) as db:
        yield GlobalOrchestrator(db)
        db.commit()
    engine.dispose()


class CreateGlobalWorkflowRequest(BaseModel):
    request_id: str
    workflow_type: GlobalWorkflowType
    business_id: str | None = None
    idempotency_key: str | None = None
    token_budget_limit: int = Field(default=100000, ge=1)


class OwnerClarificationApiRequest(BaseModel):
    clarification_id: str
    response_text: str


@router.post("/workflows")
def create_and_run_workflow(
    body: CreateGlobalWorkflowRequest,
    auth: dict[str, Any] = Depends(require_business_context),
) -> dict[str, Any]:
    _assert_business_ownership(auth, body.business_id)
    with _managed_orchestrator() as orch:
        wf = orch.create_and_execute(
            request_id=body.request_id,
            workflow_type=body.workflow_type,
            initiating_actor=auth.get("user_id", "unknown"),
            business_id=body.business_id or auth.get("business_id"),
            idempotency_key=body.idempotency_key,
            token_budget_limit=body.token_budget_limit,
        )
        return wf.model_dump(mode="json")


@router.get("/workflows/{global_workflow_id}")
def get_global_workflow(
    global_workflow_id: str,
    auth: dict[str, Any] = Depends(require_business_context),
) -> dict[str, Any]:
    with _managed_orchestrator() as orch:
        try:
            wf = orch.state_manager.get_workflow(global_workflow_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        _assert_business_ownership(auth, wf.business_id)
        return wf.model_dump(mode="json")


@router.get("/workflows/{global_workflow_id}/events")
def get_global_workflow_events(
    global_workflow_id: str,
    auth: dict[str, Any] = Depends(require_business_context),
) -> dict[str, Any]:
    with _managed_orchestrator() as orch:
        try:
            wf = orch.state_manager.get_workflow(global_workflow_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        _assert_business_ownership(auth, wf.business_id)
        rows = list(
            orch.db.scalars(
                select(AuditEventRecord)
                .where(AuditEventRecord.workflow_id == global_workflow_id)
                .order_by(AuditEventRecord.id)
            )
        )
        return {
            "global_workflow_id": global_workflow_id,
            "events": [
                {
                    "event_id": r.event_id,
                    "event_type": r.event_type,
                    "actor_agent": r.actor_agent,
                    "summary": r.summary,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ],
        }


@router.get("/workflows/{global_workflow_id}/usage")
def get_global_workflow_usage(
    global_workflow_id: str,
    auth: dict[str, Any] = Depends(require_business_context),
) -> dict[str, Any]:
    with _managed_orchestrator() as orch:
        try:
            wf = orch.state_manager.get_workflow(global_workflow_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        _assert_business_ownership(auth, wf.business_id)
        return orch.resource_manager.aggregate_workflow_usage(
            orch.db,
            global_workflow_id=global_workflow_id,
            local_workflow_ids=[wf.evidence_workflow_id or "", wf.verification_id or "", wf.case_workflow_id or ""],
        )


@router.post("/workflows/{global_workflow_id}/clarify")
def submit_clarification(
    global_workflow_id: str,
    body: OwnerClarificationApiRequest,
    auth: dict[str, Any] = Depends(require_business_context),
) -> dict[str, Any]:
    if auth.get("role") in {"SCHEME_REVIEWER", "SUPER_ADMIN"}:
        raise HTTPException(status_code=403, detail="Administrators cannot impersonate business owners for clarification.")
    with _managed_orchestrator() as orch:
        try:
            wf = orch.submit_owner_clarification(
                global_workflow_id=global_workflow_id,
                clarification_id=body.clarification_id,
                response_text=body.response_text,
                actor_id=auth.get("user_id", "owner"),
                actor_role=auth.get("role", "BUSINESS_OWNER"),
                actor_business_id=auth.get("business_id"),
            )
            return wf.model_dump(mode="json")
        except OwnershipError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except StaleRevisionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/workflows/{global_workflow_id}/cancel")
def cancel_global_workflow(
    global_workflow_id: str,
    auth: dict[str, Any] = Depends(require_business_context),
) -> dict[str, Any]:
    with _managed_orchestrator() as orch:
        try:
            wf = orch.state_manager.get_workflow(global_workflow_id)
            _assert_business_ownership(auth, wf.business_id)
            cancelled = orch.state_manager.cancel_workflow(
                global_workflow_id,
                actor=auth.get("user_id", "user"),
                reason="Cancelled via API",
                expected_revision=wf.revision,
            )
            return cancelled.model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/admin/workflows")
def list_admin_workflows(
    _admin: dict[str, Any] = Depends(require_admin_context),
) -> dict[str, Any]:
    with _managed_orchestrator() as orch:
        rows = list(orch.db.scalars(select(GlobalWorkflowORM).order_by(GlobalWorkflowORM.created_at.desc()).limit(50)))
        return {
            "workflows": [
                {
                    "global_workflow_id": r.global_workflow_id,
                    "workflow_type": r.workflow_type,
                    "business_id": r.business_id,
                    "status": r.status,
                    "current_stage": r.current_stage,
                    "active_agent": r.active_agent,
                    "revision": r.revision,
                }
                for r in rows
            ]
        }


@router.post("/schemes/investigate")
def trigger_scheme_investigation(
    request_id: str = "scheme_inv_api",
    _admin: dict[str, Any] = Depends(require_admin_context),
) -> dict[str, Any]:
    with _managed_orchestrator() as orch:
        wf = orch.create_and_execute(
            request_id=request_id,
            workflow_type=GlobalWorkflowType.SCHEME_INVESTIGATION,
            initiating_actor="ADMIN_TRIGGER",
            business_id=None,
        )
        return wf.model_dump(mode="json")
