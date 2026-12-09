"""Central synchronous Case Orchestrator controlling the end-to-end Case Agent lifecycle."""

from datetime import datetime, timezone
import time
from typing import Any, Callable
import uuid
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from agents.case.runtime import CaseAgentRuntime
from agents.verification.runtime import VerificationAgentRuntime
from app.core.config import get_settings
from app.core.exceptions import AgentExecutionLimitError, CaseAssessmentError
from app.core.logging import get_logger
from app.db.models import (
    CaseAssessmentRecord,
    CaseAssessmentVersionRecord,
    CaseDossierVersionRecord,
    CaseExecutionRecord,
    GraphVersionRecord,
    VerificationRunRecord,
)
from app.graph.client import Neo4jClient
from app.graph.read_only import ReadOnlyEvidenceGraphReader
from app.llm.base import LLMProviderAdapter
from app.llm.usage_tracker import LLMUsageTracker
from app.schemas.appraisal import CaseExecutionResult
from app.services.appraisal.assessment_engine import CaseAppraisalService
from app.services.intake.event_handler import IntakeEventHandler
from app.services.verification_audit import VerificationAuditService

logger = get_logger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CaseOrchestrator:
    """Central orchestrator owning the synchronous Case Agent appraisal & Bravest lifecycle."""

    def __init__(
        self,
        db: Session,
        *,
        graph_reader: ReadOnlyEvidenceGraphReader,
        llm: LLMProviderAdapter | None = None,
        neo4j_client: Neo4jClient | None = None,
        verification_runner: Callable[[str, str], dict[str, Any]] | None = None,
        execution_timeout_seconds: float | None = None,
        tool_timeout_seconds: float | None = None,
    ) -> None:
        self.db = db
        self.graph_reader = graph_reader
        self.neo4j_client = neo4j_client
        settings = get_settings()
        self.execution_timeout_seconds = (
            float(execution_timeout_seconds)
            if execution_timeout_seconds is not None
            else float(settings.case_agent_execution_timeout_seconds)
        )
        self.case_runtime = CaseAgentRuntime(
            db,
            graph_reader,
            llm=llm,
            tool_timeout_seconds=tool_timeout_seconds,
        )
        self.appraisal_svc = CaseAppraisalService(db, graph_reader)
        self.audit_svc = VerificationAuditService(db)
        self.usage_tracker = LLMUsageTracker(db)
        self._verification_runner = verification_runner

    def execute_initial_assessment(
        self,
        *,
        case: CaseAssessmentRecord,
        graph_version: str,
        applicable_channels: list[str] | None = None,
        idempotency_key: str | None = None,
    ) -> CaseExecutionResult:
        """Execute Stage 1 synchronously: Investigation -> Calculation -> Scheme -> Initial Dossier."""
        if idempotency_key:
            existing = self.db.scalar(
                select(CaseExecutionRecord).where(CaseExecutionRecord.idempotency_key == idempotency_key)
            )
            if existing is not None:
                if existing.overall_status == "RUNNING":
                    raise CaseAssessmentError("An initial assessment with this idempotency_key is already running.")
                return self._build_result(existing)

        gv = self.db.scalar(
            select(GraphVersionRecord).where(
                GraphVersionRecord.business_id == case.business_id,
                GraphVersionRecord.graph_version == graph_version,
            )
        )
        if gv is None:
            raise CaseAssessmentError(
                f"Graph version '{graph_version}' not found for business '{case.business_id}'."
            )

        deadline = time.monotonic() + self.execution_timeout_seconds
        exec_id = f"cexec_{uuid.uuid4().hex[:12]}"
        exec_rec = CaseExecutionRecord(
            execution_id=exec_id,
            idempotency_key=idempotency_key,
            case_id=case.case_id,
            business_id=case.business_id,
            graph_version=graph_version,
            overall_status="RUNNING",
        )
        self.db.add(exec_rec)
        case.status = "RUNNING"
        self.db.commit()

        try:
            inv_res = self.case_runtime.investigate_and_understand(
                case_id=case.case_id,
                execution_id=exec_id,
                business_id=case.business_id,
                workflow_id=case.workflow_id,
                graph_version=graph_version,
                loan_purpose=case.loan_purpose,
                requested_amount=str(case.requested_amount),
                deadline_monotonic=deadline,
            )
            exec_rec.business_understanding_status = "COMPLETED"
            exec_rec.investigation_status = (
                "CLARIFICATION_REQUIRED" if inv_res["clarification_required"] else "COMPLETED"
            )
            exec_rec.clarification_ids_json = inv_res["clarification_ids"]

            if inv_res["clarification_required"]:
                exec_rec.overall_status = "CLARIFICATION_REQUIRED"
                exec_rec.completed_at = _utcnow()
                case.status = "CLARIFICATION_REQUIRED"
                self.db.commit()
                return self._build_result(exec_rec)

            def _interp(**kwargs: Any) -> dict[str, Any]:
                return self.case_runtime.interpret_results(
                    case_id=case.case_id,
                    execution_id=exec_id,
                    business_id=case.business_id,
                    workflow_id=case.workflow_id,
                    graph_version=graph_version,
                    deadline_monotonic=deadline,
                    **kwargs,
                )

            ver_rec = self.appraisal_svc.run_assessment(
                case_id=case.case_id,
                target_graph_version=graph_version,
                assessment_stage="INITIAL",
                applicable_channels=applicable_channels,
                agent_understanding=inv_res["business_understanding"],
                agent_findings=inv_res["investigation_findings"],
                agent_interpreter=_interp,
            )
            dossier = self.db.scalar(
                select(CaseDossierVersionRecord).where(
                    CaseDossierVersionRecord.version_id == ver_rec.version_id
                )
            )
            exec_rec.financial_appraisal_status = "COMPLETED"
            exec_rec.scheme_evaluation_status = "COMPLETED"
            exec_rec.initial_version_id = ver_rec.version_id
            exec_rec.initial_dossier_id = dossier.dossier_id if dossier else None
            exec_rec.overall_status = "INITIAL_COMPLETED"
            exec_rec.completed_at = _utcnow()
            if dossier is not None:
                IntakeEventHandler(self.db).handle_dossier_completed(
                    business_id=case.business_id,
                    workflow_id=case.workflow_id,
                    case_id=case.case_id,
                    dossier_id=dossier.dossier_id,
                )
            self.db.commit()
            return self._build_result(exec_rec)
        except Exception as exc:
            self.db.rollback()
            er = self.db.scalar(select(CaseExecutionRecord).where(CaseExecutionRecord.execution_id == exec_id))
            c = self.db.scalar(select(CaseAssessmentRecord).where(CaseAssessmentRecord.case_id == case.case_id))
            if er:
                er.overall_status = "FAILED"
                er.errors_json = [str(exc)]
                er.completed_at = _utcnow()
            if c:
                c.status = "FAILED"
                c.error_message = str(exc)
            self.db.commit()
            raise

    def resume_initial_assessment(
        self,
        *,
        case: CaseAssessmentRecord,
        execution_id: str,
        clarification_id: str = "",
        owner_response: str = "",
        applicable_channels: list[str] | None = None,
    ) -> CaseExecutionResult:
        """Resume a paused Stage 1 CaseExecutionRecord after owner clarification."""
        exec_rec = (
            self.db.scalar(
                select(CaseExecutionRecord).where(
                    CaseExecutionRecord.execution_id == execution_id,
                    CaseExecutionRecord.case_id == case.case_id,
                )
            )
            if execution_id
            else self.db.scalar(
                select(CaseExecutionRecord)
                .where(
                    CaseExecutionRecord.case_id == case.case_id,
                    CaseExecutionRecord.overall_status == "CLARIFICATION_REQUIRED",
                )
                .order_by(desc(CaseExecutionRecord.id))
            )
        )
        if exec_rec is None:
            raise CaseAssessmentError(f"No paused Stage 1 CaseExecutionRecord found for case '{case.case_id}'.")

        gv = exec_rec.graph_version
        deadline = time.monotonic() + self.execution_timeout_seconds
        exec_rec.overall_status = "RUNNING"
        exec_rec.completed_at = None
        case.status = "RUNNING"
        self.db.commit()

        try:
            clar_findings = (
                [
                    {
                        "finding_id": clarification_id or "clar_resp",
                        "finding_status": "OWNER_CLARIFICATION",
                        "reasoning_summary": owner_response,
                    }
                ]
                if owner_response
                else None
            )
            inv_res = self.case_runtime.investigate_and_understand(
                case_id=case.case_id,
                execution_id=exec_rec.execution_id,
                business_id=case.business_id,
                workflow_id=case.workflow_id,
                graph_version=gv,
                loan_purpose=case.loan_purpose,
                requested_amount=str(case.requested_amount),
                bravest_findings=clar_findings,
                deadline_monotonic=deadline,
            )
            exec_rec.business_understanding_status = "COMPLETED"
            exec_rec.investigation_status = "COMPLETED"

            def _interp(**kwargs: Any) -> dict[str, Any]:
                return self.case_runtime.interpret_results(
                    case_id=case.case_id,
                    execution_id=exec_rec.execution_id,
                    business_id=case.business_id,
                    workflow_id=case.workflow_id,
                    graph_version=gv,
                    deadline_monotonic=deadline,
                    **kwargs,
                )

            ver_rec = self.appraisal_svc.run_assessment(
                case_id=case.case_id,
                target_graph_version=gv,
                assessment_stage="INITIAL",
                applicable_channels=applicable_channels,
                agent_understanding=inv_res["business_understanding"],
                agent_findings=inv_res["investigation_findings"],
                agent_interpreter=_interp,
            )
            dossier = self.db.scalar(
                select(CaseDossierVersionRecord).where(
                    CaseDossierVersionRecord.version_id == ver_rec.version_id
                )
            )
            exec_rec.financial_appraisal_status = "COMPLETED"
            exec_rec.scheme_evaluation_status = "COMPLETED"
            exec_rec.initial_version_id = ver_rec.version_id
            exec_rec.initial_dossier_id = dossier.dossier_id if dossier else None
            exec_rec.overall_status = "INITIAL_COMPLETED"
            exec_rec.completed_at = _utcnow()
            if dossier is not None:
                IntakeEventHandler(self.db).handle_dossier_completed(
                    business_id=case.business_id,
                    workflow_id=case.workflow_id,
                    case_id=case.case_id,
                    dossier_id=dossier.dossier_id,
                )
            self.db.commit()
            return self._build_result(exec_rec)
        except Exception as exc:
            self.db.rollback()
            er = self.db.scalar(select(CaseExecutionRecord).where(CaseExecutionRecord.execution_id == exec_rec.execution_id))
            if er:
                er.overall_status = "FAILED"
                er.errors_json = [str(exc)]
                er.completed_at = _utcnow()
            c = self.db.scalar(select(CaseAssessmentRecord).where(CaseAssessmentRecord.case_id == case.case_id))
            if c:
                c.status = "FAILED"
                c.error_message = str(exc)
            self.db.commit()
            raise

    def execute_reassessment(
        self,
        *,
        case: CaseAssessmentRecord,
        verification_id: str | None = None,
        run_bravest: bool = False,
        target_graph_version: str | None = None,
        applicable_channels: list[str] | None = None,
        idempotency_key: str | None = None,
    ) -> CaseExecutionResult:
        """Execute Stage 2 (optional Bravest) + Stage 3 (Updated Assessment & Dossier) synchronously."""
        if idempotency_key:
            existing = self.db.scalar(
                select(CaseExecutionRecord).where(CaseExecutionRecord.idempotency_key == idempotency_key)
            )
            if existing is not None:
                if existing.overall_status == "RUNNING":
                    raise CaseAssessmentError("A reassessment with this idempotency_key is already running.")
                return self._build_result(existing)

        active_exec = self.db.scalar(
            select(CaseExecutionRecord).where(
                CaseExecutionRecord.case_id == case.case_id,
                CaseExecutionRecord.overall_status == "RUNNING",
            )
        )
        if active_exec is not None:
            raise CaseAssessmentError(
                f"Concurrent reassessment blocked: execution '{active_exec.execution_id}' is already RUNNING."
            )

        prior_ver = (
            self.db.scalar(
                select(CaseAssessmentVersionRecord).where(
                    CaseAssessmentVersionRecord.version_id == case.latest_version_id
                )
            )
            if case.latest_version_id
            else None
        )
        prior_dossier = (
            self.db.scalar(
                select(CaseDossierVersionRecord).where(
                    CaseDossierVersionRecord.version_id == prior_ver.version_id
                )
            )
            if prior_ver
            else None
        )
        vrun_default = (
            self.db.scalar(
                select(VerificationRunRecord).where(VerificationRunRecord.verification_id == verification_id)
            )
            if verification_id and not target_graph_version
            else None
        )
        gv = target_graph_version or (
            vrun_default.graph_version if vrun_default else (prior_ver.graph_version if prior_ver else None)
        )
        if not gv:
            raise CaseAssessmentError("Cannot determine target graph_version for reassessment.")

        deadline = time.monotonic() + self.execution_timeout_seconds
        exec_id = f"cexec_{uuid.uuid4().hex[:12]}"
        exec_rec = CaseExecutionRecord(
            execution_id=exec_id,
            idempotency_key=idempotency_key,
            case_id=case.case_id,
            business_id=case.business_id,
            graph_version=gv,
            verification_id=verification_id,
            overall_status="RUNNING",
            initial_version_id=prior_ver.version_id if prior_ver else None,
            initial_dossier_id=prior_dossier.dossier_id if prior_dossier else None,
        )
        self.db.add(exec_rec)
        self.db.commit()

        # Stage 2: Invoke Bravest if requested and no verification_id supplied
        if run_bravest and not verification_id:
            try:
                if self._verification_runner is not None:
                    bravest_res = self._verification_runner(case.workflow_id, gv)
                elif self.neo4j_client is not None:
                    v_runtime = VerificationAgentRuntime(self.db, self.neo4j_client)
                    v_rec = v_runtime.start(
                        workflow_id=case.workflow_id,
                        deadline_monotonic=deadline,
                    )
                    bravest_res = {"verification_id": v_rec.verification_id, "status": v_rec.status}
                else:
                    raise CaseAssessmentError("No VerificationAgentRuntime or verification_runner configured.")

                verification_id = bravest_res.get("verification_id")
                v_status = str(bravest_res.get("status") or "COMPLETED").upper()
                exec_rec.verification_id = verification_id
                exec_rec.bravest_verification_status = v_status
                if v_status not in {"COMPLETED", "COMPLETED_QUALIFIED"}:
                    exec_rec.overall_status = "PARTIAL_VERIFICATION_INCOMPLETE"
                    exec_rec.errors_json = [f"Bravest verification ended with status '{v_status}'."]
                    exec_rec.completed_at = _utcnow()
                    self.db.commit()
                    return self._build_result(exec_rec)
            except Exception as exc:
                exec_rec.bravest_verification_status = "FAILED"
                exec_rec.overall_status = "PARTIAL_VERIFICATION_FAILED"
                exec_rec.errors_json = [f"Bravest verification failed: {exc}"]
                exec_rec.completed_at = _utcnow()
                self.db.commit()
                return self._build_result(exec_rec)
        else:
            if not verification_id:
                raise CaseAssessmentError("verification_id is required when run_bravest=False.")
            vrun = self.db.scalar(
                select(VerificationRunRecord).where(VerificationRunRecord.verification_id == verification_id)
            )
            if vrun is None or vrun.business_id != case.business_id:
                raise CaseAssessmentError(f"Verification run '{verification_id}' not found for business.")
            exec_rec.bravest_verification_status = vrun.status

        # Stage 3: Case Agent Reassessment
        try:
            if time.monotonic() > deadline:
                raise AgentExecutionLimitError("Case Agent reassessment exceeded overall execution deadline.")
            from app.services.structured_findings import finding_record_to_case_dict

            b_findings = [
                finding_record_to_case_dict(f)
                for f in self.audit_svc.list_findings_for_verification(
                    verification_id=verification_id, business_id=case.business_id
                )
            ]
            inv_res = self.case_runtime.investigate_and_understand(
                case_id=case.case_id,
                execution_id=exec_id,
                business_id=case.business_id,
                workflow_id=case.workflow_id,
                graph_version=gv,
                loan_purpose=case.loan_purpose,
                requested_amount=str(case.requested_amount),
                bravest_findings=b_findings,
                deadline_monotonic=deadline,
            )
            exec_rec.business_understanding_status = "COMPLETED"
            exec_rec.investigation_status = "COMPLETED"

            def _interp(**kwargs: Any) -> dict[str, Any]:
                return self.case_runtime.interpret_results(
                    case_id=case.case_id,
                    execution_id=exec_id,
                    business_id=case.business_id,
                    workflow_id=case.workflow_id,
                    graph_version=gv,
                    deadline_monotonic=deadline,
                    **kwargs,
                )

            upd_ver = self.appraisal_svc.run_assessment(
                case_id=case.case_id,
                target_graph_version=gv,
                assessment_stage="UPDATED",
                verification_id=verification_id,
                applicable_channels=applicable_channels,
                agent_understanding=inv_res["business_understanding"],
                agent_findings=inv_res["investigation_findings"],
                agent_interpreter=_interp,
            )
            upd_dos = self.db.scalar(
                select(CaseDossierVersionRecord).where(
                    CaseDossierVersionRecord.version_id == upd_ver.version_id
                )
            )
            exec_rec.financial_appraisal_status = "COMPLETED"
            exec_rec.scheme_evaluation_status = "COMPLETED"
            exec_rec.updated_version_id = upd_ver.version_id
            exec_rec.updated_dossier_id = upd_dos.dossier_id if upd_dos else None
            exec_rec.overall_status = "UPDATED_COMPLETED"
            exec_rec.completed_at = _utcnow()
            if upd_dos is not None:
                IntakeEventHandler(self.db).handle_dossier_completed(
                    business_id=case.business_id,
                    workflow_id=case.workflow_id,
                    case_id=case.case_id,
                    dossier_id=upd_dos.dossier_id,
                )
            self.db.commit()
            return self._build_result(exec_rec)
        except Exception as exc:
            self.db.rollback()
            er = self.db.scalar(select(CaseExecutionRecord).where(CaseExecutionRecord.execution_id == exec_id))
            if er:
                er.overall_status = "FAILED"
                er.errors_json = [str(exc)]
                er.completed_at = _utcnow()
                self.db.commit()
            raise

    def _build_result(self, exec_rec: CaseExecutionRecord) -> CaseExecutionResult:
        usage = self.usage_tracker.get_workflow_breakdown(exec_rec.case_id)
        return CaseExecutionResult(
            case_id=exec_rec.case_id,
            execution_id=exec_rec.execution_id,
            overall_status=exec_rec.overall_status,
            business_understanding_status=exec_rec.business_understanding_status,
            investigation_status=exec_rec.investigation_status,
            financial_appraisal_status=exec_rec.financial_appraisal_status,
            scheme_evaluation_status=exec_rec.scheme_evaluation_status,
            bravest_verification_status=exec_rec.bravest_verification_status,
            initial_version_id=exec_rec.initial_version_id,
            updated_version_id=exec_rec.updated_version_id,
            initial_dossier_id=exec_rec.initial_dossier_id,
            updated_dossier_id=exec_rec.updated_dossier_id,
            clarification_ids=exec_rec.clarification_ids_json,
            errors=exec_rec.errors_json,
            token_usage=usage,
        )
