"""Unit tests for Stage 1 Evidence Agent defects (completeness guard, schema, Business attrs)."""

from datetime import datetime, timezone
from decimal import Decimal
import unittest
from unittest.mock import MagicMock
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from agents.evidence.tools.graph_tools import (
    BatchCreateGraphRelationshipsInput,
    CreateGraphNodeInput,
    CreateGraphRelationshipInput,
    MaterializeIntakeRecordsInput,
    _batch_create_graph_relationships,
    _create_graph_node,
    _materialize_intake_records,
)
from agents.evidence.tools.handoff_tools import SubmitVerificationPackageInput, _submit_verification_package
from agents.evidence.tools.reconciliation_tools import find_reconciliation_candidates_for_intake
from agents.evidence.tools.registry import ToolContext
from app.core.exceptions import GraphSchemaViolationError, ToolExecutionError
from app.db.base import Base
from app.db.models import GraphVersionRecord
from app.graph.schema import NodeType, validate_relationship
from app.schemas.evidence import ConstructionStatus, EvidenceClassification, SourceOriginType, SourceReference
from app.schemas.intake import (
    BusinessProfile,
    ExtractedDocument,
    ExtractedFinancialRecord,
    IntakePackage,
    PackageMetadata,
)
from app.services.classification_policy import EvidenceClassificationPolicyService


