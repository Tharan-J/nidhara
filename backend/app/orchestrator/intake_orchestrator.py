"""Orchestrator bridge between Intake Agent and internal specialist agents."""

from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import BusinessScopeViolationError, OrchestratorHandoffError
from app.core.logging import get_logger
from app.db.models import (
    CaseAssessmentRecord,
    EvidenceRunRecord,
    IntakePackageRecord,
    IntakeSessionRecord,
    VerificationRunRecord,
)
from app.graph.client import Neo4jClient
from app.llm.base import LLMProviderAdapter
from app.services.intake.clarification_handler import IntakeClarificationHandler
from app.services.intake.package_builder import IntakePackageBuilder

logger = get_logger(__name__)


class IntakeOrchestratorBridge:
    """Routes IntakePackage handoffs and owner clarification responses through existing orchestrators."""

    def __init__(self, db: Session, neo4j_client: Neo4jClient | None = None) -> None:
        self.db = db
        self.neo4j_client = neo4j_client
        self.clarification_handler = IntakeClarificationHandler(db)
        self.package_builder = IntakePackageBuilder(db)

    def submit_intake_to_evidence(
        self,
        *,
        session_id: str,
        business_id: str,
        trigger_evidence_agent: bool = True,
        llm: LLMProviderAdapter | None = None,
    ) -> dict[str, Any]:
        """Freeze validated IntakePackage and hand off to EvidenceAgentRuntime (if enabled)."""
        sess = self.db.scalar(
            select(IntakeSessionRecord).where(IntakeSessionRecord.session_id == session_id)
        )
        if sess is None:
            raise OrchestratorHandoffError(f"Intake session '{session_id}' not found.")
        if sess.business_id != business_id:
            raise BusinessScopeViolationError("Cross-business intake submission forbidden.")

        pkg = self.package_builder.build(session_id=session_id, business_id=business_id)
        sess.submitted_package_id = pkg.metadata.package_id
        sess.status = "SUBMITTED"
        self.db.flush()

        evidence_status = "NOT_TRIGGERED"
        if trigger_evidence_agent:
            if self.neo4j_client is None:
                # Persist package without running Neo4j if neo4j_client is unavailable
                existing_pkg = self.db.scalar(
                    select(IntakePackageRecord).where(IntakePackageRecord.workflow_id == pkg.metadata.workflow_id)
                )
                if existing_pkg is None:
                    self.db.add(
                        IntakePackageRecord(
                            workflow_id=pkg.metadata.workflow_id,
                            package_id=pkg.metadata.package_id,
                            business_id=business_id,
                            payload_json=pkg.model_dump(mode="json"),
                        )
                    )
                evidence_status = "PACKAGE_PERSISTED_NO_NEO4J"
            else:
                from agents.evidence.runtime import EvidenceAgentRuntime

                ev_runtime = EvidenceAgentRuntime(db=self.db, neo4j_client=self.neo4j_client)
                if llm is not None:
                    # Allow injected LLM in tests by persisting and calling _execute_graph if needed
                    run = ev_runtime.start(pkg)
                else:
                    run = ev_runtime.start(pkg)
                evidence_status = run.status
        else:
            existing_pkg = self.db.scalar(
                select(IntakePackageRecord).where(IntakePackageRecord.workflow_id == pkg.metadata.workflow_id)
            )
            if existing_pkg is None:
                self.db.add(
                    IntakePackageRecord(
                        workflow_id=pkg.metadata.workflow_id,
                        package_id=pkg.metadata.package_id,
                        business_id=business_id,
                        payload_json=pkg.model_dump(mode="json"),
                    )
                )
            evidence_status = "PACKAGE_PERSISTED"

        self.db.commit()
        return {
            "session_id": session_id,
            "workflow_id": pkg.metadata.workflow_id,
            "package_id": pkg.metadata.package_id,
            "evidence_status": evidence_status,
        }

    def route_clarification_response(
        self,
        *,
        clarification_id: str,
        business_id: str,
        session_id: str,
        owner_response: str,
        responder_identity: str,
        language_code: str = "ta-IN",
        transcript_text: str | None = None,
        attachment_refs: list[str] | None = None,
        source_refs: list[str] | None = None,
        input_modality: str = "TEXT",
    ) -> dict[str, Any]:
        """Record owner clarification response and route it back to the requesting agent."""
        res = self.clarification_handler.submit_owner_response(
            clarification_id=clarification_id,
            business_id=business_id,
            session_id=session_id,
            owner_response=owner_response,
            responder_identity=responder_identity,
            language_code=language_code,
            transcript_text=transcript_text,
            attachment_refs=attachment_refs,
            source_refs=source_refs,
            input_modality=input_modality,
        )
        self.db.commit()
        return res

    def get_internal_agent_statuses(self, *, business_id: str, workflow_id: str) -> dict[str, Any]:
        """Summarize internal specialist agent statuses for Intake without exposing raw internals."""
        ev = self.db.scalar(
            select(EvidenceRunRecord).where(
                EvidenceRunRecord.workflow_id == workflow_id,
                EvidenceRunRecord.business_id == business_id,
            )
        )
        ver = self.db.scalar(
            select(VerificationRunRecord).where(
                VerificationRunRecord.workflow_id == workflow_id,
                VerificationRunRecord.business_id == business_id,
            )
        )
        case = self.db.scalar(
            select(CaseAssessmentRecord).where(
                CaseAssessmentRecord.workflow_id == workflow_id,
                CaseAssessmentRecord.business_id == business_id,
            )
        )
        return {
            "evidence_status": ev.status if ev else "NOT_STARTED",
            "verification_status": ver.status if ver else "NOT_STARTED",
            "case_status": case.status if case else "NOT_STARTED",
        }
