"""Evidence Agent Runtime — orchestrates LangGraph execution, persistence, and resume."""

from datetime import datetime
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import IntakeValidationError, OrchestratorHandoffError
from app.core.logging import get_logger
from app.db.models import AgentMessageRecord, EvidenceRunRecord, GraphVersionRecord, IntakePackageRecord
from app.graph.client import Neo4jClient
from app.graph.repository import EvidenceGraphRepository
from app.llm.base import LLMProviderAdapter
from app.llm.gemini_adapter import GeminiProviderAdapter
from app.llm.usage_tracker import LLMUsageTracker
from app.orchestrator.interface import OrchestratorHandoffInterface
from app.schemas.intake import IntakePackage
from app.services.classification_policy import EvidenceClassificationPolicyService
from app.services.reconciliation import TransactionReconciliationService
from agents.evidence.graph_flow import build_evidence_agent_graph
from agents.evidence.state import EvidenceAgentState
from agents.evidence.tools import ToolContext, build_evidence_tool_registry

logger = get_logger(__name__)


class EvidenceAgentRuntime:
    """Runs and resumes the LLM-powered Evidence Agent."""

    def __init__(self, db: Session, neo4j_client: Neo4jClient) -> None:
        self.db = db
        self.neo4j_client = neo4j_client

    def _build_context(
        self,
        *,
        intake: IntakePackage,
        current_graph_version: str | None = None,
    ) -> ToolContext:
        return ToolContext(
            workflow_id=intake.metadata.workflow_id,
            business_id=intake.metadata.business_id,
            db=self.db,
            intake=intake,
            graph_repo=EvidenceGraphRepository(self.neo4j_client),
            classification_policy=EvidenceClassificationPolicyService(),
            reconciliation_service=TransactionReconciliationService(self.db),
            orchestrator=OrchestratorHandoffInterface(self.db),
            current_graph_version=current_graph_version,
        )

    def _execute_graph(
        self,
        *,
        run: EvidenceRunRecord,
        intake: IntakePackage,
        initial_state: EvidenceAgentState,
        llm: LLMProviderAdapter | None = None,
        ctx_out: list[ToolContext] | None = None,
    ) -> EvidenceRunRecord:
        settings = get_settings()
        active_llm = llm or GeminiProviderAdapter()
        registry = build_evidence_tool_registry()
        ctx = self._build_context(
            intake=intake, current_graph_version=run.current_graph_version
        )
        if ctx_out is not None:
            ctx_out.append(ctx)
        usage_tracker = LLMUsageTracker(self.db)

        compiled = build_evidence_agent_graph(
            llm=active_llm,
            registry=registry,
            ctx=ctx,
            usage_tracker=usage_tracker,
        )

        try:
            final_state = compiled.invoke(
                initial_state,
                config={"recursion_limit": settings.evidence_agent_max_iterations * 3 + 10},
            )
            run.status = final_state["status"]
            run.iterations = final_state["iterations"]
            run.tool_calls_count = final_state["tool_calls_count"]
            run.current_graph_version = final_state.get("graph_version")
            run.pending_clarification_id = final_state.get("pending_clarification_id")
            run.messages_json = final_state["messages"]
            run.error_message = None
            self.db.commit()
            return run
        except Exception as exc:
            logger.error(
                "evidence_agent_execution_failed",
                workflow_id=run.workflow_id,
                error=str(exc),
            )
            run.status = "FAILED"
            run.error_message = str(exc)
            self.db.commit()
            raise

    def start(self, intake: IntakePackage) -> EvidenceRunRecord:
        """Start Evidence Agent processing for a validated IntakePackage."""
        workflow_id = intake.metadata.workflow_id
        business_id = intake.metadata.business_id

        existing = self.db.scalar(
            select(EvidenceRunRecord).where(EvidenceRunRecord.workflow_id == workflow_id)
        )
        if existing is not None:
            raise IntakeValidationError(
                f"Workflow '{workflow_id}' already exists with status '{existing.status}'."
            )

        pkg_record = self.db.scalar(
            select(IntakePackageRecord).where(IntakePackageRecord.workflow_id == workflow_id)
        )
        if pkg_record is None:
            pkg_record = IntakePackageRecord(
                workflow_id=workflow_id,
                package_id=intake.metadata.package_id,
                business_id=business_id,
                payload_json=intake.model_dump(mode="json"),
            )
            self.db.add(pkg_record)

        initial_messages = [
            {
                "role": "user",
                "content": (
                    f"Process workflow_id='{workflow_id}' for business_id='{business_id}'. "
                    "Batch independent tool calls per turn where possible, construct the "
                    "evidence graph, and submit the verification package (or request clarification)."
                ),
            }
        ]

        run = EvidenceRunRecord(
            workflow_id=workflow_id,
            business_id=business_id,
            status="RUNNING",
            iterations=0,
            tool_calls_count=0,
            messages_json=initial_messages,
        )
        self.db.add(run)
        self.db.commit()

        initial_state: EvidenceAgentState = {
            "workflow_id": workflow_id,
            "business_id": business_id,
            "messages": initial_messages,
            "pending_tool_calls": [],
            "iterations": 0,
            "tool_calls_count": 0,
            "status": "RUNNING",
            "graph_version": None,
            "clarification_requested": False,
            "pending_clarification_id": None,
            "verification_submitted": False,
            "cross_exam_submitted": False,
            "error_message": None,
        }
        return self._execute_graph(run=run, intake=intake, initial_state=initial_state)

    def apply_incremental_update(
        self,
        *,
        intake: IntakePackage,
        document_id: str | None = None,
        llm: LLMProviderAdapter | None = None,
    ) -> dict[str, Any]:
        """Apply an incremental Evidence update for new documents/facts without calling start()."""
        workflow_id = intake.metadata.workflow_id
        business_id = intake.metadata.business_id

        run = self.db.scalar(
            select(EvidenceRunRecord).where(EvidenceRunRecord.workflow_id == workflow_id)
        )
        if run is None:
            created = self.start(intake)
            return {
                "workflow_id": created.workflow_id,
                "status": created.status,
                "graph_version": created.current_graph_version,
                "changed_record_ids": [r.record_id for r in intake.financial_records],
            }

        existing_pkg = self.db.scalar(
            select(IntakePackageRecord).where(IntakePackageRecord.workflow_id == workflow_id)
        )
        prev_record_ids: set[str] = set()
        if existing_pkg is not None and isinstance(existing_pkg.payload_json, dict):
            for rec in existing_pkg.payload_json.get("financial_records") or []:
                if isinstance(rec, dict) and rec.get("record_id"):
                    prev_record_ids.add(str(rec["record_id"]))

        # Identify records introduced by this document or since the last package snapshot
        changed_record_ids = [
            r.record_id
            for r in intake.financial_records
            if (document_id and r.document_id == document_id) or (r.record_id not in prev_record_ids)
        ]
        if document_id:
            changed_record_ids.append(document_id)
        changed_record_ids = list(dict.fromkeys(changed_record_ids))

        # Idempotency: if the exact same package_id already produced a submitted graph version, skip rerun
        if (
            existing_pkg is not None
            and existing_pkg.package_id == intake.metadata.package_id
            and run.status == "COMPLETED"
            and run.current_graph_version
        ):
            gv_rec = self.db.scalar(
                select(GraphVersionRecord).where(
                    GraphVersionRecord.business_id == business_id,
                    GraphVersionRecord.graph_version == run.current_graph_version,
                    GraphVersionRecord.submitted_for_verification.is_(True),
                )
            )
            if gv_rec is not None:
                return {
                    "workflow_id": workflow_id,
                    "status": run.status,
                    "graph_version": run.current_graph_version,
                    "changed_record_ids": [],
                    "idempotent_skip": True,
                }

        if existing_pkg is None:
            self.db.add(
                IntakePackageRecord(
                    workflow_id=workflow_id,
                    package_id=intake.metadata.package_id,
                    business_id=business_id,
                    payload_json=intake.model_dump(mode="json"),
                )
            )
        else:
            existing_pkg.package_id = intake.metadata.package_id
            existing_pkg.payload_json = intake.model_dump(mode="json")

        parent_gv = run.current_graph_version
        inc_msg = {
            "role": "user",
            "content": (
                f"Orchestrator Incremental Evidence Update for workflow_id='{workflow_id}', "
                f"business_id='{business_id}', parent_graph_version='{parent_gv}', "
                f"document_id='{document_id or ''}'.\n"
                "1. Call create_graph_version(parent_graph_version=..., version_reason=...) to create a new graph version.\n"
                "2. Call materialize_intake_records(graph_version=<new_gv>) so all updated documents and records are materialized.\n"
                "3. Reconcile new entities and supported relationships without fabricating links.\n"
                "4. Call submit_verification_package(graph_version=<new_gv>)."
            ),
        }
        messages = [*run.messages_json, inc_msg]
        run.status = "RUNNING"
        run.messages_json = messages
        self.db.commit()

        initial_state: EvidenceAgentState = {
            "workflow_id": workflow_id,
            "business_id": business_id,
            "messages": messages,
            "pending_tool_calls": [],
            "iterations": run.iterations,
            "tool_calls_count": run.tool_calls_count,
            "status": "RUNNING",
            "graph_version": parent_gv,
            "clarification_requested": False,
            "pending_clarification_id": None,
            "verification_submitted": False,
            "cross_exam_submitted": False,
            "error_message": None,
        }
        updated_run = self._execute_graph(
            run=run,
            intake=intake,
            initial_state=initial_state,
            llm=llm,
        )
        new_gv = updated_run.current_graph_version
        if updated_run.status != "COMPLETED" or not new_gv:
            raise OrchestratorHandoffError(
                f"Incremental Evidence update did not complete cleanly (status='{updated_run.status}', graph_version='{new_gv}')."
            )
        return {
            "workflow_id": workflow_id,
            "status": updated_run.status,
            "graph_version": new_gv,
            "changed_record_ids": changed_record_ids,
        }

    def resume_with_clarification(
        self,
        *,
        workflow_id: str,
        clarification_id: str,
        owner_response: str,
        responded_at: datetime | None = None,
        provenance: dict[str, Any] | None = None,
    ) -> EvidenceRunRecord:
        """Resume a paused Evidence Agent run after Orchestrator returns an owner clarification."""
        run = self.db.scalar(
            select(EvidenceRunRecord).where(EvidenceRunRecord.workflow_id == workflow_id)
        )
        if run is None:
            raise OrchestratorHandoffError(f"Workflow '{workflow_id}' not found.")
        if run.status != "AWAITING_CLARIFICATION":
            raise OrchestratorHandoffError(
                f"Workflow '{workflow_id}' is in status '{run.status}', not AWAITING_CLARIFICATION."
            )

        pkg_record = self.db.scalar(
            select(IntakePackageRecord).where(IntakePackageRecord.workflow_id == workflow_id)
        )
        if pkg_record is None:
            raise OrchestratorHandoffError(
                f"IntakePackage for workflow '{workflow_id}' not found."
            )
        intake = IntakePackage.model_validate(pkg_record.payload_json)

        orchestrator = OrchestratorHandoffInterface(self.db)
        orchestrator.record_owner_clarification_response(
            clarification_id=clarification_id,
            owner_response=owner_response,
            responded_at=responded_at,
            provenance=provenance,
        )

        resume_msg = {
            "role": "user",
            "content": (
                f"Orchestrator update: The Intake Agent has returned the business owner's "
                f"clarification for clarification_id='{clarification_id}'. Call "
                f"retrieve_clarification_response(clarification_id='{clarification_id}'), "
                "treat the response as owner-provided T4 context, reconsider affected "
                "relationships, update or version the graph as needed, and complete the "
                "verification handoff."
            ),
        }
        messages = [*run.messages_json, resume_msg]
        run.status = "RUNNING"
        run.pending_clarification_id = None
        run.messages_json = messages
        self.db.commit()

        initial_state: EvidenceAgentState = {
            "workflow_id": workflow_id,
            "business_id": run.business_id,
            "messages": messages,
            "pending_tool_calls": [],
            "iterations": run.iterations,
            "tool_calls_count": run.tool_calls_count,
            "status": "RUNNING",
            "graph_version": run.current_graph_version,
            "clarification_requested": False,
            "pending_clarification_id": None,
            "verification_submitted": False,
            "cross_exam_submitted": False,
            "error_message": None,
        }
        return self._execute_graph(run=run, intake=intake, initial_state=initial_state)

    def handle_cross_examination(
        self,
        *,
        message_id: str,
        llm: LLMProviderAdapter | None = None,
    ) -> AgentMessageRecord:
        """Process a Verification Agent cross-examination or reassessment request."""
        from app.orchestrator.verification_orchestrator import VerificationOrchestratorService

        msg = self.db.scalar(
            select(AgentMessageRecord).where(AgentMessageRecord.message_id == message_id)
        )
        if msg is None:
            raise OrchestratorHandoffError(f"Agent message '{message_id}' not found.")

        run = self.db.scalar(
            select(EvidenceRunRecord).where(EvidenceRunRecord.workflow_id == msg.workflow_id)
        )
        if run is None:
            raise OrchestratorHandoffError(
                f"EvidenceRunRecord for workflow '{msg.workflow_id}' not found."
            )

        pkg_record = self.db.scalar(
            select(IntakePackageRecord).where(IntakePackageRecord.workflow_id == msg.workflow_id)
        )
        if pkg_record is None:
            raise OrchestratorHandoffError(
                f"IntakePackage for workflow '{msg.workflow_id}' not found."
            )
        intake = IntakePackage.model_validate(pkg_record.payload_json)

        cross_exam_prompt = {
            "role": "user",
            "content": (
                f"Orchestrator Cross-Examination / Reassessment Request:\n"
                f"- message_id: '{msg.message_id}'\n"
                f"- message_type: '{msg.message_type}'\n"
                f"- business_id: '{msg.business_id}'\n"
                f"- workflow_id: '{msg.workflow_id}'\n"
                f"- original_graph_version: '{msg.graph_version}'\n"
                f"- target_ids: '{msg.target_ids_csv}'\n"
                f"- question: {msg.question_text}\n"
                f"- reason: {msg.reason_text}\n"
                f"- required_supporting_evidence: {msg.required_evidence_text}\n\n"
                "Instructions:\n"
                "1. Examine actual IntakePackage records, documents, and Neo4j graph nodes/relationships.\n"
                "2. Do NOT simply agree without source evidence.\n"
                "3. Never mutate an already-submitted graph version. If a graph correction is genuinely "
                "supported by evidence, call create_graph_version(parent_graph_version=..., version_reason=...), "
                "construct the corrected nodes/relationships on the new version, and call submit_verification_package.\n"
                "4. Always finish by calling submit_cross_examination_response(...) with actual relevant_source_ids, "
                "relevant_graph_ids, findings, limitations, reassessment_outcome, and new_graph_version (if created)."
            ),
        }

        messages = [*run.messages_json, cross_exam_prompt]
        run.status = "RUNNING"
        run.messages_json = messages
        self.db.commit()

        initial_state: EvidenceAgentState = {
            "workflow_id": msg.workflow_id,
            "business_id": msg.business_id,
            "messages": messages,
            "pending_tool_calls": [],
            "iterations": run.iterations,
            "tool_calls_count": run.tool_calls_count,
            "status": "RUNNING",
            "graph_version": run.current_graph_version or msg.graph_version,
            "clarification_requested": False,
            "pending_clarification_id": None,
            "verification_submitted": False,
            "cross_exam_submitted": False,
            "error_message": None,
        }
        ctx_holder: list[ToolContext] = []
        updated_run = self._execute_graph(
            run=run,
            intake=intake,
            initial_state=initial_state,
            llm=llm,
            ctx_out=ctx_holder,
        )

        ce = ctx_holder[0].cross_examination_response if ctx_holder else None
        orch = VerificationOrchestratorService(self.db)
        if ce is not None:
            supporting_refs = list(
                dict.fromkeys(
                    [*ce.get("relevant_source_ids", []), *ce.get("relevant_graph_ids", [])]
                )
            )
            recorded = orch.record_evidence_agent_response(
                message_id=msg.message_id,
                business_id=msg.business_id,
                response_text=ce.get("findings", ""),
                supporting_evidence_refs=supporting_refs,
                assumptions_text=ce.get("assumptions", ""),
                limitations_text=ce.get("limitations", ""),
                reassessment_outcome=ce.get("reassessment_outcome", "EXPLANATION_PROVIDED"),
                resulting_graph_version=ce.get("new_graph_version"),
            )
        else:
            last_text = ""
            for m in reversed(updated_run.messages_json):
                if m.get("role") == "assistant" and m.get("content"):
                    last_text = str(m["content"])
                    break
            recorded = orch.record_evidence_agent_response(
                message_id=msg.message_id,
                business_id=msg.business_id,
                response_text=last_text or "Evidence Agent completed without structured response tool call.",
                supporting_evidence_refs=[],
                assumptions_text="",
                limitations_text="No submit_cross_examination_response tool call emitted.",
                reassessment_outcome="EXPLANATION_PROVIDED",
                resulting_graph_version=None,
            )
        self.db.commit()
        return recorded
