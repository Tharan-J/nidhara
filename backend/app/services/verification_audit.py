"""Structured relational audit and verification persistence service."""

from datetime import datetime, timezone
from typing import Any
import uuid
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import BusinessScopeViolationError, VerificationWorkflowError
from app.db.models import (
    AgentMessageRecord,
    AuditEventRecord,
    ConflictResolutionHistoryRecord,
    CrossInvestigationConflictRecord,
    FindingHistoryRecord,
    InvestigationDecisionRecord,
    InvestigationFindingRecord,
    InvestigationTaskRecord,
    OwnerApprovalRecord,
    OwnerFinancialInterpretationRecord,
    OwnerResponseRecord,
    VerificationToolExecutionRecord,
)
from app.schemas.verification import (
    OWNER_INTERPRETATION_DISCLOSURE,
    ConflictResolutionStatus,
    OwnerReviewStatus,
)


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class VerificationAuditService:
    """Append-only relational audit and investigation persistence service."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def record_audit_event(
        self,
        *,
        verification_id: str,
        workflow_id: str,
        business_id: str,
        event_type: str,
        actor_agent: str,
        graph_version: str,
        summary: str,
        target_entity_type: str = "",
        target_entity_id: str = "",
    ) -> AuditEventRecord:
        event = AuditEventRecord(
            event_id=_new_id("evt"),
            verification_id=verification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            event_type=event_type,
            actor_agent=actor_agent,
            target_entity_type=target_entity_type,
            target_entity_id=target_entity_id,
            graph_version=graph_version,
            summary=summary,
        )
        self.db.add(event)
        self.db.flush()
        return event

    def record_tool_execution(
        self,
        *,
        verification_id: str,
        workflow_id: str,
        business_id: str,
        calling_agent: str,
        thread_id: str,
        iteration: int,
        tool_name: str,
        target_entity_id: str,
        graph_version: str,
        input_parameters_summary: str,
        structured_result_summary: str,
        status: str,
        error_message: str | None = None,
        retry_count: int = 0,
        duration_ms: int = 0,
    ) -> VerificationToolExecutionRecord:
        rec = VerificationToolExecutionRecord(
            execution_id=_new_id("vte"),
            verification_id=verification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            calling_agent=calling_agent,
            thread_id=thread_id,
            iteration=iteration,
            tool_name=tool_name,
            target_entity_id=target_entity_id,
            graph_version=graph_version,
            input_parameters_summary=input_parameters_summary[:2000],
            structured_result_summary=structured_result_summary[:4000],
            status=status,
            error_message=error_message,
            retry_count=retry_count,
            duration_ms=duration_ms,
        )
        self.db.add(rec)
        self.db.flush()
        return rec

    @staticmethod
    def _normalize_thread_key(raw: str) -> str:
        key = (raw or "").strip().upper()
        if key.endswith("_THREAD"):
            key = key[: -len("_THREAD")]
        return key

    def create_task(
        self,
        *,
        verification_id: str,
        workflow_id: str,
        business_id: str,
        thread_id: str,
        thread_type: str,
        target_entities: list[str],
        objective: str,
        reason: str,
        priority: str,
        dependencies: list[str],
        graph_version: str,
        task_id: str | None = None,
    ) -> InvestigationTaskRecord:
        target_csv = ",".join(target_entities)
        norm_key = self._normalize_thread_key(thread_type or thread_id)
        new_entities = {e.strip() for e in target_entities if e.strip()}

        existing_tasks = self.db.scalars(
            select(InvestigationTaskRecord).where(
                InvestigationTaskRecord.verification_id == verification_id,
                InvestigationTaskRecord.business_id == business_id,
                InvestigationTaskRecord.graph_version == graph_version,
            )
        ).all()

        for existing in existing_tasks:
            if (
                existing.thread_type == thread_type
                and existing.objective == objective
                and existing.target_entities_csv == target_csv
            ):
                return existing

            existing_key = self._normalize_thread_key(existing.thread_type or existing.thread_id)
            if existing_key != norm_key:
                continue

            existing_entities = {
                e.strip() for e in existing.target_entities_csv.split(",") if e.strip()
            }
            scope_covered = not new_entities or new_entities.issubset(existing_entities)

            # Prevent redundant self-spawning for the same thread & scope when already
            # assigned (PENDING/IN_PROGRESS) or already completed, while allowing
            # legitimate new tasks that introduce distinct target entities.
            if scope_covered and existing.status in {
                "PENDING",
                "RUNNING",
                "IN_PROGRESS",
                "COMPLETED",
                "COMPLETED_QUALIFIED",
            }:
                return existing

        tid = task_id or _new_id("task")
        task = InvestigationTaskRecord(
            task_id=tid,
            verification_id=verification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            thread_id=thread_id,
            thread_type=thread_type,
            target_entities_csv=target_csv,
            objective=objective,
            reason=reason,
            priority=priority,
            dependency_task_ids_csv=",".join(dependencies),
            graph_version=graph_version,
            status="PENDING",
        )
        self.db.add(task)
        self.db.flush()
        self.record_audit_event(
            verification_id=verification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            event_type="INVESTIGATION_TASK_CREATED",
            actor_agent="verification_agent_coordinator",
            target_entity_type="investigation_task",
            target_entity_id=tid,
            graph_version=graph_version,
            summary=f"Created {thread_type} task '{tid}': {objective}",
        )
        return task

    def update_task_status(
        self,
        *,
        business_id: str,
        task_id: str,
        status: str,
        outcome_summary: str = "",
    ) -> InvestigationTaskRecord:
        task = self.db.scalar(
            select(InvestigationTaskRecord).where(InvestigationTaskRecord.task_id == task_id)
        )
        if task is None:
            raise VerificationWorkflowError(f"Investigation task '{task_id}' not found.")
        if task.business_id != business_id:
            raise BusinessScopeViolationError(
                f"Task '{task_id}' does not belong to business '{business_id}'."
            )
        task.status = status
        if outcome_summary:
            task.outcome_summary = outcome_summary
        self.db.flush()
        return task

    def record_finding(
        self,
        *,
        verification_id: str,
        workflow_id: str,
        business_id: str,
        task_id: str,
        thread_id: str,
        claim_references: list[str],
        supporting_evidence_refs: list[str],
        evidence_strength: str,
        validity_assessment: str,
        consistency_assessment: str,
        integrity_assessment: str,
        finding_status: str,
        reasoning_summary: str,
        limitations: str,
        graph_version: str,
        finding_id: str | None = None,
        structured_classification: dict[str, Any] | None = None,
    ) -> InvestigationFindingRecord:
        from app.services.structured_findings import attach_structured_classification

        fid = finding_id or _new_id("find")
        task = self.db.scalar(
            select(InvestigationTaskRecord).where(InvestigationTaskRecord.task_id == task_id)
        )
        if task is None:
            raise VerificationWorkflowError(f"Task '{task_id}' not found for finding.")
        if task.business_id != business_id:
            raise BusinessScopeViolationError("Cross-business finding creation forbidden.")

        finding = InvestigationFindingRecord(
            finding_id=fid,
            verification_id=verification_id,
            task_id=task_id,
            business_id=business_id,
            thread_id=thread_id,
            claim_references_csv=",".join(claim_references),
            supporting_evidence_refs_csv=",".join(supporting_evidence_refs),
            evidence_strength=evidence_strength,
            validity_assessment=validity_assessment,
            consistency_assessment=attach_structured_classification(
                consistency_assessment, structured_classification
            ),
            integrity_assessment=integrity_assessment,
            finding_status=finding_status,
            reasoning_summary=reasoning_summary,
            limitations=limitations,
            graph_version=graph_version,
        )
        self.db.add(finding)
        self.db.flush()

        history = FindingHistoryRecord(
            history_id=_new_id("fhist"),
            finding_id=fid,
            business_id=business_id,
            previous_status="NONE",
            new_status=finding_status,
            change_reason="Initial finding recorded",
            changed_by_agent=f"verification_agent_{thread_id}",
            graph_version=graph_version,
        )
        self.db.add(history)
        self.db.flush()
        self.record_audit_event(
            verification_id=verification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            event_type="FINDING_RECORDED",
            actor_agent=f"verification_agent_{thread_id}",
            target_entity_type="investigation_finding",
            target_entity_id=fid,
            graph_version=graph_version,
            summary=f"Finding '{fid}' ({finding_status}, {evidence_strength}): {reasoning_summary[:200]}",
        )
        return finding

    def update_finding_with_history(
        self,
        *,
        finding_id: str,
        business_id: str,
        new_status: str,
        change_reason: str,
        changed_by_agent: str,
        graph_version: str,
        updated_reasoning: str | None = None,
        updated_limitations: str | None = None,
    ) -> InvestigationFindingRecord:
        finding = self.db.scalar(
            select(InvestigationFindingRecord).where(
                InvestigationFindingRecord.finding_id == finding_id
            )
        )
        if finding is None:
            raise VerificationWorkflowError(f"Finding '{finding_id}' not found.")
        if finding.business_id != business_id:
            raise BusinessScopeViolationError("Cross-business finding update forbidden.")

        prev_status = finding.finding_status
        finding.finding_status = new_status
        finding.graph_version = graph_version
        if updated_reasoning is not None:
            finding.reasoning_summary = updated_reasoning
        if updated_limitations is not None:
            finding.limitations = updated_limitations

        hist = FindingHistoryRecord(
            history_id=_new_id("fhist"),
            finding_id=finding_id,
            business_id=business_id,
            previous_status=prev_status,
            new_status=new_status,
            change_reason=change_reason,
            changed_by_agent=changed_by_agent,
            graph_version=graph_version,
        )
        self.db.add(hist)
        self.db.flush()
        return finding

    def record_decision(
        self,
        *,
        verification_id: str,
        workflow_id: str,
        business_id: str,
        thread_id: str,
        decision_type: str,
        rationale: str,
        evidence_refs: list[str],
        alternatives_considered: str,
        resulting_action: str,
        graph_version: str,
        task_id: str | None = None,
        finding_id: str | None = None,
    ) -> InvestigationDecisionRecord:
        did = _new_id("dec")
        rec = InvestigationDecisionRecord(
            decision_id=did,
            verification_id=verification_id,
            business_id=business_id,
            task_id=task_id,
            finding_id=finding_id,
            thread_id=thread_id,
            decision_type=decision_type,
            rationale=rationale,
            evidence_refs_csv=",".join(evidence_refs),
            alternatives_considered=alternatives_considered,
            resulting_action=resulting_action,
            graph_version=graph_version,
        )
        self.db.add(rec)
        self.db.flush()
        self.record_audit_event(
            verification_id=verification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            event_type="DECISION_RECORDED",
            actor_agent=f"verification_agent_{thread_id}",
            target_entity_type="investigation_decision",
            target_entity_id=did,
            graph_version=graph_version,
            summary=f"Decision {decision_type}: {resulting_action}",
        )
        return rec

    def create_conflict(
        self,
        *,
        verification_id: str,
        workflow_id: str,
        business_id: str,
        conflict_type: str,
        thread_a_id: str,
        thread_b_id: str,
        finding_a_id: str,
        finding_b_id: str,
        description: str,
        graph_version: str,
    ) -> CrossInvestigationConflictRecord:
        existing = self.db.scalar(
            select(CrossInvestigationConflictRecord).where(
                CrossInvestigationConflictRecord.verification_id == verification_id,
                CrossInvestigationConflictRecord.business_id == business_id,
                (
                    (
                        (CrossInvestigationConflictRecord.finding_a_id == finding_a_id)
                        & (CrossInvestigationConflictRecord.finding_b_id == finding_b_id)
                    )
                    | (
                        (CrossInvestigationConflictRecord.finding_a_id == finding_b_id)
                        & (CrossInvestigationConflictRecord.finding_b_id == finding_a_id)
                    )
                ),
            )
        )
        if existing is not None:
            return existing

        cid = _new_id("conf")
        conflict = CrossInvestigationConflictRecord(
            conflict_id=cid,
            verification_id=verification_id,
            business_id=business_id,
            conflict_type=conflict_type,
            thread_a_id=thread_a_id,
            thread_b_id=thread_b_id,
            finding_a_id=finding_a_id,
            finding_b_id=finding_b_id,
            description=description,
            resolution_status=ConflictResolutionStatus.OPEN.value,
            graph_version=graph_version,
        )
        self.db.add(conflict)
        self.db.flush()
        self.record_audit_event(
            verification_id=verification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            event_type="CONFLICT_CREATED",
            actor_agent="verification_agent_coordinator",
            target_entity_type="cross_investigation_conflict",
            target_entity_id=cid,
            graph_version=graph_version,
            summary=f"Conflict '{cid}' ({conflict_type}) between {finding_a_id} and {finding_b_id}",
        )
        return conflict

    def update_conflict_resolution(
        self,
        *,
        business_id: str,
        conflict_id: str,
        new_status: str,
        resolution_notes: str,
        resolved_by: str,
    ) -> CrossInvestigationConflictRecord:
        conflict = self.db.scalar(
            select(CrossInvestigationConflictRecord).where(
                CrossInvestigationConflictRecord.conflict_id == conflict_id
            )
        )
        if conflict is None:
            raise VerificationWorkflowError(f"Conflict '{conflict_id}' not found.")
        if conflict.business_id != business_id:
            raise BusinessScopeViolationError("Cross-business conflict access forbidden.")

        prev_status = conflict.resolution_status
        conflict.resolution_status = new_status
        conflict.resolution_summary = resolution_notes
        hist = ConflictResolutionHistoryRecord(
            history_id=_new_id("chist"),
            conflict_id=conflict_id,
            business_id=business_id,
            previous_status=prev_status,
            new_status=new_status,
            resolution_notes=resolution_notes,
            resolved_by=resolved_by,
        )
        self.db.add(hist)
        self.db.flush()
        return conflict

    def record_owner_interpretation(
        self,
        *,
        verification_id: str,
        workflow_id: str,
        business_id: str,
        graph_version: str,
        related_claims: list[str],
        supporting_transactions: list[str],
        supporting_documents: list[str],
        ai_interpretation_text: str,
        based_on_observed_records: bool = True,
        based_on_owner_statements: bool = False,
        independent_corroboration_status: str = "NOT_INDEPENDENTLY_CORROBORATED",
    ) -> OwnerFinancialInterpretationRecord:
        iid = _new_id("interp")
        rec = OwnerFinancialInterpretationRecord(
            interpretation_id=iid,
            verification_id=verification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            graph_version=graph_version,
            related_claim_ids_csv=",".join(related_claims),
            supporting_transaction_ids_csv=",".join(supporting_transactions),
            supporting_document_ids_csv=",".join(supporting_documents),
            ai_interpretation_text=ai_interpretation_text,
            is_ai_generated=True,
            based_on_observed_records=based_on_observed_records,
            based_on_owner_statements=based_on_owner_statements,
            owner_review_status=OwnerReviewStatus.PENDING_REVIEW.value,
            independent_corroboration_status=independent_corroboration_status,
            disclosure_text=OWNER_INTERPRETATION_DISCLOSURE,
        )
        self.db.add(rec)
        self.db.flush()
        self.record_audit_event(
            verification_id=verification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            event_type="INTERPRETATION_RECORDED",
            actor_agent="verification_agent_coordinator",
            target_entity_type="owner_financial_interpretation",
            target_entity_id=iid,
            graph_version=graph_version,
            summary=f"Recorded business-context interpretation '{iid}' (status=PENDING_REVIEW)",
        )
        return rec

    def record_owner_approval(
        self,
        *,
        interpretation_id: str,
        business_id: str,
        owner_identity: str,
        approval_status: OwnerReviewStatus,
        owner_notes: str = "",
        owner_correction_text: str | None = None,
        approved_at: datetime | None = None,
    ) -> OwnerApprovalRecord:
        interp = self.db.scalar(
            select(OwnerFinancialInterpretationRecord).where(
                OwnerFinancialInterpretationRecord.interpretation_id == interpretation_id
            )
        )
        if interp is None:
            raise VerificationWorkflowError(f"Interpretation '{interpretation_id}' not found.")
        if interp.business_id != business_id:
            raise BusinessScopeViolationError("Cross-business interpretation approval forbidden.")

        ts = approved_at or datetime.now(timezone.utc)
        interp.owner_review_status = approval_status.value
        if owner_correction_text is not None:
            interp.owner_correction_text = owner_correction_text

        approval = OwnerApprovalRecord(
            approval_id=_new_id("appr"),
            interpretation_id=interpretation_id,
            business_id=business_id,
            workflow_id=interp.workflow_id,
            owner_identity=owner_identity,
            approval_status=approval_status.value,
            owner_notes=owner_notes,
            approved_at=ts,
        )
        self.db.add(approval)
        self.db.flush()
        self.record_audit_event(
            verification_id=interp.verification_id,
            workflow_id=interp.workflow_id,
            business_id=business_id,
            event_type="OWNER_APPROVAL_RECORDED",
            actor_agent="owner_via_orchestrator",
            target_entity_type="owner_financial_interpretation",
            target_entity_id=interpretation_id,
            graph_version=interp.graph_version,
            summary=(
                f"Owner '{owner_identity}' recorded '{approval_status.value}' on '{interpretation_id}'. "
                "Note: Owner approval does not constitute independent verification."
            ),
        )
        return approval

    def record_owner_response_structured(
        self,
        *,
        clarification_id: str,
        workflow_id: str,
        business_id: str,
        original_statement: str,
        normalized_response: str,
        responder_identity: str,
        attachment_refs: list[str],
        related_claim_ids: list[str],
        disposition: str,
        responded_at: datetime,
    ) -> OwnerResponseRecord:
        existing = self.db.scalar(
            select(OwnerResponseRecord).where(
                OwnerResponseRecord.clarification_id == clarification_id
            )
        )
        if existing is not None:
            return existing

        if disposition in {"EXPIRED_OR_CANCELLED", "PENDING"}:
            raise VerificationWorkflowError(
                f"Cannot record OwnerResponseRecord for '{disposition}' without an owner response."
            )

        prov_class = "OWNER_STATEMENT"

        rec = OwnerResponseRecord(
            response_id=_new_id("oresp"),
            clarification_id=clarification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            original_statement=original_statement,
            normalized_response=normalized_response,
            responder_identity=responder_identity,
            attachment_refs_csv=",".join(attachment_refs),
            related_claim_ids_csv=",".join(related_claim_ids),
            disposition=disposition,
            provenance_classification=prov_class,
            responded_at=responded_at,
        )
        try:
            with self.db.begin_nested():
                self.db.add(rec)
                self.db.flush()
            return rec
        except IntegrityError:
            existing_after = self.db.scalar(
                select(OwnerResponseRecord).where(
                    OwnerResponseRecord.clarification_id == clarification_id
                )
            )
            if existing_after is not None:
                return existing_after
            raise

    def get_agent_message(self, *, message_id: str, business_id: str) -> AgentMessageRecord:
        msg = self.db.scalar(
            select(AgentMessageRecord).where(AgentMessageRecord.message_id == message_id)
        )
        if msg is None:
            raise VerificationWorkflowError(f"Agent message '{message_id}' not found.")
        if msg.business_id != business_id:
            raise BusinessScopeViolationError("Cross-business agent message access forbidden.")
        return msg

    def list_findings_for_verification(
        self, *, verification_id: str, business_id: str
    ) -> list[InvestigationFindingRecord]:
        """Return all Bravest investigation findings for a verification run, scoped by business_id."""
        from sqlalchemy import select

        return list(
            self.db.scalars(
                select(InvestigationFindingRecord)
                .where(
                    InvestigationFindingRecord.verification_id == verification_id,
                    InvestigationFindingRecord.business_id == business_id,
                )
                .order_by(InvestigationFindingRecord.created_at.asc())
            )
        )

    def list_conflicts_for_verification(
        self, *, verification_id: str, business_id: str
    ) -> list[CrossInvestigationConflictRecord]:
        """Return all cross-investigation conflicts for a verification run, scoped by business_id."""
        from sqlalchemy import select

        return list(
            self.db.scalars(
                select(CrossInvestigationConflictRecord)
                .where(
                    CrossInvestigationConflictRecord.verification_id == verification_id,
                    CrossInvestigationConflictRecord.business_id == business_id,
                )
                .order_by(CrossInvestigationConflictRecord.created_at.asc())
            )
        )

    def list_owner_interpretations_for_verification(
        self, *, verification_id: str, business_id: str
    ) -> list[OwnerFinancialInterpretationRecord]:
        """Return all owner financial interpretations for a verification run, scoped by business_id."""
        from sqlalchemy import select

        return list(
            self.db.scalars(
                select(OwnerFinancialInterpretationRecord)
                .where(
                    OwnerFinancialInterpretationRecord.verification_id == verification_id,
                    OwnerFinancialInterpretationRecord.business_id == business_id,
                )
                .order_by(OwnerFinancialInterpretationRecord.created_at.asc())
            )
        )

    def list_owner_responses_for_verification(
        self, *, verification_id: str, business_id: str
    ) -> list[OwnerResponseRecord]:
        """Return all structured owner responses linked to a verification run, scoped by business_id."""
        from sqlalchemy import select
        from app.db.models import ClarificationRequestRecord

        return list(
            self.db.scalars(
                select(OwnerResponseRecord)
                .join(
                    ClarificationRequestRecord,
                    OwnerResponseRecord.clarification_id == ClarificationRequestRecord.clarification_id,
                )
                .where(
                    ClarificationRequestRecord.verification_id == verification_id,
                    OwnerResponseRecord.business_id == business_id,
                )
                .order_by(OwnerResponseRecord.created_at.asc())
            )
        )
