"""Real PostgreSQL parallel-session regression test for Phase B multi-clarification tracking."""

from datetime import datetime, timezone
from decimal import Decimal
import threading
import unittest
from urllib.parse import urlparse, urlunparse

import psycopg
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from agents.verification.runtime import VerificationAgentRuntime
from app.core.config import get_settings
from app.db.base import Base
from app.db.models import (
    ClarificationRequestRecord,
    DossierVersionRecord,
    GraphVersionRecord,
    IntakePackageRecord,
    InvestigationTaskRecord,
    VerificationPackageRecord,
    VerificationRunRecord,
)
from app.llm.base import LLMProviderAdapter, LLMResponse, TokenUsage, ToolCallRequest, ToolDefinition
from app.orchestrator.verification_orchestrator import VerificationOrchestratorService, get_pending_clarification_ids
from app.schemas.evidence import ConstructionStatus, SourceOriginType, SourceReference, VerificationPackage
from app.schemas.intake import (
    BusinessProfile,
    ExtractedDocument,
    ExtractedFinancialRecord,
    IntakeEntity,
    IntakePackage,
    PackageMetadata,
)


class _FakeNeo4jResult:
    def __init__(self, rows=None):
        self._rows = rows or []

    def __iter__(self):
        return iter(self._rows)

    def single(self):
        return self._rows[0] if self._rows else None


class _FakeNeo4jSession:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def run(self, query, **params):
        if "ref_ids" in params:
            return _FakeNeo4jResult([{"ref_id": rid} for rid in params["ref_ids"]])
        if "count(n)" in query:
            return _FakeNeo4jResult([{"node_type": "Transaction", "cnt": 1}])
        if "count(r)" in query:
            return _FakeNeo4jResult([])
        return _FakeNeo4jResult([])


class _FakeNeo4jDriver:
    def session(self, database="neo4j"):
        return _FakeNeo4jSession()


class _FakeNeo4jClient:
    def __init__(self):
        self.driver = _FakeNeo4jDriver()
        self.database = "neo4j"


def _extract_field(prompt: str, key: str) -> str:
    for marker in (f"{key}='", f"{key} '"):
        if marker in prompt:
            return prompt.split(marker, 1)[1].split("'", 1)[0]
    return ""


