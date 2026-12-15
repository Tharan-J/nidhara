"""Integration tests for Verification Agent <-> Evidence Agent cross-examination & reassessment."""

from datetime import datetime, timezone
from decimal import Decimal
import unittest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from agents.verification.runtime import VerificationAgentRuntime
from app.db.base import Base
from app.db.models import (
    AgentMessageRecord,
    AuditEventRecord,
    DossierVersionRecord,
    EvidenceRunRecord,
    FindingHistoryRecord,
    GraphVersionRecord,
    IntakePackageRecord,
    InvestigationFindingRecord,
    OwnerResponseRecord,
    VerificationPackageRecord,
)
from app.llm.base import LLMProviderAdapter, LLMResponse, TokenUsage, ToolCallRequest, ToolDefinition
from app.orchestrator.verification_orchestrator import VerificationOrchestratorService
from app.schemas.evidence import (
    ConstructionStatus,
    SourceOriginType,
    SourceReference,
    VerificationPackage,
)
from app.schemas.intake import (
    BusinessProfile,
    ExtractedDocument,
    ExtractedFinancialRecord,
    IntakeEntity,
    IntakePackage,
    PackageMetadata,
)
from app.schemas.verification import ClarificationStatus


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
        if "count(n)" in query:
            return _FakeNeo4jResult([{"node_type": "Transaction", "cnt": 1}])
        if "count(r)" in query:
            return _FakeNeo4jResult([])
        if "RETURN n.node_id AS node_id" in query:
            return _FakeNeo4jResult(
                [{"node_id": params.get("node_id", "gv_v2"), "node_type": "GraphVersion"}]
            )
        return _FakeNeo4jResult([])


class _FakeNeo4jDriver:
    def session(self, database="neo4j"):
        return _FakeNeo4jSession()


class _FakeNeo4jClient:
    def __init__(self):
        self.driver = _FakeNeo4jDriver()
        self.database = "neo4j"


class _VerificationTestLLM(LLMProviderAdapter):
    """Drives Verification Agent to challenge Evidence Agent on v1, then accept v2."""

    def __init__(self):
        self.challenged = False

    def generate_with_tools(
        self,
        *,
        system_instruction: str,
        messages: list[dict],
        tools: list[ToolDefinition],
    ) -> LLMResponse:
        last_user = messages[-1]["content"] if messages[-1]["role"] == "user" else ""
        if "Synthesize final audit" in last_user:
            return LLMResponse(
                text="Synthesizing.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_dos",
                        name="generate_verified_evidence_dossier",
                        arguments={"business_id": "biz_ce", "graph_version": "v2"},
                    )
                ],
                usage=TokenUsage(prompt_tokens=5, completion_tokens=5, total_tokens=10),
                model="gemini-3.5-flash-lite",
                provider="gemini",
            )

        if messages[-1]["role"] == "user":
            task_id = ""
            for tok in last_user.split():
                if tok.startswith("investigation_task_id='"):
                    task_id = tok.split("'")[1]
                    break

            if "revenue_thread" in last_user and "graph_version='v1'" in last_user and not self.challenged:
                self.challenged = True
                return LLMResponse(
                    text="Challenging Evidence Agent.",
                    tool_calls=[
                        ToolCallRequest(
                            id="tc_q",
                            name="request_evidence_reassessment",
                            arguments={
                                "business_id": "biz_ce",
                                "graph_version": "v1",
                                "reassessment_type": "correct_unsupported_relationship",
                                "target_ids": ["txn_1"],
                                "investigation_question": "Why is txn_1 classified as revenue without an invoice?",
                                "reason_for_reassessment": "Missing invoice reference.",
                                "required_supporting_evidence": "Source document or corrected graph version.",
                            },
                        )
                    ],
                    usage=TokenUsage(prompt_tokens=5, completion_tokens=5, total_tokens=10),
                    model="gemini-3.5-flash-lite",
                    provider="gemini",
                )

            gv = "v2" if "graph_version='v2'" in last_user else "v1"
            return LLMResponse(
                text="Recording finding.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_f",
                        name="record_investigation_finding",
                        arguments={
                            "business_id": "biz_ce",
                            "graph_version": gv,
                            "investigation_task_id": task_id,
                            "claim_references": ["claim_1"],
                            "supporting_evidence_references": ["txn_1"],
                            "evidence_strength": "INTERNALLY_CORROBORATED",
                            "validity_assessment": "VALID",
                            "consistency_assessment": "CONSISTENT",
                            "integrity_assessment": "NONE",
                            "finding_status": "VERIFIED",
                            "reasoning_summary": f"Verified on {gv}.",
                            "limitations": "None.",
                        },
                    )
                ],
                usage=TokenUsage(prompt_tokens=5, completion_tokens=5, total_tokens=10),
                model="gemini-3.5-flash-lite",
                provider="gemini",
            )

        return LLMResponse(
            text="Done.",
            tool_calls=[],
            usage=TokenUsage(prompt_tokens=2, completion_tokens=2, total_tokens=4),
            model="gemini-3.5-flash-lite",
            provider="gemini",
        )


