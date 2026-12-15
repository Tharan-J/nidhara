"""Deterministic regression tests for Phase B: Multiple Clarification Tracking."""

from datetime import datetime, timezone
from decimal import Decimal
import unittest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from agents.verification.runtime import VerificationAgentRuntime
from app.core.exceptions import OrchestratorHandoffError
from app.db.base import Base
from app.db.models import (
    ClarificationRequestRecord,
    DossierVersionRecord,
    GraphVersionRecord,
    IntakePackageRecord,
    InvestigationTaskRecord,
    OwnerResponseRecord,
    VerificationPackageRecord,
)
from app.llm.base import LLMProviderAdapter, LLMResponse, TokenUsage, ToolCallRequest, ToolDefinition
from app.orchestrator.verification_orchestrator import (
    VerificationOrchestratorService,
    get_pending_clarification_ids,
)
from app.schemas.evidence import ConstructionStatus, SourceOriginType, SourceReference, VerificationPackage
from app.schemas.intake import (
    BusinessProfile,
    ExtractedDocument,
    ExtractedFinancialRecord,
    IntakeEntity,
    IntakePackage,
    PackageMetadata,
)
from app.schemas.verification import ClarificationStatus
from evaluation.runner import AgentExecutionBoundary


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
        query = getattr(query, "text", str(query))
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


