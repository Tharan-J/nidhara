"""Verification Agent Agent Runtime — orchestrates LangGraph verification, persistence, and resume."""

from datetime import datetime
import time
from typing import Any, Callable
import uuid
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from agents.verification.graph_flow import build_verification_coordinator_graph
from agents.verification.state import InvestigationThreadState, VerificationWorkflowState
from agents.verification.subgraph import build_investigation_subgraph
from agents.verification.tools import build_verification_tool_registry
from agents.verification.tools.registry import VerificationToolContext
from app.core.config import get_settings
from app.core.exceptions import OrchestratorHandoffError, VerificationWorkflowError
from app.core.logging import get_logger
from app.db.models import (
    ClarificationRequestRecord,
    CrossInvestigationConflictRecord,
    EvidenceRunRecord,
    IntakePackageRecord,
    InvestigationFindingRecord,
    InvestigationTaskRecord,
    OwnerApprovalRecord,
    OwnerResponseRecord,
    VerificationPackageRecord,
    VerificationRunRecord,
)
from app.graph.client import Neo4jClient
from app.graph.read_only import ReadOnlyEvidenceGraphReader
from app.llm.base import LLMProviderAdapter
from app.llm.gemini_adapter import GeminiProviderAdapter
from app.llm.usage_tracker import LLMUsageTracker
from app.orchestrator.verification_orchestrator import (
    VerificationOrchestratorService,
    get_pending_clarification_ids,
)
from app.schemas.intake import IntakePackage
from app.schemas.verification import ClarificationStatus, OwnerReviewStatus
from app.services.dossier import DossierGeneratorService
from app.services.verification_audit import VerificationAuditService

logger = get_logger(__name__)