class _EvidenceReassessLLM(LLMProviderAdapter):
    """Drives Evidence Agent to create v2 and submit structured cross-exam response."""

    def generate_with_tools(
        self,
        *,
        system_instruction: str,
        messages: list[dict],
        tools: list[ToolDefinition],
    ) -> LLMResponse:
        last = messages[-1]
        if last["role"] == "user":
            msg_id = ""
            for line in last["content"].splitlines():
                if line.startswith("- message_id:"):
                    msg_id = line.split("'")[1]
                    break
            return LLMResponse(
                text="Creating v2 and submitting cross-exam response.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_gv",
                        name="create_graph_version",
                        arguments={
                            "business_id": "biz_ce",
                            "parent_graph_version": "v1",
                            "version_reason": "Reassessed txn_1 after Verification Agent challenge.",
                        },
                    ),
                    ToolCallRequest(
                        id="tc_ce",
                        name="submit_cross_examination_response",
                        arguments={
                            "message_id": msg_id,
                            "business_id": "biz_ce",
                            "workflow_id": "wf_ce",
                            "original_graph_version": "v1",
                            "relevant_source_ids": ["bank_1"],
                            "relevant_graph_ids": ["txn_1"],
                            "findings": "Verified bank_1 supports txn_1; created v2.",
                            "limitations": "Invoice missing.",
                            "assumptions": "Bank API record.",
                            "recommended_corrections": "Created v2.",
                            "reassessment_outcome": "GRAPH_CORRECTED_NEW_VERSION",
                            "new_graph_version": "v2",
                        },
                    ),
                ],
                usage=TokenUsage(prompt_tokens=5, completion_tokens=5, total_tokens=10),
                model="gemini-3.5-flash-lite",
                provider="gemini",
            )
        return LLMResponse(
            text="Complete.",
            tool_calls=[],
            usage=TokenUsage(prompt_tokens=2, completion_tokens=2, total_tokens=4),
            model="gemini-3.5-flash-lite",
            provider="gemini",
        )


class _FailingEvidenceLLM(LLMProviderAdapter):
    def generate_with_tools(self, *, system_instruction, messages, tools) -> LLMResponse:
        raise RuntimeError("Simulated Gemini timeout")


