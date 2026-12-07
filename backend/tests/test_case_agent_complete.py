"""Comprehensive unit & integration tests for Nidhara Case Agent."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import unittest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from agents.case.runtime import CaseAgentRuntime
from app.core.auth import RequestIdentity, authorize_business_access
from app.core.exceptions import CaseVersionImmutableError
from app.db.base import Base
from app.db.models import (
    CaseAssessmentJobRecord,
    CaseAssessmentRecord,
    CaseAssessmentVersionRecord,
    CaseBravestReassessmentRecord,
    CaseDossierVersionRecord,
    CaseSchemeEvaluationRecord,
    GraphVersionRecord,
    InvestigationFindingRecord,
    InvestigationTaskRecord,
    LLMUsageRecord,
    SchemeCatalogueRecord,
    TransactionAllocationRecord,
    VerificationRunRecord,
)
from app.db.session import get_db
from app.llm.base import LLMProviderAdapter, LLMResponse, TokenUsage, ToolCallRequest, ToolDefinition
from app.main import app
from app.schemas.appraisal import CalculationStatus
from app.services.appraisal.assessment_engine import CaseAppraisalService
from app.services.appraisal.evidence_mapper import build_financial_evidence_dataset
from app.services.appraisal.profitability_cashflow import analyze_profitability_and_cashflow
from app.services.appraisal.revenue import analyze_revenue
from app.services.appraisal.scheme_importer import validate_and_import_scheme_csv
from app.services.appraisal.scheme_repository import SchemeRepository
from app.workers.case_worker import claim_next_job, recover_stale_jobs


class _FakeGraphReader:
    """In-memory paginated read-only graph reader for tests."""

    def __init__(self, nodes_by_gv: dict[str, list[dict]], rels_by_gv: dict[str, list[dict]]) -> None:
        self.nodes_by_gv = nodes_by_gv
        self.rels_by_gv = rels_by_gv

    def get_graph_overview(self, *, business_id: str, graph_version: str) -> dict:
        nodes = self.nodes_by_gv.get(graph_version, [])
        return {"business_id": business_id, "graph_version": graph_version, "total_nodes": len(nodes)}

    def get_node_details(self, *, business_id: str, graph_version: str, node_id: str) -> dict | None:
        for n in self.nodes_by_gv.get(graph_version, []):
            if n["node_id"] == node_id:
                return n
        return None

    def list_nodes_paginated(
        self, *, business_id: str, graph_version: str, node_type: str | None = None, offset: int = 0, limit: int = 50
    ) -> dict:
        items = [
            n for n in self.nodes_by_gv.get(graph_version, [])
            if node_type is None or n["node_type"] == node_type
        ]
        sliced = items[offset : offset + limit]
        return {
            "items": sliced,
            "total": len(items),
            "offset": offset,
            "limit": limit,
            "has_more": (offset + len(sliced)) < len(items),
        }

    def list_relationships_paginated(
        self, *, business_id: str, graph_version: str, relationship_types: list[str] | None = None, offset: int = 0, limit: int = 50
    ) -> dict:
        items = [
            r for r in self.rels_by_gv.get(graph_version, [])
            if relationship_types is None or r["relationship_type"] in relationship_types
        ]
        sliced = items[offset : offset + limit]
        return {
            "items": sliced,
            "total": len(items),
            "offset": offset,
            "limit": limit,
            "has_more": (offset + len(sliced)) < len(items),
        }


class _MockCaseLLM(LLMProviderAdapter):
    def __init__(self) -> None:
        self.calls = 0

    def generate_with_tools(
        self, *, system_instruction: str, messages: list[dict], tools: list[ToolDefinition]
    ) -> LLMResponse:
        self.calls += 1
        if self.calls == 1:
            return LLMResponse(
                text="",
                tool_calls=[ToolCallRequest(id="tc_1", name="get_graph_overview", arguments={})],
                usage=TokenUsage(prompt_tokens=100, completion_tokens=20, total_tokens=120),
                model="mock-gemini",
                provider="mock",
            )
        return LLMResponse(
            text="Based on verified cash inflows and OACADS, Cash DSCR is 1.62x with 6 months preliminary consistency.",
            tool_calls=[],
            usage=TokenUsage(prompt_tokens=150, completion_tokens=40, total_tokens=190),
            model="mock-gemini",
            provider="mock",
        )


def _sample_graph_v1() -> tuple[list[dict], list[dict]]:
    nodes = [
        {
            "node_id": "biz_1",
            "node_type": "Business",
            "evidence_classification": "T1",
            "uncertainty_status": "SUPPORTED",
            "properties": {
                "trade_name": "Kaveri Tailoring & Textiles",
                "owner_name": "Meena",
                "business_type": "retail_tailoring",
                "location": "Coimbatore, Tamil Nadu",
                "registration_numbers": {"udyam": "UDYAM-TN-01-0001234"},
                "declared_attributes": {
                    "opening_inventory": "50000",
                    "closing_inventory": "40000",
                    "essential_household_cash_requirement": "15000",
                },
            },
            "source_references": [],
        },
        {
            "node_id": "cp_1",
            "node_type": "Counterparty",
            "evidence_classification": "T2",
            "uncertainty_status": "SUPPORTED",
            "properties": {"name": "Sri Murugan Garments", "role": "customer"},
            "source_references": [],
        },
    ]
    # 6 months of bank + upi + invoice coverage
    months = ["2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06"]
    nodes.append(
        {
            "node_id": "doc_bank",
            "node_type": "Document",
            "evidence_classification": "T1",
            "uncertainty_status": "SUPPORTED",
            "properties": {"document_type": "bank_statement", "extracted_fields": {"covered_months": months}},
            "source_references": [],
        }
    )
    nodes.append(
        {
            "node_id": "doc_upi",
            "node_type": "Document",
            "evidence_classification": "T1",
            "uncertainty_status": "SUPPORTED",
            "properties": {"document_type": "upi_statement", "extracted_fields": {"covered_months": months}},
            "source_references": [],
        }
    )
    nodes.append(
        {
            "node_id": "doc_inv",
            "node_type": "Document",
            "evidence_classification": "T3",
            "uncertainty_status": "SUPPORTED",
            "properties": {"document_type": "invoice_register", "extracted_fields": {"covered_months": months}},
            "source_references": [],
        }
    )

    rels: list[dict] = []
    for idx, ym in enumerate(months, start=1):
        inv_id = f"inv_{idx}"
        tx_id = f"tx_rev_{idx}"
        nodes.append(
            {
                "node_id": inv_id,
                "node_type": "Invoice",
                "evidence_classification": "T3",
                "uncertainty_status": "SUPPORTED",
                "properties": {"amount": "100000", "currency": "INR", "direction": "credit", "transaction_date": f"{ym}-05"},
                "source_references": [],
            }
        )
        nodes.append(
            {
                "node_id": tx_id,
                "node_type": "Transaction",
                "evidence_classification": "T1",
                "uncertainty_status": "SUPPORTED",
                "properties": {
                    "amount": "100000",
                    "currency": "INR",
                    "direction": "credit",
                    "transaction_date": f"{ym}-10",
                    "payment_method": "upi",
                    "counterparty_entity_id": "cp_1",
                },
                "source_references": [],
            }
        )
        rels.append(
            {
                "relationship_id": f"{tx_id}:SETTLES:{inv_id}:v1",
                "relationship_type": "SETTLES",
                "source_node_id": tx_id,
                "source_node_type": "Transaction",
                "target_node_id": inv_id,
                "target_node_type": "Invoice",
                "uncertainty_status": "SUPPORTED",
            }
        )

    # Unclassified bank credit (must NOT become revenue)
    nodes.append(
        {
            "node_id": "tx_unclass",
            "node_type": "Transaction",
            "evidence_classification": "T1",
            "uncertainty_status": "SUPPORTED",
            "properties": {"amount": "25000", "currency": "INR", "direction": "credit", "transaction_date": "2026-03-15", "description": "NEFT CREDIT"},
            "source_references": [],
        }
    )
    # Expenses: COGS, General Opex, Taxes, Essential Maintenance, Existing Debt, Un-drawn Chit
    expenses = [
        ("tx_cogs", "180000", "DIRECT_COGS", "Raw fabric purchase"),
        ("tx_opex", "120000", "GENERAL_OPERATING_EXPENSE", "Shop rent and electricity"),
        ("tx_tax", "30000", "TAX_OUTFLOW", "GST cash payment"),
        ("tx_maint", "12000", "ESSENTIAL_MAINTENANCE", "Sewing machine servicing"),
        ("tx_emi", "30000", "DEBT_SERVICE_OBLIGATION", "Existing bank loan EMI"),
        ("tx_chit", "18000", "CHIT_SAVINGS_UNOBLIGATED", "Monthly chit savings"),
    ]
    for nid, amt, cat, desc in expenses:
        nodes.append(
            {
                "node_id": nid,
                "node_type": "Transaction",
                "evidence_classification": "T1",
                "uncertainty_status": "SUPPORTED",
                "properties": {
                    "amount": amt,
                    "currency": "INR",
                    "direction": "debit",
                    "transaction_date": "2026-04-20",
                    "expense_category": cat,
                    "description": desc,
                },
                "source_references": [],
            }
        )

    for n in nodes:
        n.setdefault("graph_version", "v1")
    return nodes, rels


class CaseAgentTestSuite(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, autocommit=False, autoflush=False, expire_on_commit=False)
        self.db = self.SessionLocal()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_accrual_cogs_and_missing_inventory_guard(self) -> None:
        nodes, rels = _sample_graph_v1()
        # Remove inventory from biz_1
        nodes[0]["properties"]["declared_attributes"].pop("opening_inventory")
        nodes[0]["properties"]["declared_attributes"].pop("closing_inventory")

        ds = build_financial_evidence_dataset(
            business_id="biz_1", graph_version="v1", nodes=nodes, relationships=rels, allocations=[]
        )
        rev_out = analyze_revenue(ds)
        cf_out = analyze_profitability_and_cashflow(ds, rev_out, inventory_applicable=True)
        gp = next(m for m in cf_out.metrics if m.metric_code == "GROSS_PROFIT")
        self.assertEqual(gp.calculation_status, CalculationStatus.PARTIALLY_CALCULATED)
        self.assertIsNone(gp.value_numeric)

    def test_missing_expenses_never_zero_and_no_double_counting(self) -> None:
        nodes, rels = _sample_graph_v1()
        # With full data: Inflows=600k, COGS=180k, Opex=120k => OCS=300k
        # Taxes=30k, Maint=12k, HH=15k*6=90k => OACADS = 300k - 30k - 12k - 90k = 168k (28k/month)
        ds = build_financial_evidence_dataset(
            business_id="biz_1", graph_version="v1", nodes=nodes, relationships=rels, allocations=[]
        )
        rev_out = analyze_revenue(ds)
        cf_out = analyze_profitability_and_cashflow(ds, rev_out)
        ocs = next(m for m in cf_out.metrics if m.metric_code == "OPERATING_CASH_SURPLUS")
        oacads = next(m for m in cf_out.metrics if m.metric_code == "OACADS")
        self.assertEqual(ocs.value_numeric, Decimal("300000"))
        self.assertEqual(oacads.value_numeric, Decimal("28000.00"))

        # Remove tax record -> OACADS must be PARTIALLY_CALCULATED (never 0)
        nodes_no_tax = [n for n in nodes if n["node_id"] != "tx_tax"]
        ds2 = build_financial_evidence_dataset(
            business_id="biz_1", graph_version="v1", nodes=nodes_no_tax, relationships=rels, allocations=[]
        )
        cf_out2 = analyze_profitability_and_cashflow(ds2, analyze_revenue(ds2))
        oacads2 = next(m for m in cf_out2.metrics if m.metric_code == "OACADS")
        self.assertEqual(oacads2.calculation_status, CalculationStatus.PARTIALLY_CALCULATED)
        self.assertIsNone(oacads2.value_numeric)

    def test_revenue_deduplication_and_unclassified_credits(self) -> None:
        nodes, rels = _sample_graph_v1()
        ds = build_financial_evidence_dataset(
            business_id="biz_1", graph_version="v1", nodes=nodes, relationships=rels, allocations=[]
        )
        rev_out = analyze_revenue(ds)
        # 6 invoices of 100k settled by 6 txs of 100k => 600k (NOT 1.2M), unclassified 25k excluded
        self.assertEqual(rev_out.cash_operating_inflows_total, Decimal("600000.00"))
        self.assertEqual(rev_out.accrual_operating_revenue_total, Decimal("600000.00"))
        self.assertEqual(rev_out.consistency_tier, "PRELIMINARY_CONSISTENCY")
        unclass = next(m for m in rev_out.metrics if m.metric_code == "UNCLASSIFIED_CREDITS")
        self.assertEqual(unclass.value_numeric, Decimal("25000"))

    def test_scheme_csv_import_idempotency_and_repository(self) -> None:
        csv_path = Path(__file__).resolve().parents[1] / "nidhara_scheme_seed_catalogue.csv"
        rep1 = validate_and_import_scheme_csv(self.db, csv_path)
        self.assertEqual(rep1.total_rows, 8)
        self.assertEqual(rep1.inserted, 8)
        self.assertEqual(rep1.errors, [])

        # Idempotent re-import must not create duplicates
        rep2 = validate_and_import_scheme_csv(self.db, csv_path)
        self.assertEqual(rep2.inserted, 0)
        self.assertEqual(rep2.updated, 8)
        all_rows = list(self.db.scalars(select(SchemeCatalogueRecord)))
        self.assertEqual(len(all_rows), 8)

        repo = SchemeRepository(self.db)
        tn_rows = repo.filter_schemes(geography="Coimbatore, Tamil Nadu")
        codes = {r.scheme_code for r in tn_rows}
        self.assertIn("PMMY", codes)
        self.assertIn("TN_NEEDS", codes)
        self.assertIn("TN_TWEES", codes)
        self.assertEqual(repo.get_scheme_by_code("PMEGP").project_cost_limits_json["manufacturing_max_inr"], 5000000)

    def test_initial_bravest_updated_lifecycle_and_immutability(self) -> None:
        csv_path = Path(__file__).resolve().parents[1] / "nidhara_scheme_seed_catalogue.csv"
        validate_and_import_scheme_csv(self.db, csv_path)
        nodes_v1, rels_v1 = _sample_graph_v1()
        nodes_v2 = list(nodes_v1) + [
            {
                "node_id": "tx_new_v2",
                "node_type": "Transaction",
                "evidence_classification": "T1",
                "uncertainty_status": "SUPPORTED",
                "properties": {
                    "amount": "50000",
                    "currency": "INR",
                    "direction": "credit",
                    "transaction_date": "2026-06-25",
                    "payment_method": "upi",
                    "counterparty_entity_id": "cp_1",
                    "origin_graph_version": "v2",
                },
                "source_references": [],
            }
        ]
        reader = _FakeGraphReader({"v1": nodes_v1, "v2": nodes_v2}, {"v1": rels_v1, "v2": rels_v1})

        self.db.add(GraphVersionRecord(business_id="biz_1", graph_version="v1", version_reason="Initial"))
        self.db.add(GraphVersionRecord(business_id="biz_1", graph_version="v2", parent_graph_version="v1", version_reason="Owner addendum"))
        self.db.add(
            CaseAssessmentRecord(
                case_id="case_1",
                business_id="biz_1",
                workflow_id="wf_1",
                loan_purpose="Working capital",
                requested_amount=Decimal("200000"),
                requested_tenure_months=24,
                proposed_interest_rate_pct=Decimal("12.0"),
            )
        )
        self.db.add(
            VerificationRunRecord(
                verification_id="ver_1",
                workflow_id="wf_1",
                business_id="biz_1",
                graph_version="v1",
                status="COMPLETED",
            )
        )
        self.db.add(
            InvestigationTaskRecord(
                task_id="task_1",
                verification_id="ver_1",
                workflow_id="wf_1",
                business_id="biz_1",
                thread_id="REVENUE",
                thread_type="REVENUE",
                objective="Verify UPI inflows",
                reason="Initial check",
                priority="HIGH",
                graph_version="v1",
            )
        )
        self.db.add(
            InvestigationFindingRecord(
                finding_id="bf_1",
                verification_id="ver_1",
                task_id="task_1",
                business_id="biz_1",
                thread_id="REVENUE",
                claim_references_csv="tx_rev_1",
                supporting_evidence_refs_csv="tx_rev_1",
                evidence_strength="STRONG",
                validity_assessment="VALID",
                consistency_assessment="CONSISTENT",
                integrity_assessment="CLEAN",
                finding_status="VERIFIED",
                reasoning_summary="Verified against bank statement",
                graph_version="v1",
            )
        )
        self.db.commit()

        svc = CaseAppraisalService(self.db, reader)  # type: ignore[arg-type]
        v1_rec = svc.run_assessment(case_id="case_1", target_graph_version="v1", assessment_stage="INITIAL")
        self.assertTrue(v1_rec.is_locked)
        with self.assertRaises(CaseVersionImmutableError):
            svc.assert_version_mutable(v1_rec)

        v2_rec = svc.run_assessment(
            case_id="case_1",
            target_graph_version="v2",
            assessment_stage="UPDATED",
            verification_id="ver_1",
        )
        self.assertEqual(v2_rec.version_number, 2)
        reassess = self.db.scalar(select(CaseBravestReassessmentRecord))
        self.assertIsNotNone(reassess)
        self.assertIn("tx_new_v2", reassess.post_verification_unverified_node_ids_json)

        dos_v2 = self.db.scalar(
            select(CaseDossierVersionRecord).where(CaseDossierVersionRecord.version_id == v2_rec.version_id)
        )
        self.assertIsNotNone(dos_v2)
        self.assertEqual(dos_v2.sections_json["14_bravest_verification_findings"]["post_verification_unverified_evidence"]["count"], 1)
        scheme_evals = list(self.db.scalars(select(CaseSchemeEvaluationRecord).where(CaseSchemeEvaluationRecord.version_id == v2_rec.version_id)))
        self.assertEqual(len(scheme_evals), 8)

        # Test Case Agent Q&A with mocked LLM
        mock_llm = _MockCaseLLM()
        runtime = CaseAgentRuntime(self.db, reader, llm=mock_llm)  # type: ignore[arg-type]
        qa = runtime.answer_question(case_id="case_1", version_id=v2_rec.version_id, question="What is the Cash DSCR?")
        self.assertIn("1.62x", qa["answer"])
        self.assertEqual(qa["tool_calls_count"], 1)
        usage_rows = list(self.db.scalars(select(LLMUsageRecord).where(LLMUsageRecord.agent_name == "case_agent")))
        self.assertEqual(len(usage_rows), 2)

    def test_durable_worker_queue_and_auth(self) -> None:
        self.db.add(
            CaseAssessmentRecord(
                case_id="case_q",
                business_id="biz_q",
                workflow_id="wf_q",
                requested_amount=Decimal("100000"),
                requested_tenure_months=12,
                proposed_interest_rate_pct=Decimal("10.0"),
            )
        )
        self.db.add(
            CaseAssessmentJobRecord(
                job_id="job_1",
                case_id="case_q",
                business_id="biz_q",
                job_type="INITIAL",
                target_graph_version="v1",
                idempotency_key="idem_1",
                status="PENDING",
            )
        )
        self.db.commit()

        # Duplicate active job rejected by uq_active_case_job
        self.db.add(
            CaseAssessmentJobRecord(
                job_id="job_2",
                case_id="case_q",
                business_id="biz_q",
                job_type="INITIAL",
                target_graph_version="v1",
                idempotency_key="idem_2",
                status="PENDING",
            )
        )
        with self.assertRaises(IntegrityError):
            self.db.commit()
        self.db.rollback()

        claimed = claim_next_job(self.db, worker_id="w1")
        self.assertIsNotNone(claimed)
        self.assertEqual(claimed.status, "CLAIMED")

        # Simulate stale heartbeat
        claimed.heartbeat_at = datetime.now(timezone.utc) - timedelta(seconds=120)
        self.db.commit()
        recovered = recover_stale_jobs(self.db, stale_seconds=90)
        self.assertEqual(recovered, 1)

        # Auth check
        identity = RequestIdentity(subject_id="u1", allowed_business_ids=frozenset({"biz_q"}), is_admin=False)
        authorize_business_access("biz_q", identity)
        with self.assertRaises(Exception):
            authorize_business_access("other_biz", identity)

    def test_api_endpoints(self) -> None:
        self.db.add(GraphVersionRecord(business_id="biz_api", graph_version="v1", version_reason="Init"))
        self.db.commit()

        def _override_db():
            yield self.db

        app.dependency_overrides[get_db] = _override_db
        try:
            client = TestClient(app)
            resp = client.post(
                "/api/v1/cases",
                json={
                    "business_id": "biz_api",
                    "workflow_id": "wf_api",
                    "graph_version": "v1",
                    "requested_amount": "150000",
                    "requested_tenure_months": 18,
                    "proposed_interest_rate_pct": "11.5",
                    "async_mode": True,
                },
            )
            self.assertEqual(resp.status_code, 201)
            case_id = resp.json()["case_id"]
            st_resp = client.get(f"/api/v1/cases/{case_id}")
            self.assertEqual(st_resp.status_code, 200)
            self.assertEqual(st_resp.json()["active_job_status"], "PENDING")
        finally:
            app.dependency_overrides.clear()


if __name__ == "__main__":
    unittest.main()
