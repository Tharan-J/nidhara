"""Orchestrator integration service for Nidhara Verification Agent verification workflows."""

from datetime import datetime, timezone
import uuid
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import BusinessScopeViolationError, OrchestratorHandoffError
from app.core.logging import get_logger
from app.db.models import (
    AgentMessageRecord,
    ClarificationRequestRecord,
    EvidenceRunRecord,
    IntakePackageRecord,
    VerificationRunRecord,
)
from app.schemas.verification import ClarificationStatus
from app.services.verification_audit import VerificationAuditService

logger = get_logger(__name__)


class VerificationOrchestratorService:
    """Routes Verification Agent <-> Evidence Agent and Verification Agent <-> Intake Agent handoffs."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit = VerificationAuditService(db)

    def _find_existing_pending_message(
        self,
        *,
        verification_id: str,
        message_type: str,
        target_ids_csv: str,
        question_text: str,
    ) -> AgentMessageRecord | None:
        return self.db.scalar(
            select(AgentMessageRecord).where(
                AgentMessageRecord.verification_id == verification_id,
                AgentMessageRecord.message_type == message_type,
                AgentMessageRecord.target_ids_csv == target_ids_csv,
                AgentMessageRecord.question_text == question_text,
                AgentMessageRecord.status == "PENDING",
            )
        )

    def submit_evidence_question(
        self,
        *,
        verification_id: str,
        workflow_id: str,
        business_id: str,
        graph_version: str,
        target_ids: list[str],
        question_text: str,
        reason_text: str,
        required_evidence_text: str,
        related_finding_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        target_csv = ",".join(target_ids)
        existing = self._find_existing_pending_message(
            verification_id=verification_id,
            message_type="CROSS_EXAMINATION_QUESTION",
            target_ids_csv=target_csv,
            question_text=question_text,
        )
        if existing is not None:
            return {
                "message_id": existing.message_id,
                "status": existing.status,
                "routed_via": "orchestrator_to_evidence_agent",
                "deduplicated": True,
            }

        msg_id = f"msg_{uuid.uuid4().hex[:12]}"
        rec = AgentMessageRecord(
            message_id=msg_id,
            verification_id=verification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            sender_agent="verification_agent",
            recipient_agent="evidence_agent",
            message_type="CROSS_EXAMINATION_QUESTION",
            target_ids_csv=",".join(target_ids),
            question_text=question_text,
            reason_text=reason_text,
            required_evidence_text=required_evidence_text,
            related_finding_ids_csv=",".join(related_finding_ids or []),
            graph_version=graph_version,
            status="PENDING",
        )
        self.db.add(rec)
        run = self.db.scalar(
            select(VerificationRunRecord).where(
                VerificationRunRecord.verification_id == verification_id
            )
        )
        if run:
            run.pending_evidence_message_id = msg_id
        self.db.flush()

        self.audit.record_audit_event(
            verification_id=verification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            event_type="EVIDENCE_QUESTION_SUBMITTED",
            actor_agent="verification_agent",
            target_entity_type="agent_message",
            target_entity_id=msg_id,
            graph_version=graph_version,
            summary=f"Submitted cross-examination question '{msg_id}' to Evidence Agent.",
        )
        return {
            "message_id": msg_id,
            "status": "PENDING",
            "routed_via": "orchestrator_to_evidence_agent",
        }

    def submit_evidence_reassessment(
        self,
        *,
        verification_id: str,
        workflow_id: str,
        business_id: str,
        graph_version: str,
        reassessment_type: str,
        target_ids: list[str],
        question_text: str,
        reason_text: str,
        required_evidence_text: str,
        related_finding_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        msg_type = f"REASSESSMENT:{reassessment_type}"
        target_csv = ",".join(target_ids)
        existing = self._find_existing_pending_message(
            verification_id=verification_id,
            message_type=msg_type,
            target_ids_csv=target_csv,
            question_text=question_text,
        )
        if existing is not None:
            return {
                "message_id": existing.message_id,
                "status": existing.status,
                "reassessment_type": reassessment_type,
                "routed_via": "orchestrator_to_evidence_agent",
                "deduplicated": True,
            }

        msg_id = f"msg_{uuid.uuid4().hex[:12]}"
        rec = AgentMessageRecord(
            message_id=msg_id,
            verification_id=verification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            sender_agent="verification_agent",
            recipient_agent="evidence_agent",
            message_type=f"REASSESSMENT:{reassessment_type}",
            target_ids_csv=",".join(target_ids),
            question_text=question_text,
            reason_text=reason_text,
            required_evidence_text=required_evidence_text,
            related_finding_ids_csv=",".join(related_finding_ids or []),
            graph_version=graph_version,
            status="PENDING",
        )
        self.db.add(rec)
        run = self.db.scalar(
            select(VerificationRunRecord).where(
                VerificationRunRecord.verification_id == verification_id
            )
        )
        if run:
            run.pending_evidence_message_id = msg_id
        self.db.flush()

        self.audit.record_audit_event(
            verification_id=verification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            event_type="EVIDENCE_REASSESSMENT_REQUESTED",
            actor_agent="verification_agent",
            target_entity_type="agent_message",
            target_entity_id=msg_id,
            graph_version=graph_version,
            summary=f"Requested Evidence Agent reassessment ({reassessment_type}) via '{msg_id}'.",
        )
        return {
            "message_id": msg_id,
            "status": "PENDING",
            "reassessment_type": reassessment_type,
            "routed_via": "orchestrator_to_evidence_agent",
        }

    def record_evidence_agent_response(
        self,
        *,
        message_id: str,
        business_id: str,
        response_text: str,
        supporting_evidence_refs: list[str],
        assumptions_text: str,
        limitations_text: str,
        reassessment_outcome: str,
        resulting_graph_version: str | None = None,
    ) -> AgentMessageRecord:
        msg = self.audit.get_agent_message(message_id=message_id, business_id=business_id)
        msg.response_text = response_text
        msg.supporting_evidence_refs_csv = ",".join(supporting_evidence_refs)
        msg.assumptions_text = assumptions_text
        msg.limitations_text = limitations_text
        msg.reassessment_outcome = reassessment_outcome
        msg.resulting_graph_version = resulting_graph_version
        msg.status = "RESPONDED"
        msg.responded_at = datetime.now(timezone.utc)
        self.db.flush()

        self.audit.record_audit_event(
            verification_id=msg.verification_id,
            workflow_id=msg.workflow_id,
            business_id=business_id,
            event_type="EVIDENCE_AGENT_RESPONDED",
            actor_agent="evidence_agent",
            target_entity_type="agent_message",
            target_entity_id=message_id,
            graph_version=resulting_graph_version or msg.graph_version,
            summary=f"Evidence Agent responded to '{message_id}' (outcome={reassessment_outcome}).",
        )
        return msg

    def submit_verification_clarification(
        self,
        *,
        verification_id: str,
        workflow_id: str,
        business_id: str,
        graph_version: str,
        affected_record_ids: list[str],
        question_for_business_owner: str,
        why_it_matters: str,
        alternative_documents: list[str],
        priority: str,
        materiality: str,
    ) -> dict[str, Any]:
        clarification_id = f"clar_{uuid.uuid4().hex[:12]}"
        record = ClarificationRequestRecord(
            clarification_id=clarification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            affected_record_ids_json=affected_record_ids,
            ambiguity_description=why_it_matters,
            possible_interpretations_json=[],
            question_for_business_owner=question_for_business_owner,
            required_context=why_it_matters,
            status=ClarificationStatus.PENDING.value,
            requested_by_agent="verification_agent",
            graph_version=graph_version,
            why_it_matters=why_it_matters,
            priority=priority,
            materiality=materiality,
            alternative_documents_csv=",".join(alternative_documents),
        )
        self.db.add(record)

        run = self.db.scalar(
            select(VerificationRunRecord).where(
                VerificationRunRecord.verification_id == verification_id
            )
        )
        if run:
            run.pending_clarification_id = clarification_id
            run.status = "AWAITING_CLARIFICATION"

        self.db.flush()
        self.audit.record_audit_event(
            verification_id=verification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            event_type="OWNER_CLARIFICATION_REQUESTED",
            actor_agent="verification_agent",
            target_entity_type="clarification_request",
            target_entity_id=clarification_id,
            graph_version=graph_version,
            summary=f"Clarification '{clarification_id}' routed via Orchestrator to Intake Agent.",
        )
        return {
            "clarification_id": clarification_id,
            "status": ClarificationStatus.PENDING.value,
            "routed_via": "orchestrator_to_intake_agent",
        }

    def supply_owner_clarification_response(
        self,
        *,
        clarification_id: str,
        business_id: str,
        owner_response: str,
        responder_identity: str,
        disposition: ClarificationStatus = ClarificationStatus.OWNER_RESPONDED,
        attachment_refs: list[str] | None = None,
        responded_at: datetime | None = None,
        provenance: dict[str, Any] | None = None,
    ) -> ClarificationRequestRecord:
        record = self.db.scalar(
            select(ClarificationRequestRecord).where(
                ClarificationRequestRecord.clarification_id == clarification_id
            )
        )
        if record is None:
            raise OrchestratorHandoffError(f"Clarification '{clarification_id}' not found.")
        if record.business_id != business_id:
            raise BusinessScopeViolationError("Cross-business clarification response forbidden.")

        ts = responded_at or datetime.now(timezone.utc)
        record.owner_response = owner_response
        record.responded_at = ts
        record.provenance_json = {
            **(provenance or {}),
            "responder_identity": responder_identity,
        }
        record.status = disposition.value
        self.db.flush()

        self.audit.record_owner_response_structured(
            clarification_id=clarification_id,
            workflow_id=record.workflow_id,
            business_id=business_id,
            original_statement=owner_response,
            normalized_response=owner_response.strip(),
            responder_identity=responder_identity,
            attachment_refs=attachment_refs or [],
            related_claim_ids=record.affected_record_ids_json,
            disposition=disposition.value,
            responded_at=ts,
        )
        return record

    def dispatch_pending_evidence_messages(
        self,
        *,
        verification_id: str,
        neo4j_client: Any,
        llm: Any = None,
    ) -> list[AgentMessageRecord]:
        """Dispatch all PENDING AgentMessageRecords to EvidenceAgentRuntime."""
        from agents.evidence.runtime import EvidenceAgentRuntime

        pending = self.db.scalars(
            select(AgentMessageRecord)
            .where(
                AgentMessageRecord.verification_id == verification_id,
                AgentMessageRecord.status == "PENDING",
            )
            .order_by(AgentMessageRecord.id)
        ).all()

        results: list[AgentMessageRecord] = []
        if not pending:
            return results

        ev_runtime = EvidenceAgentRuntime(db=self.db, neo4j_client=neo4j_client)
        for msg in pending:
            try:
                updated = ev_runtime.handle_cross_examination(
                    message_id=msg.message_id, llm=llm
                )
                results.append(updated)
            except Exception as exc:
                logger.error(
                    "evidence_cross_exam_dispatch_failed",
                    message_id=msg.message_id,
                    error=str(exc),
                )
                msg.status = "FAILED"
                msg.reassessment_outcome = "DISPATCH_FAILED"
                msg.limitations_text = f"Evidence Agent dispatch failed: {exc}"
                msg.responded_at = datetime.now(timezone.utc)
                self.audit.record_audit_event(
                    verification_id=msg.verification_id,
                    workflow_id=msg.workflow_id,
                    business_id=msg.business_id,
                    event_type="EVIDENCE_CROSS_EXAM_FAILED",
                    actor_agent="orchestrator",
                    target_entity_type="agent_message",
                    target_entity_id=msg.message_id,
                    graph_version=msg.graph_version,
                    summary=f"Cross-examination dispatch failed for '{msg.message_id}': {exc}",
                )
                self.db.flush()
                results.append(msg)

        run = self.db.scalar(
            select(VerificationRunRecord).where(
                VerificationRunRecord.verification_id == verification_id
            )
        )
        if run:
            still_pending = self.db.scalar(
                select(AgentMessageRecord).where(
                    AgentMessageRecord.verification_id == verification_id,
                    AgentMessageRecord.status == "PENDING",
                )
            )
            run.pending_evidence_message_id = (
                still_pending.message_id if still_pending else None
            )
            self.db.flush()

        return results