class EvidenceStage1FixTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine, autocommit=False, autoflush=False)()
        self.db.add(GraphVersionRecord(business_id="BIZ-1", graph_version="v1", version_reason="Test"))
        self.db.commit()

        self.intake = IntakePackage(
            metadata=PackageMetadata(
                workflow_id="wf-1",
                package_id="pkg-1",
                business_id="BIZ-1",
                created_at=datetime.now(timezone.utc),
            ),
            business_profile=BusinessProfile(
                business_id="BIZ-1",
                trade_name="Test Tailors",
                owner_name="Meena",
                registration_numbers={"Udyam": "UDYAM-123"},
                declared_attributes={"opening_inventory": 38000, "closing_inventory": 52000},
                source_references=[SourceReference(source_id="DOC-1", source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT)],
            ),
            extracted_documents=[
                ExtractedDocument(
                    document_id="DOC-1",
                    document_type="Bank statement",
                    original_source_ref="bank.pdf",
                )
            ],
            financial_records=[
                ExtractedFinancialRecord(
                    record_id="TX-1",
                    record_type="transaction",
                    direction="credit",
                    amount=Decimal("1000"),
                    document_id="DOC-1",
                )
            ],
        )

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_submit_verification_package_blocks_incomplete_graph(self) -> None:
        mock_repo = MagicMock()
        mock_repo.get_full_graph.return_value = {
            "nodes": [{"node_id": "BIZ-NODE", "node_type": "Business"}],
            "relationships": [],
        }
        ctx = ToolContext(
            workflow_id="wf-1",
            business_id="BIZ-1",
            db=self.db,
            intake=self.intake,
            graph_repo=mock_repo,
            classification_policy=EvidenceClassificationPolicyService(),
            reconciliation_service=MagicMock(),
            orchestrator=MagicMock(),
        )
        args = SubmitVerificationPackageInput(
            business_id="BIZ-1",
            graph_version="v1",
            construction_status=ConstructionStatus.COMPLETED,
            transactions_processed=["TX-1"],
        )
        with self.assertRaises(ToolExecutionError) as cm:
            _submit_verification_package(ctx, args)
        self.assertIn("DOC-1", str(cm.exception))
        self.assertIn("TX-1", str(cm.exception))
        self.assertFalse(ctx.verification_submitted)

        # Succeeds once Document, Transaction, and SUPPORTED_BY exist in Neo4j
        mock_repo.get_full_graph.return_value = {
            "nodes": [
                {"node_id": "DOC-1", "node_type": "Document"},
                {"node_id": "TX-1", "node_type": "Transaction"},
            ],
            "relationships": [
                {"source_node_id": "TX-1", "relationship_type": "SUPPORTED_BY", "target_node_id": "DOC-1"}
            ],
        }
        ctx.orchestrator.submit_verification_package.return_value = {"status": "SUBMITTED_TO_VERIFICATION_AGENT"}
        res = _submit_verification_package(ctx, args)
        self.assertEqual(res["status"], "SUBMITTED_TO_VERIFICATION_AGENT")
        self.assertTrue(ctx.verification_submitted)

    def test_counterparty_to_business_associated_with_allowed(self) -> None:
        rel = validate_relationship("ASSOCIATED_WITH", NodeType.COUNTERPARTY, NodeType.BUSINESS)
        self.assertEqual(rel.value, "ASSOCIATED_WITH")
        with self.assertRaises(GraphSchemaViolationError):
            validate_relationship("ISSUED", NodeType.COUNTERPARTY, NodeType.BUSINESS)

    def test_business_node_preserves_declared_attributes_and_registrations(self) -> None:
        captured: dict = {}

        def _fake_create_node(**kwargs):
            captured.update(kwargs)
            return {"node_id": kwargs["stable_node_id"], "node_type": kwargs["node_type"]}

        mock_repo = MagicMock()
        mock_repo.create_node.side_effect = _fake_create_node
        ctx = ToolContext(
            workflow_id="wf-1",
            business_id="BIZ-1",
            db=self.db,
            intake=self.intake,
            graph_repo=mock_repo,
            classification_policy=EvidenceClassificationPolicyService(),
            reconciliation_service=MagicMock(),
            orchestrator=MagicMock(),
        )
        args = CreateGraphNodeInput(
            node_type="Business",
            stable_node_id="BIZ-NODE",
            properties={"trade_name": "Test Tailors"},
            source_references=[],
            evidence_classification=EvidenceClassification.T4,
            graph_version="v1",
        )
        _create_graph_node(ctx, args)
        self.assertEqual(captured["properties"]["registration_numbers"], {"Udyam": "UDYAM-123"})
        self.assertEqual(captured["properties"]["declared_attributes"]["opening_inventory"], 38000)
        self.assertEqual(len(captured["source_references"]), 1)

    def test_materialize_intake_records_complete_idempotent_and_partial_retry(self) -> None:
        intake = IntakePackage(
            metadata=PackageMetadata(
                workflow_id="wf-1",
                package_id="pkg-1",
                business_id="BIZ-1",
                created_at=datetime.now(timezone.utc),
            ),
            business_profile=BusinessProfile(business_id="BIZ-1", trade_name="Test", owner_name="Meena"),
            extracted_documents=[
                ExtractedDocument(document_id="DOC-1", document_type="Bank", original_source_ref="b.pdf")
            ],
            financial_records=[
                ExtractedFinancialRecord(record_id="TX-1", record_type="transaction", direction="credit", amount=Decimal("100"), document_id="DOC-1"),
                ExtractedFinancialRecord(record_id="INV-1", record_type="invoice", direction="debit", amount=Decimal("200"), document_id="DOC-1"),
                ExtractedFinancialRecord(record_id="ORD-1", record_type="order", direction="credit", amount=Decimal("300"), document_id="DOC-1"),
                ExtractedFinancialRecord(record_id="CB-1", record_type="receipt", direction="credit", amount=Decimal("400"), document_id="DOC-1"),
            ],
        )
        stored_nodes: dict[str, dict] = {}
        fail_once = {"done": False}

        def _fake_merge_node(**kwargs):
            if kwargs["stable_node_id"] == "INV-1" and not fail_once["done"]:
                fail_once["done"] = True
                raise RuntimeError("Transient Neo4j error")
            stored_nodes[kwargs["stable_node_id"]] = kwargs
            return {"node_id": kwargs["stable_node_id"]}

        mock_repo = MagicMock()
        mock_repo.create_node.side_effect = _fake_merge_node
        ctx = ToolContext(
            workflow_id="wf-1",
            business_id="BIZ-1",
            db=self.db,
            intake=intake,
            graph_repo=mock_repo,
            classification_policy=EvidenceClassificationPolicyService(),
            reconciliation_service=MagicMock(),
            orchestrator=MagicMock(),
        )
        args = MaterializeIntakeRecordsInput(graph_version="v1")

        # First call: partial failure on INV-1
        res1 = _materialize_intake_records(ctx, args)
        self.assertEqual(res1["documents_materialized"], 1)
        self.assertEqual(res1["records_materialized"], 3)
        self.assertEqual(len(res1["errors"]), 1)
        self.assertEqual(res1["errors"][0]["id"], "INV-1")
        mock_repo.create_relationship.assert_not_called()

        # Retry: idempotent, heals INV-1, no duplicates
        res2 = _materialize_intake_records(ctx, args)
        self.assertEqual(res2["documents_materialized"], 1)
        self.assertEqual(res2["records_materialized"], 4)
        self.assertEqual(res2["errors"], [])
        self.assertEqual(len(stored_nodes), 5)
        self.assertEqual(stored_nodes["TX-1"]["graph_version"], "v1")
        self.assertEqual(stored_nodes["TX-1"]["construction_provenance"], "evidence_agent_materializer")
        self.assertEqual(stored_nodes["INV-1"]["node_type"], "Invoice")
        self.assertEqual(stored_nodes["CB-1"]["node_type"], "Receipt")

    def test_reconciliation_candidates_partial_supplier_cashbook_ambiguous_unmatched(self) -> None:
        dt = datetime(2026, 6, 7, tzinfo=timezone.utc)
        intake = IntakePackage(
            metadata=PackageMetadata(workflow_id="wf-r", package_id="pkg-r", business_id="BIZ-R", created_at=dt),
            business_profile=BusinessProfile(business_id="BIZ-R", trade_name="Test", owner_name="Meena"),
            extracted_documents=[
                ExtractedDocument(document_id="DOC-BANK", document_type="Bank", original_source_ref="b.pdf"),
                ExtractedDocument(document_id="DOC-INV", document_type="Invoice", original_source_ref="i.pdf"),
            ],
            financial_records=[
                # 1. Partial payment exact ref match
                ExtractedFinancialRecord(record_id="TX-P", record_type="transaction", direction="credit", amount=Decimal("400"), transaction_date=dt, reference_number="UPI-1", document_id="DOC-BANK"),
                ExtractedFinancialRecord(record_id="INV-P", record_type="invoice", direction="credit", amount=Decimal("1000"), transaction_date=dt, reference_number="UPI-1", counterparty_name="Cust A", document_id="DOC-INV"),
                # 2. Supplier debit exact ref match
                ExtractedFinancialRecord(record_id="TX-SUP", record_type="transaction", direction="debit", amount=Decimal("500"), transaction_date=dt, reference_number="UPI-SUP", description="Sri Tex", document_id="DOC-BANK"),
                ExtractedFinancialRecord(record_id="PUR-1", record_type="invoice", direction="debit", amount=Decimal("500"), transaction_date=dt, reference_number="UPI-SUP", counterparty_name="Sri Tex", document_id="DOC-INV"),
                # 3. Cashbook-to-bank match
                ExtractedFinancialRecord(record_id="CB-1", record_type="receipt", direction="credit", amount=Decimal("8500"), transaction_date=dt, description="Daily sales (Amount deposited in bank)", document_id="DOC-INV"),
                ExtractedFinancialRecord(record_id="TX-DEP", record_type="transaction", direction="credit", amount=Decimal("8500"), transaction_date=dt, reference_number="CDM-1", description="ATM cash deposit", document_id="DOC-BANK"),
                # 4. Ambiguous same-amount without ref match
                ExtractedFinancialRecord(record_id="TX-AMB", record_type="transaction", direction="credit", amount=Decimal("777"), transaction_date=dt, description="UPI TRANSFER", document_id="DOC-BANK"),
                ExtractedFinancialRecord(record_id="INV-AMB", record_type="invoice", direction="credit", amount=Decimal("777"), transaction_date=dt, counterparty_name="Cust B", document_id="DOC-INV"),
                # 5. Unmatched round-amount credit
                ExtractedFinancialRecord(record_id="TX-UNM", record_type="transaction", direction="credit", amount=Decimal("20000"), transaction_date=dt, reference_number="UPI-X", description="UPI TRANSFER RECEIVED", document_id="DOC-BANK"),
            ],
        )
        res = find_reconciliation_candidates_for_intake(intake)
        self.assertEqual(len(res["exact_reference_matches"]), 2)
        partial = [m for m in res["exact_reference_matches"] if m["transaction_id"] == "TX-P"][0]
        self.assertTrue(partial["is_partial_payment"])
        self.assertEqual(len(res["cashbook_to_bank_matches"]), 1)
        self.assertEqual(len(res["ambiguous_candidates"]), 1)
        self.assertEqual(res["ambiguous_candidates"][0]["transaction_id"], "TX-AMB")
        unmatched_ids = {u["record_id"] for u in res["unmatched_transactions"]}
        self.assertIn("TX-UNM", unmatched_ids)
        self.assertIn("TX-AMB", unmatched_ids)

    def test_batch_create_relationships_dedup_provenance_and_handoff_guard(self) -> None:
        # Test batch_create_graph_relationships idempotency & provenance
        stored_rels: dict[str, dict] = {}

        def _fake_create_rel(**kwargs):
            key = f"{kwargs['source_node_id']}:{kwargs['relationship_type']}:{kwargs['target_node_id']}:{kwargs['graph_version']}"
            stored_rels[key] = kwargs
            return {"relationship_id": key, **kwargs}

        mock_repo = MagicMock()
        mock_repo.create_relationship.side_effect = _fake_create_rel
        ctx = ToolContext(
            workflow_id="wf-1",
            business_id="BIZ-1",
            db=self.db,
            intake=self.intake,
            graph_repo=mock_repo,
            classification_policy=EvidenceClassificationPolicyService(),
            reconciliation_service=MagicMock(),
            orchestrator=MagicMock(),
        )
        rel_in = CreateGraphRelationshipInput(
            source_node_id="TX-1",
            target_node_id="DOC-1",
            relationship_type="SUPPORTED_BY",
            supporting_evidence_ids=["DOC-1"],
            rationale="Bank statement supports TX-1",
            uncertainty_status="SUPPORTED",
            graph_version="v1",
        )
        res = _batch_create_graph_relationships(
            ctx, BatchCreateGraphRelationshipsInput(relationships=[rel_in, rel_in])
        )
        self.assertEqual(res["created_count"], 2)
        self.assertEqual(len(stored_rels), 1)  # Idempotent MERGE key per graph_version

        # Handoff guard rejects when SUPPORTED_BY is missing
        mock_repo.get_full_graph.return_value = {
            "nodes": [
                {"node_id": "DOC-1", "node_type": "Document"},
                {"node_id": "TX-1", "node_type": "Transaction"},
            ],
            "relationships": [],
        }
        with self.assertRaises(ToolExecutionError):
            _submit_verification_package(
                ctx,
                SubmitVerificationPackageInput(
                    business_id="BIZ-1",
                    graph_version="v1",
                    construction_status=ConstructionStatus.COMPLETED,
                ),
            )

        # Handoff succeeds when SUPPORTED_BY exists (even if unmatched TX has no SETTLES edge)
        mock_repo.get_full_graph.return_value["relationships"] = [
            {"source_node_id": "TX-1", "relationship_type": "SUPPORTED_BY", "target_node_id": "DOC-1"}
        ]
        ctx.orchestrator.submit_verification_package.return_value = {"status": "SUBMITTED_TO_VERIFICATION_AGENT"}
        ok = _submit_verification_package(
            ctx,
            SubmitVerificationPackageInput(
                business_id="BIZ-1",
                graph_version="v1",
                construction_status=ConstructionStatus.COMPLETED,
            ),
        )
        self.assertEqual(ok["status"], "SUBMITTED_TO_VERIFICATION_AGENT")

    def test_graph_version_isolation_same_doc_ids_and_partial_retry_state(self) -> None:
        from app.llm.base import LLMProviderAdapter, LLMResponse, TokenUsage, ToolCallRequest
        from app.llm.usage_tracker import LLMUsageTracker
        from agents.evidence.graph_flow import build_evidence_agent_graph
        from agents.evidence.tools import build_evidence_tool_registry

        # 1. Verify same document_ids across separate graph_versions (and repeated materialization in same version)
        intake = IntakePackage(
            metadata=PackageMetadata(
                workflow_id="wf-1",
                package_id="pkg-1",
                business_id="BIZ-1",
                created_at=datetime.now(timezone.utc),
            ),
            business_profile=BusinessProfile(business_id="BIZ-1", trade_name="Test", owner_name="Meena"),
            extracted_documents=[
                ExtractedDocument(document_id="DOC-001", document_type="Bank", original_source_ref="b.pdf")
            ],
            financial_records=[
                ExtractedFinancialRecord(
                    record_id="TX-ISO-1",
                    record_type="transaction",
                    direction="credit",
                    amount=Decimal("1000"),
                    document_id="DOC-001",
                    source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                    is_authenticated=True,
                )
            ],
        )

        # Track composite uniqueness on (business_id, graph_version, node_id) and (business_id, graph_version, document_id)
        doc_keys: set[tuple[str, str, str]] = set()
        nodes_by_key: dict[tuple[str, str, str], dict] = {}

        def _create_node_scoped(**kwargs):
            key = (kwargs["business_id"], kwargs["graph_version"], kwargs["stable_node_id"])
            if kwargs["node_type"] == "Document":
                dkey = (kwargs["business_id"], kwargs["graph_version"], kwargs["properties"].get("document_id"))
                # Idempotent merge on same (business_id, graph_version, node_id), isolated across graph_versions
                if key not in nodes_by_key and dkey in doc_keys:
                    raise RuntimeError(f"Duplicate document_id {dkey}")
                doc_keys.add(dkey)
            nodes_by_key[key] = kwargs
            return {"node_id": kwargs["stable_node_id"], "node_type": kwargs["node_type"]}

        mock_repo = MagicMock()
        mock_repo.create_node.side_effect = _create_node_scoped
        ctx = ToolContext(
            workflow_id="wf-1",
            business_id="BIZ-1",
            db=self.db,
            intake=intake,
            graph_repo=mock_repo,
            classification_policy=EvidenceClassificationPolicyService(),
            reconciliation_service=MagicMock(),
            orchestrator=MagicMock(),
        )
        from app.db.models import GraphVersionRecord

        self.db.add(GraphVersionRecord(business_id="BIZ-1", graph_version="v2", version_reason="v2"))
        self.db.commit()

        r_v1_a = _materialize_intake_records(ctx, MaterializeIntakeRecordsInput(graph_version="v1"))
        r_v1_b = _materialize_intake_records(ctx, MaterializeIntakeRecordsInput(graph_version="v1"))
        r_v2 = _materialize_intake_records(ctx, MaterializeIntakeRecordsInput(graph_version="v2"))
        self.assertEqual(r_v1_a["status"], "complete")
        self.assertEqual(r_v1_b["documents_materialized"], 1)
        self.assertEqual(r_v2["documents_materialized"], 1)
        # Same DOC-001 and TX-ISO-1 exist independently in v1 and v2, no duplicates within v1
        v1_nodes = [k for k in nodes_by_key if k[1] == "v1"]
        v2_nodes = [k for k in nodes_by_key if k[1] == "v2"]
        self.assertEqual(len(v1_nodes), 2)
        self.assertEqual(len(v2_nodes), 2)

        # 2. Verify workflow state & token usage preserved across LLM retry / partial completion
        class _FakeLLM(LLMProviderAdapter):
            def __init__(self):
                self.calls = 0

            def generate_with_tools(self, *, system_instruction, messages, tools):
                self.calls += 1
                if self.calls == 1:
                    return LLMResponse(
                        text="step1",
                        tool_calls=[ToolCallRequest(id="t1", name="get_intake_package", arguments={"workflow_id": "wf-1"})],
                        usage=TokenUsage(prompt_tokens=100, completion_tokens=20, total_tokens=120),
                        model="gemini-3.5-flash-lite",
                        provider="gemini",
                        retry_count=0,
                    )
                return LLMResponse(
                    text="done",
                    tool_calls=[],
                    usage=TokenUsage(prompt_tokens=200, completion_tokens=30, total_tokens=230),
                    model="gemini-3.5-flash-lite",
                    provider="gemini",
                    retry_count=2,
                )

        usage_tracker = MagicMock(spec=LLMUsageTracker)
        registry = build_evidence_tool_registry()
        graph = build_evidence_agent_graph(
            llm=_FakeLLM(),
            registry=registry,
            ctx=ctx,
            usage_tracker=usage_tracker,
        )
        final_state = graph.invoke(
            {
                "workflow_id": "wf-1",
                "business_id": "BIZ-1",
                "graph_version": None,
                "messages": [{"role": "user", "content": "start"}],
                "pending_tool_calls": [],
                "iterations": 0,
                "tool_calls_count": 0,
                "clarification_requested": False,
                "pending_clarification_id": None,
                "verification_submitted": False,
                "cross_exam_submitted": False,
                "status": "RUNNING",
            }
        )
        self.assertEqual(final_state["iterations"], 2)
        self.assertEqual(final_state["tool_calls_count"], 1)
        self.assertEqual(usage_tracker.record_usage.call_count, 2)
        second_call_kwargs = usage_tracker.record_usage.call_args_list[1].kwargs
        self.assertEqual(second_call_kwargs["request_id"], "iter:2:retries:2")


if __name__ == "__main__":
    unittest.main()
