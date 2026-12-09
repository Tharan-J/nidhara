"""Unified clarification lifecycle handler across Evidence, Bravest, and Case Agents."""

from datetime import datetime, timezone
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import BusinessScopeViolationError, OrchestratorHandoffError
from app.core.logging import get_logger
from app.db.models import CaseExecutionRecord, ClarificationRequestRecord, OwnerResponseRecord
from app.orchestrator.interface import OrchestratorHandoffInterface
from app.orchestrator.task_coordinator import TaskCoordinatorService
from app.orchestrator.verification_orchestrator import VerificationOrchestratorService
from app.schemas.verification import ClarificationStatus
from app.services.intake.notification_service import IntakeNotificationService

logger = get_logger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class IntakeClarificationHandler:
    """Routes pending clarifications from all 3 internal agents to Intake and returns owner responses."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.ev_orchestrator = OrchestratorHandoffInterface(db)
        self.ver_orchestrator = VerificationOrchestratorService(db)

    def list_pending_for_business(
        self, *, business_id: str, workflow_id: str | None = None
    ) -> list[ClarificationRequestRecord]:
        stmt = select(ClarificationRequestRecord).where(
            ClarificationRequestRecord.business_id == business_id,
            ClarificationRequestRecord.status.in_(["PENDING", "PRESENTED"]),
        )
        if workflow_id:
            stmt = stmt.where(ClarificationRequestRecord.workflow_id == workflow_id)
        return list(self.db.scalars(stmt.order_by(ClarificationRequestRecord.id)).all())

    def mark_presented(
        self, *, clarification_id: str, business_id: str, session_id: str
    ) -> ClarificationRequestRecord:
        rec = self.db.scalar(
            select(ClarificationRequestRecord).where(
                ClarificationRequestRecord.clarification_id == clarification_id
            )
        )
        if rec is None:
            raise OrchestratorHandoffError(f"Clarification '{clarification_id}' not found.")
        if rec.business_id != business_id:
            raise BusinessScopeViolationError("Cross-business clarification access forbidden.")
        rec.intake_session_id = session_id
        if rec.presented_at is None:
            rec.presented_at = _utcnow()
        if rec.status == "PENDING":
            rec.status = "PRESENTED"
            IntakeNotificationService(self.db).record_event(
                business_id=business_id,
                workflow_id=rec.workflow_id,
                clarification_id=clarification_id,
                event_type="CLARIFICATION_DELIVERED",
                eligible=True,
                delivered=True,
                message_text=rec.question_for_business_owner,
                metadata={"clarification_id": clarification_id, "session_id": session_id},
            )
        self.db.flush()
        return rec

    def submit_owner_response(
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
        """Persist owner response with provenance and route back to the requesting agent via orchestrator."""
        rec = self.db.scalar(
            select(ClarificationRequestRecord).where(
                ClarificationRequestRecord.clarification_id == clarification_id
            )
        )
        if rec is None:
            raise OrchestratorHandoffError(f"Clarification '{clarification_id}' not found.")
        if rec.business_id != business_id:
            raise BusinessScopeViolationError("Cross-business clarification response forbidden.")

        # Duplicate response prevention
        existing_resp = self.db.scalar(
            select(OwnerResponseRecord).where(
                OwnerResponseRecord.clarification_id == clarification_id
            )
        )
        if existing_resp is not None or rec.routed_back_at is not None:
            return {
                "clarification_id": clarification_id,
                "status": rec.status,
                "requesting_agent": rec.requested_by_agent,
                "duplicate_prevented": True,
                "routed_back_at": rec.routed_back_at.isoformat() if rec.routed_back_at else None,
            }

        now = _utcnow()
        provenance = {
            "source_origin": "OWNER_DECLARED",
            "intake_session_id": session_id,
            "input_modality": input_modality,
            "language_code": language_code,
            "transcript_text": transcript_text,
            "attachment_refs": attachment_refs or [],
            "source_refs": source_refs or [],
        }

        rec.intake_session_id = session_id
        if rec.presented_at is None:
            rec.presented_at = now

        req_agent = (rec.requested_by_agent or "evidence_agent").strip().lower()

        if req_agent == "verification_agent":
            self.ver_orchestrator.supply_owner_clarification_response(
                clarification_id=clarification_id,
                business_id=business_id,
                owner_response=owner_response,
                responder_identity=responder_identity,
                disposition=ClarificationStatus.OWNER_RESPONDED,
                attachment_refs=attachment_refs or [],
                responded_at=now,
                provenance=provenance,
                verification_id=rec.verification_id,
            )
        else:
            # Evidence Agent or Case Agent clarification via OrchestratorHandoffInterface
            self.ev_orchestrator.record_owner_clarification_response(
                clarification_id=clarification_id,
                owner_response=owner_response,
                responded_at=now,
                provenance=provenance,
            )

        rec.routed_back_at = now
        coordinator = TaskCoordinatorService(self.db)
        resume_task_id: str | None = None
        if req_agent == "verification_agent" and rec.verification_id:
            t = coordinator.enqueue_task(
                business_id=business_id,
                workflow_id=rec.workflow_id,
                originating_agent="intake_agent",
                receiving_agent="verification_agent",
                task_type="VERIFICATION_RESUME_CLARIFICATION",
                correlation_id=clarification_id,
                idempotency_key=f"ver_resume:{rec.verification_id}:{clarification_id}",
                related_record_ids=list(rec.affected_record_ids_json or []),
                payload={
                    "verification_id": rec.verification_id,
                    "clarification_id": clarification_id,
                    "owner_response": owner_response,
                    "responder_identity": responder_identity,
                    "attachment_refs": attachment_refs or [],
                    "provenance": provenance,
                },
            )
            resume_task_id = t.task_id
        elif req_agent == "evidence_agent":
            t = coordinator.enqueue_task(
                business_id=business_id,
                workflow_id=rec.workflow_id,
                originating_agent="intake_agent",
                receiving_agent="evidence_agent",
                task_type="EVIDENCE_RESUME_CLARIFICATION",
                correlation_id=clarification_id,
                idempotency_key=f"ev_resume:{rec.workflow_id}:{clarification_id}",
                related_record_ids=list(rec.affected_record_ids_json or []),
                payload={
                    "clarification_id": clarification_id,
                    "owner_response": owner_response,
                    "provenance": provenance,
                },
            )
            resume_task_id = t.task_id
        elif req_agent == "case_agent":
            exec_rec = (
                self.db.scalar(
                    select(CaseExecutionRecord).where(
                        CaseExecutionRecord.execution_id == rec.execution_id
                    )
                )
                if rec.execution_id
                else None
            )
            is_stage1_pause = (
                exec_rec is not None
                and exec_rec.verification_id is None
                and exec_rec.initial_version_id is None
            )
            if is_stage1_pause or not rec.verification_id:
                t = coordinator.enqueue_task(
                    business_id=business_id,
                    workflow_id=rec.workflow_id,
                    originating_agent="intake_agent",
                    receiving_agent="case_agent",
                    task_type="CASE_RESUME_INITIAL_ASSESSMENT",
                    correlation_id=clarification_id,
                    idempotency_key=f"case_resume_init:{rec.workflow_id}:{clarification_id}",
                    related_record_ids=list(rec.affected_record_ids_json or []),
                    workflow_stage="INITIAL_CASE",
                    payload={
                        "clarification_id": clarification_id,
                        "owner_response": owner_response,
                        "provenance": provenance,
                        "execution_id": rec.execution_id or "",
                        "case_id": exec_rec.case_id if exec_rec else "",
                    },
                )
            else:
                t = coordinator.enqueue_task(
                    business_id=business_id,
                    workflow_id=rec.workflow_id,
                    originating_agent="intake_agent",
                    receiving_agent="case_agent",
                    task_type="CASE_REASSESSMENT",
                    correlation_id=clarification_id,
                    idempotency_key=f"case_resume:{rec.workflow_id}:{clarification_id}",
                    related_record_ids=list(rec.affected_record_ids_json or []),
                    workflow_stage="FINAL_CASE",
                    payload={
                        "clarification_id": clarification_id,
                        "owner_response": owner_response,
                        "provenance": provenance,
                        "verification_id": rec.verification_id,
                    },
                )
            resume_task_id = t.task_id

        self.db.flush()

        logger.info(
            "clarification_routed_back",
            clarification_id=clarification_id,
            requesting_agent=req_agent,
            business_id=business_id,
            resume_task_id=resume_task_id,
        )
        return {
            "clarification_id": clarification_id,
            "status": rec.status,
            "requesting_agent": req_agent,
            "duplicate_prevented": False,
            "routed_back_at": now.isoformat(),
            "resume_task_id": resume_task_id,
        }
