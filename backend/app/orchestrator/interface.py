"""Authorized Orchestrator handoff interface for Evidence Agent.

The Evidence Agent never directly invokes the Intake Agent or Verification Agent.
All clarification requests and verification package submissions flow through this interface.
"""

from datetime import datetime, timezone
import uuid
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import BusinessScopeViolationError, OrchestratorHandoffError
from app.core.logging import get_logger
from app.db.models import (
    ClarificationRequestRecord,
    EvidenceRunRecord,
    GraphVersionRecord,
    VerificationPackageRecord,
)
from app.schemas.evidence import VerificationPackage

logger = get_logger(__name__)


class OrchestratorHandoffInterface:
    """Manages authorized handoffs between Evidence Agent and Orchestrator."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def submit_clarification_request(
        self,
        *,
        workflow_id: str,
        business_id: str,
        affected_record_ids: list[str],
        ambiguity_description: str,
        possible_interpretations: list[str],
        question_for_business_owner: str,
        required_context: str = "",
    ) -> dict[str, Any]:
        """Register a clarification request for the Orchestrator to route to Intake Agent."""
        clarification_id = f"clar_{uuid.uuid4().hex[:12]}"
        record = ClarificationRequestRecord(
            clarification_id=clarification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            affected_record_ids_json=affected_record_ids,
            ambiguity_description=ambiguity_description,
            possible_interpretations_json=possible_interpretations,
            question_for_business_owner=question_for_business_owner,
            required_context=required_context,
            status="PENDING",
        )
        self.db.add(record)

        run = self.db.scalar(
            select(EvidenceRunRecord).where(EvidenceRunRecord.workflow_id == workflow_id)
        )
        if run:
            run.pending_clarification_id = clarification_id
            run.status = "AWAITING_CLARIFICATION"

        self.db.flush()
        logger.info(
            "clarification_request_submitted",
            workflow_id=workflow_id,
            business_id=business_id,
            clarification_id=clarification_id,
        )
        return {
            "clarification_id": clarification_id,
            "status": "PENDING",
            "routed_via": "orchestrator_to_intake_agent",
            "message": (
                "Clarification request submitted to Orchestrator. Execution will pause "
                "for Intake Agent response."
            ),
        }

    def retrieve_clarification_response(
        self,
        *,
        clarification_id: str,
        business_id: str,
    ) -> dict[str, Any]:
        """Retrieve an owner clarification response returned via the Orchestrator."""
        record = self.db.scalar(
            select(ClarificationRequestRecord).where(
                ClarificationRequestRecord.clarification_id == clarification_id
            )
        )
        if record is None:
            raise OrchestratorHandoffError(
                f"Clarification '{clarification_id}' not found."
            )
        if record.business_id != business_id:
            raise BusinessScopeViolationError(
                f"Clarification '{clarification_id}' does not belong to business '{business_id}'."
            )

        return {
            "clarification_id": record.clarification_id,
            "status": record.status,
            "question": record.question_for_business_owner,
            "owner_response": record.owner_response,
            "response_timestamp": record.responded_at.isoformat() if record.responded_at else None,
            "related_records": record.affected_record_ids_json,
            "response_provenance": {
                "source_origin": "OWNER_DECLARED",
                "evidence_classification_note": (
                    "Owner-provided clarification (T4). Does not automatically upgrade evidence to T2 or T3."
                ),
                **record.provenance_json,
            },
        }

    def record_owner_clarification_response(
        self,
        *,
        clarification_id: str,
        owner_response: str,
        responded_at: datetime | None = None,
        provenance: dict[str, Any] | None = None,
    ) -> ClarificationRequestRecord:
        """Called by Orchestrator when Intake Agent returns the business owner's response."""
        record = self.db.scalar(
            select(ClarificationRequestRecord).where(
                ClarificationRequestRecord.clarification_id == clarification_id
            )
        )
        if record is None:
            raise OrchestratorHandoffError(
                f"Clarification '{clarification_id}' not found."
            )

        record.owner_response = owner_response
        record.responded_at = responded_at or datetime.now(timezone.utc)
        record.provenance_json = provenance or {}
        record.status = "ANSWERED"
        self.db.flush()
        return record

    def submit_verification_package(
        self,
        package: VerificationPackage,
    ) -> dict[str, Any]:
        """Submit the completed graph construction package to the Verification Agent via Orchestrator."""
        gv = self.db.scalar(
            select(GraphVersionRecord).where(
                GraphVersionRecord.business_id == package.business_id,
                GraphVersionRecord.graph_version == package.graph_version,
            )
        )
        if gv is None:
            raise OrchestratorHandoffError(
                f"Graph version '{package.graph_version}' does not exist for business '{package.business_id}'."
            )

        gv.submitted_for_verification = True

        vp_record = VerificationPackageRecord(
            workflow_id=package.workflow_id,
            business_id=package.business_id,
            graph_version=package.graph_version,
            package_json=package.model_dump(mode="json"),
        )
        self.db.add(vp_record)

        run = self.db.scalar(
            select(EvidenceRunRecord).where(
                EvidenceRunRecord.workflow_id == package.workflow_id
            )
        )
        if run:
            run.status = "COMPLETED"
            run.current_graph_version = package.graph_version

        self.db.flush()
        logger.info(
            "verification_package_submitted",
            workflow_id=package.workflow_id,
            business_id=package.business_id,
            graph_version=package.graph_version,
        )
        return {
            "status": "SUBMITTED_TO_VERIFICATION_AGENT",
            "workflow_id": package.workflow_id,
            "business_id": package.business_id,
            "graph_version": package.graph_version,
            "submitted_at": package.submitted_at.isoformat(),
        }
