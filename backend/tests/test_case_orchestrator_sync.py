"""Tests for synchronous CaseOrchestrator covering all 16 required scenarios."""

from decimal import Decimal
from pathlib import Path
import time
import unittest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.exceptions import AgentExecutionLimitError, CaseAssessmentError, LLMProviderError
from app.db.base import Base
from app.db.models import (
    CaseAssessmentJobRecord,
    CaseAssessmentRecord,
    CaseAssessmentVersionRecord,
    CaseDossierVersionRecord,
    CaseExecutionRecord,
    ClarificationRequestRecord,
    GraphVersionRecord,
    InvestigationFindingRecord,
    InvestigationTaskRecord,
    LLMUsageRecord,
    ToolExecutionTraceRecord,
    VerificationRunRecord,
)
from app.db.session import get_db
from app.llm.base import LLMProviderAdapter, LLMResponse, TokenUsage, ToolCallRequest, ToolDefinition
from app.main import app
from app.orchestrator.case_orchestrator import CaseOrchestrator
from app.services.appraisal.evidence_mapper import build_financial_evidence_dataset
from app.services.appraisal.revenue import analyze_revenue
from app.services.appraisal.scheme_importer import validate_and_import_scheme_csv
from tests.test_case_agent_complete import _FakeGraphReader, _sample_graph_v1


class _ScriptedInvestigationLLM(LLMProviderAdapter):
    """Multi-step scripted LLM invoking graph tools, recording understanding/findings, and interpreting."""

    def __init__(self, *, trigger_clarification: bool = False, fail_on_call: bool = False) -> None:
        self.calls = 0
        self.trigger_clarification = trigger_clarification
        self.fail_on_call = fail_on_call

    def generate_with_tools(
        self, *, system_instruction: str, messages: list[dict], tools: list[ToolDefinition]
    ) -> LLMResponse:
        self.calls += 1
        if self.fail_on_call:
            raise RuntimeError("Simulated Gemini timeout")

        tool_names = {t.name for t in tools}
        # Interpretation phase
        if "get_graph_overview" not in tool_names:
            return LLMResponse(
                text="Interpretation complete.",
                tool_calls=[
                    ToolCallRequest(
                        id=f"interp_{self.calls}",
                        name="record_investigation_finding",
                        arguments={
                            "category": "INTERPRETATION",
                            "severity": "INFO",
                            "description": "Tailoring business shows steady 6-month UPI inflows.",
                            "evidence_refs": ["tx_rev_1"],
                            "explanation": "Cash DSCR and OACADS are grounded in observed records.",
                        },
                    )
                ],
                usage=TokenUsage(prompt_tokens=80, completion_tokens=30, cached_tokens=20, total_tokens=110),
                model="gemini-test",
                provider="gemini",
            )

        if self.calls == 1:
            return LLMResponse(
                text="",
                tool_calls=[ToolCallRequest(id="tc_1", name="get_graph_overview", arguments={})],
                usage=TokenUsage(prompt_tokens=100, completion_tokens=15, cached_tokens=10, total_tokens=115),
                model="gemini-test",
                provider="gemini",
            )
        if self.calls == 2:
            return LLMResponse(
                text="",
                tool_calls=[
                    ToolCallRequest(id="tc_2", name="get_node_details", arguments={"node_id": "biz_1"}),
                    ToolCallRequest(
                        id="tc_3",
                        name="record_business_understanding",
                        arguments={
                            "business_model_summary": "Retail tailoring enterprise in Coimbatore",
                            "operating_process": "Custom stitching & retail fabric sales",
                            "sales_channels": ["UPI", "Cash"],
                            "seasonal_patterns": "Festival peak Q3/Q4",
                            "source_refs": ["biz_1", "doc_bank"],
                        },
                    ),
                ],
                usage=TokenUsage(prompt_tokens=120, completion_tokens=40, cached_tokens=30, total_tokens=160),
                model="gemini-test",
                provider="gemini",
            )
        if self.trigger_clarification:
            return LLMResponse(
                text="",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_clar",
                        name="request_owner_clarification",
                        arguments={
                            "question": "Please confirm your essential monthly household expenses.",
                            "ambiguity_description": "Household cash requirement missing.",
                            "affected_record_ids": ["biz_1"],
                            "priority": "HIGH",
                        },
                    )
                ],
                usage=TokenUsage(prompt_tokens=90, completion_tokens=25, total_tokens=115),
                model="gemini-test",
                provider="gemini",
            )
        return LLMResponse(
            text="Investigation complete.",
            tool_calls=[
                ToolCallRequest(
                    id="tc_done",
                    name="complete_investigation",
                    arguments={"summary": "Explored business profile and revenue records."},
                )
            ],
            usage=TokenUsage(prompt_tokens=110, completion_tokens=20, total_tokens=130),
            model="gemini-test",
            provider="gemini",
        )


class CaseOrchestratorSyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, autocommit=False, autoflush=False, expire_on_commit=False)
        self.db = self.SessionLocal()
        csv_path = Path(__file__).resolve().parents[1] / "nidhara_scheme_seed_catalogue.csv"
        validate_and_import_scheme_csv(self.db, csv_path)
        self.db.add(GraphVersionRecord(business_id="biz_1", graph_version="v1", version_reason="Initial"))
        self.db.add(GraphVersionRecord(business_id="biz_1", graph_version="v2", parent_graph_version="v1", version_reason="Addendum"))
        self.db.add(
            CaseAssessmentRecord(
                case_id="case_sync_1",
                business_id="biz_1",
                workflow_id="wf_sync_1",
                loan_purpose="Working capital",
                requested_amount=Decimal("200000"),
                requested_tenure_months=24,
                proposed_interest_rate_pct=Decimal("12.0"),
            )
        )
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_full_synchronous_lifecycle_with_bravest(self) -> None:
        nodes_v1, rels_v1 = _sample_graph_v1()
        nodes_v2 = list(nodes_v1) + [
            {
                "node_id": "tx_post_v2",
                "node_type": "Transaction",
                "graph_version": "v2",
                "evidence_classification": "T1",
                "uncertainty_status": "SUPPORTED",
                "properties": {
                    "amount": "40000",
                    "currency": "INR",
                    "direction": "credit",
                    "transaction_date": "2026-06-28",
                    "payment_method": "upi",
                    "counterparty_entity_id": "cp_1",
                    "origin_graph_version": "v2",
                },
                "source_references": [],
            }
        ]
        reader = _FakeGraphReader({"v1": nodes_v1, "v2": nodes_v2}, {"v1": rels_v1, "v2": rels_v1})
        llm = _ScriptedInvestigationLLM()

        def _fake_bravest(workflow_id: str, gv: str) -> dict:
            self.db.add(
                VerificationRunRecord(
                    verification_id="ver_sync_1",
                    workflow_id=workflow_id,
                    business_id="biz_1",
                    graph_version="v1",
                    status="COMPLETED",
                )
            )
            self.db.add(
                InvestigationTaskRecord(
                    task_id="task_sync_1",
                    verification_id="ver_sync_1",
                    workflow_id=workflow_id,
                    business_id="biz_1",
                    thread_id="REVENUE",
                    thread_type="REVENUE",
                    objective="Verify revenue",
                    reason="Check",
                    priority="HIGH",
                    graph_version="v1",
                )
            )
            self.db.add(
                InvestigationFindingRecord(
                    finding_id="bf_sync_1",
                    verification_id="ver_sync_1",
                    task_id="task_sync_1",
                    business_id="biz_1",
                    thread_id="REVENUE",
                    claim_references_csv="tx_rev_1",
                    supporting_evidence_refs_csv="tx_rev_1",
                    evidence_strength="STRONG",
                    validity_assessment="VALID",
                    consistency_assessment="CONSISTENT",
                    integrity_assessment="CLEAN",
                    finding_status="VERIFIED",
                    reasoning_summary="Verified",
                    graph_version="v1",
                )
            )
            self.db.flush()
            return {"verification_id": "ver_sync_1", "status": "COMPLETED"}

        orch = CaseOrchestrator(
            self.db,
            graph_reader=reader,  # type: ignore[arg-type]
            llm=llm,
            verification_runner=_fake_bravest,
        )
        case = self.db.scalar(select(CaseAssessmentRecord).where(CaseAssessmentRecord.case_id == "case_sync_1"))

        # Stage 1: Synchronous Initial Assessment
        res1 = orch.execute_initial_assessment(case=case, graph_version="v1")
        self.assertEqual(res1.overall_status, "INITIAL_COMPLETED")
        self.assertIsNotNone(res1.initial_dossier_id)
        self.assertGreater(llm.calls, 0)
        # No background jobs created on synchronous path
        self.assertEqual(len(list(self.db.scalars(select(CaseAssessmentJobRecord)))), 0)
        # Tool traces persisted
        traces = list(self.db.scalars(select(ToolExecutionTraceRecord).where(ToolExecutionTraceRecord.workflow_id == res1.execution_id)))
        self.assertGreaterEqual(len(traces), 3)
        # Token usage attributed with execution_id and cached_tokens
        usage_rows = list(self.db.scalars(select(LLMUsageRecord).where(LLMUsageRecord.execution_id == res1.execution_id)))
        self.assertGreater(len(usage_rows), 0)
        self.assertTrue(any(u.cached_tokens > 0 for u in usage_rows))

        # Stage 2 & 3: Bravest + Reassessment on v2
        res2 = orch.execute_reassessment(case=case, run_bravest=True, target_graph_version="v2")
        self.assertEqual(res2.overall_status, "UPDATED_COMPLETED")
        self.assertIsNotNone(res2.updated_dossier_id)
        self.assertNotEqual(res1.initial_version_id, res2.updated_version_id)

        # Initial dossier remains immutable
        dos1 = self.db.scalar(select(CaseDossierVersionRecord).where(CaseDossierVersionRecord.dossier_id == res1.initial_dossier_id))
        dos2 = self.db.scalar(select(CaseDossierVersionRecord).where(CaseDossierVersionRecord.dossier_id == res2.updated_dossier_id))
        self.assertEqual(dos1.assessment_stage, "INITIAL")
        self.assertEqual(dos2.assessment_stage, "UPDATED")
        self.assertEqual(dos2.sections_json["14_bravest_verification_findings"]["post_verification_unverified_evidence"]["count"], 1)

        # Verify source_refs preserved on LLM-populated business_profile_json attributes
        ver1 = self.db.scalar(select(CaseAssessmentVersionRecord).where(CaseAssessmentVersionRecord.version_id == res1.initial_version_id))
        self.assertEqual(ver1.business_profile_json["operating_process"]["source_refs"], ["biz_1", "doc_bank"])
        self.assertEqual(ver1.business_profile_json["seasonal_patterns"]["source_refs"], ["biz_1", "doc_bank"])

    def test_clarification_required_stops_cleanly(self) -> None:
        nodes_v1, rels_v1 = _sample_graph_v1()
        reader = _FakeGraphReader({"v1": nodes_v1}, {"v1": rels_v1})
        llm = _ScriptedInvestigationLLM(trigger_clarification=True)
        orch = CaseOrchestrator(self.db, graph_reader=reader, llm=llm)  # type: ignore[arg-type]
        case = self.db.scalar(select(CaseAssessmentRecord).where(CaseAssessmentRecord.case_id == "case_sync_1"))

        res = orch.execute_initial_assessment(case=case, graph_version="v1")
        self.assertEqual(res.overall_status, "CLARIFICATION_REQUIRED")
        self.assertEqual(len(res.clarification_ids), 1)
        self.assertIsNone(res.initial_dossier_id)
        clar = self.db.scalar(select(ClarificationRequestRecord).where(ClarificationRequestRecord.clarification_id == res.clarification_ids[0]))
        self.assertEqual(clar.requested_by_agent, "case_agent")

    def test_llm_failure_and_bravest_failure_handling(self) -> None:
        nodes_v1, rels_v1 = _sample_graph_v1()
        reader = _FakeGraphReader({"v1": nodes_v1}, {"v1": rels_v1})
        failing_llm = _ScriptedInvestigationLLM(fail_on_call=True)
        orch = CaseOrchestrator(self.db, graph_reader=reader, llm=failing_llm)  # type: ignore[arg-type]
        case = self.db.scalar(select(CaseAssessmentRecord).where(CaseAssessmentRecord.case_id == "case_sync_1"))

        with self.assertRaises(LLMProviderError):
            orch.execute_initial_assessment(case=case, graph_version="v1")
        failed_usage = self.db.scalar(select(LLMUsageRecord).where(LLMUsageRecord.status == "FAILED"))
        self.assertIsNotNone(failed_usage)
        exec_rec = self.db.scalar(select(CaseExecutionRecord).where(CaseExecutionRecord.case_id == "case_sync_1"))
        self.assertEqual(exec_rec.overall_status, "FAILED")

        # Bravest failure preserves partial state without falsely marking verified
        def _failing_bravest(_wf: str, _gv: str) -> dict:
            raise RuntimeError("Bravest unavailable")

        orch2 = CaseOrchestrator(
            self.db,
            graph_reader=reader,  # type: ignore[arg-type]
            llm=_ScriptedInvestigationLLM(),
            verification_runner=_failing_bravest,
        )
        res_partial = orch2.execute_reassessment(case=case, run_bravest=True, target_graph_version="v1")
        self.assertEqual(res_partial.overall_status, "PARTIAL_VERIFICATION_FAILED")
        self.assertEqual(res_partial.bravest_verification_status, "FAILED")
        self.assertIsNone(res_partial.updated_dossier_id)

    def test_synchronous_idempotency_and_concurrent_reassess_lock(self) -> None:
        nodes_v1, rels_v1 = _sample_graph_v1()
        reader = _FakeGraphReader({"v1": nodes_v1}, {"v1": rels_v1})
        orch = CaseOrchestrator(self.db, graph_reader=reader, llm=_ScriptedInvestigationLLM())  # type: ignore[arg-type]
        case = self.db.scalar(select(CaseAssessmentRecord).where(CaseAssessmentRecord.case_id == "case_sync_1"))

        r1 = orch.execute_initial_assessment(case=case, graph_version="v1", idempotency_key="idem_sync_init")
        r2 = orch.execute_initial_assessment(case=case, graph_version="v1", idempotency_key="idem_sync_init")
        self.assertEqual(r1.execution_id, r2.execution_id)
        self.assertEqual(r1.initial_dossier_id, r2.initial_dossier_id)
        self.assertEqual(len(list(self.db.scalars(select(CaseDossierVersionRecord)))), 1)

        # Simulate active RUNNING execution blocking concurrent reassessment
        self.db.add(
            CaseExecutionRecord(
                execution_id="exec_running_1",
                case_id="case_sync_1",
                business_id="biz_1",
                graph_version="v1",
                overall_status="RUNNING",
            )
        )
        self.db.commit()
        with self.assertRaises(CaseAssessmentError):
            orch.execute_reassessment(case=case, run_bravest=True, target_graph_version="v1")

    def test_api_repeated_sync_requests_idempotent(self) -> None:
        def _override_db():
            yield self.db

        app.dependency_overrides[get_db] = _override_db
        # Seed a completed execution matching the default idempotency key for biz_1/wf_api_idem/v1
        self.db.add(
            CaseAssessmentRecord(
                case_id="case_api_idem",
                business_id="biz_1",
                workflow_id="wf_api_idem",
                loan_purpose="Working capital",
                requested_amount=Decimal("100000"),
                requested_tenure_months=12,
                proposed_interest_rate_pct=Decimal("12.0"),
                status="INITIAL_COMPLETED",
            )
        )
        self.db.add(
            CaseExecutionRecord(
                execution_id="exec_api_idem",
                idempotency_key="init:biz_1:wf_api_idem:v1",
                case_id="case_api_idem",
                business_id="biz_1",
                graph_version="v1",
                overall_status="INITIAL_COMPLETED",
                initial_dossier_id="cdos_existing",
            )
        )
        self.db.commit()
        try:
            client = TestClient(app)
            resp = client.post(
                "/api/v1/cases",
                json={
                    "business_id": "biz_1",
                    "workflow_id": "wf_api_idem",
                    "graph_version": "v1",
                    "requested_amount": "100000",
                    "requested_tenure_months": 12,
                    "proposed_interest_rate_pct": "12.0",
                },
            )
            self.assertEqual(resp.status_code, 201)
            self.assertEqual(resp.json()["execution_id"], "exec_api_idem")
            self.assertEqual(resp.json()["initial_dossier_id"], "cdos_existing")
        finally:
            app.dependency_overrides.clear()

    def test_receipt_vs_tx_and_order_vs_invoice_dedup(self) -> None:
        nodes, rels = _sample_graph_v1()
        # Add Receipt backed by tx_rev_1 (must NOT be double-counted) + fulfilled Order + pending Order
        nodes.extend([
            {
                "node_id": "rcpt_tx_backed",
                "node_type": "Receipt",
                "graph_version": "v1",
                "evidence_classification": "T1",
                "uncertainty_status": "SUPPORTED",
                "properties": {"amount": "100000", "currency": "INR", "direction": "credit", "transaction_date": "2026-01-10", "counterparty_entity_id": "cp_1"},
                "source_references": [],
            },
            {
                "node_id": "ord_fulfilled",
                "node_type": "Order",
                "graph_version": "v1",
                "evidence_classification": "T3",
                "uncertainty_status": "SUPPORTED",
                "properties": {"amount": "100000", "currency": "INR", "direction": "credit", "transaction_date": "2026-01-02"},
                "source_references": [],
            },
            {
                "node_id": "ord_pending",
                "node_type": "Order",
                "graph_version": "v1",
                "evidence_classification": "T3",
                "uncertainty_status": "SUPPORTED",
                "properties": {"amount": "45000", "currency": "INR", "direction": "credit", "transaction_date": "2026-06-29"},
                "source_references": [],
            },
        ])
        rels.extend([
            {
                "relationship_id": "rcpt_tx_backed:SUPPORTED_BY:tx_rev_1:v1",
                "relationship_type": "SUPPORTED_BY",
                "source_node_id": "rcpt_tx_backed",
                "source_node_type": "Receipt",
                "target_node_id": "tx_rev_1",
                "target_node_type": "Transaction",
                "uncertainty_status": "SUPPORTED",
            },
            {
                "relationship_id": "inv_1:REFERENCES:ord_fulfilled:v1",
                "relationship_type": "REFERENCES",
                "source_node_id": "inv_1",
                "source_node_type": "Invoice",
                "target_node_id": "ord_fulfilled",
                "target_node_type": "Order",
                "uncertainty_status": "SUPPORTED",
            },
        ])
        ds = build_financial_evidence_dataset(
            business_id="biz_1", graph_version="v1", nodes=nodes, relationships=rels, allocations=[]
        )
        rev = analyze_revenue(ds)
        self.assertEqual(rev.cash_operating_inflows_total, Decimal("600000.00"))
        inflow_metric = next(m for m in rev.metrics if m.metric_code == "CASH_OPERATING_INFLOWS")
        self.assertEqual(inflow_metric.value_json["pending_orders_not_counted_as_revenue"], "45000.00")
        roles = {r.neo4j_node_id: r.role_in_metric for r in inflow_metric.evidence_refs}
        self.assertEqual(roles["rcpt_tx_backed"], "DEDUPLICATED_OUT_TX_BACKED_RECEIPT")
        self.assertEqual(roles["ord_fulfilled"], "EXCLUDED_FULFILLED_ORDER")
        self.assertEqual(roles["ord_pending"], "EXCLUDED_PENDING_ORDER")

    def test_tool_timeout_and_execution_deadline(self) -> None:
        nodes_v1, rels_v1 = _sample_graph_v1()

        class _SlowGraphReader(_FakeGraphReader):
            def get_graph_overview(self, *, business_id: str, graph_version: str) -> dict:
                time.sleep(0.2)
                return super().get_graph_overview(business_id=business_id, graph_version=graph_version)

        reader = _SlowGraphReader({"v1": nodes_v1}, {"v1": rels_v1})
        orch = CaseOrchestrator(
            self.db,
            graph_reader=reader,  # type: ignore[arg-type]
            llm=_ScriptedInvestigationLLM(),
            tool_timeout_seconds=0.05,
            execution_timeout_seconds=10.0,
        )
        case = self.db.scalar(select(CaseAssessmentRecord).where(CaseAssessmentRecord.case_id == "case_sync_1"))
        res = orch.execute_initial_assessment(case=case, graph_version="v1")
        timeout_trace = self.db.scalar(
            select(ToolExecutionTraceRecord).where(
                ToolExecutionTraceRecord.workflow_id == res.execution_id,
                ToolExecutionTraceRecord.status == "TIMEOUT",
            )
        )
        self.assertIsNotNone(timeout_trace)

        # Overall execution deadline exceeded
        class _SlowLLM(LLMProviderAdapter):
            def generate_with_tools(self, *, system_instruction: str, messages: list[dict], tools: list[ToolDefinition]) -> LLMResponse:
                time.sleep(0.15)
                return LLMResponse(text="done", tool_calls=[], usage=TokenUsage(), model="m", provider="p")

        orch_dl = CaseOrchestrator(
            self.db,
            graph_reader=_FakeGraphReader({"v1": nodes_v1}, {"v1": rels_v1}),  # type: ignore[arg-type]
            llm=_SlowLLM(),
            execution_timeout_seconds=0.01,
        )
        with self.assertRaises(AgentExecutionLimitError):
            orch_dl.execute_initial_assessment(case=case, graph_version="v1", idempotency_key="idem_dl")


if __name__ == "__main__":
    unittest.main()
