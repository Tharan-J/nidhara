"""Verification Agent Agent Runtime — orchestrates LangGraph verification, persistence, and resume."""

from datetime import datetime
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
    EvidenceRunRecord,
    IntakePackageRecord,
    InvestigationFindingRecord,
    InvestigationTaskRecord,
    OwnerApprovalRecord,
    VerificationPackageRecord,
    VerificationRunRecord,
)
from app.graph.client import Neo4jClient
from app.graph.read_only import ReadOnlyEvidenceGraphReader
from app.llm.base import LLMProviderAdapter
from app.llm.gemini_adapter import GeminiProviderAdapter
from app.llm.usage_tracker import LLMUsageTracker
from app.orchestrator.verification_orchestrator import VerificationOrchestratorService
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
        active_llm = llm or GeminiProviderAdapter()
        registry = build_verification_tool_registry()
        graph_reader = ReadOnlyEvidenceGraphReader(self.neo4j_client)
        orchestrator = VerificationOrchestratorService(self.db)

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
            "pending_evidence_message_id": None,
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

        settings = get_settings()
        try:
            final_state = compiled.invoke(
                initial_state,
                config={"recursion_limit": settings.verification_agent_max_iterations * 3 + 10},
            )
            run.status = final_state["status"]
            run.graph_version = final_state["graph_version"]
            run.iterations = final_state["iterations"]
            run.tool_calls_count = final_state["tool_calls_count"]
            run.pending_clarification_id = final_state.get("pending_clarification_id")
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
    ) -> VerificationRunRecord:
        """Resume a paused Verification Agent run after Intake Agent supplies an actual owner response."""
        run = self.db.scalar(
            select(VerificationRunRecord).where(
                VerificationRunRecord.verification_id == verification_id
            )
        )
        if run is None:
            raise OrchestratorHandoffError(f"Verification run '{verification_id}' not found.")
        if run.status != "AWAITING_CLARIFICATION":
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
        )

        audit = VerificationAuditService(self.db)
        active_gv = run.graph_version

        # 1. Identify affected tasks and findings
        affected_tasks = self.db.scalars(
            select(InvestigationTaskRecord).where(
                InvestigationTaskRecord.verification_id == verification_id,
                InvestigationTaskRecord.status == "AWAITING_CLARIFICATION",
            )
        ).all()
        if not affected_tasks:
            affected_tasks = self.db.scalars(
                select(InvestigationTaskRecord)
                .where(InvestigationTaskRecord.verification_id == verification_id)
                .order_by(InvestigationTaskRecord.id)
                .limit(1)
            ).all()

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

        # 4. Re-invoke Verification Agent subgraph for affected tasks when LLM is available
        intake = self._load_intake(run.workflow_id)
        active_llm = llm or GeminiProviderAdapter()
        registry = build_verification_tool_registry()
        graph_reader = ReadOnlyEvidenceGraphReader(self.neo4j_client)
        settings = get_settings()
        usage_tracker = LLMUsageTracker(self.db)

        for task in affected_tasks:
            ctx = VerificationToolContext(
                verification_id=verification_id,
                workflow_id=run.workflow_id,
                business_id=run.business_id,
                graph_version=active_gv,
                db=self.db,
                graph_reader=graph_reader,
                audit_service=audit,
                intake=intake,
                orchestrator=orchestrator,
                calling_agent=f"verification_agent_{task.thread_id}",
                thread_id=task.thread_id,
            )
            subgraph = build_investigation_subgraph(
                llm=active_llm,
                registry=registry,
                ctx=ctx,
                usage_tracker=usage_tracker,
            )
            thread_state: InvestigationThreadState = {
                "thread_id": task.thread_id,
                "thread_type": task.thread_type,
                "task_id": task.task_id,
                "objectives": task.objective,
                "target_entities": [e for e in task.target_entities_csv.split(",") if e],
                "visited_nodes": [],
                "visited_relationships": [],
                "retrieved_evidence_refs": [],
                "tool_execution_ids": [],
                "questions_asked": [clarification_id],
                "responses_received": [owner_response],
                "findings": [],
                "unresolved_issues": [],
                "coverage": {},
                "status": "RUNNING",
                "iterations": 0,
                "tool_calls_count": 0,
                "messages": [
                    {
                        "role": "user",
                        "content": (
                            f"Resume investigation thread '{task.thread_id}' ({task.thread_type}) "
                            f"for verification_id='{verification_id}', business_id='{run.business_id}', "
                            f"graph_version='{active_gv}', investigation_task_id='{task.task_id}'.\n"
                            f"Owner clarification '{clarification_id}' received ({disposition.value}). "
                            f"Call get_owner_response(business_id='{run.business_id}', clarification_id='{clarification_id}'), "
                            "treat it strictly as an owner assertion (OWNER_STATEMENT / T4, never independent verification), "
                            "re-examine the graph, record updated findings with record_investigation_finding, and record your decision."
                        ),
                    }
                ],
                "pending_tool_calls": [],
                "stop_action": None,
                "clarification_requested": False,
                "pending_clarification_id": None,
                "evidence_challenge_requested": False,
                "pending_evidence_message_id": None,
                "escalated_for_review": False,
            }
            final_thread = subgraph.invoke(
                thread_state,
                config={"recursion_limit": settings.verification_agent_max_thread_iterations * 3 + 10},
            )
            run.iterations += final_thread["iterations"]
            run.tool_calls_count += final_thread["tool_calls_count"]

        # 5. Regenerate dossier with updated investigation results
        dossier = DossierGeneratorService(self.db).generate_and_persist(
            verification_id=verification_id,
            graph_version=active_gv,
            intake=intake,
        )
        run.graph_version = active_gv
        run.pending_clarification_id = None
        run.active_dossier_version = dossier.dossier_version
        run.status = "COMPLETED"
        self.db.commit()
        return run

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
