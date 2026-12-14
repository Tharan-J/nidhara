"""GlobalStateManager for persistent multi-agent workflow lifecycle and optimistic concurrency."""

from __future__ import annotations

from datetime import datetime, timezone
import uuid
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.global_workflow_models import GlobalWorkflowORM
from app.db.models import AuditEventRecord
from app.schemas.global_workflow import (
    GlobalWorkflowContract,
    GlobalWorkflowStatus,
    GlobalWorkflowType,
)


class InvalidTransitionError(ValueError):
    """Raised when a workflow state transition is not permitted."""


class StaleRevisionError(ValueError):
    """Raised when expected_revision does not match the persisted revision."""


class OwnershipError(PermissionError):
    """Raised when an actor attempts to access or resume an unauthorized workflow."""


ALLOWED_TRANSITIONS: dict[GlobalWorkflowStatus, set[GlobalWorkflowStatus]] = {
    GlobalWorkflowStatus.CREATED: {
        GlobalWorkflowStatus.RUNNING,
        GlobalWorkflowStatus.CANCELLED,
        GlobalWorkflowStatus.FAILED,
    },
    GlobalWorkflowStatus.RUNNING: {
        GlobalWorkflowStatus.RUNNING,
        GlobalWorkflowStatus.REWORK_REQUIRED,
        GlobalWorkflowStatus.WAITING_FOR_OWNER,
        GlobalWorkflowStatus.WAITING_FOR_ADMIN,
        GlobalWorkflowStatus.RETRY_PENDING,
        GlobalWorkflowStatus.COMPLETED,
        GlobalWorkflowStatus.PARTIALLY_COMPLETED,
        GlobalWorkflowStatus.FAILED,
        GlobalWorkflowStatus.BUDGET_EXCEEDED,
        GlobalWorkflowStatus.CANCELLED,
    },
    GlobalWorkflowStatus.REWORK_REQUIRED: {
        GlobalWorkflowStatus.RUNNING,
        GlobalWorkflowStatus.FAILED,
        GlobalWorkflowStatus.CANCELLED,
    },
    GlobalWorkflowStatus.WAITING_FOR_OWNER: {
        GlobalWorkflowStatus.RUNNING,
        GlobalWorkflowStatus.CANCELLED,
        GlobalWorkflowStatus.FAILED,
    },
    GlobalWorkflowStatus.WAITING_FOR_ADMIN: {
        GlobalWorkflowStatus.RUNNING,
        GlobalWorkflowStatus.COMPLETED,
        GlobalWorkflowStatus.CANCELLED,
        GlobalWorkflowStatus.FAILED,
    },
    GlobalWorkflowStatus.RETRY_PENDING: {
        GlobalWorkflowStatus.RUNNING,
        GlobalWorkflowStatus.FAILED,
        GlobalWorkflowStatus.CANCELLED,
    },
    GlobalWorkflowStatus.COMPLETED: set(),
    GlobalWorkflowStatus.PARTIALLY_COMPLETED: {
        GlobalWorkflowStatus.RUNNING,
        GlobalWorkflowStatus.COMPLETED,
        GlobalWorkflowStatus.CANCELLED,
    },
    GlobalWorkflowStatus.FAILED: {
        GlobalWorkflowStatus.RETRY_PENDING,
    },
    GlobalWorkflowStatus.BUDGET_EXCEEDED: {
        GlobalWorkflowStatus.CANCELLED,
    },
    GlobalWorkflowStatus.CANCELLED: set(),
}

_TERMINAL_OR_COMPLETE = {
    GlobalWorkflowStatus.COMPLETED.value,
    GlobalWorkflowStatus.FAILED.value,
    GlobalWorkflowStatus.CANCELLED.value,
    GlobalWorkflowStatus.BUDGET_EXCEEDED.value,
}


def _to_contract(row: GlobalWorkflowORM) -> GlobalWorkflowContract:
    return GlobalWorkflowContract(
        global_workflow_id=row.global_workflow_id,
        request_id=row.request_id,
        business_id=row.business_id,
        initiating_actor=row.initiating_actor,
        workflow_type=GlobalWorkflowType(row.workflow_type),
        current_stage=row.current_stage,
        status=GlobalWorkflowStatus(row.status),
        active_agent=row.active_agent,
        evidence_workflow_id=row.evidence_workflow_id,
        verification_id=row.verification_id,
        case_workflow_id=row.case_workflow_id,
        evidence_graph_version=row.evidence_graph_version,
        verification_package_id=row.verification_package_id,
        dossier_id=row.dossier_id,
        case_assessment_id=row.case_assessment_id,
        pending_clarification_ids=list(row.pending_clarification_ids_json or []),
        admin_review_id=row.admin_review_id,
        pause_reason=row.pause_reason,
        resume_token=row.resume_token,
        token_budget_limit=row.token_budget_limit,
        tokens_used=row.tokens_used,
        execution_count=row.execution_count,
        revision=row.revision,
        idempotency_key=row.idempotency_key,
        failure_info=row.failure_info_json,
        created_at=row.created_at,
        updated_at=row.updated_at,
        completed_at=row.completed_at,
    )


