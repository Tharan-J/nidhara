"""Regression and concurrency tests for graph-backed claim-level clarification deduplication."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
import tempfile
import unittest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from agents.verification.tools.intake_comm_tools import GetOwnerResponseInput, _get_owner_response
from agents.verification.tools.registry import VerificationToolContext
from app.db.base import Base
from app.db.models import (
    ClarificationRequestRecord,
    IntakePackageRecord,
    OwnerResponseRecord,
    VerificationRunRecord,
)
from app.graph.read_only import ReadOnlyEvidenceGraphReader
from app.orchestrator.verification_orchestrator import VerificationOrchestratorService
from app.schemas.evidence import SourceOriginType
from app.schemas.intake import (
    BusinessProfile,
    ExtractedDocument,
    ExtractedFinancialRecord,
    IntakeEntity,
    IntakePackage,
    PackageMetadata,
)
from app.schemas.verification import ClarificationStatus
from app.services.verification_audit import VerificationAuditService


class _FakeGraphReader:
    """Deterministic in-memory graph reader supporting search_nodes and get_node_details."""

    def __init__(self, nodes: dict[str, dict], rels_by_node: dict[str, list[dict]] | None = None) -> None:
        self._nodes = nodes
        self._rels = rels_by_node or {}

    def search_nodes(self, *, business_id: str, graph_version: str, node_type: str | None = None, limit: int = 25) -> list[dict]:
        return list(self._nodes.values())[:limit]

    def get_node_details(self, *, business_id: str, graph_version: str, node_id: str) -> dict | None:
        node = self._nodes.get(node_id)
        if node is None:
            return None
        return {
            "node": node,
            "relationships": self._rels.get(node_id, []),
        }


class TestClaimLevelDeduplication(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.engine = create_engine(
            f"sqlite:///{self._tmpdir.name}/test_dedup.db",
            connect_args={"check_same_thread": False},
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = self.Session()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()
        self._tmpdir.cleanup()

    def _create_run(self, vid: str, wid: str, bid: str) -> VerificationRunRecord:
        run = VerificationRunRecord(
            verification_id=vid, workflow_id=wid, business_id=bid, graph_version="v1", status="INVESTIGATING"
        )
        self.db.add(run)
        self.db.commit()
        return run

    def test_alternate_invoice_revision_identifiers_deduplicated_via_graph(self) -> None:
        self._create_run("ver_rev", "wf_rev", "biz_rev")
        graph = _FakeGraphReader(
            nodes={
                "NODE-INV-OLD": {
                    "node_id": "NODE-INV-OLD",
                    "node_type": "Invoice",
                    "properties": {"invoice_number": "INV-TEST-501", "amount": 45000},
                },
                "NODE-INV-CORR": {
                    "node_id": "NODE-INV-CORR",
                    "node_type": "Invoice",
                    "properties": {"invoice_number": "INV-TEST-501", "amount": 42000},
                },
                "NODE-TXN-1": {
                    "node_id": "NODE-TXN-1",
                    "node_type": "Transaction",
                    "properties": {"reference_number": "NEFT-1", "amount": 42000},
                },
            },
            rels_by_node={
                "NODE-INV-OLD": [
                    {"relationship_type": "CONTRADICTED_BY", "source_node_id": "NODE-INV-OLD", "target_node_id": "NODE-INV-CORR"}
                ],
                "NODE-INV-CORR": [
                    {"relationship_type": "CONTRADICTED_BY", "source_node_id": "NODE-INV-OLD", "target_node_id": "NODE-INV-CORR"},
                    {"relationship_type": "SETTLES", "source_node_id": "NODE-TXN-1", "target_node_id": "NODE-INV-CORR"},
                ],
                "NODE-TXN-1": [
                    {"relationship_type": "SETTLES", "source_node_id": "NODE-TXN-1", "target_node_id": "NODE-INV-CORR"}
                ],
            },
        )
        orch = VerificationOrchestratorService(self.db)

        r1 = orch.submit_verification_clarification(
            verification_id="ver_rev", workflow_id="wf_rev", business_id="biz_rev", graph_version="v1",
            affected_record_ids=["TXN-1", "INV-501-OLD", "INV-501-CORR"],
            question_for_business_owner="Please clarify the commercial reason for revising invoice INV-TEST-501 from INR 45,000 to INR 42,000.",
            why_it_matters="Revision authenticity.", alternative_documents=[], priority="HIGH", materiality="HIGH",
            task_id="task_rev", thread_id="revenue_thread", graph_reader=graph,
        )
        self.assertEqual(r1["status"], "PENDING")

        # Second thread asks the same revision question using invoice_number INV-TEST-501
        r2 = orch.submit_verification_clarification(
            verification_id="ver_rev", workflow_id="wf_rev", business_id="biz_rev", graph_version="v1",
            affected_record_ids=["INV-TEST-501"],
            question_for_business_owner="Why was INV-TEST-501 adjusted downward by INR 3,000 from 45,000 to 42,000?",
            why_it_matters="Order revision.", alternative_documents=[], priority="HIGH", materiality="HIGH",
            task_id="task_ord", thread_id="orders_thread", graph_reader=graph,
        )
        self.assertTrue(r2.get("deduplicated"))
        self.assertEqual(r2["clarification_id"], r1["clarification_id"])
        self.assertEqual(
            len(self.db.scalars(select(ClarificationRequestRecord).where(ClarificationRequestRecord.verification_id == "ver_rev")).all()),
            1,
        )

    def test_invoice_and_settlement_txn_deduplicated_while_unrelated_claims_preserved(self) -> None:
        self._create_run("ver_set", "wf_set", "biz_set")
        graph = _FakeGraphReader(
            nodes={
                "INV-2": {"node_id": "INV-2", "node_type": "Invoice", "properties": {"invoice_number": "INV-P-2", "amount": 22000}},
                "TXN-C2": {"node_id": "TXN-C2", "node_type": "Transaction", "properties": {"reference_number": "NEFT-C2", "amount": 19500}},
                "TXN-UNK1": {"node_id": "TXN-UNK1", "node_type": "Transaction", "properties": {"reference_number": "UPI-UNK-1", "amount": 7500}},
                "DOC-BANK": {"node_id": "DOC-BANK", "node_type": "Document", "properties": {"document_id": "DOC-BANK"}},
                "CUST-1": {"node_id": "CUST-1", "node_type": "Counterparty", "properties": {"name": "Pearl"}},
            },
            rels_by_node={
                "INV-2": [
                    {"relationship_type": "SETTLES", "source_node_id": "TXN-C2", "target_node_id": "INV-2"},
                    {"relationship_type": "INVOLVES", "source_node_id": "INV-2", "target_node_id": "CUST-1"},
                ],
                "TXN-C2": [
                    {"relationship_type": "SETTLES", "source_node_id": "TXN-C2", "target_node_id": "INV-2"},
                    {"relationship_type": "DERIVED_FROM", "source_node_id": "TXN-C2", "target_node_id": "DOC-BANK"},
                ],
                "TXN-UNK1": [
                    {"relationship_type": "DERIVED_FROM", "source_node_id": "TXN-UNK1", "target_node_id": "DOC-BANK"},
                ],
            },
        )
        orch = VerificationOrchestratorService(self.db)

        r1 = orch.submit_verification_clarification(
            verification_id="ver_set", workflow_id="wf_set", business_id="biz_set", graph_version="v1",
            affected_record_ids=["TXN-C2"],
            question_for_business_owner="For Pearl invoice INV-P-2 (INR 22,000), receipt TXN-C2 is INR 19,500; is the INR 2,500 difference a discount, TDS, or short-pay?",
            why_it_matters="Variance.", alternative_documents=[], priority="HIGH", materiality="HIGH",
            task_id="task_rev", thread_id="revenue_thread", graph_reader=graph,
        )
        r2 = orch.submit_verification_clarification(
            verification_id="ver_set", workflow_id="wf_set", business_id="biz_set", graph_version="v1",
            affected_record_ids=["INV-2"],
            question_for_business_owner="Please explain the INR 2,500 variance between invoice INV-P-2 (22,000) and receipt 19,500 (TDS, discount, or short payment).",
            why_it_matters="Settlement.", alternative_documents=[], priority="HIGH", materiality="HIGH",
            task_id="task_txn", thread_id="transactions_thread", graph_reader=graph,
        )
        self.assertTrue(r2.get("deduplicated"))
        self.assertEqual(r2["clarification_id"], r1["clarification_id"])

        # Shared bank document (DOC-BANK) must NOT deduplicate distinct claim TXN-UNK1
        r3 = orch.submit_verification_clarification(
            verification_id="ver_set", workflow_id="wf_set", business_id="biz_set", graph_version="v1",
            affected_record_ids=["TXN-UNK1"],
            question_for_business_owner="Who sent the INR 7,500 UPI credit UPI-UNK-1 and what is its commercial purpose?",
            why_it_matters="Unknown inflow.", alternative_documents=[], priority="HIGH", materiality="HIGH",
            task_id="task_cp", thread_id="counterparties_thread", graph_reader=graph,
        )
        self.assertFalse(r3.get("deduplicated", False))
        self.assertNotEqual(r3["clarification_id"], r1["clarification_id"])

    def test_same_claim_different_question_not_deduplicated(self) -> None:
        self._create_run("ver_diffq", "wf_diffq", "biz_diffq")
        orch = VerificationOrchestratorService(self.db)

        r1 = orch.submit_verification_clarification(
            verification_id="ver_diffq", workflow_id="wf_diffq", business_id="biz_diffq", graph_version="v1",
            affected_record_ids=["INV-501"],
            question_for_business_owner="Why was invoice INV-501 revised from 45,000 to 42,000?",
            why_it_matters="Pricing.", alternative_documents=[], priority="HIGH", materiality="HIGH",
            task_id="task_rev", thread_id="revenue_thread",
        )
        r2 = orch.submit_verification_clarification(
            verification_id="ver_diffq", workflow_id="wf_diffq", business_id="biz_diffq", graph_version="v1",
            affected_record_ids=["INV-501"],
            question_for_business_owner="Please upload the signed delivery challan and lorry transport receipt for dispatch.",
            why_it_matters="Fulfillment proof.", alternative_documents=[], priority="MEDIUM", materiality="MEDIUM",
            task_id="task_ord", thread_id="orders_thread",
        )
        self.assertFalse(r2.get("deduplicated", False))
        self.assertNotEqual(r2["clarification_id"], r1["clarification_id"])

    def test_partial_multi_question_answer_tracks_answered_and_unanswered_claims(self) -> None:
        now = datetime.now(timezone.utc)
        self._create_run("ver_part", "wf_part", "biz_part")
        pkg = IntakePackage(
            metadata=PackageMetadata(package_id="pkg_p", workflow_id="wf_part", business_id="biz_part", created_at=now),
            business_profile=BusinessProfile(
                business_id="biz_part", legal_name="Test Co", trade_name="Test Co", owner_name="Owner", industry="Retail", reporting_currency="INR"
            ),
            entities=[],
            extracted_documents=[],
            financial_records=[
                ExtractedFinancialRecord(
                    record_id="TXN-REL", record_type="transaction", amount=Decimal("10000.00"), currency="INR",
                    counterparty_name="Aravind P", source_document_id="doc_b", source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                ),
                ExtractedFinancialRecord(
                    record_id="TXN-UNK1", record_type="transaction", amount=Decimal("7500.00"), currency="INR",
                    reference_number="UPI-UNK-12", source_document_id="doc_b", source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                ),
            ],
            claims=[],
        )
        self.db.add(IntakePackageRecord(workflow_id="wf_part", package_id="pkg_p", business_id="biz_part", payload_json=pkg.model_dump(mode="json")))
        self.db.commit()

        orch = VerificationOrchestratorService(self.db)
        r1 = orch.submit_verification_clarification(
            verification_id="ver_part", workflow_id="wf_part", business_id="biz_part", graph_version="v1",
            affected_record_ids=["TXN-REL", "TXN-UNK1"],
            question_for_business_owner="1. Purpose of Aravind P INR 10,000? 2. Purpose of UPI-UNK-12 INR 7,500?",
            why_it_matters="Classification.", alternative_documents=[], priority="HIGH", materiality="HIGH",
            task_id="task_rev", thread_id="revenue_thread",
        )
        clar = orch.supply_owner_clarification_response(
            clarification_id=r1["clarification_id"],
            business_id="biz_part",
            owner_response="Aravind P's INR 10,000 transfer was a short-term personal loan.",
            responder_identity="Owner",
            disposition=ClarificationStatus.OWNER_RESPONDED,
            verification_id="ver_part",
        )
        self.db.commit()
        self.assertEqual(clar.provenance_json.get("answered_claims"), ["TXN-REL"])
        self.assertEqual(clar.provenance_json.get("unanswered_claims"), ["TXN-UNK1"])

        ctx = VerificationToolContext(
            verification_id="ver_part", workflow_id="wf_part", business_id="biz_part", graph_version="v1",
            db=self.db, graph_reader=_FakeGraphReader({}), audit_service=VerificationAuditService(self.db), orchestrator=orch,
        )
        tool_out = _get_owner_response(ctx, GetOwnerResponseInput(business_id="biz_part", clarification_id=r1["clarification_id"]))
        self.assertEqual(tool_out["unanswered_claims"], ["TXN-UNK1"])
        self.assertIn("Partial response", tool_out["independent_verification_note"])

        # Post-partial OWNER_RESPONDED: already-answered claim (including alternate ID) is recognized as already_answered
        graph = _FakeGraphReader(
            nodes={
                "NODE-TXN-REL": {"node_id": "NODE-TXN-REL", "node_type": "Transaction", "properties": {"reference_number": "IMPS-REL"}},
                "NODE-TXN-UNK1": {"node_id": "NODE-TXN-UNK1", "node_type": "Transaction", "properties": {"reference_number": "UPI-UNK-12"}},
            }
        )
        r_ans = orch.submit_verification_clarification(
            verification_id="ver_part", workflow_id="wf_part", business_id="biz_part", graph_version="v1",
            affected_record_ids=["IMPS-REL"],
            question_for_business_owner="Purpose of Aravind P INR 10,000 IMPS-REL transfer?",
            why_it_matters="Classification.", alternative_documents=[], priority="HIGH", materiality="HIGH",
            task_id="task_exp", thread_id="expenses_thread", graph_reader=graph,
        )
        self.assertTrue(r_ans.get("already_answered"))
        self.assertTrue(r_ans.get("deduplicated"))
        self.assertEqual(r_ans["clarification_id"], r1["clarification_id"])

        # Unanswered claim (including alternate ID) is eligible without raising TypeError
        r_unans = orch.submit_verification_clarification(
            verification_id="ver_part", workflow_id="wf_part", business_id="biz_part", graph_version="v1",
            affected_record_ids=["UPI-UNK-12"],
            question_for_business_owner="Purpose of UPI-UNK-12 INR 7,500?",
            why_it_matters="Unknown inflow.", alternative_documents=[], priority="HIGH", materiality="HIGH",
            task_id="task_exp2", thread_id="expenses_thread", graph_reader=graph,
        )
        self.assertEqual(r_unans["status"], "PENDING")
        self.assertFalse(r_unans.get("deduplicated", False))
        self.assertNotEqual(r_unans["clarification_id"], r1["clarification_id"])

    def test_expired_and_unavailable_prevent_repeats_and_concurrent_distinct_succeed(self) -> None:
        self._create_run("ver_term", "wf_term", "biz_term")
        orch = VerificationOrchestratorService(self.db)

        # EXPIRED_OR_CANCELLED blocks repeated same question without fabricating OwnerResponseRecord
        r_exp = orch.submit_verification_clarification(
            verification_id="ver_term", workflow_id="wf_term", business_id="biz_term", graph_version="v1",
            affected_record_ids=["CLAIM-EXP"],
            question_for_business_owner="Who paid CLAIM-EXP?", why_it_matters="Gap.",
            alternative_documents=[], priority="MEDIUM", materiality="MEDIUM",
            task_id="task_1", thread_id="revenue_thread",
        )
        orch.supply_owner_clarification_response(
            clarification_id=r_exp["clarification_id"], business_id="biz_term",
            owner_response="", responder_identity="system",
            disposition=ClarificationStatus.EXPIRED_OR_CANCELLED, verification_id="ver_term",
        )
        self.db.commit()
        self.assertIsNone(self.db.scalar(select(OwnerResponseRecord).where(OwnerResponseRecord.clarification_id == r_exp["clarification_id"])))
        r_exp_retry = orch.submit_verification_clarification(
            verification_id="ver_term", workflow_id="wf_term", business_id="biz_term", graph_version="v1",
            affected_record_ids=["CLAIM-EXP"],
            question_for_business_owner="Who paid CLAIM-EXP?", why_it_matters="Retry.",
            alternative_documents=[], priority="MEDIUM", materiality="MEDIUM",
            task_id="task_2", thread_id="orders_thread",
        )
        self.assertTrue(r_exp_retry.get("already_answered"))
        self.assertEqual(r_exp_retry["status"], "EXPIRED_OR_CANCELLED")

        # Concurrent distinct claims in separate threads succeed independently
        def _submit(idx: int) -> dict:
            s = self.Session()
            try:
                res = VerificationOrchestratorService(s).submit_verification_clarification(
                    verification_id="ver_term", workflow_id="wf_term", business_id="biz_term", graph_version="v1",
                    affected_record_ids=[f"DISTINCT-{idx}"],
                    question_for_business_owner=f"Clarify DISTINCT-{idx}?", why_it_matters="Distinct.",
                    alternative_documents=[], priority="MEDIUM", materiality="MEDIUM",
                    task_id=f"task_c{idx}", thread_id=f"thread_{idx}",
                )
                s.commit()
                return res
            finally:
                s.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_submit, 1)
            f2 = pool.submit(_submit, 2)
            c1, c2 = f1.result(), f2.result()
        self.assertNotEqual(c1["clarification_id"], c2["clarification_id"])
        self.assertFalse(c1.get("deduplicated", False))
        self.assertFalse(c2.get("deduplicated", False))
