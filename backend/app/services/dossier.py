"""Deterministic 8-section Verified Financial Evidence Dossier generator (Part 7)."""

from datetime import datetime, timezone
from decimal import Decimal
import uuid
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.exceptions import VerificationWorkflowError
from app.db.models import (
    AgentMessageRecord,
    ClarificationRequestRecord,
    CrossInvestigationConflictRecord,
    DossierVersionRecord,
    GraphVersionRecord,
    InvestigationDecisionRecord,
    InvestigationFindingRecord,
    InvestigationTaskRecord,
    OwnerApprovalRecord,
    OwnerFinancialInterpretationRecord,
    OwnerResponseRecord,
    VerificationRunRecord,
    VerificationToolExecutionRecord,
)
from app.schemas.intake import IntakePackage
from app.schemas.verification import OWNER_INTERPRETATION_DISCLOSURE


class DossierGeneratorService:
    """Generates versioned 8-section dossiers strictly from persisted records."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def generate_and_persist(
        self,
        *,
        verification_id: str,
        graph_version: str,
        intake: IntakePackage | None = None,
    ) -> DossierVersionRecord:
        run = self.db.scalar(
            select(VerificationRunRecord).where(
                VerificationRunRecord.verification_id == verification_id
            )
        )
        if run is None:
            raise VerificationWorkflowError(f"Verification run '{verification_id}' not found.")

        existing_versions = self.db.scalars(
            select(DossierVersionRecord).where(
                DossierVersionRecord.verification_id == verification_id
            )
        ).all()
        dossier_version = f"d{len(existing_versions) + 1}"
        dossier_id = f"dos_{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc)

        tasks = self.db.scalars(
            select(InvestigationTaskRecord)
            .where(InvestigationTaskRecord.verification_id == verification_id)
            .order_by(InvestigationTaskRecord.id)
        ).all()
        findings = self.db.scalars(
            select(InvestigationFindingRecord)
            .where(InvestigationFindingRecord.verification_id == verification_id)
            .order_by(InvestigationFindingRecord.id)
        ).all()
        conflicts = self.db.scalars(
            select(CrossInvestigationConflictRecord)
            .where(CrossInvestigationConflictRecord.verification_id == verification_id)
            .order_by(CrossInvestigationConflictRecord.id)
        ).all()
        messages = self.db.scalars(
            select(AgentMessageRecord)
            .where(AgentMessageRecord.verification_id == verification_id)
            .order_by(AgentMessageRecord.id)
        ).all()
        clarifications = self.db.scalars(
            select(ClarificationRequestRecord)
            .where(ClarificationRequestRecord.workflow_id == run.workflow_id)
            .order_by(ClarificationRequestRecord.id)
        ).all()
        interpretations = self.db.scalars(
            select(OwnerFinancialInterpretationRecord)
            .where(OwnerFinancialInterpretationRecord.verification_id == verification_id)
            .order_by(OwnerFinancialInterpretationRecord.id)
        ).all()
        approvals = self.db.scalars(
            select(OwnerApprovalRecord)
            .where(OwnerApprovalRecord.workflow_id == run.workflow_id)
            .order_by(OwnerApprovalRecord.id)
        ).all()
        decisions = self.db.scalars(
            select(InvestigationDecisionRecord)
            .where(InvestigationDecisionRecord.verification_id == verification_id)
            .order_by(InvestigationDecisionRecord.id)
        ).all()
        tool_execs = self.db.scalars(
            select(VerificationToolExecutionRecord)
            .where(VerificationToolExecutionRecord.verification_id == verification_id)
            .order_by(VerificationToolExecutionRecord.id)
        ).all()
        graph_versions = self.db.scalars(
            select(GraphVersionRecord)
            .where(GraphVersionRecord.business_id == run.business_id)
            .order_by(GraphVersionRecord.id)
        ).all()

        # Section 1: Business Financial Overview
        sec1_lines = [
            f"Business ID: {run.business_id}",
            f"Graph Version Audited: {graph_version}",
        ]
        if intake is not None:
            credit_total = Decimal("0")
            debit_total = Decimal("0")
            order_count = 0
            invoice_count = 0
            dates: list[str] = []
            for rec in intake.financial_records:
                if rec.record_type == "transaction":
                    if rec.direction == "credit":
                        credit_total += rec.amount
                    elif rec.direction == "debit":
                        debit_total += rec.amount
                elif rec.record_type == "order":
                    order_count += 1
                elif rec.record_type == "invoice":
                    invoice_count += 1
                if rec.transaction_date:
                    dates.append(rec.transaction_date.date().isoformat())

            period_str = f"{min(dates)} to {max(dates)}" if dates else "Not established in records"
            sec1_lines.extend(
                [
                    f"Business Name: {intake.business_profile.trade_name} (Owner: {intake.business_profile.owner_name})",
                    f"Observed Incoming Transaction Activity: {credit_total} INR (raw transaction inflow; NOT automatically revenue)",
                    f"Observed Outgoing Transaction Activity: {debit_total} INR (raw transaction outflow; NOT automatically operating expense)",
                    f"Observed Orders: {order_count} | Observed Invoices: {invoice_count}",
                    f"Financial Period Covered: {period_str}",
                    f"Documents Provided: {len(intake.extracted_documents)}",
                ]
            )
        else:
            sec1_lines.append("IntakePackage details unavailable in current context; overview limited to verification records.")

        # Section 2: Verified Evidence
        verified_findings = [f for f in findings if f.finding_status == "VERIFIED"]
        sec2_lines = [
            f"- [{f.finding_id}] (Strength: {f.evidence_strength}, Refs: {f.supporting_evidence_refs_csv or 'none'}): {f.reasoning_summary}"
            for f in verified_findings
        ] or ["No findings reached unconditional VERIFIED status."]

        # Section 3: Qualified Evidence
        qualified_findings = [f for f in findings if f.finding_status == "QUALIFIED"]
        sec3_lines = [
            f"- [{f.finding_id}] (Strength: {f.evidence_strength}, Limitations: {f.limitations or 'none'}): {f.reasoning_summary}"
            for f in qualified_findings
        ] or ["No qualified findings recorded."]

        # Section 4: Business-Context Financial Interpretation
        sec4_lines = [f"DISCLOSURE: {OWNER_INTERPRETATION_DISCLOSURE}", ""]
        if interpretations:
            for interp in interpretations:
                sec4_lines.append(
                    f"- [{interp.interpretation_id}] AI-Generated={interp.is_ai_generated} | "
                    f"Observed-Records={interp.based_on_observed_records} | "
                    f"Owner-Statements={interp.based_on_owner_statements} | "
                    f"Owner-Review-Status={interp.owner_review_status} | "
                    f"Independent-Corroboration={interp.independent_corroboration_status}\n"
                    f"  Interpretation: {interp.ai_interpretation_text}"
                )
                if interp.owner_correction_text:
                    sec4_lines.append(f"  Owner Correction: {interp.owner_correction_text}")
        else:
            sec4_lines.append("No business-context financial interpretation recorded yet.")

        # Section 5: Discrepancies and Integrity Findings
        integrity_findings = [
            f
            for f in findings
            if f.finding_status != "SUPERSEDED"
            and (f.finding_status in {"DISPUTED", "ESCALATED"} or f.integrity_assessment != "NONE")
        ]
        sec5_lines = [
            f"- [{f.finding_id}] ({f.integrity_assessment} / {f.finding_status}): {f.reasoning_summary}"
            for f in integrity_findings
        ]
        for c in conflicts:
            sec5_lines.append(
                f"- Conflict [{c.conflict_id}] ({c.conflict_type} | Status: {c.resolution_status} | "
                f"Findings: {c.finding_a_id} vs {c.finding_b_id} | Graph: {c.graph_version}): "
                f"{c.description} | Resolution: {c.resolution_summary or 'None recorded'}"
            )
        if not sec5_lines:
            sec5_lines.append("No discrepancies or integrity findings recorded.")

        # Section 6: Evidence Gaps and Limitations
        unresolved_findings = [f for f in findings if f.finding_status == "UNRESOLVED"]
        sec6_lines = [
            f"- [{f.finding_id}] (Unresolved): {f.reasoning_summary} | Limitations: {f.limitations}"
            for f in unresolved_findings
        ]
        pending_clars = [c for c in clarifications if c.status == "PENDING"]
        for c in pending_clars:
            sec6_lines.append(
                f"- Pending Owner Clarification [{c.clarification_id}]: {c.question_for_business_owner}"
            )
        if not sec6_lines:
            sec6_lines.append("No unresolved evidence gaps recorded.")

        # Section 7: Recommendations
        sec7_lines = []
        if pending_clars:
            sec7_lines.append("Obtain pending business-owner clarifications and supporting source documents.")
        if any(m.status == "PENDING" for m in messages):
            sec7_lines.append("Complete pending Evidence Agent cross-examination / reassessment responses.")
        if not sec7_lines:
            sec7_lines.append(
                "Maintain authenticated source records (bank statements/AA, GST/e-invoicing, signed delivery proofs) for uncorroborated items."
            )

        # Section 8: Audit Traceability
        sec8_lines = [
            f"Verification ID: {verification_id}",
            f"Workflow ID: {run.workflow_id}",
            f"Active Graph Version: {graph_version} (Total Graph Versions: {len(graph_versions)})",
            f"Dossier Version: {dossier_version}",
            f"Generated At: {now.isoformat()}",
            f"Investigation Tasks ({len(tasks)}): {', '.join(t.task_id for t in tasks) or 'none'}",
            f"Findings ({len(findings)}): {', '.join(f.finding_id for f in findings) or 'none'}",
            f"Conflicts ({len(conflicts)}): {', '.join(f'{c.conflict_id}({c.resolution_status})' for c in conflicts) or 'none'}",
            f"Decisions ({len(decisions)}): {', '.join(d.decision_id for d in decisions) or 'none'}",
            f"Tool Executions ({len(tool_execs)}): {', '.join(e.execution_id for e in tool_execs[:20]) or 'none'}",
            f"Cross-Agent Messages ({len(messages)}): {', '.join(m.message_id for m in messages) or 'none'}",
            f"Owner Approvals ({len(approvals)}): {', '.join(a.approval_id for a in approvals) or 'none'}",
        ]

        dossier = DossierVersionRecord(
            dossier_id=dossier_id,
            verification_id=verification_id,
            workflow_id=run.workflow_id,
            business_id=run.business_id,
            dossier_version=dossier_version,
            graph_version=graph_version,
            section_1_business_financial_overview="\n".join(sec1_lines),
            section_2_verified_evidence="\n".join(sec2_lines),
            section_3_qualified_evidence="\n".join(sec3_lines),
            section_4_business_context_interpretation="\n".join(sec4_lines),
            section_5_discrepancies_and_integrity="\n".join(sec5_lines),
            section_6_evidence_gaps_and_limitations="\n".join(sec6_lines),
            section_7_recommendations="\n".join(sec7_lines),
            section_8_audit_traceability="\n".join(sec8_lines),
            disclosure_included=True,
            generated_at=now,
        )
        self.db.add(dossier)
        run.active_dossier_version = dossier_version
        self.db.flush()
        return dossier

    def get_latest_dossier(self, *, verification_id: str) -> DossierVersionRecord | None:
        return self.db.scalar(
            select(DossierVersionRecord)
            .where(DossierVersionRecord.verification_id == verification_id)
            .order_by(desc(DossierVersionRecord.id))
        )