class TestCrossExaminationFlow(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:", future=True)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.Session()
        self.neo4j = _FakeNeo4jClient()

        now = datetime.now(timezone.utc)
        intake = IntakePackage(
            metadata=PackageMetadata(
                workflow_id="wf_ce",
                package_id="pkg_ce",
                business_id="biz_ce",
                created_at=now,
            ),
            business_profile=BusinessProfile(
                business_id="biz_ce",
                trade_name="CE Traders",
                owner_name="Owner",
            ),
            extracted_documents=[
                ExtractedDocument(
                    document_id="doc_bank",
                    document_type="bank_statement",
                    source_origin=SourceOriginType.BANK_API,
                    is_authenticated=True,
                    original_source_ref="bank_1",
                )
            ],
            financial_records=[
                ExtractedFinancialRecord(
                    record_id="txn_1",
                    record_type="transaction",
                    direction="credit",
                    amount=Decimal("5000.00"),
                    transaction_date=now,
                    document_id="doc_bank",
                    source_origin=SourceOriginType.BANK_API,
                    is_authenticated=True,
                    source_references=[
                        SourceReference(
                            source_id="bank_1",
                            record_id="txn_1",
                            source_origin=SourceOriginType.BANK_API,
                            is_authenticated=True,
                        )
                    ],
                )
            ],
            entities=[
                IntakeEntity(entity_id="ent_1", entity_type="Business", name="CE Traders")
            ],
        )
        self.db.add(
            IntakePackageRecord(
                workflow_id="wf_ce",
                package_id="pkg_ce",
                business_id="biz_ce",
                payload_json=intake.model_dump(mode="json"),
            )
        )
        self.db.add(
            EvidenceRunRecord(
                workflow_id="wf_ce",
                business_id="biz_ce",
                status="COMPLETED",
                current_graph_version="v1",
                iterations=1,
                tool_calls_count=1,
                messages_json=[],
            )
        )
        self.db.add(
            GraphVersionRecord(
                business_id="biz_ce",
                graph_version="v1",
                parent_graph_version=None,
                version_reason="Initial v1",
                submitted_for_verification=True,
            )
        )
        vp = VerificationPackage(
            business_id="biz_ce",
            workflow_id="wf_ce",
            graph_version="v1",
            construction_status=ConstructionStatus.COMPLETED,
            entities_created=["ent_1"],
            transactions_processed=["txn_1"],
        )
        self.db.add(
            VerificationPackageRecord(
                workflow_id="wf_ce",
                business_id="biz_ce",
                graph_version="v1",
                package_json=vp.model_dump(mode="json"),
            )
        )
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def test_cross_examination_creates_v2_and_resumes_verification(self):
        runtime = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        run = runtime.start(
            workflow_id="wf_ce",
            llm=_VerificationTestLLM(),
            evidence_llm=_EvidenceReassessLLM(),
        )

        self.assertEqual(run.status, "COMPLETED")
        self.assertEqual(run.graph_version, "v2")

        gvs = self.db.scalars(
            select(GraphVersionRecord).where(GraphVersionRecord.business_id == "biz_ce")
        ).all()
        self.assertEqual([g.graph_version for g in gvs], ["v1", "v2"])
        self.assertTrue(gvs[0].submitted_for_verification)

        msgs = self.db.scalars(select(AgentMessageRecord)).all()
        self.assertEqual(len(msgs), 1)
        self.assertEqual(msgs[0].status, "RESPONDED")
        self.assertEqual(msgs[0].resulting_graph_version, "v2")

        dossiers = self.db.scalars(select(DossierVersionRecord)).all()
        self.assertEqual(len(dossiers), 1)
        self.assertEqual(dossiers[0].graph_version, "v2")

    def test_deduplication_and_dispatch_failure_pause(self):
        orch = VerificationOrchestratorService(self.db)
        # Seed a run
        runtime = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        run = runtime.start(
            workflow_id="wf_ce",
            llm=_VerificationTestLLM(),
            evidence_llm=_FailingEvidenceLLM(),
        )
        self.assertEqual(run.status, "AWAITING_EVIDENCE_RESPONSE")

        msgs = self.db.scalars(select(AgentMessageRecord)).all()
        self.assertEqual(len(msgs), 1)
        self.assertEqual(msgs[0].status, "FAILED")
        self.assertEqual(msgs[0].reassessment_outcome, "DISPATCH_FAILED")

        # No dossier synthesized while awaiting evidence response
        dossiers = self.db.scalars(select(DossierVersionRecord)).all()
        self.assertEqual(len(dossiers), 0)

        # Deduplication test
        r1 = orch.submit_evidence_question(
            verification_id=run.verification_id,
            workflow_id="wf_ce",
            business_id="biz_ce",
            graph_version="v1",
            target_ids=["txn_1"],
            question_text="Same Q?",
            reason_text="R",
            required_evidence_text="E",
        )
        r2 = orch.submit_evidence_question(
            verification_id=run.verification_id,
            workflow_id="wf_ce",
            business_id="biz_ce",
            graph_version="v1",
            target_ids=["txn_1"],
            question_text="Same Q?",
            reason_text="R",
            required_evidence_text="E",
        )
        self.assertEqual(r1["message_id"], r2["message_id"])
        self.assertTrue(r2.get("deduplicated"))


if __name__ == "__main__":
    unittest.main()