class _MultiClarLLM(LLMProviderAdapter):
    """Drives revenue_thread and expenses_thread to both request clarifications."""

    def __init__(self, *, fail_on_synthesis: bool = False, duplicate_clar_in_thread: bool = False):
        self.fail_on_synthesis = fail_on_synthesis
        self.duplicate_clar_in_thread = duplicate_clar_in_thread
        self.thread_calls: list[str] = []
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
            if self.fail_on_synthesis:
                raise RuntimeError("Simulated synthesis failure")
            self.synthesized = True
            return LLMResponse(
                text="Synthesizing.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_interp",
                        name="record_owner_interpretation",
                        arguments={
                            "business_id": "biz_mc",
                            "graph_version": "v1",
                            "related_claims": ["claim_1"],
                            "supporting_transactions": ["txn_1"],
                            "supporting_documents": ["doc_1"],
                            "ai_interpretation_text": "Multi-clarification audit synthesized.",
                            "based_on_observed_records": True,
                            "based_on_owner_statements": True,
                            "independent_corroboration_status": "Owner statements remain T4",
                        },
                    ),
                    ToolCallRequest(
                        id="tc_dos",
                        name="generate_verified_evidence_dossier",
                        arguments={"business_id": "biz_mc", "graph_version": "v1"},
                    ),
                ],
                usage=TokenUsage(total_tokens=10),
                provider="gemini",
                model="fake-gemini",
            )

        if "Resolve or classify OPEN cross-investigation conflicts" in last_user:
            return LLMResponse(
                text="Marking conflict UNRESOLVED.",
                tool_calls=[],
                usage=TokenUsage(total_tokens=10),
                provider="gemini",
                model="fake-gemini",
            )

        thread_id = _extract_field(last_user, "thread")
        task_id = _extract_field(last_user, "investigation_task_id")
        self.thread_calls.append(thread_id)

        is_resume = last_user.startswith("Resume investigation thread")
        has_tool_response = any(m.get("role") == "tool" for m in messages)

        if is_resume and not has_tool_response:
            clar_id = _extract_field(last_user, "clarification_id")
            return LLMResponse(
                text="Reading owner response.",
                tool_calls=[
                    ToolCallRequest(
                        id=f"tc_get_{thread_id}",
                        name="get_owner_response",
                        arguments={"business_id": "biz_mc", "clarification_id": clar_id},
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
                            "business_id": "biz_mc",
                            "graph_version": "v1",
                            "investigation_task_id": task_id,
                            "claim_references": ["claim_1"],
                            "supporting_evidence_references": ["doc_1"],
                            "evidence_strength": "OWNER_STATEMENT",
                            "validity_assessment": "QUALIFIED. Owner statement recorded as T4.",
                            "consistency_assessment": "CONSISTENT. Matches context.",
                            "integrity_assessment": "NONE",
                            "finding_status": "QUALIFIED",
                            "reasoning_summary": f"Resumed {thread_id} with T4 owner statement.",
                        },
                    ),
                    ToolCallRequest(
                        id=f"tc_dec_{thread_id}",
                        name="record_investigation_decision",
                        arguments={
                            "business_id": "biz_mc",
                            "graph_version": "v1",
                            "task_id": task_id,
                            "decision_type": "STOP_QUALIFIED",
                            "rationale": f"Completed {thread_id} after clarification.",
                            "resulting_action": "Stop thread.",
                        },
                    ),
                ],
                usage=TokenUsage(total_tokens=10),
                provider="gemini",
                model="fake-gemini",
            )

        if thread_id in {"revenue_thread", "expenses_thread"}:
            tcalls = [
                ToolCallRequest(
                    id=f"tc_clar_{thread_id}",
                    name="create_owner_clarification",
                    arguments={
                        "business_id": "biz_mc",
                        "graph_version": "v1",
                        "related_claim_and_transaction_ids": [f"claim_{thread_id}"],
                        "specific_question": f"Clarify {thread_id} item?",
                        "why_information_matters": "Needed for classification.",
                    },
                ),
            ]
            if self.duplicate_clar_in_thread and thread_id == "revenue_thread":
                tcalls.append(
                    ToolCallRequest(
                        id="tc_clar_dup",
                        name="create_owner_clarification",
                        arguments={
                            "business_id": "biz_mc",
                            "graph_version": "v1",
                            "related_claim_and_transaction_ids": [f"claim_{thread_id}"],
                            "specific_question": f"  clarify   {thread_id} item? ",
                            "why_information_matters": "Duplicate retry.",
                        },
                    )
                )
            tcalls.append(
                ToolCallRequest(
                    id=f"tc_dec_{thread_id}",
                    name="record_investigation_decision",
                    arguments={
                        "business_id": "biz_mc",
                        "graph_version": "v1",
                        "task_id": task_id,
                        "decision_type": "REQUEST_OWNER_INPUT",
                        "rationale": "Owner clarification needed.",
                        "resulting_action": "Pause thread.",
                    },
                )
            )
            return LLMResponse(
                text=f"Requesting clarification for {thread_id}.",
                tool_calls=tcalls,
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
                        "business_id": "biz_mc",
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
                        "business_id": "biz_mc",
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


class TestMultiClarificationTracking(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = self.Session()
        self.neo4j = _FakeNeo4jClient()
        self._seed()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def _seed(self) -> None:
        now = datetime.now(timezone.utc)
        pkg = IntakePackage(
            metadata=PackageMetadata(
                package_id="pkg_mc",
                workflow_id="wf_mc",
                business_id="biz_mc",
                created_at=now,
                intake_agent_version="1.0.0",
            ),
            business_profile=BusinessProfile(
                business_id="biz_mc",
                legal_name="MC Traders",
                trade_name="MC Traders",
                owner_name="Owner MC",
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
                    original_source_ref="uploads/mc/bank.pdf",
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
            workflow_id="wf_mc",
            business_id="biz_mc",
            graph_version="v1",
            construction_status=ConstructionStatus.COMPLETED,
            source_references=[
                SourceReference(source_id="doc_1", document_id="doc_1", source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED)
            ],
            entities_created=["txn_1"],
        )
        self.db.add(IntakePackageRecord(workflow_id="wf_mc", package_id="pkg_mc", business_id="biz_mc", payload_json=pkg.model_dump(mode="json")))
        self.db.add(GraphVersionRecord(business_id="biz_mc", graph_version="v1", version_reason="Test graph"))
        self.db.add(VerificationPackageRecord(workflow_id="wf_mc", business_id="biz_mc", graph_version="v1", package_json=vp.model_dump(mode="json")))
        self.db.commit()

    def test_01_sequential_multi_clarification_preserves_other_pending_and_blocks_premature_dossier(self) -> None:
        llm = _MultiClarLLM()
        rt = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        run = rt.start(workflow_id="wf_mc", llm=llm)
        self.assertEqual(run.status, "AWAITING_CLARIFICATION")

        clars = self.db.scalars(select(ClarificationRequestRecord).order_by(ClarificationRequestRecord.id)).all()
        self.assertEqual(len(clars), 2)
        self.assertEqual({c.thread_id for c in clars}, {"revenue_thread", "expenses_thread"})
        self.assertTrue(all(c.verification_id == run.verification_id and c.task_id for c in clars))

        clar_rev = next(c for c in clars if c.thread_id == "revenue_thread")
        clar_exp = next(c for c in clars if c.thread_id == "expenses_thread")
        self.assertEqual(
            get_pending_clarification_ids(self.db, verification_id=run.verification_id, workflow_id="wf_mc"),
            [clar_rev.clarification_id, clar_exp.clarification_id],
        )

        # Answer A (revenue_thread): only revenue_thread resumes; expenses_thread stays paused; NO dossier
        llm.thread_calls.clear()
        run_after_a = rt.resume_with_clarification(
            verification_id=run.verification_id,
            clarification_id=clar_rev.clarification_id,
            owner_response="Revenue explanation.",
            responder_identity="Owner MC",
            llm=llm,
        )
        self.assertEqual(set(llm.thread_calls), {"revenue_thread"})
        self.assertEqual(run_after_a.status, "AWAITING_CLARIFICATION")
        self.assertEqual(run_after_a.pending_clarification_id, clar_exp.clarification_id)
        self.assertFalse(llm.synthesized)
        self.assertEqual(self.db.scalars(select(DossierVersionRecord)).all(), [])

        exp_task = self.db.scalar(select(InvestigationTaskRecord).where(InvestigationTaskRecord.thread_id == "expenses_thread"))
        self.assertEqual(exp_task.status, "AWAITING_CLARIFICATION")

        # Answer B (expenses_thread): only expenses_thread resumes; synthesis & dossier now complete
        llm.thread_calls.clear()
        run_after_b = rt.resume_with_clarification(
            verification_id=run.verification_id,
            clarification_id=clar_exp.clarification_id,
            owner_response="Expense explanation.",
            responder_identity="Owner MC",
            llm=llm,
        )
        self.assertEqual(set(llm.thread_calls), {"expenses_thread"})
        self.assertEqual(run_after_b.status, "COMPLETED")
        self.assertIsNone(run_after_b.pending_clarification_id)
        self.assertTrue(llm.synthesized)
        self.assertEqual(run_after_b.active_dossier_version, "d1")
        self.assertEqual(len(self.db.scalars(select(DossierVersionRecord)).all()), 1)

    def test_02_out_of_order_response_b_before_a(self) -> None:
        llm = _MultiClarLLM()
        rt = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        run = rt.start(workflow_id="wf_mc", llm=llm)
        clars = self.db.scalars(select(ClarificationRequestRecord).order_by(ClarificationRequestRecord.id)).all()
        clar_rev = next(c for c in clars if c.thread_id == "revenue_thread")
        clar_exp = next(c for c in clars if c.thread_id == "expenses_thread")

        # Answer B first (out of order)
        llm.thread_calls.clear()
        r1 = rt.resume_with_clarification(
            verification_id=run.verification_id,
            clarification_id=clar_exp.clarification_id,
            owner_response="Expense first.",
            responder_identity="Owner MC",
            llm=llm,
        )
        self.assertEqual(set(llm.thread_calls), {"expenses_thread"})
        self.assertEqual(r1.status, "AWAITING_CLARIFICATION")
        self.assertEqual(r1.pending_clarification_id, clar_rev.clarification_id)
        rev_task = self.db.scalar(select(InvestigationTaskRecord).where(InvestigationTaskRecord.thread_id == "revenue_thread"))
        self.assertEqual(rev_task.status, "AWAITING_CLARIFICATION")

        # Answer A second
        llm.thread_calls.clear()
        r2 = rt.resume_with_clarification(
            verification_id=run.verification_id,
            clarification_id=clar_rev.clarification_id,
            owner_response="Revenue second.",
            responder_identity="Owner MC",
            llm=llm,
        )
        self.assertEqual(set(llm.thread_calls), {"revenue_thread"})
        self.assertEqual(r2.status, "COMPLETED")
        self.assertIsNone(r2.pending_clarification_id)

    def test_03_duplicate_pending_clarification_deduplicated_atomically(self) -> None:
        llm = _MultiClarLLM(duplicate_clar_in_thread=True)
        rt = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        run = rt.start(workflow_id="wf_mc", llm=llm)
        rev_clars = self.db.scalars(
            select(ClarificationRequestRecord).where(
                ClarificationRequestRecord.verification_id == run.verification_id,
                ClarificationRequestRecord.thread_id == "revenue_thread",
            )
        ).all()
        self.assertEqual(len(rev_clars), 1)

        # Direct duplicate orchestrator call also returns same clarification_id
        orch = VerificationOrchestratorService(self.db)
        dup = orch.submit_verification_clarification(
            verification_id=run.verification_id,
            workflow_id="wf_mc",
            business_id="biz_mc",
            graph_version="v1",
            affected_record_ids=["claim_revenue_thread"],
            question_for_business_owner="Clarify revenue_thread item?",
            why_it_matters="Retry.",
            alternative_documents=[],
            priority="MEDIUM",
            materiality="MEDIUM",
            task_id=rev_clars[0].task_id,
            thread_id="revenue_thread",
        )
        self.assertTrue(dup.get("deduplicated"))
        self.assertEqual(dup["clarification_id"], rev_clars[0].clarification_id)

    def test_04_failed_resume_retry_idempotent_and_rejects_arbitrary_failed(self) -> None:
        llm = _MultiClarLLM(fail_on_synthesis=True)
        rt = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        run = rt.start(workflow_id="wf_mc", llm=llm)
        clars = self.db.scalars(select(ClarificationRequestRecord).order_by(ClarificationRequestRecord.id)).all()
        clar_rev = next(c for c in clars if c.thread_id == "revenue_thread")
        clar_exp = next(c for c in clars if c.thread_id == "expenses_thread")

        # Complete first clarification normally
        rt.resume_with_clarification(
            verification_id=run.verification_id,
            clarification_id=clar_rev.clarification_id,
            owner_response="Rev ok.",
            responder_identity="Owner MC",
            llm=llm,
        )

        # Second clarification fails during synthesis -> run.status == FAILED, owner response already committed
        with self.assertRaises(RuntimeError):
            rt.resume_with_clarification(
                verification_id=run.verification_id,
                clarification_id=clar_exp.clarification_id,
                owner_response="Exp ok.",
                responder_identity="Owner MC",
                llm=llm,
            )
        self.assertEqual(run.status, "FAILED")
        self.assertEqual(
            len(self.db.scalars(select(OwnerResponseRecord).where(OwnerResponseRecord.clarification_id == clar_exp.clarification_id)).all()),
            1,
        )

        # Arbitrary FAILED retry on unanswered or unrelated clarification must be rejected
        with self.assertRaises(OrchestratorHandoffError):
            rt.resume_with_clarification(
                verification_id=run.verification_id,
                clarification_id="clar_nonexistent",
                owner_response="Bad.",
                responder_identity="Owner MC",
                llm=llm,
            )

        # Safe retry on clar_exp succeeds without duplicating OwnerResponseRecord or rerunning completed tasks
        llm.fail_on_synthesis = False
        llm.thread_calls.clear()
        retried = rt.resume_with_clarification(
            verification_id=run.verification_id,
            clarification_id=clar_exp.clarification_id,
            owner_response="Exp ok.",
            responder_identity="Owner MC",
            llm=llm,
        )
        self.assertEqual(retried.status, "COMPLETED")
        self.assertEqual(set(llm.thread_calls), {"expenses_thread"})
        self.assertEqual(
            len(self.db.scalars(select(OwnerResponseRecord).where(OwnerResponseRecord.clarification_id == clar_exp.clarification_id)).all()),
            1,
        )

    def test_05_legacy_clarification_without_task_or_thread_id(self) -> None:
        llm = _MultiClarLLM()
        rt = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        run = rt.start(workflow_id="wf_mc", llm=llm)
        clars = self.db.scalars(select(ClarificationRequestRecord).order_by(ClarificationRequestRecord.id)).all()
        # Simulate legacy row: remove second clar and clear task_id/thread_id on first
        self.db.delete(clars[1])
        clars[0].task_id = None
        clars[0].thread_id = None
        exp_task = self.db.scalar(select(InvestigationTaskRecord).where(InvestigationTaskRecord.thread_id == "expenses_thread"))
        exp_task.status = "COMPLETED_QUALIFIED"
        self.db.commit()

        resumed = rt.resume_with_clarification(
            verification_id=run.verification_id,
            clarification_id=clars[0].clarification_id,
            owner_response="Legacy response.",
            responder_identity="Owner MC",
            llm=llm,
        )
        self.assertEqual(resumed.status, "COMPLETED")
        self.assertEqual(resumed.active_dossier_version, "d1")

    def test_06_evaluation_runner_multi_cycle_loop(self) -> None:
        class _Resp:
            def __init__(self, status_code: int, data: dict):
                self.status_code = status_code
                self._data = data
                self.text = str(data)

            def json(self) -> dict:
                return self._data

        class _MockClient:
            def __init__(self):
                self.resume_calls: list[str] = []

            def post(self, url: str, **kwargs):
                if url == "/api/v1/intake":
                    return _Resp(201, {"status": "ACCEPTED"})
                if url.endswith("/evidence/runs"):
                    return _Resp(201, {"status": "COMPLETED", "graph_version": "v1"})
                if url.endswith("/verification/runs"):
                    return _Resp(201, {"verification_id": "ver_1", "status": "AWAITING_CLARIFICATION", "pending_clarification_id": "clar_1"})
                if "/clarifications/clar_1/resume" in url:
                    self.resume_calls.append("clar_1")
                    return _Resp(200, {"verification_id": "ver_1", "status": "AWAITING_CLARIFICATION", "pending_clarification_id": "clar_2"})
                if "/clarifications/clar_2/resume" in url:
                    self.resume_calls.append("clar_2")
                    return _Resp(200, {"verification_id": "ver_1", "status": "COMPLETED", "pending_clarification_id": None})
                return _Resp(404, {})

            def get(self, url: str, **kwargs):
                if "/evidence/graphs/" in url:
                    return _Resp(200, {"nodes": [], "relationships": []})
                if "/dossier" in url:
                    return _Resp(200, {"dossier_id": "dos_1"})
                if "/audit-trail" in url:
                    return _Resp(200, {"findings": [], "conflicts": []})
                return _Resp(404, {})

        client = _MockClient()
        boundary = AgentExecutionBoundary(client)  # type: ignore[arg-type]
        boundary.load_external_owner_response = lambda sid: {  # type: ignore[method-assign]
            "responses": [
                {"owner_response": "Ans 1", "responder_identity": "Owner"},
                {"owner_response": "Ans 2", "responder_identity": "Owner"},
            ]
        }
        out = boundary.execute_scenario("S04", "test_run")
        self.assertEqual(client.resume_calls, ["clar_1", "clar_2"])
        self.assertEqual(out["verification_status"], "COMPLETED")
        self.assertEqual(out["errors"], [])

    def test_07_api_clarification_listing_and_cross_verification_isolation(self) -> None:
        from fastapi.testclient import TestClient
        from app.api.v1.verification import get_neo4j_client
        from app.db.session import get_db
        from app.main import app

        llm = _MultiClarLLM()
        rt = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        run = rt.start(workflow_id="wf_mc", llm=llm)

        # Seed a clarification belonging to another verification/business
        self.db.add(
            ClarificationRequestRecord(
                clarification_id="clar_other_biz",
                workflow_id="wf_other",
                verification_id="ver_other",
                business_id="biz_other",
                affected_record_ids_json=["x"],
                ambiguity_description="other",
                possible_interpretations_json=[],
                question_for_business_owner="Other?",
                status="PENDING",
                requested_by_agent="verification_agent",
            )
        )
        self.db.commit()

        app.dependency_overrides[get_db] = lambda: self.db
        app.dependency_overrides[get_neo4j_client] = lambda: self.neo4j
        try:
            client = TestClient(app)
            run_resp = client.get(f"/api/v1/verification/runs/{run.verification_id}")
            self.assertEqual(run_resp.status_code, 200)
            body = run_resp.json()
            self.assertEqual(len(body["pending_clarification_ids"]), 2)
            self.assertEqual(body["pending_clarification_id"], body["pending_clarification_ids"][0])

            list_resp = client.get(f"/api/v1/verification/runs/{run.verification_id}/clarifications")
            self.assertEqual(list_resp.status_code, 200)
            listed = list_resp.json()["clarifications"]
            self.assertEqual(len(listed), 2)
            self.assertNotIn("clar_other_biz", [c["clarification_id"] for c in listed])

            not_found = client.get("/api/v1/verification/runs/ver_missing/clarifications")
            self.assertEqual(not_found.status_code, 404)

            cross_resume = client.post(
                f"/api/v1/verification/runs/{run.verification_id}/clarifications/clar_other_biz/resume",
                json={"owner_response": "Try cross", "responder_identity": "Owner"},
            )
            self.assertEqual(cross_resume.status_code, 400)
        finally:
            app.dependency_overrides.clear()

    def test_08_dossier_rollback_after_flush_failure_and_clean_retry(self) -> None:
        from unittest.mock import patch
        from app.services.dossier import DossierGeneratorService

        llm = _MultiClarLLM()
        rt = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        run = rt.start(workflow_id="wf_mc", llm=llm)
        clars = self.db.scalars(select(ClarificationRequestRecord).order_by(ClarificationRequestRecord.id)).all()

        # Resolve first clarification normally
        rt.resume_with_clarification(
            verification_id=run.verification_id,
            clarification_id=clars[0].clarification_id,
            owner_response="Ans 1",
            responder_identity="Owner MC",
            llm=llm,
        )

        # Simulate failure immediately after DossierGeneratorService flushes dossier row
        orig_gen = DossierGeneratorService.generate_and_persist

        def _fail_after_flush(self_svc, **kwargs):
            orig_gen(self_svc, **kwargs)
            raise RuntimeError("Simulated post-dossier flush failure")

        with patch.object(DossierGeneratorService, "generate_and_persist", _fail_after_flush):
            with self.assertRaises(RuntimeError):
                rt.resume_with_clarification(
                    verification_id=run.verification_id,
                    clarification_id=clars[1].clarification_id,
                    owner_response="Ans 2",
                    responder_identity="Owner MC",
                    llm=llm,
                )

        self.assertEqual(run.status, "FAILED")
        self.assertEqual(self.db.scalars(select(DossierVersionRecord)).all(), [])

        # Retry succeeds and persists exactly one dossier d1
        retried = rt.resume_with_clarification(
            verification_id=run.verification_id,
            clarification_id=clars[1].clarification_id,
            owner_response="Ans 2",
            responder_identity="Owner MC",
            llm=llm,
        )
        self.assertEqual(retried.status, "COMPLETED")
        self.assertEqual(retried.active_dossier_version, "d1")
        self.assertEqual(len(self.db.scalars(select(DossierVersionRecord)).all()), 1)
