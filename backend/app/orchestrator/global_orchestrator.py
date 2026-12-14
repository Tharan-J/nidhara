"""Deterministic LangGraph Global Orchestrator coordinating Evidence, Verification, and Case Agents."""

from __future__ import annotations

import uuid
from typing import Any
from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    ClarificationRequestRecord,
    DossierVersionRecord,
    OwnerResponseRecord,
    VerificationPackageRecord,
)
from app.llm.gemini_adapter import GeminiProviderAdapter
from app.llm.usage_tracker import LLMUsageTracker
from app.orchestrator.global_state_manager import GlobalStateManager
from app.orchestrator.resource_manager import BudgetExceededError, GlobalResourceManager
from app.schemas.global_workflow import (
    GlobalOrchestratorState,
    GlobalWorkflowContract,
    GlobalWorkflowStatus,
    GlobalWorkflowType,
)


class GlobalOrchestrator:
    """Deterministic cross-agent coordinator using LangGraph + GlobalStateManager."""

    def __init__(
        self,
        db: Session,
        *,
        neo4j_client: Any = None,
        resource_manager: GlobalResourceManager | None = None,
    ) -> None:
        self.db = db
        self.neo4j_client = neo4j_client
        self.state_manager = GlobalStateManager(db)
        self.resource_manager = resource_manager or GlobalResourceManager()
        self.graph = self._build_graph()

    def _build_graph(self):
        builder = StateGraph(GlobalOrchestratorState)
        builder.add_node("route", self._node_route)
        builder.add_node("evidence", self._node_evidence)
        builder.add_node("verification", self._node_verification)
        builder.add_node("case", self._node_case)

        builder.add_edge(START, "route")
        builder.add_conditional_edges(
            "route",
            lambda s: s.get("current_stage", "CASE"),
            {
                "EVIDENCE": "evidence",
                "VERIFICATION": "verification",
                "CASE": "case",
                "DONE": END,
            },
        )
        builder.add_conditional_edges(
            "evidence",
            lambda s: s.get("current_stage", "VERIFICATION"),
            {
                "VERIFICATION": "verification",
                "DONE": END,
            },
        )
        builder.add_conditional_edges(
            "verification",
            lambda s: s.get("current_stage", "CASE"),
            {
                "EVIDENCE": "evidence",
                "CASE": "case",
                "DONE": END,
            },
        )
        builder.add_edge("case", END)
        return builder.compile()

    def _node_route(self, state: GlobalOrchestratorState) -> GlobalOrchestratorState:
        wf_type = GlobalWorkflowType(state["workflow_type"])
        if wf_type in {
            GlobalWorkflowType.SCHEME_ELIGIBILITY,
            GlobalWorkflowType.WHAT_IF_ANALYSIS,
            GlobalWorkflowType.CONVERSATIONAL_ASSISTANCE,
            GlobalWorkflowType.SCHEME_INVESTIGATION,
            GlobalWorkflowType.SCHEME_ADMIN_REVIEW,
            GlobalWorkflowType.SCHEME_IMPACT_REASSESSMENT,
        }:
            return {"current_stage": "CASE"}

        if state.get("dossier_id"):
            return {"current_stage": "CASE"}
        if state.get("verification_package_id"):
            return {"current_stage": "VERIFICATION"}
        return {"current_stage": "EVIDENCE"}

    def _node_evidence(self, state: GlobalOrchestratorState) -> GlobalOrchestratorState:
        gwf_id = state["global_workflow_id"]
        wf = self.state_manager.get_workflow(gwf_id)
        try:
            self.resource_manager.check_dispatch_budget(wf)
        except BudgetExceededError:
            self.state_manager.record_budget_exceeded(gwf_id, actor="GLOBAL_ORCHESTRATOR")
            return {"current_stage": "DONE", "status": GlobalWorkflowStatus.BUDGET_EXCEEDED.value}

        wf = self.state_manager.update_stage(
            gwf_id, stage="EVIDENCE", active_agent="EVIDENCE_AGENT", expected_revision=wf.revision
        )
        # Check if a VerificationPackageRecord already exists for this business_id
        pkg = None
        if wf.business_id:
            pkg = self.db.scalar(
                select(VerificationPackageRecord)
                .where(VerificationPackageRecord.business_id == wf.business_id)
                .order_by(VerificationPackageRecord.id.desc())
            )
        if pkg:
            wf = self.state_manager.record_agent_execution(
                gwf_id,
                agent_name="EVIDENCE_AGENT",
                evidence_workflow_id=pkg.workflow_id,
                verification_package_id=pkg.package_id,
                evidence_graph_version=pkg.graph_version,
                expected_revision=wf.revision,
            )
            return {
                "current_stage": "VERIFICATION",
                "verification_package_id": pkg.package_id,
                "evidence_workflow_id": pkg.workflow_id,
                "revision": wf.revision,
            }

        # No upstream package yet; record execution and proceed to verification/case
        wf = self.state_manager.record_agent_execution(
            gwf_id,
            agent_name="EVIDENCE_AGENT",
            expected_revision=wf.revision,
        )
        return {"current_stage": "VERIFICATION", "revision": wf.revision}

    def _node_verification(self, state: GlobalOrchestratorState) -> GlobalOrchestratorState:
        gwf_id = state["global_workflow_id"]
        wf = self.state_manager.get_workflow(gwf_id)
        try:
            self.resource_manager.check_dispatch_budget(wf)
        except BudgetExceededError:
            self.state_manager.record_budget_exceeded(gwf_id, actor="GLOBAL_ORCHESTRATOR")
            return {"current_stage": "DONE", "status": GlobalWorkflowStatus.BUDGET_EXCEEDED.value}

        wf = self.state_manager.update_stage(
            gwf_id, stage="VERIFICATION", active_agent="VERIFICATION_AGENT", expected_revision=wf.revision
        )

        # Check for pending owner clarifications for this business
        if wf.business_id:
            pending_clars = list(
                self.db.scalars(
                    select(ClarificationRequestRecord.clarification_id).where(
                        ClarificationRequestRecord.business_id == wf.business_id,
                        ClarificationRequestRecord.status == "PENDING",
                    )
                )
            )
            if pending_clars:
                wf = self.state_manager.pause_for_owner(
                    gwf_id,
                    clarification_ids=pending_clars,
                    reason="Pending business owner clarification",
                    expected_revision=wf.revision,
                )
                return {
                    "current_stage": "DONE",
                    "status": wf.status.value,
                    "pending_clarification_ids": pending_clars,
                    "revision": wf.revision,
                }

            dossier = self.db.scalar(
                select(DossierVersionRecord)
                .where(DossierVersionRecord.business_id == wf.business_id)
                .order_by(DossierVersionRecord.id.desc())
            )
            if dossier:
                wf = self.state_manager.record_agent_execution(
                    gwf_id,
                    agent_name="VERIFICATION_AGENT",
                    verification_id=dossier.verification_id,
                    dossier_id=dossier.dossier_id,
                    expected_revision=wf.revision,
                )
                return {
                    "current_stage": "CASE",
                    "dossier_id": dossier.dossier_id,
                    "verification_id": dossier.verification_id,
                    "revision": wf.revision,
                }

        wf = self.state_manager.record_agent_execution(
            gwf_id,
            agent_name="VERIFICATION_AGENT",
            expected_revision=wf.revision,
        )
        return {"current_stage": "CASE", "revision": wf.revision}

    def _node_case(self, state: GlobalOrchestratorState) -> GlobalOrchestratorState:
        gwf_id = state["global_workflow_id"]
        wf = self.state_manager.get_workflow(gwf_id)
        try:
            self.resource_manager.check_dispatch_budget(wf)
        except BudgetExceededError:
            self.state_manager.record_budget_exceeded(gwf_id, actor="GLOBAL_ORCHESTRATOR")
            return {"current_stage": "DONE", "status": GlobalWorkflowStatus.BUDGET_EXCEEDED.value}

        wf = self.state_manager.update_stage(
            gwf_id, stage="CASE", active_agent="CASE_AGENT", expected_revision=wf.revision
        )

        from agents.case_agent.runtime import CaseAgentRuntime
        from agents.case_agent.schemas import CaseAgentRequest, TaskType
        task_map = {
            GlobalWorkflowType.CREDIT_READINESS_ASSESSMENT: TaskType.CREDIT_READINESS_ASSESSMENT,
            GlobalWorkflowType.SCHEME_ELIGIBILITY: TaskType.SCHEME_ELIGIBILITY,
            GlobalWorkflowType.WHAT_IF_ANALYSIS: TaskType.WHAT_IF_ANALYSIS,
            GlobalWorkflowType.CONVERSATIONAL_ASSISTANCE: TaskType.CREDIT_READINESS_ASSESSMENT,
            GlobalWorkflowType.SCHEME_INVESTIGATION: TaskType.SOURCE_INVESTIGATION,
            GlobalWorkflowType.SCHEME_ADMIN_REVIEW: TaskType.SCHEME_UPDATE_REVIEW,
            GlobalWorkflowType.SCHEME_IMPACT_REASSESSMENT: TaskType.UPDATE_IMPACT_ANALYSIS,
        }
        case_task = task_map.get(wf.workflow_type, TaskType.CREDIT_READINESS_ASSESSMENT)
        from langgraph.checkpoint.postgres import PostgresSaver
        settings = get_settings()
        pg_dsn = settings.database_url.replace("postgresql+psycopg://", "postgresql://")
        with PostgresSaver.from_conn_string(pg_dsn) as cp:
            cp.setup()
            rt = CaseAgentRuntime(persistence_mode="postgres", db_session=self.db, checkpointer=cp)
            req = CaseAgentRequest(
                request_id=wf.request_id,
                task_type=case_task,
                business_id=wf.business_id,
                query=f"Global workflow {wf.global_workflow_id} ({wf.workflow_type.value})",
            )
            out = rt.run(req)
        wf = self.state_manager.record_agent_execution(
            gwf_id,
            agent_name="CASE_AGENT",
            case_workflow_id=out.get("workflow_id"),
            case_assessment_id=out.get("execution_id"),
            expected_revision=wf.revision,
        )
        wf = self.state_manager.complete_workflow(
            gwf_id,
            actor="CASE_AGENT",
            reason="Global workflow completed",
            expected_revision=wf.revision,
        )
        return {
            "current_stage": "DONE",
            "status": wf.status.value,
            "case_workflow_id": wf.case_workflow_id,
            "revision": wf.revision,
        }

    def create_and_execute(
        self,
        *,
        request_id: str,
        workflow_type: GlobalWorkflowType,
        initiating_actor: str,
        business_id: str | None = None,
        idempotency_key: str | None = None,
        token_budget_limit: int = 100000,
    ) -> GlobalWorkflowContract:
        wf = self.state_manager.create_workflow(
            request_id=request_id,
            workflow_type=workflow_type,
            initiating_actor=initiating_actor,
            business_id=business_id,
            idempotency_key=idempotency_key,
            token_budget_limit=token_budget_limit,
        )
        if wf.status != GlobalWorkflowStatus.CREATED:
            return wf

        wf = self.state_manager.start_workflow(
            wf.global_workflow_id,
            active_agent="GLOBAL_ORCHESTRATOR",
            stage="ROUTING",
            expected_revision=wf.revision,
        )
        self.graph.invoke(
            {
                "global_workflow_id": wf.global_workflow_id,
                "request_id": wf.request_id,
                "business_id": wf.business_id,
                "workflow_type": wf.workflow_type.value,
                "current_stage": "ROUTE",
                "status": wf.status.value,
                "revision": wf.revision,
            }
        )
        return self.state_manager.get_workflow(wf.global_workflow_id)

    def submit_owner_clarification(
        self,
        *,
        global_workflow_id: str,
        clarification_id: str,
        response_text: str,
        actor_id: str,
        actor_role: str,
        actor_business_id: str | None,
    ) -> GlobalWorkflowContract:
        wf = self.state_manager.get_workflow(global_workflow_id)
        self.state_manager.validate_ownership(
            wf, actor_business_id=actor_business_id, actor_role=actor_role
        )
        clar = self.db.get(ClarificationRequestRecord, clarification_id)
        if clar and clar.status == "PENDING":
            clar.status = "ANSWERED"
            self.db.add(
                OwnerResponseRecord(
                    response_id=f"resp_{uuid.uuid4().hex[:12]}",
                    clarification_id=clarification_id,
                    workflow_id=clar.workflow_id,
                    business_id=clar.business_id,
                    response_text=response_text,
                )
            )
            self.db.flush()

        resumed = self.state_manager.resume_workflow(
            global_workflow_id,
            actor_id=actor_id,
            actor_role=actor_role,
            actor_business_id=actor_business_id,
            resolved_clarification_ids=[clarification_id],
        )
        self.graph.invoke(
            {
                "global_workflow_id": resumed.global_workflow_id,
                "request_id": resumed.request_id,
                "business_id": resumed.business_id,
                "workflow_type": resumed.workflow_type.value,
                "current_stage": "ROUTE",
                "status": resumed.status.value,
                "revision": resumed.revision,
            }
        )
        return self.state_manager.get_workflow(global_workflow_id)