class _ConcurrentClarLLM(LLMProviderAdapter):
    """Synchronizes revenue_thread and expenses_thread with a barrier so they run concurrently."""

    def __init__(self) -> None:
        self.barrier = threading.Barrier(2, timeout=5.0)
        self.synthesized = False

    def generate_with_tools(
        self,
        *,
        system_instruction: str,
        messages: list[dict],
        tools: list[ToolDefinition],
    ) -> LLMResponse:
        last_user = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                last_user = m.get("content", "")
                break

        if "Synthesize final audit" in last_user:
            self.synthesized = True
            return LLMResponse(
                text="Synthesizing.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_interp",
                        name="record_owner_interpretation",
                        arguments={
                            "business_id": "biz_pg_par",
                            "graph_version": "v1",
                            "related_claims": ["claim_1"],
                            "supporting_transactions": ["txn_1"],
                            "supporting_documents": ["doc_1"],
                            "ai_interpretation_text": "Parallel clarification audit synthesized.",
                            "based_on_observed_records": True,
                            "based_on_owner_statements": True,
                            "independent_corroboration_status": "Owner statements remain T4",
                        },
                    ),
                    ToolCallRequest(
                        id="tc_dos",
                        name="generate_verified_evidence_dossier",
                        arguments={"business_id": "biz_pg_par", "graph_version": "v1"},
                    ),
                ],
                usage=TokenUsage(total_tokens=10),
                provider="gemini",
                model="fake-gemini",
            )

        if "Resolve or classify OPEN cross-investigation conflicts" in last_user:
            return LLMResponse(
                text="No further conflict actions.",
                tool_calls=[],
                usage=TokenUsage(total_tokens=10),
                provider="gemini",
                model="fake-gemini",
            )

        thread_id = _extract_field(last_user, "thread")
        task_id = _extract_field(last_user, "investigation_task_id")
        is_resume = last_user.startswith("Resume investigation thread")
        has_tool_response = any(m.get("role") == "tool" for m in messages)

        if is_resume and not has_tool_response:
            clar_id = _extract_field(last_user, "clarification_id")
            return LLMResponse(
                text="Fetching owner response.",
                tool_calls=[
                    ToolCallRequest(
                        id=f"tc_get_{thread_id}",
                        name="get_owner_response",
                        arguments={"business_id": "biz_pg_par", "clarification_id": clar_id},
                    )
                ],
                usage=TokenUsage(total_tokens=10),
                provider="gemini",
                model="fake-gemini",
            )

        if is_resume and has_tool_response:
            return LLMResponse(
                text="Recording resumed finding.",
                tool_calls=[
                    ToolCallRequest(
                        id=f"tc_find_{thread_id}",
                        name="record_investigation_finding",
                        arguments={
                            "business_id": "biz_pg_par",
                            "graph_version": "v1",
                            "investigation_task_id": task_id,
                            "claim_references": ["claim_1"],
                            "supporting_evidence_references": ["doc_1"],
                            "evidence_strength": "OWNER_STATEMENT",
                            "validity_assessment": "QUALIFIED. Owner statement recorded as T4.",
                            "consistency_assessment": "CONSISTENT. Matches context.",
                            "integrity_assessment": "NONE",
                            "finding_status": "QUALIFIED",
                            "reasoning_summary": f"Resumed {thread_id}.",
                        },
                    ),
                    ToolCallRequest(
                        id=f"tc_dec_{thread_id}",
                        name="record_investigation_decision",
                        arguments={
                            "business_id": "biz_pg_par",
                            "graph_version": "v1",
                            "task_id": task_id,
                            "decision_type": "STOP_QUALIFIED",
                            "rationale": f"Completed {thread_id}.",
                            "resulting_action": "Stop thread.",
                        },
                    ),
                ],
                usage=TokenUsage(total_tokens=10),
                provider="gemini",
                model="fake-gemini",
            )

        if thread_id in {"revenue_thread", "expenses_thread"}:
            # Force both threads to enter clarification creation concurrently
            self.barrier.wait()
            return LLMResponse(
                text=f"Requesting clarification for {thread_id}.",
                tool_calls=[
                    ToolCallRequest(
                        id=f"tc_clar_{thread_id}",
                        name="create_owner_clarification",
                        arguments={
                            "business_id": "biz_pg_par",
                            "graph_version": "v1",
                            "related_claim_and_transaction_ids": [f"claim_{thread_id}"],
                            "specific_question": f"Clarify {thread_id} item?",
                            "why_information_matters": "Needed for classification.",
                        },
                    ),
                    ToolCallRequest(
                        id=f"tc_dec_{thread_id}",
                        name="record_investigation_decision",
                        arguments={
                            "business_id": "biz_pg_par",
                            "graph_version": "v1",
                            "task_id": task_id,
                            "decision_type": "REQUEST_OWNER_INPUT",
                            "rationale": "Owner clarification needed.",
                            "resulting_action": "Pause thread.",
                        },
                    ),
                ],
                usage=TokenUsage(total_tokens=10),
                provider="gemini",
                model="fake-gemini",
            )

        return LLMResponse(
            text=f"Completing {thread_id}.",
            tool_calls=[
                ToolCallRequest(
                    id=f"tc_find_{thread_id}",
                    name="record_investigation_finding",
                    arguments={
                        "business_id": "biz_pg_par",
                        "graph_version": "v1",
                        "investigation_task_id": task_id,
                        "claim_references": ["claim_1"],
                        "supporting_evidence_references": ["doc_1"],
                        "evidence_strength": "THIRD_PARTY_CORROBORATED",
                        "validity_assessment": "VALID. Corroborated.",
                        "consistency_assessment": "CONSISTENT. Matches bank.",
                        "integrity_assessment": "NONE",
                        "finding_status": "VERIFIED",
                        "reasoning_summary": "Verified.",
                    },
                ),
                ToolCallRequest(
                    id=f"tc_dec_{thread_id}",
                    name="record_investigation_decision",
                    arguments={
                        "business_id": "biz_pg_par",
                        "graph_version": "v1",
                        "task_id": task_id,
                        "decision_type": "STOP_QUALIFIED",
                        "rationale": "Verified.",
                        "resulting_action": "Stop.",
                    },
                ),
            ],
            usage=TokenUsage(total_tokens=10),
            provider="gemini",
            model="fake-gemini",
        )