class VerificationAgentRuntime:
    """Runs, pauses, resumes, and synthesizes Nidhara Verification Agent verification workflows."""

    def __init__(self, db: Session, neo4j_client: Neo4jClient) -> None:
        self.db = db
        self.neo4j_client = neo4j_client

    def _load_intake(self, workflow_id: str) -> IntakePackage | None:
        pkg_record = self.db.scalar(
            select(IntakePackageRecord).where(IntakePackageRecord.workflow_id == workflow_id)
        )
        if pkg_record is None:
            return None
        return IntakePackage.model_validate(pkg_record.payload_json)

    def start(
        self,
        *,
        workflow_id: str,
        graph_version: str | None = None,
        llm: LLMProviderAdapter | None = None,
        evidence_llm: LLMProviderAdapter | None = None,
        session_factory: Callable[[], Session] | None = None,
        deadline_monotonic: float | None = None,
    ) -> VerificationRunRecord:
        """Start Verification Agent verification for a submitted Evidence Agent VerificationPackage."""
        stmt = select(VerificationPackageRecord).where(
            VerificationPackageRecord.workflow_id == workflow_id
        )
        if graph_version:
            stmt = stmt.where(VerificationPackageRecord.graph_version == graph_version)
        vp_record = self.db.scalar(stmt.order_by(desc(VerificationPackageRecord.id)))
        if vp_record is None:
            raise VerificationWorkflowError(
                f"No VerificationPackage found for workflow_id='{workflow_id}'."
            )

        verification_id = f"ver_{uuid.uuid4().hex[:12]}"
        run = VerificationRunRecord(
            verification_id=verification_id,
            workflow_id=workflow_id,
            business_id=vp_record.business_id,
            graph_version=vp_record.graph_version,
            status="RUNNING",
        )
        self.db.add(run)
        self.db.commit()

        intake = self._load_intake(workflow_id)
        active_llm = llm or GeminiProviderAdapter(workload="verification")
        registry = build_verification_tool_registry()
        graph_reader = ReadOnlyEvidenceGraphReader(self.neo4j_client)
        orchestrator = VerificationOrchestratorService(self.db)

        settings = get_settings()
        compiled = build_verification_coordinator_graph(
            llm=active_llm,
            registry=registry,
            db=self.db,
            graph_reader=graph_reader,
            intake=intake,
            orchestrator=orchestrator,
            session_factory=session_factory,
            neo4j_client=self.neo4j_client,
            evidence_llm=evidence_llm,
            deadline_monotonic=(
                deadline_monotonic
                if deadline_monotonic is not None
                else (time.monotonic() + float(settings.verification_agent_execution_timeout_seconds))
            ),
        )

        initial_state: VerificationWorkflowState = {
            "verification_id": verification_id,
            "workflow_id": workflow_id,
            "business_id": vp_record.business_id,
            "graph_version": vp_record.graph_version,
            "verification_package": vp_record.package_json,
            "business_context": {},
            "investigation_plan": [],
            "thread_results": [],
            "conflicts": [],
            "pending_clarification_id": None,
            "pending_clarification_ids": [],
            "pending_evidence_message_id": None,
            "resumed_clarification_context": None,
            "cross_exam_rounds": 0,
            "threads_to_recheck": [],
            "dispatched_task_ids": [],
            "dynamic_dispatch_rounds": 0,
            "conflict_resolution_rounds": 0,
            "status": "RUNNING",
            "iterations": 0,
            "tool_calls_count": 0,
            "dossier_id": None,
            "error_message": None,
            "messages": [],
            "pending_tool_calls": [],
        }

        try:
            final_state = compiled.invoke(
                initial_state,
                config={"recursion_limit": settings.verification_agent_max_iterations * 3 + 10},
            )
            run.status = self._effective_run_status(
                verification_id=verification_id,
                candidate_status=final_state["status"],
            )
            run.graph_version = final_state["graph_version"]
            run.iterations = final_state["iterations"]
            run.tool_calls_count = final_state["tool_calls_count"]
            run.pending_clarification_id = final_state.get("pending_clarification_id") or self._next_pending_clarification_id(verification_id)
            run.pending_evidence_message_id = final_state.get("pending_evidence_message_id")
            run.error_message = None
            self.db.commit()
            return run
        except Exception as exc:
            logger.error(
                "verification_agent_execution_failed",
                verification_id=verification_id,
                error=str(exc),
            )
            run.status = "FAILED"
            run.error_message = str(exc)
            self.db.commit()
            raise

    def resume_with_clarification(
        self,
        *,
        verification_id: str,
        clarification_id: str,
        owner_response: str,
        responder_identity: str,
        disposition: ClarificationStatus = ClarificationStatus.OWNER_RESPONDED,
        attachment_refs: list[str] | None = None,
        responded_at: datetime | None = None,
        provenance: dict[str, Any] | None = None,
        llm: LLMProviderAdapter | None = None,
        evidence_llm: LLMProviderAdapter | None = None,
        session_factory: Callable[[], Session] | None = None,
        deadline_monotonic: float | None = None,
    ) -> VerificationRunRecord:
        """Resume a paused Verification Agent run after Intake Agent supplies an actual owner response."""
        run = self.db.scalar(
            select(VerificationRunRecord).where(
                VerificationRunRecord.verification_id == verification_id
            )
        )
        if run is None:
            raise OrchestratorHandoffError(f"Verification run '{verification_id}' not found.")

        clar_lookup = self.db.scalar(
            select(ClarificationRequestRecord).where(
                ClarificationRequestRecord.clarification_id == clarification_id
            )
        )
        if clar_lookup is None:
            raise OrchestratorHandoffError(f"Clarification '{clarification_id}' not found.")
        if clar_lookup.workflow_id != run.workflow_id or (
            clar_lookup.verification_id is not None and clar_lookup.verification_id != verification_id
        ):
            raise OrchestratorHandoffError(
                f"Clarification '{clarification_id}' does not belong to verification '{verification_id}'."
            )

        if run.status in {"FAILED", "COMPLETED"}:
            persisted_resp = self.db.scalar(
                select(OwnerResponseRecord).where(
                    OwnerResponseRecord.clarification_id == clarification_id
                )
            )
            if (
                clar_lookup.status == ClarificationStatus.PENDING.value
                or (
                    persisted_resp is None
                    and clar_lookup.status != ClarificationStatus.EXPIRED_OR_CANCELLED.value
                )
            ):
                raise OrchestratorHandoffError(
                    f"Verification '{verification_id}' is in status '{run.status}' and cannot resume "
                    f"clarification '{clarification_id}' without a persisted owner response."
                )
        elif run.status not in {"AWAITING_CLARIFICATION", "COMPLETED_QUALIFIED"}:
            raise OrchestratorHandoffError(
                f"Verification '{verification_id}' is in status '{run.status}', not AWAITING_CLARIFICATION."
            )

        orchestrator = VerificationOrchestratorService(self.db)
        clar_record = orchestrator.supply_owner_clarification_response(
            clarification_id=clarification_id,
            business_id=run.business_id,
            owner_response=owner_response,
            responder_identity=responder_identity,
            disposition=disposition,
            attachment_refs=attachment_refs,
            responded_at=responded_at,
            provenance=provenance,
            verification_id=verification_id,
        )
        # Commit owner response before reassessment or coordinator resumption.
        self.db.commit()

        audit = VerificationAuditService(self.db)
        active_gv = run.graph_version

        # 1. Identify matched task/thread (with legacy fallback only when task_id & thread_id are null)
        affected_tasks: list[InvestigationTaskRecord] = []
        if clar_record.task_id:
            matched = self.db.scalar(
                select(InvestigationTaskRecord).where(
                    InvestigationTaskRecord.verification_id == verification_id,
                    InvestigationTaskRecord.task_id == clar_record.task_id,
                )
            )
            if matched is not None:
                affected_tasks = [matched]
        elif clar_record.thread_id:
            affected_tasks = list(
                self.db.scalars(
                    select(InvestigationTaskRecord)
                    .where(
                        InvestigationTaskRecord.verification_id == verification_id,
                        InvestigationTaskRecord.thread_id == clar_record.thread_id,
                    )
                    .order_by(InvestigationTaskRecord.id)
                ).all()
            )
        else:
            # Legacy fallback for historical ClarificationRequestRecords without task_id/thread_id
            affected_tasks = list(
                self.db.scalars(
                    select(InvestigationTaskRecord).where(
                        InvestigationTaskRecord.verification_id == verification_id,
                        InvestigationTaskRecord.status == "AWAITING_CLARIFICATION",
                    )
                ).all()
            )
            if not affected_tasks:
                affected_tasks = list(
                    self.db.scalars(
                        select(InvestigationTaskRecord)
                        .where(InvestigationTaskRecord.verification_id == verification_id)
                        .order_by(InvestigationTaskRecord.id)
                        .limit(1)
                    ).all()
                )

        affected_findings = self.db.scalars(
            select(InvestigationFindingRecord).where(
                InvestigationFindingRecord.verification_id == verification_id
            )
        ).all()
        affected_ids = set(clar_record.affected_record_ids_json or [])

        # 2. If EvidenceRunRecord exists and owner provided substantive info, route reassessment via Evidence Agent
        ev_run = self.db.scalar(
            select(EvidenceRunRecord).where(EvidenceRunRecord.workflow_id == run.workflow_id)
        )
        if ev_run is not None and disposition not in {
            ClarificationStatus.OWNER_UNAVAILABLE,
            ClarificationStatus.EXPIRED_OR_CANCELLED,
        }:
            reassess = orchestrator.submit_evidence_reassessment(
                verification_id=verification_id,
                workflow_id=run.workflow_id,
                business_id=run.business_id,
                graph_version=active_gv,
                reassessment_type="owner_clarification_reassessment",
                target_ids=list(affected_ids) or [clarification_id],
                question_text=(
                    f"Owner clarification '{clarification_id}' received ({disposition.value}): "
                    f"{owner_response}. Reassess affected graph relationships as T4 owner-declared context."
                ),
                reason_text=clar_record.why_it_matters or "Owner clarification response received.",
                required_evidence_text="Owner clarification response and any attached documents (remain T4).",
            )
            dispatched = orchestrator.dispatch_pending_evidence_messages(
                verification_id=verification_id,
                neo4j_client=self.neo4j_client,
                llm=evidence_llm,
            )
            for msg in dispatched:
                if msg.resulting_graph_version:
                    active_gv = msg.resulting_graph_version

        # 3. Update finding history on affected findings
        for f in affected_findings:
            ev_tokens = {s.strip() for s in f.supporting_evidence_refs_csv.split(",") if s.strip()}
            cl_tokens = {s.strip() for s in f.claim_references_csv.split(",") if s.strip()}
            if not affected_ids or (affected_ids & (ev_tokens | cl_tokens)):
                audit.update_finding_with_history(
                    finding_id=f.finding_id,
                    business_id=run.business_id,
                    new_status=f.finding_status,
                    change_reason=(
                        f"Reassessed after owner clarification '{clarification_id}' "
                        f"({disposition.value}; remains owner assertion T4)."
                    ),
                    changed_by_agent="verification_agent_coordinator",
                    graph_version=active_gv,
                )

        return self._invoke_thread_resumption(
            run=run,
            active_gv=active_gv,
            affected_tasks=affected_tasks,
            orchestrator=orchestrator,
            llm=llm,
            evidence_llm=evidence_llm,
            session_factory=session_factory,
            resumed_clarification_context={
                "clarification_id": clarification_id,
                "disposition": disposition.value,
                "owner_response": owner_response,
            },
            failure_context={"clarification_id": clarification_id},
            deadline_monotonic=deadline_monotonic,
        )

    def resume_threads_for_graph_update(
        self,
        *,
        verification_id: str,
        graph_version: str | None = None,
        thread_ids: list[str] | None = None,
        llm: LLMProviderAdapter | None = None,
        evidence_llm: LLMProviderAdapter | None = None,
        session_factory: Callable[[], Session] | None = None,
    ) -> VerificationRunRecord:
        """Rerun verification threads marked NEEDS_RERUN (or specified) against a newer graph version."""
        run = self.db.scalar(
            select(VerificationRunRecord).where(
                VerificationRunRecord.verification_id == verification_id
            )
        )
        if run is None:
            raise VerificationWorkflowError(f"Verification run '{verification_id}' not found.")

        active_gv = graph_version or run.graph_version
        all_tasks = self.db.scalars(
            select(InvestigationTaskRecord)
            .where(InvestigationTaskRecord.verification_id == verification_id)
            .order_by(InvestigationTaskRecord.id)
        ).all()

        requested_threads = {str(t).strip() for t in (thread_ids or []) if str(t).strip()}
        affected_tasks = [
            t
            for t in all_tasks
            if (requested_threads and t.thread_id in requested_threads)
            or (not requested_threads and t.status == "NEEDS_RERUN")
        ]
        if not affected_tasks:
            run.graph_version = active_gv
            run.error_message = None
            self.db.commit()
            return run

        for t in affected_tasks:
            t.status = "PENDING"
            t.error_message = None
        run.status = "INVESTIGATING"
        run.graph_version = active_gv
        self.db.commit()

        orchestrator = VerificationOrchestratorService(self.db)
        return self._invoke_thread_resumption(
            run=run,
            active_gv=active_gv,
            affected_tasks=affected_tasks,
            orchestrator=orchestrator,
            llm=llm,
            evidence_llm=evidence_llm,
            session_factory=session_factory,
            resumed_clarification_context=None,
            failure_context={"graph_version": active_gv, "thread_ids": [t.thread_id for t in affected_tasks]},
        )

    def _invoke_thread_resumption(
        self,
        *,
        run: VerificationRunRecord,
        active_gv: str,
        affected_tasks: list[InvestigationTaskRecord],
        orchestrator: VerificationOrchestratorService,
        llm: LLMProviderAdapter | None,
        evidence_llm: LLMProviderAdapter | None,
        session_factory: Callable[[], Session] | None,
        resumed_clarification_context: dict[str, Any] | None,
        failure_context: dict[str, Any],
        deadline_monotonic: float | None = None,
    ) -> VerificationRunRecord:
        verification_id = run.verification_id
        # Reconstruct VerificationWorkflowState and resume coordinator at dispatch_threads
        intake = self._load_intake(run.workflow_id)
        active_llm = llm or GeminiProviderAdapter(workload="verification")
        registry = build_verification_tool_registry()
        graph_reader = ReadOnlyEvidenceGraphReader(self.neo4j_client)
        settings = get_settings()

        vp_record = self.db.scalar(
            select(VerificationPackageRecord)
            .where(
                VerificationPackageRecord.workflow_id == run.workflow_id,
                VerificationPackageRecord.graph_version == active_gv,
            )
            .order_by(desc(VerificationPackageRecord.id))
        )
        if vp_record is None:
            vp_record = self.db.scalar(
                select(VerificationPackageRecord)
                .where(VerificationPackageRecord.workflow_id == run.workflow_id)
                .order_by(desc(VerificationPackageRecord.id))
            )
        vp_json = vp_record.package_json if vp_record is not None else {}

        all_tasks = self.db.scalars(
            select(InvestigationTaskRecord)
            .where(InvestigationTaskRecord.verification_id == verification_id)
            .order_by(InvestigationTaskRecord.id)
        ).all()
        affected_task_ids = {t.task_id for t in affected_tasks}
        threads_to_recheck = [t.thread_id for t in affected_tasks]
        dispatched_task_ids = [
            t.task_id
            for t in all_tasks
            if t.status != "PENDING" and t.task_id not in affected_task_ids
        ]
        investigation_plan = [
            {
                "task_id": t.task_id,
                "thread_id": t.thread_id,
                "thread_type": t.thread_type,
                "objective": t.objective,
                "reason": t.reason,
                "priority": t.priority,
                "target_entities": [e for e in t.target_entities_csv.split(",") if e],
            }
            for t in all_tasks
        ]
        thread_results = [
            {
                "thread_id": t.thread_id,
                "thread_type": t.thread_type,
                "task_id": t.task_id,
                "status": t.status,
                "iterations": 0,
                "tool_calls_count": 0,
                "visited_nodes": [],
                "visited_relationships": [],
                "pending_clarification_id": None,
                "pending_evidence_message_id": None,
                "escalated_for_review": t.status == "ESCALATED",
            }
            for t in all_tasks
            if t.task_id not in affected_task_ids and t.status != "PENDING"
        ]
        existing_conflicts = self.db.scalars(
            select(CrossInvestigationConflictRecord)
            .where(CrossInvestigationConflictRecord.verification_id == verification_id)
            .order_by(CrossInvestigationConflictRecord.id)
        ).all()
        conflicts_state = [
            {
                "conflict_id": c.conflict_id,
                "conflict_type": c.conflict_type,
                "resolution_status": c.resolution_status,
                "finding_a_id": c.finding_a_id,
                "finding_b_id": c.finding_b_id,
            }
            for c in existing_conflicts
        ]
        overview = graph_reader.get_graph_overview(
            business_id=run.business_id,
            graph_version=active_gv,
        )
        business_context = {
            "graph_overview": overview,
            "unresolved_relationships_count": len(vp_json.get("unresolved_relationships", [])),
            "duplicate_candidates_count": len(vp_json.get("duplicate_candidates", [])),
            "construction_warnings": vp_json.get("construction_warnings", []),
            "business_profile": (
                intake.business_profile.model_dump(mode="json") if intake else {}
            ),
        }

        compiled = build_verification_coordinator_graph(
            llm=active_llm,
            registry=registry,
            db=self.db,
            graph_reader=graph_reader,
            intake=intake,
            orchestrator=orchestrator,
            session_factory=session_factory,
            neo4j_client=self.neo4j_client,
            evidence_llm=evidence_llm,
            deadline_monotonic=(
                deadline_monotonic
                if deadline_monotonic is not None
                else (time.monotonic() + float(settings.verification_agent_execution_timeout_seconds))
            ),
        )
        remaining_pending = get_pending_clarification_ids(
            self.db,
            verification_id=verification_id,
            workflow_id=run.workflow_id,
        )
        resume_state: VerificationWorkflowState = {
            "verification_id": verification_id,
            "workflow_id": run.workflow_id,
            "business_id": run.business_id,
            "graph_version": active_gv,
            "verification_package": vp_json,
            "business_context": business_context,
            "investigation_plan": investigation_plan,
            "thread_results": thread_results,
            "conflicts": conflicts_state,
            "pending_clarification_id": remaining_pending[0] if remaining_pending else None,
            "pending_clarification_ids": remaining_pending,
            "pending_evidence_message_id": run.pending_evidence_message_id,
            "resumed_clarification_context": resumed_clarification_context,
            "cross_exam_rounds": 0,
            "threads_to_recheck": threads_to_recheck,
            "dispatched_task_ids": dispatched_task_ids,
            "dynamic_dispatch_rounds": 0,
            "conflict_resolution_rounds": 0,
            "status": "INVESTIGATING",
            "iterations": run.iterations,
            "tool_calls_count": run.tool_calls_count,
            "dossier_id": None,
            "error_message": None,
            "messages": [],
            "pending_tool_calls": [],
        }

        try:
            final_state = compiled.invoke(
                resume_state,
                config={"recursion_limit": settings.verification_agent_max_iterations * 3 + 10},
            )
            run.status = self._effective_run_status(
                verification_id=verification_id,
                candidate_status=final_state["status"],
            )
            run.graph_version = final_state["graph_version"]
            run.iterations = final_state["iterations"]
            run.tool_calls_count = final_state["tool_calls_count"]
            run.pending_clarification_id = final_state.get("pending_clarification_id") or self._next_pending_clarification_id(verification_id)
            run.pending_evidence_message_id = final_state.get("pending_evidence_message_id")
            run.error_message = None
            self.db.commit()
            return run
        except Exception as exc:
            logger.error(
                "verification_agent_resume_failed",
                verification_id=verification_id,
                **failure_context,
                error=str(exc),
            )
            self.db.rollback()
            run.status = "FAILED"
            run.error_message = str(exc)
            self.db.commit()
            raise

    def _next_pending_clarification_id(self, verification_id: str) -> str | None:
        return self.db.scalar(
            select(ClarificationRequestRecord.clarification_id)
            .where(
                ClarificationRequestRecord.verification_id == verification_id,
                ClarificationRequestRecord.status == ClarificationStatus.PENDING.value,
            )
            .order_by(ClarificationRequestRecord.id)
            .limit(1)
        )

    def _effective_run_status(self, *, verification_id: str, candidate_status: str) -> str:
        if candidate_status in {"COMPLETED", "COMPLETED_QUALIFIED"}:
            rework_thread = self.db.scalar(
                select(InvestigationTaskRecord.task_id)
                .where(
                    InvestigationTaskRecord.verification_id == verification_id,
                    InvestigationTaskRecord.status == "AWAITING_EVIDENCE_REWORK",
                )
                .limit(1)
            )
            if rework_thread is not None:
                return "AWAITING_CLARIFICATION"

            open_clar_thread = self.db.scalar(
                select(InvestigationTaskRecord.task_id)
                .where(
                    InvestigationTaskRecord.verification_id == verification_id,
                    InvestigationTaskRecord.status == "AWAITING_CLARIFICATION",
                )
                .limit(1)
            )
            has_pending_clar = open_clar_thread is not None or self._next_pending_clarification_id(verification_id) is not None
            if has_pending_clar:
                if candidate_status == "COMPLETED_QUALIFIED":
                    run = self.db.scalar(
                        select(VerificationRunRecord).where(
                            VerificationRunRecord.verification_id == verification_id
                        )
                    )
                    if run is not None:
                        from agents.verification.invalidation import can_release_qualified_snapshot

                        if can_release_qualified_snapshot(
                            db=self.db,
                            verification_id=verification_id,
                            workflow_id=run.workflow_id,
                            business_id=run.business_id,
                            graph_version=run.graph_version,
                            graph_reader=ReadOnlyEvidenceGraphReader(self.neo4j_client),
                        ):
                            return "COMPLETED_QUALIFIED"
                return "AWAITING_CLARIFICATION"
        return candidate_status

    def record_owner_interpretation_approval(
        self,
        *,
        verification_id: str,
        interpretation_id: str,
        owner_identity: str,
        approval_status: OwnerReviewStatus,
        owner_notes: str = "",
        owner_correction_text: str | None = None,
        approved_at: datetime | None = None,
    ) -> tuple[OwnerApprovalRecord, str]:
        """Record explicit owner approval/dispute and regenerate the dossier version."""
        run = self.db.scalar(
            select(VerificationRunRecord).where(
                VerificationRunRecord.verification_id == verification_id
            )
        )
        if run is None:
            raise VerificationWorkflowError(f"Verification run '{verification_id}' not found.")

        audit = VerificationAuditService(self.db)
        approval = audit.record_owner_approval(
            interpretation_id=interpretation_id,
            business_id=run.business_id,
            owner_identity=owner_identity,
            approval_status=approval_status,
            owner_notes=owner_notes,
            owner_correction_text=owner_correction_text,
            approved_at=approved_at,
        )
        intake = self._load_intake(run.workflow_id)
        dossier = DossierGeneratorService(self.db).generate_and_persist(
            verification_id=verification_id,
            graph_version=run.graph_version,
            intake=intake,
        )
        self.db.commit()
        return approval, dossier.dossier_version
