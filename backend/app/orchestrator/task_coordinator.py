"""Shared Transactional Outbox & Authoritative Durable Workflow Coordinator."""

from collections import deque
from datetime import datetime, timedelta, timezone
import threading
from typing import Any
import uuid
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import BusinessScopeViolationError, OrchestratorHandoffError
from app.core.logging import get_logger
from app.db.models import (
    AgentTaskDependencyRecord,
    AgentTaskRecord,
    BusinessWorkflowRecord,
    CaseAssessmentRecord,
    CaseExecutionRecord,
    EvidenceRunRecord,
    IntakeSessionRecord,
    InvestigationTaskRecord,
    VerificationRunRecord,
)
from app.db.session import SessionLocal
from app.graph.client import Neo4jClient
from app.graph.read_only import ReadOnlyEvidenceGraphReader
from app.llm.base import LLMProviderAdapter

logger = get_logger(__name__)

_RETRY_BACKOFF_SECONDS = (30, 120, 300)
_STALE_LEASE_SECONDS = 90
_HEARTBEAT_INTERVAL_SECONDS = 15

INTAKE_WORKER_TASK_TYPES = ("INTAKE_INTERPRET_DOCUMENT",)
SPECIALIST_WORKER_TASK_TYPES = (
    "EVIDENCE_PROCESS_PACKAGE",
    "EVIDENCE_REWORK",
    "EVIDENCE_INCREMENTAL_UPDATE",
    "EVIDENCE_RESUME_CLARIFICATION",
    "VERIFICATION_START",
    "VERIFICATION_RESUME_THREAD",
    "VERIFICATION_RESUME_CLARIFICATION",
    "CASE_INITIAL_ASSESSMENT",
    "CASE_RESUME_INITIAL_ASSESSMENT",
    "CASE_FINAL_ASSESSMENT",
    "CASE_REASSESSMENT",
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TaskCoordinatorService:
    """Single shared coordination service for workflow state, outbox, dependencies, and dispatch."""

    def __init__(self, db: Session, neo4j_client: Neo4jClient | None = None) -> None:
        self.db = db
        self.neo4j_client = neo4j_client

    # ------------------------------------------------------------------
    # Authoritative BusinessWorkflowRecord lifecycle
    # ------------------------------------------------------------------
    def ensure_workflow(
        self,
        *,
        workflow_id: str,
        business_id: str,
        workflow_mode: str = "FIRST_TIME",
        supersede_existing: bool = False,
    ) -> BusinessWorkflowRecord:
        """Ensure a BusinessWorkflowRecord exists, enforcing one active workflow per business."""
        if business_id == "__ORPHANED_LEGACY__":
            raise BusinessScopeViolationError("Cannot create or activate workflow for quarantined orphan business.")

        existing = self.db.scalar(
            select(BusinessWorkflowRecord).where(BusinessWorkflowRecord.workflow_id == workflow_id)
        )
        if existing is not None:
            return existing

        active = self.db.scalar(
            select(BusinessWorkflowRecord)
            .where(
                BusinessWorkflowRecord.business_id == business_id,
                BusinessWorkflowRecord.is_active.is_(True),
            )
            .with_for_update()
        )
        if active is not None:
            if supersede_existing:
                active.is_active = False
                active.overall_status = "SUPERSEDED"
                active.superseded_by_workflow_id = workflow_id
                self.db.flush()
            else:
                raise OrchestratorHandoffError(
                    f"Business '{business_id}' already has active workflow '{active.workflow_id}'."
                )

        wf = BusinessWorkflowRecord(
            workflow_id=workflow_id,
            business_id=business_id,
            workflow_mode=workflow_mode,
            overall_status="INTAKE_IN_PROGRESS",
            is_active=True,
        )
        self.db.add(wf)
        self.db.flush()
        return wf

    def _lock_workflow(self, workflow_id: str) -> BusinessWorkflowRecord | None:
        return self.db.scalar(
            select(BusinessWorkflowRecord)
            .where(BusinessWorkflowRecord.workflow_id == workflow_id)
            .with_for_update()
        )

    # ------------------------------------------------------------------
    # Dependency DAG validation & release
    # ------------------------------------------------------------------
    def _would_create_cycle(self, dependent_task_id: str, prerequisite_ids: list[str]) -> bool:
        """Bounded BFS reachability check preventing multi-hop dependency cycles."""
        if dependent_task_id in prerequisite_ids:
            return True
        visited: set[str] = set()
        queue: deque[str] = deque(prerequisite_ids)
        while queue:
            cur = queue.popleft()
            if cur == dependent_task_id:
                return True
            if cur in visited:
                continue
            visited.add(cur)
            next_prereqs = self.db.scalars(
                select(AgentTaskDependencyRecord.prerequisite_task_id).where(
                    AgentTaskDependencyRecord.dependent_task_id == cur
                )
            ).all()
            queue.extend(next_prereqs)
        return False

    def _all_prerequisites_succeeded(self, dependent_task_id: str) -> bool:
        prereq_ids = list(
            self.db.scalars(
                select(AgentTaskDependencyRecord.prerequisite_task_id).where(
                    AgentTaskDependencyRecord.dependent_task_id == dependent_task_id
                )
            ).all()
        )
        if not prereq_ids:
            return True
        incomplete = self.db.scalar(
            select(AgentTaskRecord.task_id).where(
                AgentTaskRecord.task_id.in_(prereq_ids),
                AgentTaskRecord.status != "SUCCEEDED",
            )
        )
        return incomplete is None

    def release_dependent_tasks(self, finished_task_id: str) -> list[str]:
        """Transaction-safe promotion of WAITING_DEPENDENCY tasks whose prerequisites all SUCCEEDED."""
        dep_ids = sorted(
            set(
                self.db.scalars(
                    select(AgentTaskDependencyRecord.dependent_task_id).where(
                        AgentTaskDependencyRecord.prerequisite_task_id == finished_task_id
                    )
                ).all()
            )
        )
        released: list[str] = []
        for dep_id in dep_ids:
            dep_task = self.db.scalar(
                select(AgentTaskRecord)
                .where(
                    AgentTaskRecord.task_id == dep_id,
                    AgentTaskRecord.status == "WAITING_DEPENDENCY",
                )
                .with_for_update()
            )
            if dep_task is None:
                continue
            if self._all_prerequisites_succeeded(dep_id):
                dep_task.status = "PENDING"
                dep_task.next_run_at = _utcnow()
                released.append(dep_id)
        if released:
            self.db.flush()
        return released

    # ------------------------------------------------------------------
    # Transactional Outbox Creation & Claiming
    # ------------------------------------------------------------------
    def enqueue_task(
        self,
        *,
        business_id: str,
        workflow_id: str,
        originating_agent: str,
        receiving_agent: str,
        task_type: str,
        correlation_id: str,
        idempotency_key: str,
        payload: dict[str, Any] | None = None,
        related_record_ids: list[str] | None = None,
        package_version: str | None = None,
        max_attempts: int = 3,
        parent_task_id: str | None = None,
        workflow_stage: str | None = None,
        depends_on_task_ids: list[str] | None = None,
    ) -> AgentTaskRecord:
        """Create an AgentTaskRecord (and optional dependency edges) in the active DB transaction."""
        existing = self.db.scalar(
            select(AgentTaskRecord).where(
                AgentTaskRecord.idempotency_key == idempotency_key,
                AgentTaskRecord.status.in_(
                    ["WAITING_DEPENDENCY", "PENDING", "CLAIMED", "RUNNING", "RETRY_WAIT", "SUCCEEDED"]
                ),
            )
        )
        if existing is not None:
            return existing

        # Ensure parent workflow exists for FK integrity in standalone/test callers
        wf = self.db.scalar(
            select(BusinessWorkflowRecord).where(BusinessWorkflowRecord.workflow_id == workflow_id)
        )
        if wf is None and business_id != "__ORPHANED_LEGACY__":
            self.ensure_workflow(workflow_id=workflow_id, business_id=business_id, supersede_existing=True)

        clean_prereqs = sorted({str(pid).strip() for pid in (depends_on_task_ids or []) if pid})
        task_id = f"atask_{uuid.uuid4().hex[:12]}"
        if clean_prereqs and self._would_create_cycle(task_id, clean_prereqs):
            raise OrchestratorHandoffError("Cannot enqueue task: dependency cycle detected.")

        initial_status = "WAITING_DEPENDENCY" if clean_prereqs else "PENDING"
        task = AgentTaskRecord(
            task_id=task_id,
            parent_task_id=parent_task_id,
            business_id=business_id,
            workflow_id=workflow_id,
            workflow_stage=workflow_stage,
            originating_agent=originating_agent,
            receiving_agent=receiving_agent,
            task_type=task_type,
            related_record_ids_json=list(related_record_ids or []),
            correlation_id=correlation_id,
            package_version=package_version,
            idempotency_key=idempotency_key,
            payload_json=dict(payload or {}),
            status=initial_status,
            max_attempts=max_attempts,
        )
        try:
            with self.db.begin_nested():
                self.db.add(task)
                self.db.flush()
                for prereq_id in clean_prereqs:
                    self.db.add(
                        AgentTaskDependencyRecord(
                            dependent_task_id=task_id,
                            prerequisite_task_id=prereq_id,
                        )
                    )
                self.db.flush()
                # Immediate evaluation: promote in the same transaction if all prerequisites already succeeded
                if clean_prereqs and self._all_prerequisites_succeeded(task_id):
                    task.status = "PENDING"
                    self.db.flush()
            return task
        except IntegrityError:
            existing_active = self.db.scalar(
                select(AgentTaskRecord).where(
                    AgentTaskRecord.idempotency_key == idempotency_key,
                    AgentTaskRecord.status.in_(
                        ["WAITING_DEPENDENCY", "PENDING", "CLAIMED", "RUNNING", "RETRY_WAIT"]
                    ),
                )
            )
            if existing_active is not None:
                return existing_active
            raise

    def claim_next_task(
        self, *, worker_id: str, task_types: tuple[str, ...]
    ) -> AgentTaskRecord | None:
        """Atomically claim one eligible task using FOR UPDATE SKIP LOCKED."""
        now = _utcnow()
        stmt = (
            select(AgentTaskRecord)
            .where(
                AgentTaskRecord.task_type.in_(list(task_types)),
                AgentTaskRecord.status.in_(["PENDING", "RETRY_WAIT"]),
                AgentTaskRecord.next_run_at <= now,
            )
            .order_by(AgentTaskRecord.created_at.asc())
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        task = self.db.scalar(stmt)
        if task is None:
            return None
        task.status = "CLAIMED"
        task.locked_by = worker_id
        task.locked_at = now
        task.heartbeat_at = now
        self.db.commit()
        return task

    def recover_stale_tasks(self, *, stale_seconds: int = _STALE_LEASE_SECONDS) -> int:
        """Reclaim orphaned CLAIMED/RUNNING tasks whose heartbeat expired."""
        cutoff = _utcnow() - timedelta(seconds=stale_seconds)
        stale = list(
            self.db.scalars(
                select(AgentTaskRecord).where(
                    AgentTaskRecord.status.in_(["CLAIMED", "RUNNING"]),
                    AgentTaskRecord.heartbeat_at < cutoff,
                )
            ).all()
        )
        recovered = 0
        for t in stale:
            t.attempt_count += 1
            t.locked_by = None
            t.locked_at = None
            if t.attempt_count >= t.max_attempts:
                t.status = "DEAD_LETTER"
                t.error_message = "Exceeded max_attempts after stale heartbeat recovery."
            else:
                t.status = "RETRY_WAIT"
                delay = _RETRY_BACKOFF_SECONDS[min(t.attempt_count - 1, len(_RETRY_BACKOFF_SECONDS) - 1)]
                t.next_run_at = _utcnow() + timedelta(seconds=delay)
            recovered += 1
        if recovered:
            self.db.commit()
        return recovered

    def mark_case_assessments_stale(
        self,
        *,
        business_id: str,
        reason: str,
        profile_version_hash: str | None = None,
    ) -> int:
        """Mark existing CaseAssessmentRecords stale when underlying facts or transactions change."""
        rows = list(
            self.db.scalars(
                select(CaseAssessmentRecord).where(CaseAssessmentRecord.business_id == business_id)
            ).all()
        )
        updated = 0
        for row in rows:
            if profile_version_hash and row.profile_version_hash == profile_version_hash:
                continue
            row.is_stale = True
            row.stale_reason = reason
            updated += 1
        if updated:
            self.db.flush()
        return updated

    # ------------------------------------------------------------------
    # Execution with Heartbeat & Transactional Stage Fan-Out
    # ------------------------------------------------------------------
    def execute_task(
        self,
        task: AgentTaskRecord,
        *,
        llm: LLMProviderAdapter | None = None,
    ) -> dict[str, Any]:
        """Execute a claimed AgentTaskRecord with 15s heartbeat renewal and transactional fan-out."""
        stop_hb = threading.Event()

        def _heartbeat_loop() -> None:
            while not stop_hb.wait(_HEARTBEAT_INTERVAL_SECONDS):
                hb_db = SessionLocal()
                try:
                    t_row = hb_db.scalar(
                        select(AgentTaskRecord).where(AgentTaskRecord.task_id == task.task_id)
                    )
                    if t_row and t_row.status in {"CLAIMED", "RUNNING"}:
                        t_row.heartbeat_at = _utcnow()
                        hb_db.commit()
                except Exception:
                    hb_db.rollback()
                finally:
                    hb_db.close()

        hb_thread = threading.Thread(target=_heartbeat_loop, daemon=True)
        hb_thread.start()

        task.status = "RUNNING"
        task.heartbeat_at = _utcnow()
        self.db.commit()

        try:
            from app.orchestrator.outcomes import AgentOutcome, normalize_agent_outcome

            res = self._dispatch(task, llm=llm)
            if isinstance(res, dict) and "outcome" not in res:
                raw_status = (
                    res.get("status")
                    or res.get("evidence_status")
                    or res.get("overall_status")
                    or "SUCCEEDED"
                )
                res["outcome"] = normalize_agent_outcome(status=str(raw_status)).value
            task.status = "SUCCEEDED"
            task.result_json = res
            task.locked_by = None
            task.error_message = None
            self._on_task_succeeded(task, res)
            self.release_dependent_tasks(task.task_id)
            self.db.commit()
            return res
        except Exception as exc:
            from app.orchestrator.outcomes import AgentOutcome

            self.db.rollback()
            t = self.db.scalar(select(AgentTaskRecord).where(AgentTaskRecord.task_id == task.task_id))
            if t:
                t.attempt_count += 1
                t.locked_by = None
                t.locked_at = None
                t.error_message = str(exc)
                if t.attempt_count >= t.max_attempts:
                    t.status = "DEAD_LETTER"
                    t.result_json = {**(t.result_json or {}), "outcome": AgentOutcome.PERMANENT_FAILURE.value}
                    wf_row = self._lock_workflow(t.workflow_id)
                    if wf_row is not None:
                        wf_row.overall_status = "BLOCKED"
                        wf_row.is_active = True
                else:
                    t.status = "RETRY_WAIT"
                    t.result_json = {**(t.result_json or {}), "outcome": AgentOutcome.RETRYABLE_FAILURE.value}
                    delay = _RETRY_BACKOFF_SECONDS[min(t.attempt_count - 1, len(_RETRY_BACKOFF_SECONDS) - 1)]
                    t.next_run_at = _utcnow() + timedelta(seconds=delay)
                self.db.commit()
            logger.error("agent_task_failed", task_id=task.task_id, task_type=task.task_type, error=str(exc))
            raise
        finally:
            stop_hb.set()
            hb_thread.join(timeout=2.0)

    def _on_task_succeeded(self, task: AgentTaskRecord, res: dict[str, Any]) -> None:
        """Deterministic stage transition & parallel fan-out inside the task completion transaction."""
        wf = self._lock_workflow(task.workflow_id)
        if wf is None:
            return
        p = task.payload_json or {}
        settings = get_settings()

        if task.task_type == "INTAKE_INTERPRET_DOCUMENT":
            sess_id = str(p.get("session_id") or "")
            if not sess_id:
                sess = self.db.scalar(
                    select(IntakeSessionRecord).where(IntakeSessionRecord.workflow_id == task.workflow_id)
                )
                sess_id = sess.session_id if sess else ""
            if sess_id and wf.evidence_stage_status == "NOT_STARTED" and (
                p.get("auto_submit_evidence", False) or settings.auto_handoff_on_readiness
            ):
                from app.services.intake.package_builder import IntakePackageBuilder

                readiness = IntakePackageBuilder(self.db).evaluate_readiness(
                    session_id=sess_id, business_id=task.business_id
                )
                if readiness.ready:
                    wf.evidence_stage_status = "PENDING"
                    wf.overall_status = "EVIDENCE_PENDING"
                    self.enqueue_task(
                        business_id=task.business_id,
                        workflow_id=task.workflow_id,
                        originating_agent="intake_agent",
                        receiving_agent="evidence_agent",
                        task_type="EVIDENCE_PROCESS_PACKAGE",
                        correlation_id=task.correlation_id,
                        idempotency_key=f"ev_pkg_init:{task.workflow_id}",
                        payload={"session_id": sess_id},
                        related_record_ids=list(task.related_record_ids_json or []),
                        parent_task_id=task.task_id,
                        workflow_stage="EVIDENCE",
                    )
            elif sess_id and wf.active_graph_version:
                self.mark_case_assessments_stale(
                    business_id=task.business_id,
                    reason=f"New interpreted document {res.get('document_id')} in active workflow.",
                )
                wf.overall_status = "REASSESSMENT_REQUIRED"
                self.enqueue_task(
                    business_id=task.business_id,
                    workflow_id=task.workflow_id,
                    originating_agent="intake_agent",
                    receiving_agent="evidence_agent",
                    task_type="EVIDENCE_INCREMENTAL_UPDATE",
                    correlation_id=str(res.get("document_id") or task.correlation_id),
                    idempotency_key=f"ev_inc:{task.workflow_id}:{res.get('document_id')}",
                    payload={"session_id": sess_id, "document_id": res.get("document_id")},
                    related_record_ids=list(task.related_record_ids_json or []),
                    parent_task_id=task.task_id,
                    workflow_stage="EVIDENCE",
                )
            return

        if task.task_type in {"EVIDENCE_PROCESS_PACKAGE", "EVIDENCE_RESUME_CLARIFICATION"}:
            ev_run = self.db.scalar(
                select(EvidenceRunRecord).where(EvidenceRunRecord.workflow_id == task.workflow_id)
            )
            ev_status = str((ev_run.status if ev_run else None) or res.get("evidence_status") or res.get("status") or "").upper()
            gv = (ev_run.current_graph_version if ev_run else None) or res.get("graph_version") or wf.active_graph_version
            if gv:
                wf.active_graph_version = gv
            if ev_status == "AWAITING_CLARIFICATION":
                wf.evidence_stage_status = "AWAITING_CLARIFICATION"
                return
            if ev_status == "COMPLETED" and gv:
                wf.evidence_stage_status = "COMPLETED"
                # First initial completion only: never duplicate initial Case or Bravest runs
                if (
                    wf.initial_case_stage_status == "NOT_STARTED"
                    and wf.verification_stage_status == "NOT_STARTED"
                    and wf.active_verification_id is None
                ):
                    wf.initial_case_stage_status = "PENDING"
                    wf.verification_stage_status = "PENDING"
                    wf.overall_status = "PROCESSING_PARALLEL"
                    self.enqueue_task(
                        business_id=task.business_id,
                        workflow_id=task.workflow_id,
                        originating_agent="evidence_agent",
                        receiving_agent="case_agent",
                        task_type="CASE_INITIAL_ASSESSMENT",
                        correlation_id=gv,
                        idempotency_key=f"init_case:{task.workflow_id}",
                        payload={"graph_version": gv},
                        parent_task_id=task.task_id,
                        workflow_stage="INITIAL_CASE",
                    )
                    self.enqueue_task(
                        business_id=task.business_id,
                        workflow_id=task.workflow_id,
                        originating_agent="evidence_agent",
                        receiving_agent="verification_agent",
                        task_type="VERIFICATION_START",
                        correlation_id=gv,
                        idempotency_key=f"init_ver:{task.workflow_id}",
                        payload={"graph_version": gv},
                        parent_task_id=task.task_id,
                        workflow_stage="VERIFICATION",
                    )
            return

        if task.task_type in {"EVIDENCE_REWORK", "EVIDENCE_INCREMENTAL_UPDATE"}:
            new_gv = res.get("graph_version")
            if new_gv:
                wf.active_graph_version = str(new_gv)
            changed_ids = {str(x).strip() for x in (res.get("changed_record_ids") or []) if x}
            rerun_thread_ids: list[str] = []
            if wf.active_verification_id:
                from agents.verification.invalidation import select_affected_thread_ids

                inv_tasks = list(
                    self.db.scalars(
                        select(InvestigationTaskRecord).where(
                            InvestigationTaskRecord.verification_id == wf.active_verification_id
                        )
                    ).all()
                )
                if changed_ids or (task.task_type == "EVIDENCE_INCREMENTAL_UPDATE" and new_gv):
                    affected_thread_ids = set(
                        select_affected_thread_ids(
                            db=self.db,
                            verification_id=wf.active_verification_id,
                            workflow_id=task.workflow_id,
                            graph_version=wf.active_graph_version,
                            changed_ids=changed_ids,
                            thread_tasks=inv_tasks,
                        )
                    )
                    for it in inv_tasks:
                        if it.thread_id in affected_thread_ids and it.status in {"COMPLETED", "COMPLETED_QUALIFIED"}:
                            it.status = "NEEDS_RERUN"
                            rerun_thread_ids.append(it.thread_id)

                if task.task_type == "EVIDENCE_INCREMENTAL_UPDATE":
                    if rerun_thread_ids:
                        wf.verification_stage_status = "IN_PROGRESS"
                        wf.overall_status = "VERIFICATION_RUNNING"
                        wf.is_active = True
                        self.enqueue_task(
                            business_id=task.business_id,
                            workflow_id=task.workflow_id,
                            originating_agent="evidence_agent",
                            receiving_agent="verification_agent",
                            task_type="VERIFICATION_RESUME_THREAD",
                            correlation_id=wf.active_verification_id,
                            idempotency_key=f"ver_resume_ev:{task.task_id}",
                            payload={
                                "verification_id": wf.active_verification_id,
                                "graph_version": wf.active_graph_version,
                                "thread_ids": rerun_thread_ids,
                            },
                            parent_task_id=task.task_id,
                            workflow_stage="VERIFICATION",
                        )
                    elif wf.final_case_stage_status != "NOT_STARTED" or wf.initial_case_stage_status in {
                        "COMPLETED",
                        "COMPLETED_QUALIFIED",
                    }:
                        wf.final_case_stage_status = "PENDING"
                        wf.overall_status = "REASSESSMENT_REQUIRED"
                        wf.is_active = True
                        self.enqueue_task(
                            business_id=task.business_id,
                            workflow_id=task.workflow_id,
                            originating_agent="evidence_agent",
                            receiving_agent="case_agent",
                            task_type="CASE_REASSESSMENT",
                            correlation_id=wf.active_verification_id,
                            idempotency_key=f"case_reassess_ev:{task.task_id}",
                            payload={
                                "graph_version": wf.active_graph_version,
                                "verification_id": wf.active_verification_id,
                            },
                            parent_task_id=task.task_id,
                            workflow_stage="FINAL_CASE",
                        )
            return

        if task.task_type in {"VERIFICATION_START", "VERIFICATION_RESUME_THREAD", "VERIFICATION_RESUME_CLARIFICATION"}:
            ver_id = str(res.get("verification_id") or wf.active_verification_id or "")
            if ver_id:
                wf.active_verification_id = ver_id
            vrun = (
                self.db.scalar(
                    select(VerificationRunRecord).where(VerificationRunRecord.verification_id == ver_id)
                )
                if ver_id
                else None
            )
            if vrun is None:
                return
            v_status = str(vrun.status or "").upper()
            # Guard: do not mark verification complete while Evidence rework is pending,
            # or while clarification is pending without a qualified snapshot.
            blocking_statuses = (
                ["AWAITING_EVIDENCE_REWORK"]
                if v_status == "COMPLETED_QUALIFIED"
                else ["AWAITING_EVIDENCE_REWORK", "AWAITING_CLARIFICATION"]
            )
            waiting_threads = self.db.scalar(
                select(InvestigationTaskRecord.task_id).where(
                    InvestigationTaskRecord.verification_id == ver_id,
                    InvestigationTaskRecord.status.in_(blocking_statuses),
                )
            )
            if waiting_threads is not None:
                wf.verification_stage_status = "IN_PROGRESS"
                return
            if v_status in {"COMPLETED", "COMPLETED_QUALIFIED", "ESCALATED"}:
                wf.verification_stage_status = v_status
                from app.services.appraisal.materiality import MaterialityPolicyEvaluator

                reader = ReadOnlyEvidenceGraphReader(self.neo4j_client) if self.neo4j_client else None
                mat = MaterialityPolicyEvaluator(self.db, graph_reader=reader).evaluate_workflow(
                    workflow_id=task.workflow_id,
                    business_id=task.business_id,
                    graph_version=wf.active_graph_version or vrun.graph_version,
                )
                if mat.can_release_final_case and wf.final_case_stage_status == "NOT_STARTED":
                    wf.final_case_stage_status = "PENDING"
                    self.enqueue_task(
                        business_id=task.business_id,
                        workflow_id=task.workflow_id,
                        originating_agent="verification_agent",
                        receiving_agent="case_agent",
                        task_type="CASE_FINAL_ASSESSMENT",
                        correlation_id=ver_id,
                        idempotency_key=f"final_case:{task.workflow_id}:{ver_id}",
                        payload={
                            "verification_id": ver_id,
                            "graph_version": wf.active_graph_version or vrun.graph_version,
                            "recommended_stage": mat.recommended_stage,
                            "disclosures": mat.disclosures,
                        },
                        parent_task_id=task.task_id,
                        workflow_stage="FINAL_CASE",
                    )
                elif mat.can_release_final_case and task.task_type in {
                    "VERIFICATION_RESUME_THREAD",
                    "VERIFICATION_RESUME_CLARIFICATION",
                }:
                    wf.final_case_stage_status = "PENDING"
                    wf.overall_status = "REASSESSMENT_REQUIRED"
                    wf.is_active = True
                    self.enqueue_task(
                        business_id=task.business_id,
                        workflow_id=task.workflow_id,
                        originating_agent="verification_agent",
                        receiving_agent="case_agent",
                        task_type="CASE_REASSESSMENT",
                        correlation_id=ver_id,
                        idempotency_key=f"case_reassess:{task.task_id}",
                        payload={
                            "verification_id": ver_id,
                            "graph_version": wf.active_graph_version or vrun.graph_version,
                            "recommended_stage": mat.recommended_stage,
                            "disclosures": mat.disclosures,
                        },
                        parent_task_id=task.task_id,
                        workflow_stage="FINAL_CASE",
                    )
                elif not mat.can_release_final_case:
                    wf.overall_status = "AWAITING_MATERIAL_CLARIFICATION"
            elif v_status == "AWAITING_CLARIFICATION":
                wf.verification_stage_status = "AWAITING_CLARIFICATION"
            return

        if task.task_type in {"CASE_INITIAL_ASSESSMENT", "CASE_RESUME_INITIAL_ASSESSMENT"}:
            if res.get("case_id"):
                wf.active_case_id = str(res["case_id"])
            status_val = str(res.get("overall_status") or "").upper()
            if status_val == "CLARIFICATION_REQUIRED":
                wf.initial_case_stage_status = "AWAITING_CLARIFICATION"
            else:
                wf.initial_case_stage_status = "COMPLETED"
                if wf.final_case_stage_status != "COMPLETED":
                    wf.overall_status = "INITIAL_DOSSIER_READY"
                    wf.is_active = True  # Explicitly keep active-workflow lock!
            return

        if task.task_type in {"CASE_FINAL_ASSESSMENT", "CASE_REASSESSMENT"}:
            if res.get("case_id"):
                wf.active_case_id = str(res["case_id"])
            sibling_tasks = list(
                self.db.scalars(
                    select(AgentTaskRecord).where(
                        AgentTaskRecord.workflow_id == task.workflow_id,
                        AgentTaskRecord.task_id != task.task_id,
                    )
                ).all()
            )
            open_statuses = {"WAITING_DEPENDENCY", "PENDING", "CLAIMED", "RUNNING", "RETRY_WAIT"}
            has_open_work = any(t.status in open_statuses for t in sibling_tasks)
            relevant_failure_types = {
                "EVIDENCE_PROCESS_PACKAGE",
                "EVIDENCE_INCREMENTAL_UPDATE",
                "EVIDENCE_REWORK",
                "VERIFICATION_START",
                "VERIFICATION_RESUME_THREAD",
                "VERIFICATION_RESUME_CLARIFICATION",
                "INTAKE_INTERPRET_DOCUMENT",
                "CASE_INITIAL_ASSESSMENT",
                "CASE_RESUME_INITIAL_ASSESSMENT",
                "CASE_FINAL_ASSESSMENT",
                "CASE_REASSESSMENT",
            }
            has_unresolved_failure = any(
                t.status in {"DEAD_LETTER", "FAILED"}
                and t.task_type in relevant_failure_types
                and not any(
                    later.status == "SUCCEEDED"
                    and later.task_type == t.task_type
                    and later.id > t.id
                    for later in sibling_tasks
                )
                for t in sibling_tasks
            )
            verification_incomplete = bool(
                wf.active_verification_id
                and wf.verification_stage_status not in {"COMPLETED", "COMPLETED_QUALIFIED", "ESCALATED"}
            )
            has_material_consistency_error = False
            if wf.active_case_id:
                latest_case = self.db.scalar(
                    select(CaseAssessmentRecord).where(CaseAssessmentRecord.case_id == wf.active_case_id)
                )
                if latest_case and latest_case.latest_version_id:
                    from app.db.models import CaseAssessmentFindingRecord

                    crit_cons = self.db.scalar(
                        select(CaseAssessmentFindingRecord).where(
                            CaseAssessmentFindingRecord.version_id == latest_case.latest_version_id,
                            CaseAssessmentFindingRecord.category == "CONSISTENCY_CHECK",
                            CaseAssessmentFindingRecord.severity == "CRITICAL",
                        )
                    )
                    if crit_cons is not None:
                        has_material_consistency_error = True
            if has_unresolved_failure or has_material_consistency_error:
                wf.final_case_stage_status = "BLOCKED"
                wf.overall_status = "BLOCKED"
                wf.is_active = True
                return
            if has_open_work or verification_incomplete:
                wf.final_case_stage_status = "REASSESSMENT_REQUIRED"
                wf.overall_status = "REASSESSMENT_REQUIRED"
                wf.is_active = True
                return
            wf.final_case_stage_status = "COMPLETED"
            wf.overall_status = "FINAL_DOSSIER_READY"
            wf.is_active = False  # Only terminal dossier state closes the workflow
            return

    def _ensure_case_record(self, *, business_id: str, workflow_id: str) -> CaseAssessmentRecord:
        case = self.db.scalar(
            select(CaseAssessmentRecord).where(
                CaseAssessmentRecord.business_id == business_id,
                CaseAssessmentRecord.workflow_id == workflow_id,
            )
        )
        if case is None:
            case = self.db.scalar(
                select(CaseAssessmentRecord).where(CaseAssessmentRecord.business_id == business_id)
            )
        from decimal import Decimal, InvalidOperation
        import re
        from app.db.models import BusinessProfileFactRecord

        req_amount = Decimal("0.00")
        req_tenure = 12
        req_purpose = "Working capital / business expansion"
        has_declared_amount = False

        credit_facts = list(
            self.db.scalars(
                select(BusinessProfileFactRecord).where(
                    BusinessProfileFactRecord.business_id == business_id,
                    BusinessProfileFactRecord.domain == "credit_requirements",
                    BusinessProfileFactRecord.availability_status == "KNOWN",
                    BusinessProfileFactRecord.is_current.is_(True),
                )
            ).all()
        )
        for cf in credit_facts:
            val = cf.value_json
            if (
                cf.field_path
                in {
                    "credit_requirements.loan_amount_requested",
                    "credit_requirements.requested_amount",
                    "credit_requirements.loan_amount",
                    "credit_requirements.amount",
                }
                and val not in (None, "")
            ):
                cleaned = re.sub(r"[^\d.]", "", str(val))
                if cleaned:
                    try:
                        parsed = Decimal(cleaned)
                        if parsed > Decimal("0"):
                            req_amount = parsed.quantize(Decimal("0.01"))
                            has_declared_amount = True
                    except InvalidOperation:
                        pass
            elif (
                cf.field_path
                in {"credit_requirements.purpose", "credit_requirements.loan_purpose"}
                and isinstance(val, str)
                and val.strip()
            ):
                req_purpose = val.strip()
            elif cf.field_path in {"credit_requirements.tenure_months", "credit_requirements.loan_tenure_months"} and val not in (None, ""):
                digits = re.sub(r"[^\d]", "", str(val))
                if digits:
                    t_val = int(digits)
                    if 1 <= t_val <= 360:
                        req_tenure = t_val

        if case is None:
            case = CaseAssessmentRecord(
                case_id=f"case_{uuid.uuid4().hex[:12]}",
                business_id=business_id,
                workflow_id=workflow_id,
                loan_purpose=req_purpose,
                requested_amount=req_amount,
                requested_tenure_months=req_tenure,
                proposed_interest_rate_pct=Decimal("12.0000"),
                status="PENDING",
            )
            self.db.add(case)
            self.db.flush()
        elif has_declared_amount and case.requested_amount != req_amount:
            case.requested_amount = req_amount
            case.loan_purpose = req_purpose
            case.requested_tenure_months = req_tenure
            self.db.flush()
        return case

    def _dispatch(self, task: AgentTaskRecord, *, llm: LLMProviderAdapter | None = None) -> dict[str, Any]:
        p = task.payload_json or {}

        if task.task_type == "INTAKE_INTERPRET_DOCUMENT":
            from app.services.intake.document_interpreter import IntakeDocumentInterpreterService

            doc_id = str(p["document_id"])
            doc = IntakeDocumentInterpreterService(self.db, llm=llm).interpret_document(document_id=doc_id)
            return {
                "document_id": doc.document_id,
                "session_id": doc.session_id,
                "interpretation_status": doc.interpretation_status,
            }

        if task.task_type == "EVIDENCE_PROCESS_PACKAGE":
            from app.orchestrator.intake_orchestrator import IntakeOrchestratorBridge

            session_id = str(p["session_id"])
            return IntakeOrchestratorBridge(self.db, neo4j_client=self.neo4j_client).submit_intake_to_evidence(
                session_id=session_id,
                business_id=task.business_id,
                trigger_evidence_agent=self.neo4j_client is not None,
                llm=llm,
            )

        if task.task_type == "EVIDENCE_INCREMENTAL_UPDATE":
            if self.neo4j_client is None:
                raise RuntimeError("Neo4jClient is required for EVIDENCE_INCREMENTAL_UPDATE.")
            from agents.evidence.runtime import EvidenceAgentRuntime
            from app.services.intake.package_builder import IntakePackageBuilder

            session_id = str(p["session_id"])
            pkg = IntakePackageBuilder(self.db).build(session_id=session_id, business_id=task.business_id)
            return EvidenceAgentRuntime(db=self.db, neo4j_client=self.neo4j_client).apply_incremental_update(
                intake=pkg,
                document_id=str(p["document_id"]) if p.get("document_id") else None,
                llm=llm,
            )

        if task.task_type == "EVIDENCE_REWORK":
            if self.neo4j_client is None:
                raise RuntimeError("Neo4jClient is required for EVIDENCE_REWORK.")
            from agents.evidence.runtime import EvidenceAgentRuntime

            msg_id = str(p["message_id"])
            out = EvidenceAgentRuntime(self.db, self.neo4j_client).respond_to_cross_examination(
                message_id=msg_id,
                llm=llm,
            )
            return out

        if task.task_type == "EVIDENCE_RESUME_CLARIFICATION":
            if self.neo4j_client is None:
                raise RuntimeError("Neo4jClient is required for EVIDENCE_RESUME_CLARIFICATION.")
            from agents.evidence.runtime import EvidenceAgentRuntime

            run = EvidenceAgentRuntime(self.db, self.neo4j_client).resume_with_clarification(
                workflow_id=task.workflow_id,
                clarification_id=str(p["clarification_id"]),
                owner_response=str(p["owner_response"]),
                provenance=p.get("provenance"),
            )
            return {
                "workflow_id": run.workflow_id,
                "status": run.status,
                "graph_version": run.current_graph_version,
            }

        if task.task_type == "VERIFICATION_START":
            if self.neo4j_client is None:
                raise RuntimeError("Neo4jClient is required for VERIFICATION_START.")
            from agents.verification.runtime import VerificationAgentRuntime

            vrun = VerificationAgentRuntime(self.db, self.neo4j_client).start(
                workflow_id=task.workflow_id,
                graph_version=p.get("graph_version"),
                llm=llm,
            )
            return {"verification_id": vrun.verification_id, "status": vrun.status}

        if task.task_type == "VERIFICATION_RESUME_CLARIFICATION":
            if self.neo4j_client is None:
                raise RuntimeError(f"Neo4jClient is required for {task.task_type}.")
            from agents.verification.runtime import VerificationAgentRuntime

            vrun = VerificationAgentRuntime(self.db, self.neo4j_client).resume_with_clarification(
                verification_id=str(p["verification_id"]),
                clarification_id=str(p["clarification_id"]),
                owner_response=str(p["owner_response"]),
                responder_identity=str(p.get("responder_identity") or "owner"),
                attachment_refs=list(p.get("attachment_refs") or []),
                provenance=p.get("provenance"),
                llm=llm,
            )
            return {"verification_id": vrun.verification_id, "status": vrun.status}

        if task.task_type == "VERIFICATION_RESUME_THREAD":
            if self.neo4j_client is None:
                raise RuntimeError(f"Neo4jClient is required for {task.task_type}.")
            from agents.verification.runtime import VerificationAgentRuntime

            vrun = VerificationAgentRuntime(self.db, self.neo4j_client).resume_threads_for_graph_update(
                verification_id=str(p["verification_id"]),
                graph_version=str(p["graph_version"]) if p.get("graph_version") else None,
                thread_ids=[str(t) for t in (p.get("thread_ids") or []) if t] or None,
                llm=llm,
            )
            return {
                "verification_id": vrun.verification_id,
                "status": vrun.status,
                "graph_version": vrun.graph_version,
            }

        if task.task_type in {
            "CASE_INITIAL_ASSESSMENT",
            "CASE_RESUME_INITIAL_ASSESSMENT",
            "CASE_FINAL_ASSESSMENT",
            "CASE_REASSESSMENT",
        }:
            if self.neo4j_client is None:
                raise RuntimeError(f"Neo4jClient is required for {task.task_type}.")
            from app.orchestrator.case_orchestrator import CaseOrchestrator

            case = self._ensure_case_record(business_id=task.business_id, workflow_id=task.workflow_id)
            orch = CaseOrchestrator(
                self.db,
                graph_reader=ReadOnlyEvidenceGraphReader(self.neo4j_client),
                llm=llm,
                neo4j_client=self.neo4j_client,
            )
            if task.task_type == "CASE_INITIAL_ASSESSMENT":
                res = orch.execute_initial_assessment(
                    case=case,
                    graph_version=str(p["graph_version"]),
                    idempotency_key=task.idempotency_key,
                )
            elif task.task_type == "CASE_RESUME_INITIAL_ASSESSMENT":
                exec_id = str(p.get("execution_id") or "")
                res = orch.resume_initial_assessment(
                    case=case,
                    execution_id=exec_id,
                    clarification_id=str(p.get("clarification_id") or ""),
                    owner_response=str(p.get("owner_response") or ""),
                )
            else:
                res = orch.execute_reassessment(
                    case=case,
                    verification_id=p.get("verification_id"),
                    run_bravest=bool(p.get("run_bravest", False)),
                    target_graph_version=p.get("graph_version"),
                    idempotency_key=task.idempotency_key,
                )
            case.is_stale = False
            case.stale_reason = None
            return {"case_id": res.case_id, "overall_status": res.overall_status}

        raise RuntimeError(f"Unsupported AgentTaskRecord task_type '{task.task_type}'.")

    def list_tasks(
        self,
        *,
        status: str | None = None,
        business_id: str | None = None,
    ) -> list[AgentTaskRecord]:
        stmt = select(AgentTaskRecord)
        if status:
            stmt = stmt.where(AgentTaskRecord.status == status)
        if business_id:
            stmt = stmt.where(AgentTaskRecord.business_id == business_id)
        return list(self.db.scalars(stmt.order_by(AgentTaskRecord.id.desc())).all())