class TestParallelClarificationPostgres(unittest.TestCase):
    _test_db_name = "nidhara_test_parallel_clar"
    _admin_url: str = ""
    _test_sa_url: str = ""
    _engine = None
    _Session = None

    @classmethod
    def setUpClass(cls) -> None:
        base_url = get_settings().database_url
        sa_parsed = urlparse(base_url)
        cls._test_sa_url = urlunparse(sa_parsed._replace(path=f"/{cls._test_db_name}"))
        pg_parsed = urlparse(base_url.replace("postgresql+psycopg://", "postgresql://"))
        cls._admin_url = urlunparse(pg_parsed._replace(path="/postgres"))

        try:
            with psycopg.connect(cls._admin_url, autocommit=True) as conn:
                conn.execute(f"DROP DATABASE IF EXISTS {cls._test_db_name} WITH (FORCE)")
                conn.execute(f"CREATE DATABASE {cls._test_db_name}")
        except psycopg.OperationalError as exc:
            raise unittest.SkipTest(f"PostgreSQL server unreachable for parallel-session test: {exc}")

        cls._engine = create_engine(cls._test_sa_url, pool_size=10, max_overflow=10)
        Base.metadata.create_all(cls._engine)
        cls._Session = sessionmaker(bind=cls._engine, autoflush=False, autocommit=False)

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._engine is not None:
            cls._engine.dispose()
        if cls._admin_url:
            try:
                with psycopg.connect(cls._admin_url, autocommit=True) as conn:
                    conn.execute(f"DROP DATABASE IF EXISTS {cls._test_db_name} WITH (FORCE)")
            except psycopg.OperationalError:
                pass

    def setUp(self) -> None:
        self.db = self._Session()
        self.neo4j = _FakeNeo4jClient()
        now = datetime.now(timezone.utc)
        pkg = IntakePackage(
            metadata=PackageMetadata(
                package_id="pkg_pg_par",
                workflow_id="wf_pg_par",
                business_id="biz_pg_par",
                created_at=now,
                intake_agent_version="1.0.0",
            ),
            business_profile=BusinessProfile(
                business_id="biz_pg_par",
                legal_name="PG Parallel Traders",
                trade_name="PG Parallel Traders",
                owner_name="Owner PG",
                industry="Retail",
                reporting_currency="INR",
            ),
            entities=[IntakeEntity(entity_id="cust_1", entity_type="Counterparty", name="Southern Motors")],
            extracted_documents=[
                ExtractedDocument(
                    document_id="doc_1",
                    document_type="BANK_STATEMENT",
                    source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                    is_authenticated=True,
                    original_source_ref="uploads/pg/bank.pdf",
                    raw_text_summary="NEFT 42,000",
                )
            ],
            financial_records=[
                ExtractedFinancialRecord(
                    record_id="txn_1",
                    record_type="transaction",
                    amount=Decimal("42000.00"),
                    currency="INR",
                    date="2026-10-09",
                    source_document_id="doc_1",
                    source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                    description="NEFT credit",
                )
            ],
            claims=["claim_1"],
        )
        vp = VerificationPackage(
            workflow_id="wf_pg_par",
            business_id="biz_pg_par",
            graph_version="v1",
            construction_status=ConstructionStatus.COMPLETED,
            source_references=[
                SourceReference(source_id="doc_1", document_id="doc_1", source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED)
            ],
            entities_created=["txn_1"],
        )
        self.db.add(IntakePackageRecord(workflow_id="wf_pg_par", package_id="pkg_pg_par", business_id="biz_pg_par", payload_json=pkg.model_dump(mode="json")))
        self.db.add(GraphVersionRecord(business_id="biz_pg_par", graph_version="v1", version_reason="PG parallel test"))
        self.db.add(VerificationPackageRecord(workflow_id="wf_pg_par", business_id="biz_pg_par", graph_version="v1", package_json=vp.model_dump(mode="json")))
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        Base.metadata.drop_all(self._engine)
        Base.metadata.create_all(self._engine)

    def test_parallel_threads_create_distinct_clarifications_on_real_postgres(self) -> None:
        from unittest.mock import patch

        llm = _ConcurrentClarLLM()
        rt = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        with patch.object(get_settings(), "verification_agent_max_parallel_threads", 5):
            run = rt.start(workflow_id="wf_pg_par", llm=llm, session_factory=self._Session)

        self.assertEqual(run.status, "AWAITING_CLARIFICATION")
        self.assertEqual(self.db.scalars(select(DossierVersionRecord)).all(), [])

        clars = self.db.scalars(
            select(ClarificationRequestRecord)
            .where(ClarificationRequestRecord.verification_id == run.verification_id)
            .order_by(ClarificationRequestRecord.id)
        ).all()
        self.assertEqual(len(clars), 2)
        self.assertEqual({c.thread_id for c in clars}, {"revenue_thread", "expenses_thread"})

        tasks_by_tid = {
            t.thread_id: t
            for t in self.db.scalars(
                select(InvestigationTaskRecord).where(
                    InvestigationTaskRecord.verification_id == run.verification_id
                )
            ).all()
        }
        for c in clars:
            self.assertEqual(c.verification_id, run.verification_id)
            self.assertEqual(c.task_id, tasks_by_tid[c.thread_id].task_id)
            self.assertEqual(c.status, "PENDING")

        pending_ids = get_pending_clarification_ids(
            self.db,
            verification_id=run.verification_id,
            workflow_id="wf_pg_par",
        )
        self.assertEqual(pending_ids, [c.clarification_id for c in clars])
        self.assertEqual(run.pending_clarification_id, pending_ids[0])

        # Resume both sequentially and verify final completion
        r1 = rt.resume_with_clarification(
            verification_id=run.verification_id,
            clarification_id=pending_ids[0],
            owner_response="Ans 1",
            responder_identity="Owner PG",
            llm=llm,
            session_factory=self._Session,
        )
        self.assertEqual(r1.status, "AWAITING_CLARIFICATION")
        self.assertEqual(r1.pending_clarification_id, pending_ids[1])
        self.assertEqual(self.db.scalars(select(DossierVersionRecord)).all(), [])

        r2 = rt.resume_with_clarification(
            verification_id=run.verification_id,
            clarification_id=pending_ids[1],
            owner_response="Ans 2",
            responder_identity="Owner PG",
            llm=llm,
            session_factory=self._Session,
        )
        self.assertEqual(r2.status, "COMPLETED")
        self.assertIsNone(r2.pending_clarification_id)
        self.assertTrue(llm.synthesized)
        self.assertEqual(r2.active_dossier_version, "d1")
        self.assertEqual(len(self.db.scalars(select(DossierVersionRecord)).all()), 1)

    def test_concurrent_equivalent_claims_on_real_postgres_create_single_pending(self) -> None:
        from concurrent.futures import ThreadPoolExecutor

        class _EquivGraphReader:
            def search_nodes(self, *, business_id: str, graph_version: str, node_type: str | None = None, limit: int = 25):
                return [
                    {"node_id": "INV-2", "node_type": "Invoice", "properties": {"invoice_number": "INV-P-2", "amount": 22000}},
                    {"node_id": "TXN-C2", "node_type": "Transaction", "properties": {"reference_number": "NEFT-C2", "amount": 19500}},
                ]

            def get_node_details(self, *, business_id: str, graph_version: str, node_id: str):
                if node_id == "INV-2":
                    return {
                        "node": {"node_id": "INV-2", "node_type": "Invoice", "properties": {"invoice_number": "INV-P-2"}},
                        "relationships": [{"relationship_type": "SETTLES", "source_node_id": "TXN-C2", "target_node_id": "INV-2"}],
                    }
                if node_id == "TXN-C2":
                    return {
                        "node": {"node_id": "TXN-C2", "node_type": "Transaction", "properties": {"reference_number": "NEFT-C2"}},
                        "relationships": [{"relationship_type": "SETTLES", "source_node_id": "TXN-C2", "target_node_id": "INV-2"}],
                    }
                return None

        run = VerificationRunRecord(
            verification_id="ver_pg_eq",
            workflow_id="wf_pg_par",
            business_id="biz_pg_par",
            graph_version="v1",
            status="INVESTIGATING",
        )
        self.db.add(run)
        self.db.commit()

        barrier = threading.Barrier(2)
        graph = _EquivGraphReader()

        def _submit(affected: list[str], question: str, task_id: str, thread_id: str) -> dict:
            sess = self._Session()
            try:
                orch = VerificationOrchestratorService(sess)
                barrier.wait(timeout=5)
                res = orch.submit_verification_clarification(
                    verification_id="ver_pg_eq",
                    workflow_id="wf_pg_par",
                    business_id="biz_pg_par",
                    graph_version="v1",
                    affected_record_ids=affected,
                    question_for_business_owner=question,
                    why_it_matters="Settlement variance.",
                    alternative_documents=[],
                    priority="HIGH",
                    materiality="HIGH",
                    task_id=task_id,
                    thread_id=thread_id,
                    graph_reader=graph,
                )
                sess.commit()
                return res
            finally:
                sess.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(
                _submit,
                ["TXN-C2"],
                "For invoice INV-P-2 (22,000), receipt TXN-C2 is 19,500; explain the 2,500 variance (TDS, discount, or short-pay).",
                "task_rev_eq",
                "revenue_thread",
            )
            f2 = pool.submit(
                _submit,
                ["INV-2"],
                "Why is there a 2,500 variance between invoice INV-P-2 (22,000) and receipt 19,500?",
                "task_txn_eq",
                "transactions_thread",
            )
            c1, c2 = f1.result(), f2.result()

        self.assertEqual(c1["clarification_id"], c2["clarification_id"])
        self.assertTrue(c1.get("deduplicated") or c2.get("deduplicated"))
        clars = self.db.scalars(
            select(ClarificationRequestRecord).where(ClarificationRequestRecord.verification_id == "ver_pg_eq")
        ).all()
        self.assertEqual(len(clars), 1)
        self.assertEqual(clars[0].status, "PENDING")

        # Same claim with a genuinely different question must remain eligible for a separate clarification
        c3 = VerificationOrchestratorService(self.db).submit_verification_clarification(
            verification_id="ver_pg_eq",
            workflow_id="wf_pg_par",
            business_id="biz_pg_par",
            graph_version="v1",
            affected_record_ids=["INV-2"],
            question_for_business_owner="Please upload the signed delivery challan and lorry receipt for dispatch.",
            why_it_matters="Delivery proof.",
            alternative_documents=[],
            priority="MEDIUM",
            materiality="MEDIUM",
            task_id="task_ord_eq",
            thread_id="orders_thread",
            graph_reader=graph,
        )
        self.db.commit()
        self.assertFalse(c3.get("deduplicated", False))
        self.assertNotEqual(c3["clarification_id"], c1["clarification_id"])
        self.assertEqual(
            len(self.db.scalars(select(ClarificationRequestRecord).where(ClarificationRequestRecord.verification_id == "ver_pg_eq")).all()),
            2,
        )