class GlobalStateManager:
    """PostgreSQL-backed state manager for global multi-agent workflows."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def _record_event(
        self,
        *,
        row: GlobalWorkflowORM,
        event_type: str,
        actor: str,
        previous_state: str | None,
        new_state: str,
        reason: str,
        correlation_id: str | None = None,
    ) -> None:
        if row.verification_id:
            self.db.add(
                AuditEventRecord(
                    event_id=f"gwf_evt_{uuid.uuid4().hex[:12]}",
                    verification_id=row.verification_id,
                    workflow_id=row.global_workflow_id,
                    business_id=row.business_id or "SYSTEM",
                    event_type=event_type,
                    actor_agent=actor,
                    target_entity_type="GLOBAL_WORKFLOW",
                    target_entity_id=row.global_workflow_id,
                    graph_version=row.evidence_graph_version or "GLOBAL",
                    summary=f"{previous_state}->{new_state}: {reason} (rev={row.revision}, corr={correlation_id or row.request_id})",
                )
            )

    def _get_row_for_update(self, global_workflow_id: str, expected_revision: int | None = None) -> GlobalWorkflowORM:
        row = self.db.get(GlobalWorkflowORM, global_workflow_id)
        if not row:
            raise ValueError(f"Global workflow {global_workflow_id} not found")
        if expected_revision is not None and row.revision != expected_revision:
            raise StaleRevisionError(
                f"Stale revision for {global_workflow_id}: expected {expected_revision}, actual {row.revision}"
            )
        return row

    def _transition(
        self,
        row: GlobalWorkflowORM,
        target: GlobalWorkflowStatus,
        *,
        actor: str,
        reason: str,
        event_type: str = "GLOBAL_WORKFLOW_TRANSITION",
    ) -> None:
        current = GlobalWorkflowStatus(row.status)
        if target not in ALLOWED_TRANSITIONS[current]:
            raise InvalidTransitionError(f"Transition {current.value} -> {target.value} is not allowed")
        prev = row.status
        row.status = target.value
        row.revision += 1
        row.updated_at = datetime.now(timezone.utc)
        if target in {GlobalWorkflowStatus.COMPLETED, GlobalWorkflowStatus.FAILED, GlobalWorkflowStatus.CANCELLED}:
            row.completed_at = row.updated_at
        self._record_event(
            row=row,
            event_type=event_type,
            actor=actor,
            previous_state=prev,
            new_state=target.value,
            reason=reason,
        )

    def create_workflow(
        self,
        *,
        request_id: str,
        workflow_type: GlobalWorkflowType,
        initiating_actor: str,
        business_id: str | None = None,
        idempotency_key: str | None = None,
        token_budget_limit: int = 100000,
    ) -> GlobalWorkflowContract:
        if idempotency_key:
            existing = self.db.scalar(
                select(GlobalWorkflowORM).where(GlobalWorkflowORM.idempotency_key == idempotency_key)
            )
            if existing:
                return _to_contract(existing)

        gwf_id = f"gwf_{uuid.uuid4().hex[:12]}"
        row = GlobalWorkflowORM(
            global_workflow_id=gwf_id,
            request_id=request_id,
            business_id=business_id,
            initiating_actor=initiating_actor,
            workflow_type=workflow_type.value,
            current_stage="INIT",
            status=GlobalWorkflowStatus.CREATED.value,
            pending_clarification_ids_json=[],
            token_budget_limit=token_budget_limit,
            tokens_used=0,
            execution_count=0,
            revision=1,
            idempotency_key=idempotency_key,
        )
        self.db.add(row)
        self._record_event(
            row=row,
            event_type="GLOBAL_WORKFLOW_CREATED",
            actor=initiating_actor,
            previous_state=None,
            new_state=GlobalWorkflowStatus.CREATED.value,
            reason=f"Created {workflow_type.value}",
        )
        self.db.flush()
        return _to_contract(row)

    def get_workflow(self, global_workflow_id: str) -> GlobalWorkflowContract:
        row = self._get_row_for_update(global_workflow_id)
        return _to_contract(row)

    def validate_ownership(
        self,
        workflow: GlobalWorkflowContract,
        *,
        actor_business_id: str | None,
        actor_role: str,
    ) -> None:
        if actor_role in {"SCHEME_REVIEWER", "SUPER_ADMIN"}:
            return
        if workflow.business_id and workflow.business_id != actor_business_id:
            raise OwnershipError(
                f"Business {actor_business_id} is not authorized for workflow {workflow.global_workflow_id}"
            )

    def start_workflow(
        self,
        global_workflow_id: str,
        *,
        active_agent: str,
        stage: str = "STARTED",
        expected_revision: int | None = None,
    ) -> GlobalWorkflowContract:
        row = self._get_row_for_update(global_workflow_id, expected_revision)
        row.active_agent = active_agent
        row.current_stage = stage
        self._transition(row, GlobalWorkflowStatus.RUNNING, actor=active_agent, reason=f"Started at {stage}")
        self.db.flush()
        return _to_contract(row)

    def update_stage(
        self,
        global_workflow_id: str,
        *,
        stage: str,
        active_agent: str,
        expected_revision: int | None = None,
    ) -> GlobalWorkflowContract:
        row = self._get_row_for_update(global_workflow_id, expected_revision)
        row.current_stage = stage
        row.active_agent = active_agent
        self._transition(row, GlobalWorkflowStatus.RUNNING, actor=active_agent, reason=f"Stage updated to {stage}")
        self.db.flush()
        return _to_contract(row)

    def record_agent_execution(
        self,
        global_workflow_id: str,
        *,
        agent_name: str,
        tokens_used_delta: int = 0,
        evidence_workflow_id: str | None = None,
        verification_id: str | None = None,
        case_workflow_id: str | None = None,
        evidence_graph_version: str | None = None,
        verification_package_id: str | None = None,
        dossier_id: str | None = None,
        case_assessment_id: str | None = None,
        expected_revision: int | None = None,
    ) -> GlobalWorkflowContract:
        row = self._get_row_for_update(global_workflow_id, expected_revision)
        row.execution_count += 1
        row.tokens_used += max(0, tokens_used_delta)
        if evidence_workflow_id:
            row.evidence_workflow_id = evidence_workflow_id
        if verification_id:
            row.verification_id = verification_id
        if case_workflow_id:
            row.case_workflow_id = case_workflow_id
        if evidence_graph_version:
            row.evidence_graph_version = evidence_graph_version
        if verification_package_id:
            row.verification_package_id = verification_package_id
        if dossier_id:
            row.dossier_id = dossier_id
        if case_assessment_id:
            row.case_assessment_id = case_assessment_id
        row.revision += 1
        row.updated_at = datetime.now(timezone.utc)
        self._record_event(
            row=row,
            event_type="AGENT_EXECUTION_RECORDED",
            actor=agent_name,
            previous_state=row.status,
            new_state=row.status,
            reason=f"Recorded execution #{row.execution_count} for {agent_name}",
        )
        self.db.flush()
        return _to_contract(row)

    def register_rework(
        self,
        global_workflow_id: str,
        *,
        actor: str,
        reason: str,
        expected_revision: int | None = None,
    ) -> GlobalWorkflowContract:
        row = self._get_row_for_update(global_workflow_id, expected_revision)
        row.pause_reason = reason
        self._transition(row, GlobalWorkflowStatus.REWORK_REQUIRED, actor=actor, reason=reason)
        self.db.flush()
        return _to_contract(row)

    def pause_for_owner(
        self,
        global_workflow_id: str,
        *,
        clarification_ids: list[str],
        reason: str,
        actor: str = "VERIFICATION_AGENT",
        expected_revision: int | None = None,
    ) -> GlobalWorkflowContract:
        row = self._get_row_for_update(global_workflow_id, expected_revision)
        merged = list(dict.fromkeys([*(row.pending_clarification_ids_json or []), *clarification_ids]))
        row.pending_clarification_ids_json = merged
        row.pause_reason = reason
        row.resume_token = f"res_owner_{uuid.uuid4().hex[:10]}"
        self._transition(row, GlobalWorkflowStatus.WAITING_FOR_OWNER, actor=actor, reason=reason)
        self.db.flush()
        return _to_contract(row)

    def pause_for_admin(
        self,
        global_workflow_id: str,
        *,
        admin_review_id: str,
        reason: str,
        actor: str = "CASE_AGENT",
        expected_revision: int | None = None,
    ) -> GlobalWorkflowContract:
        row = self._get_row_for_update(global_workflow_id, expected_revision)
        row.admin_review_id = admin_review_id
        row.pause_reason = reason
        row.resume_token = f"res_admin_{uuid.uuid4().hex[:10]}"
        self._transition(row, GlobalWorkflowStatus.WAITING_FOR_ADMIN, actor=actor, reason=reason)
        self.db.flush()
        return _to_contract(row)

    def resume_workflow(
        self,
        global_workflow_id: str,
        *,
        actor_id: str,
        actor_role: str,
        actor_business_id: str | None = None,
        resolved_clarification_ids: list[str] | None = None,
        expected_revision: int | None = None,
    ) -> GlobalWorkflowContract:
        row = self._get_row_for_update(global_workflow_id, expected_revision)
        contract = _to_contract(row)
        self.validate_ownership(contract, actor_business_id=actor_business_id, actor_role=actor_role)
        if row.status == GlobalWorkflowStatus.WAITING_FOR_ADMIN.value and actor_role not in {
            "SCHEME_REVIEWER",
            "SUPER_ADMIN",
        }:
            raise OwnershipError("Administrator role required to resume WAITING_FOR_ADMIN workflow")
        if resolved_clarification_ids:
            remaining = [
                cid for cid in (row.pending_clarification_ids_json or []) if cid not in set(resolved_clarification_ids)
            ]
            row.pending_clarification_ids_json = remaining
        row.pause_reason = None
        self._transition(row, GlobalWorkflowStatus.RUNNING, actor=actor_id, reason="Workflow resumed")
        self.db.flush()
        return _to_contract(row)

    def record_failure(
        self,
        global_workflow_id: str,
        *,
        actor: str,
        error_code: str,
        error_message: str,
        expected_revision: int | None = None,
    ) -> GlobalWorkflowContract:
        row = self._get_row_for_update(global_workflow_id, expected_revision)
        row.failure_info_json = {"error_code": error_code, "message": error_message}
        self._transition(row, GlobalWorkflowStatus.FAILED, actor=actor, reason=f"{error_code}: {error_message}")
        self.db.flush()
        return _to_contract(row)

    def schedule_retry(
        self,
        global_workflow_id: str,
        *,
        actor: str,
        reason: str,
        expected_revision: int | None = None,
    ) -> GlobalWorkflowContract:
        row = self._get_row_for_update(global_workflow_id, expected_revision)
        self._transition(row, GlobalWorkflowStatus.RETRY_PENDING, actor=actor, reason=reason)
        self.db.flush()
        return _to_contract(row)

    def record_budget_exceeded(
        self,
        global_workflow_id: str,
        *,
        actor: str,
        expected_revision: int | None = None,
    ) -> GlobalWorkflowContract:
        row = self._get_row_for_update(global_workflow_id, expected_revision)
        self._transition(
            row,
            GlobalWorkflowStatus.BUDGET_EXCEEDED,
            actor=actor,
            reason=f"Token budget exceeded ({row.tokens_used}/{row.token_budget_limit})",
        )
        self.db.flush()
        return _to_contract(row)

    def complete_workflow(
        self,
        global_workflow_id: str,
        *,
        actor: str,
        reason: str = "Completed",
        expected_revision: int | None = None,
    ) -> GlobalWorkflowContract:
        row = self._get_row_for_update(global_workflow_id, expected_revision)
        self._transition(row, GlobalWorkflowStatus.COMPLETED, actor=actor, reason=reason)
        self.db.flush()
        return _to_contract(row)

    def record_partial_completion(
        self,
        global_workflow_id: str,
        *,
        actor: str,
        reason: str,
        expected_revision: int | None = None,
    ) -> GlobalWorkflowContract:
        row = self._get_row_for_update(global_workflow_id, expected_revision)
        self._transition(row, GlobalWorkflowStatus.PARTIALLY_COMPLETED, actor=actor, reason=reason)
        self.db.flush()
        return _to_contract(row)

    def cancel_workflow(
        self,
        global_workflow_id: str,
        *,
        actor: str,
        reason: str,
        expected_revision: int | None = None,
    ) -> GlobalWorkflowContract:
        row = self._get_row_for_update(global_workflow_id, expected_revision)
        self._transition(row, GlobalWorkflowStatus.CANCELLED, actor=actor, reason=reason)
        self.db.flush()
        return _to_contract(row)

    def list_incomplete_workflows(self, business_id: str | None = None) -> list[GlobalWorkflowContract]:
        stmt = select(GlobalWorkflowORM).where(GlobalWorkflowORM.status.not_in(_TERMINAL_OR_COMPLETE))
        if business_id is not None:
            stmt = stmt.where(GlobalWorkflowORM.business_id == business_id)
        rows = list(self.db.scalars(stmt.order_by(GlobalWorkflowORM.created_at)))
        return [_to_contract(r) for r in rows]
