"""Deterministic regression tests for S06 finding guard and S05 partial clarification resume."""

from datetime import datetime, timezone
from decimal import Decimal
import unittest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from agents.verification.runtime import VerificationAgentRuntime
from app.db.base import Base
from app.db.models import (
    ClarificationRequestRecord,
    DossierVersionRecord,
    GraphVersionRecord,
    IntakePackageRecord,
    InvestigationFindingRecord,
    OwnerResponseRecord,
    VerificationPackageRecord,
)
from app.llm.base import LLMProviderAdapter, LLMResponse, TokenUsage, ToolCallRequest, ToolDefinition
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


class _FakeNeo4jResult:
    def __init__(self, rows=None):
        self._rows = rows or []

    def __iter__(self):
        return iter(self._rows)

    def single(self):
        return self._rows[0] if self._rows else None


class _FakeNeo4jSession:
    def __init__(self, nodes: dict[str, dict]):
        self._nodes = nodes

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def run(self, query: str, **params):
        query = getattr(query, "text", str(query))
        if "node_id: $node_id" in query and "RETURN properties(n) AS props" in query:
            node = self._nodes.get(params.get("node_id", ""))
            return _FakeNeo4jResult([{"props": node}] if node else [])
        if "RETURN collect(DISTINCT" in query:
            return _FakeNeo4jResult([{"rels": []}])
        if "node_id IN $ref_ids" in query:
            ids = [i for i in params.get("ref_ids", []) if i in self._nodes]
            return _FakeNeo4jResult([{"ref_id": i} for i in ids])
        if "relationship_id IN $ref_ids" in query:
            return _FakeNeo4jResult([])
        return _FakeNeo4jResult([])


class _FakeDriver:
    def __init__(self, nodes: dict[str, dict]):
        self._nodes = nodes

    def session(self, database: str = "neo4j"):
        return _FakeNeo4jSession(self._nodes)


class _FakeNeo4jClient:
    database = "neo4j"

    def __init__(self, nodes: dict[str, dict]):
        self.driver = _FakeDriver(nodes)


def _extract(text: str, prefix: str) -> str:
    return text.split(prefix, 1)[1].split("'", 1)[0]


class _S06MisclassifyingLLM(LLMProviderAdapter):
    """Simulates S06 LLM passing OWNER_STATEMENT/QUALIFIED despite OWNER_UNAVAILABLE."""

    def generate_with_tools(
        self,
        *,
        system_instruction: str,
        messages: list[dict],
        tools: list[ToolDefinition],
    ) -> LLMResponse:
        last_user = next(
            (m["content"] for m in reversed(messages) if m.get("role") == "user"),
            "",
        )
        has_tool_response = any(m.get("role") == "tool" for m in messages)

        if "Resolve or classify OPEN cross-investigation conflicts" in last_user:
            return LLMResponse(
                text="No conflicts.",
                tool_calls=[],
                usage=TokenUsage(total_tokens=5),
                provider="gemini",
                model="fake-gemini",
            )
        if "Synthesize final audit" in last_user:
            if not has_tool_response:
                return LLMResponse(
                    text="Synthesize.",
                    tool_calls=[
                        ToolCallRequest(
                            id="tc_int",
                            name="record_owner_interpretation",
                            arguments={
                                "business_id": "biz_s06_t",
                                "graph_version": "v1",
                                "related_claims": ["S06-RCPT-2", "TP-91"],
                                "supporting_transactions": [],
                                "supporting_documents": ["S06-DOC-SUP-1"],
                                "ai_interpretation_text": "S06 test interpretation.",
                                "based_on_observed_records": True,
                                "based_on_owner_statements": True,
                                "independent_corroboration_status": "PARTIAL_CORROBORATION",
                            },
                        ),
                        ToolCallRequest(
                            id="tc_dos",
                            name="generate_verified_evidence_dossier",
                            arguments={"business_id": "biz_s06_t", "graph_version": "v1"},
                        ),
                    ],
                    usage=TokenUsage(total_tokens=10),
                    provider="gemini",
                    model="fake-gemini",
                )
            return LLMResponse(
                text="Done.",
                tool_calls=[],
                usage=TokenUsage(total_tokens=5),
                provider="gemini",
                model="fake-gemini",
            )

        if has_tool_response and "Resume investigation thread" not in last_user:
            return LLMResponse(
                text="Thread complete.",
                tool_calls=[],
                usage=TokenUsage(total_tokens=5),
                provider="gemini",
                model="fake-gemini",
            )

        is_resume = "Resume investigation thread" in last_user
        if is_resume and not has_tool_response:
            clar_id = _extract(last_user, "clarification_id='")
            return LLMResponse(
                text="Fetch owner response.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_get",
                        name="get_owner_response",
                        arguments={"business_id": "biz_s06_t", "clarification_id": clar_id},
                    )
                ],
                usage=TokenUsage(total_tokens=10),
                provider="gemini",
                model="fake-gemini",
            )

        task_id = _extract(last_user, "investigation_task_id='")
        thread_id = _extract(last_user, "thread '")
        if is_resume and has_tool_response:
            # Reproduce S06 defect: LLM passes OWNER_STATEMENT + QUALIFIED even with unrelated T2 ref
            return LLMResponse(
                text="Record finding.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_find_bad",
                        name="record_investigation_finding",
                        arguments={
                            "business_id": "biz_s06_t",
                            "graph_version": "v1",
                            "investigation_task_id": task_id,
                            "claim_references": ["S06-RCPT-2"],
                            "supporting_evidence_references": ["S06-NODE-RCPT-2", "S06-NODE-SUP"],
                            "evidence_strength": "OWNER_STATEMENT",
                            "validity_assessment": "QUALIFIED. Owner cannot recall.",
                            "consistency_assessment": "CONSISTENT. Gap preserved.",
                            "integrity_assessment": "DOCUMENTATION_GAP",
                            "finding_status": "QUALIFIED",
                            "reasoning_summary": "Owner responded OWNER_UNAVAILABLE for S06-RCPT-2.",
                        },
                    ),
                    ToolCallRequest(
                        id="tc_dec_r",
                        name="record_investigation_decision",
                        arguments={
                            "business_id": "biz_s06_t",
                            "graph_version": "v1",
                            "task_id": task_id,
                            "decision_type": "STOP_QUALIFIED",
                            "rationale": "Exhausted.",
                            "resulting_action": "Stop.",
                        },
                    ),
                ],
                usage=TokenUsage(total_tokens=10),
                provider="gemini",
                model="fake-gemini",
            )

        if thread_id == "revenue_thread":
            return LLMResponse(
                text="Clarify.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_clar",
                        name="create_owner_clarification",
                        arguments={
                            "business_id": "biz_s06_t",
                            "graph_version": "v1",
                            "related_claim_and_transaction_ids": ["S06-RCPT-2"],
                            "specific_question": "Who paid INR 3,000 cash entry S06-RCPT-2?",
                            "why_information_matters": "Missing counterparty.",
                        },
                    ),
                    ToolCallRequest(
                        id="tc_dec_req",
                        name="record_investigation_decision",
                        arguments={
                            "business_id": "biz_s06_t",
                            "graph_version": "v1",
                            "task_id": task_id,
                            "decision_type": "REQUEST_OWNER_INPUT",
                            "rationale": "Need customer identity.",
                            "resulting_action": "Pause.",
                        },
                    ),
                ],
                usage=TokenUsage(total_tokens=10),
                provider="gemini",
                model="fake-gemini",
            )

        if thread_id == "expenses_thread":
            return LLMResponse(
                text="Verified supplier.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_sup",
                        name="record_investigation_finding",
                        arguments={
                            "business_id": "biz_s06_t",
                            "graph_version": "v1",
                            "investigation_task_id": task_id,
                            "claim_references": ["TP-91"],
                            "supporting_evidence_references": ["S06-NODE-SUP"],
                            "evidence_strength": "THIRD_PARTY_CORROBORATED",
                            "validity_assessment": "VALID. Supplier statement TP-91.",
                            "consistency_assessment": "CONSISTENT.",
                            "integrity_assessment": "NONE",
                            "finding_status": "VERIFIED",
                            "reasoning_summary": "Supplier TP-91 third-party corroborated.",
                        },
                    ),
                    ToolCallRequest(
                        id="tc_dec_sup",
                        name="record_investigation_decision",
                        arguments={
                            "business_id": "biz_s06_t",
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

        return LLMResponse(
            text="Done.",
            tool_calls=[
                ToolCallRequest(
                    id=f"tc_dec_{thread_id}",
                    name="record_investigation_decision",
                    arguments={
                        "business_id": "biz_s06_t",
                        "graph_version": "v1",
                        "task_id": task_id,
                        "decision_type": "STOP_QUALIFIED",
                        "rationale": "Done.",
                        "resulting_action": "Stop.",
                    },
                )
            ],
            usage=TokenUsage(total_tokens=10),
            provider="gemini",
            model="fake-gemini",
        )


class _S05PartialClarLLM(LLMProviderAdapter):
    """Simulates S05 3-question clarification where owner only answers Question 1."""

    def __init__(self) -> None:
        self.captured_resume_prompts: list[str] = []

    def generate_with_tools(
        self,
        *,
        system_instruction: str,
        messages: list[dict],
        tools: list[ToolDefinition],
    ) -> LLMResponse:
        last_user = next(
            (m["content"] for m in reversed(messages) if m.get("role") == "user"),
            "",
        )
        has_tool_response = any(m.get("role") == "tool" for m in messages)

        if "Resolve or classify OPEN cross-investigation conflicts" in last_user:
            return LLMResponse(
                text="Conflicts reviewed.",
                tool_calls=[],
                usage=TokenUsage(total_tokens=5),
                provider="gemini",
                model="fake-gemini",
            )
        if "Synthesize final audit" in last_user:
            if not has_tool_response:
                return LLMResponse(
                    text="Synthesize.",
                    tool_calls=[
                        ToolCallRequest(
                            id="tc_int",
                            name="record_owner_interpretation",
                            arguments={
                                "business_id": "biz_s05_t",
                                "graph_version": "v1",
                                "related_claims": ["INV-S05-1", "S05-TXN-FAM", "S05-TXN-RELBIZ"],
                                "supporting_transactions": ["S05-TXN-1", "S05-TXN-FAM", "S05-TXN-RELBIZ"],
                                "supporting_documents": ["S05-DOC-BANK-1"],
                                "ai_interpretation_text": "S05 partial answer interpretation.",
                                "based_on_observed_records": True,
                                "based_on_owner_statements": True,
                                "independent_corroboration_status": "PARTIAL_CORROBORATION",
                            },
                        ),
                        ToolCallRequest(
                            id="tc_dos",
                            name="generate_verified_evidence_dossier",
                            arguments={"business_id": "biz_s05_t", "graph_version": "v1"},
                        ),
                    ],
                    usage=TokenUsage(total_tokens=10),
                    provider="gemini",
                    model="fake-gemini",
                )
            return LLMResponse(
                text="Done.",
                tool_calls=[],
                usage=TokenUsage(total_tokens=5),
                provider="gemini",
                model="fake-gemini",
            )

        if has_tool_response and "Resume investigation thread" not in last_user:
            return LLMResponse(
                text="Thread complete.",
                tool_calls=[],
                usage=TokenUsage(total_tokens=5),
                provider="gemini",
                model="fake-gemini",
            )

        is_resume = "Resume investigation thread" in last_user
        if is_resume and not has_tool_response:
            self.captured_resume_prompts.append(last_user)
            clar_id = _extract(last_user, "clarification_id='")
            return LLMResponse(
                text="Fetch owner response.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_get",
                        name="get_owner_response",
                        arguments={"business_id": "biz_s05_t", "clarification_id": clar_id},
                    )
                ],
                usage=TokenUsage(total_tokens=10),
                provider="gemini",
                model="fake-gemini",
            )

        task_id = _extract(last_user, "investigation_task_id='")
        thread_id = _extract(last_user, "thread '")
        if is_resume and has_tool_response:
            return LLMResponse(
                text="Reassess Q1 and leave Q2/Q3 unresolved.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_q1",
                        name="record_investigation_finding",
                        arguments={
                            "business_id": "biz_s05_t",
                            "graph_version": "v1",
                            "investigation_task_id": task_id,
                            "claim_references": ["INV-S05-1", "S05-TXN-1"],
                            "supporting_evidence_references": ["S05-NODE-TXN-1", "S05-NODE-INV-1"],
                            "evidence_strength": "THIRD_PARTY_CORROBORATED",
                            "validity_assessment": "QUALIFIED. Indirect routing corroborated by remittance advice.",
                            "consistency_assessment": "CONSISTENT.",
                            "integrity_assessment": "DOCUMENTATION_GAP",
                            "finding_status": "QUALIFIED",
                            "reasoning_summary": "Q1 reassessed: INR 25,000 from Senthil Natarajan settles INV-S05-1.",
                        },
                    ),
                    ToolCallRequest(
                        id="tc_q23",
                        name="record_investigation_finding",
                        arguments={
                            "business_id": "biz_s05_t",
                            "graph_version": "v1",
                            "investigation_task_id": task_id,
                            "claim_references": ["S05-TXN-FAM", "S05-TXN-RELBIZ"],
                            "supporting_evidence_references": ["S05-NODE-TXN-FAM", "S05-NODE-TXN-RELBIZ"],
                            "evidence_strength": "THIRD_PARTY_CORROBORATED",
                            "validity_assessment": "QUALIFIED. Bank cash movement confirmed; commercial purpose unresolved.",
                            "consistency_assessment": "CONSISTENT.",
                            "integrity_assessment": "DOCUMENTATION_GAP",
                            "finding_status": "UNRESOLVED",
                            "reasoning_summary": "Bank records confirm cash movement for INR 12,000 and INR 6,000, but commercial purpose remains UNRESOLVED after partial owner response.",
                        },
                    ),
                    ToolCallRequest(
                        id="tc_dec_r",
                        name="record_investigation_decision",
                        arguments={
                            "business_id": "biz_s05_t",
                            "graph_version": "v1",
                            "task_id": task_id,
                            "decision_type": "STOP_QUALIFIED",
                            "rationale": "Q1 reassessed; Q2/Q3 preserved as UNRESOLVED without re-asking.",
                            "resulting_action": "Stop.",
                        },
                    ),
                ],
                usage=TokenUsage(total_tokens=10),
                provider="gemini",
                model="fake-gemini",
            )

        if thread_id == "revenue_thread":
            return LLMResponse(
                text="Clarify all three.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_clar",
                        name="create_owner_clarification",
                        arguments={
                            "business_id": "biz_s05_t",
                            "graph_version": "v1",
                            "related_claim_and_transaction_ids": ["S05-INV-1", "S05-TXN-1", "S05-TXN-FAM", "S05-TXN-RELBIZ"],
                            "specific_question": (
                                "1. Confirm INR 25,000 from Senthil Natarajan for INV-S05-1. "
                                "2. Purpose of INR 12,000 from Priya Natarajan. "
                                "3. Purpose of INR 6,000 from Vani Traders."
                            ),
                            "why_information_matters": "Distinguish revenue vs non-operating transfers.",
                        },
                    ),
                    ToolCallRequest(
                        id="tc_dec_req",
                        name="record_investigation_decision",
                        arguments={
                            "business_id": "biz_s05_t",
                            "graph_version": "v1",
                            "task_id": task_id,
                            "decision_type": "REQUEST_OWNER_INPUT",
                            "rationale": "Need commercial purpose.",
                            "resulting_action": "Pause.",
                        },
                    ),
                ],
                usage=TokenUsage(total_tokens=10),
                provider="gemini",
                model="fake-gemini",
            )

        return LLMResponse(
            text="Done.",
            tool_calls=[
                ToolCallRequest(
                    id=f"tc_dec_{thread_id}",
                    name="record_investigation_decision",
                    arguments={
                        "business_id": "biz_s05_t",
                        "graph_version": "v1",
                        "task_id": task_id,
                        "decision_type": "STOP_QUALIFIED",
                        "rationale": "Done.",
                        "resulting_action": "Stop.",
                    },
                )
            ],
            usage=TokenUsage(total_tokens=10),
            provider="gemini",
            model="fake-gemini",
        )


class TestS05S06PolicyGuards(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = self.Session()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_s06_owner_unavailable_finding_guard_and_dossier(self) -> None:
        now = datetime.now(timezone.utc)
        pkg = IntakePackage(
            metadata=PackageMetadata(package_id="pkg_s06_t", workflow_id="wf_s06_t", business_id="biz_s06_t", created_at=now),
            business_profile=BusinessProfile(
                business_id="biz_s06_t", legal_name="Bala Hardware", trade_name="Bala Hardware", owner_name="Balasubramanian K", industry="Retail", reporting_currency="INR"
            ),
            entities=[IntakeEntity(entity_id="S06-SUP", entity_type="Counterparty", name="Trichy Pipes")],
            extracted_documents=[
                ExtractedDocument(
                    document_id="S06-DOC-REG-1", document_type="SALES_REGISTER", source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT, is_authenticated=False, original_source_ref="reg.jpg"
                ),
                ExtractedDocument(
                    document_id="S06-DOC-SUP-1", document_type="SUPPLIER_STATEMENT", source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED, is_authenticated=True, original_source_ref="sup.pdf"
                ),
            ],
            financial_records=[
                ExtractedFinancialRecord(
                    record_id="S06-RCPT-2", record_type="receipt", amount=Decimal("3000.00"), currency="INR", date=None, source_document_id="S06-DOC-REG-1", source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT, description="Cash"
                )
            ],
            claims=["S06-RCPT-2", "TP-91"],
        )
        vp = VerificationPackage(
            workflow_id="wf_s06_t",
            business_id="biz_s06_t",
            graph_version="v1",
            construction_status=ConstructionStatus.COMPLETED,
            source_references=[SourceReference(source_id="S06-DOC-SUP-1", document_id="S06-DOC-SUP-1", source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED)],
            entities_created=["S06-NODE-RCPT-2", "S06-NODE-SUP"],
        )
        self.db.add(IntakePackageRecord(workflow_id="wf_s06_t", package_id="pkg_s06_t", business_id="biz_s06_t", payload_json=pkg.model_dump(mode="json")))
        self.db.add(GraphVersionRecord(business_id="biz_s06_t", graph_version="v1", version_reason="Test"))
        self.db.add(VerificationPackageRecord(workflow_id="wf_s06_t", business_id="biz_s06_t", graph_version="v1", package_json=vp.model_dump(mode="json")))
        self.db.commit()

        neo4j = _FakeNeo4jClient({
            "S06-NODE-RCPT-2": {"node_id": "S06-NODE-RCPT-2", "evidence_classification": "T4", "node_type": "Receipt"},
            "S06-NODE-SUP": {"node_id": "S06-NODE-SUP", "evidence_classification": "T2", "node_type": "Counterparty"},
        })
        rt = VerificationAgentRuntime(db=self.db, neo4j_client=neo4j)
        run = rt.start(workflow_id="wf_s06_t", llm=_S06MisclassifyingLLM())
        self.assertEqual(run.status, "AWAITING_CLARIFICATION")

        literal_resp = "I do not remember which customer paid the INR 3,000 cash entry and I have no other notebook or bill for it."
        resumed = rt.resume_with_clarification(
            verification_id=run.verification_id,
            clarification_id=run.pending_clarification_id,
            owner_response=literal_resp,
            responder_identity="Balasubramanian K",
            disposition=ClarificationStatus.OWNER_UNAVAILABLE,
            llm=_S06MisclassifyingLLM(),
        )
        self.assertEqual(resumed.status, "COMPLETED")

        # Owner response retains OWNER_STATEMENT provenance and literal statement
        oresp = self.db.scalar(select(OwnerResponseRecord))
        self.assertEqual(oresp.disposition, "OWNER_UNAVAILABLE")
        self.assertEqual(oresp.provenance_classification, "OWNER_STATEMENT")
        self.assertEqual(oresp.original_statement, literal_resp)

        # S06-RCPT-2 finding enforced to UNSUPPORTED / UNRESOLVED despite LLM passing OWNER_STATEMENT / QUALIFIED
        rcpt_finding = self.db.scalar(
            select(InvestigationFindingRecord).where(InvestigationFindingRecord.claim_references_csv == "S06-RCPT-2")
        )
        self.assertIsNotNone(rcpt_finding)
        self.assertEqual(rcpt_finding.evidence_strength, "UNSUPPORTED")
        self.assertEqual(rcpt_finding.finding_status, "UNRESOLVED")
        self.assertIn("Independent corroboration: NONE", rcpt_finding.limitations)

        # Separate claim with genuine independent corroboration is NOT downgraded
        sup_finding = self.db.scalar(
            select(InvestigationFindingRecord).where(InvestigationFindingRecord.claim_references_csv == "TP-91")
        )
        self.assertIsNotNone(sup_finding)
        self.assertEqual(sup_finding.evidence_strength, "THIRD_PARTY_CORROBORATED")
        self.assertEqual(sup_finding.finding_status, "VERIFIED")

        # Dossier places S06-RCPT-2 under section 6 (evidence gaps), not section 3 (qualified)
        dossier = self.db.scalar(select(DossierVersionRecord).where(DossierVersionRecord.verification_id == run.verification_id))
        self.assertIn(rcpt_finding.finding_id, dossier.section_6_evidence_gaps_and_limitations)
        self.assertNotIn(rcpt_finding.finding_id, dossier.section_3_qualified_evidence)

    def test_s05_partial_multi_question_clarification_resume(self) -> None:
        now = datetime.now(timezone.utc)
        pkg = IntakePackage(
            metadata=PackageMetadata(package_id="pkg_s05_t", workflow_id="wf_s05_t", business_id="biz_s05_t", created_at=now),
            business_profile=BusinessProfile(
                business_id="biz_s05_t", legal_name="Vani Plastics", trade_name="Vani Plastics", owner_name="Vani Natarajan", industry="Manufacturing", reporting_currency="INR"
            ),
            entities=[],
            extracted_documents=[
                ExtractedDocument(
                    document_id="S05-DOC-BANK-1", document_type="BANK_STATEMENT", source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED, is_authenticated=True, original_source_ref="bank.pdf"
                )
            ],
            financial_records=[
                ExtractedFinancialRecord(
                    record_id="S05-TXN-1", record_type="transaction", amount=Decimal("25000.00"), currency="INR", date="2026-10-07", source_document_id="S05-DOC-BANK-1", source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED, description="NEFT"
                ),
                ExtractedFinancialRecord(
                    record_id="S05-TXN-FAM", record_type="transaction", amount=Decimal("12000.00"), currency="INR", date="2026-10-11", source_document_id="S05-DOC-BANK-1", source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED, description="Family"
                ),
                ExtractedFinancialRecord(
                    record_id="S05-TXN-RELBIZ", record_type="transaction", amount=Decimal("6000.00"), currency="INR", date="2026-10-15", source_document_id="S05-DOC-BANK-1", source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED, description="Related"
                ),
            ],
            claims=["INV-S05-1", "S05-TXN-FAM", "S05-TXN-RELBIZ"],
        )
        vp = VerificationPackage(
            workflow_id="wf_s05_t",
            business_id="biz_s05_t",
            graph_version="v1",
            construction_status=ConstructionStatus.COMPLETED,
            source_references=[SourceReference(source_id="S05-DOC-BANK-1", document_id="S05-DOC-BANK-1", source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED)],
            entities_created=["S05-NODE-TXN-1", "S05-NODE-INV-1", "S05-NODE-TXN-FAM", "S05-NODE-TXN-RELBIZ"],
        )
        self.db.add(IntakePackageRecord(workflow_id="wf_s05_t", package_id="pkg_s05_t", business_id="biz_s05_t", payload_json=pkg.model_dump(mode="json")))
        self.db.add(GraphVersionRecord(business_id="biz_s05_t", graph_version="v1", version_reason="Test"))
        self.db.add(VerificationPackageRecord(workflow_id="wf_s05_t", business_id="biz_s05_t", graph_version="v1", package_json=vp.model_dump(mode="json")))
        self.db.commit()

        neo4j = _FakeNeo4jClient({
            "S05-NODE-TXN-1": {"node_id": "S05-NODE-TXN-1", "evidence_classification": "T2", "node_type": "Transaction"},
            "S05-NODE-INV-1": {"node_id": "S05-NODE-INV-1", "evidence_classification": "T4", "node_type": "Invoice"},
            "S05-NODE-TXN-FAM": {"node_id": "S05-NODE-TXN-FAM", "evidence_classification": "T2", "node_type": "Transaction"},
            "S05-NODE-TXN-RELBIZ": {"node_id": "S05-NODE-TXN-RELBIZ", "evidence_classification": "T2", "node_type": "Transaction"},
        })
        llm = _S05PartialClarLLM()
        rt = VerificationAgentRuntime(db=self.db, neo4j_client=neo4j)
        run = rt.start(workflow_id="wf_s05_t", llm=llm)
        self.assertEqual(run.status, "AWAITING_CLARIFICATION")

        resumed = rt.resume_with_clarification(
            verification_id=run.verification_id,
            clarification_id=run.pending_clarification_id,
            owner_response="Senthil Natarajan collected INR 25,000 from Apex Packaging for INV-S05-1.",
            responder_identity="Vani Natarajan",
            disposition=ClarificationStatus.OWNER_RESPONDED,
            llm=llm,
        )
        self.assertEqual(resumed.status, "COMPLETED")
        self.assertTrue(
            any(
                "do NOT assume OWNER_RESPONDED resolves unanswered items" in p
                and "do NOT infer commercial purpose from counterparty relationship alone" in p
                for p in llm.captured_resume_prompts
            )
        )

        # Q1 reassessed; Q2 & Q3 remain UNRESOLVED with bank-level cash movement refs preserved
        q1 = self.db.scalar(
            select(InvestigationFindingRecord).where(InvestigationFindingRecord.claim_references_csv == "INV-S05-1,S05-TXN-1")
        )
        self.assertIsNotNone(q1)
        self.assertEqual(q1.finding_status, "QUALIFIED")

        q23 = self.db.scalar(
            select(InvestigationFindingRecord).where(InvestigationFindingRecord.claim_references_csv == "S05-TXN-FAM,S05-TXN-RELBIZ")
        )
        self.assertIsNotNone(q23)
        self.assertEqual(q23.finding_status, "UNRESOLVED")
        self.assertIn("S05-NODE-TXN-FAM", q23.supporting_evidence_refs_csv)
        self.assertIn("S05-NODE-TXN-RELBIZ", q23.supporting_evidence_refs_csv)

        # Clarification not repeatedly asked, and dossier explicitly reports unresolved gap
        self.assertEqual(len(self.db.scalars(select(ClarificationRequestRecord)).all()), 1)
        dossier = self.db.scalar(select(DossierVersionRecord).where(DossierVersionRecord.verification_id == run.verification_id))
        self.assertIsNotNone(dossier)
        self.assertIn(q23.finding_id, dossier.section_6_evidence_gaps_and_limitations)
        self.assertNotIn("No unresolved evidence gaps recorded.", dossier.section_6_evidence_gaps_and_limitations)

    def test_s06_owner_unavailable_already_unresolved_still_normalizes_strength_and_preserves_genuine_t2(self) -> None:
        from agents.verification.tools.persistence_tools import (
            RecordInvestigationFindingInput,
            _record_investigation_finding,
        )
        from agents.verification.tools.registry import VerificationToolContext
        from app.db.models import InvestigationTaskRecord, VerificationRunRecord
        from app.graph.read_only import ReadOnlyEvidenceGraphReader
        from app.orchestrator.verification_orchestrator import VerificationOrchestratorService
        from app.services.verification_audit import VerificationAuditService

        run = VerificationRunRecord(
            verification_id="ver_u1", workflow_id="wf_u1", business_id="biz_u1", graph_version="v1", status="INVESTIGATING"
        )
        task = InvestigationTaskRecord(
            task_id="task_u1", verification_id="ver_u1", workflow_id="wf_u1", business_id="biz_u1",
            thread_id="revenue_thread", thread_type="revenue", graph_version="v1", status="RUNNING",
            objective="Test objective", reason="Test reason",
        )
        clar = ClarificationRequestRecord(
            clarification_id="clar_u1", workflow_id="wf_u1", verification_id="ver_u1",
            task_id="task_u1", thread_id="revenue_thread", business_id="biz_u1",
            affected_record_ids_json=["S06-RCPT-2"], ambiguity_description="?", possible_interpretations_json=[],
            question_for_business_owner="Who paid?", required_context="?", status="OWNER_UNAVAILABLE",
            requested_by_agent="verification_agent", graph_version="v1", why_it_matters="?",
        )
        self.db.add_all([run, task, clar])
        self.db.commit()

        neo4j = _FakeNeo4jClient({
            "S06-NODE-RCPT-2": {"node_id": "S06-NODE-RCPT-2", "evidence_classification": "T4", "node_type": "Receipt"},
            "S06-NODE-TXN-GEN": {"node_id": "S06-NODE-TXN-GEN", "evidence_classification": "T2", "node_type": "Transaction"},
        })
        ctx = VerificationToolContext(
            verification_id="ver_u1", workflow_id="wf_u1", business_id="biz_u1", graph_version="v1",
            db=self.db, graph_reader=ReadOnlyEvidenceGraphReader(neo4j),
            audit_service=VerificationAuditService(self.db),
            orchestrator=VerificationOrchestratorService(self.db),
            task_id="task_u1", thread_id="revenue_thread",
        )

        # Case 1: LLM passes OWNER_STATEMENT + UNRESOLVED -> normalized to UNSUPPORTED + UNRESOLVED
        out_unres = _record_investigation_finding(
            ctx,
            RecordInvestigationFindingInput(
                business_id="biz_u1", graph_version="v1", investigation_task_id="task_u1",
                claim_references=["S06-RCPT-2"], supporting_evidence_references=["S06-NODE-RCPT-2"],
                evidence_strength="OWNER_STATEMENT", validity_assessment="QUALIFIED.",
                consistency_assessment="CONSISTENT.", integrity_assessment="DOCUMENTATION_GAP",
                finding_status="UNRESOLVED", reasoning_summary="Owner unavailable.",
            ),
        )
        self.assertEqual(out_unres["evidence_strength"], "UNSUPPORTED")
        self.assertEqual(out_unres["finding_status"], "UNRESOLVED")

        # Case 2: Genuine T2 corroboration for the exact claim is preserved
        clar2 = ClarificationRequestRecord(
            clarification_id="clar_u2", workflow_id="wf_u1", verification_id="ver_u1",
            task_id="task_u1", thread_id="revenue_thread", business_id="biz_u1",
            affected_record_ids_json=["S06-NODE-TXN-GEN"], ambiguity_description="?", possible_interpretations_json=[],
            question_for_business_owner="Who paid gen?", required_context="?", status="OWNER_UNAVAILABLE",
            requested_by_agent="verification_agent", graph_version="v1", why_it_matters="?",
        )
        self.db.add(clar2)
        self.db.commit()
        out_gen = _record_investigation_finding(
            ctx,
            RecordInvestigationFindingInput(
                business_id="biz_u1", graph_version="v1", investigation_task_id="task_u1",
                claim_references=["S06-NODE-TXN-GEN"], supporting_evidence_references=["S06-NODE-TXN-GEN"],
                evidence_strength="THIRD_PARTY_CORROBORATED", validity_assessment="VALID.",
                consistency_assessment="CONSISTENT.", integrity_assessment="NONE",
                finding_status="VERIFIED", reasoning_summary="Genuine T2.",
            ),
        )
        self.assertEqual(out_gen["evidence_strength"], "THIRD_PARTY_CORROBORATED")
        self.assertEqual(out_gen["finding_status"], "VERIFIED")

    def test_cross_thread_duplicate_clarification_blocked_and_distinct_allowed(self) -> None:
        from app.db.models import VerificationRunRecord
        from app.orchestrator.verification_orchestrator import VerificationOrchestratorService

        run = VerificationRunRecord(
            verification_id="ver_dedup", workflow_id="wf_dedup", business_id="biz_dedup", graph_version="v1", status="INVESTIGATING"
        )
        self.db.add(run)
        self.db.commit()
        orch = VerificationOrchestratorService(self.db)

        # Thread 1 asks about S06-RCPT-1 and S06-RCPT-2
        r1 = orch.submit_verification_clarification(
            verification_id="ver_dedup", workflow_id="wf_dedup", business_id="biz_dedup", graph_version="v1",
            affected_record_ids=["S06-RCPT-1", "S06-RCPT-2"],
            question_for_business_owner="Who paid S06-RCPT-2?", why_it_matters="Missing counterparty.",
            alternative_documents=[], priority="HIGH", materiality="HIGH",
            task_id="task_rev", thread_id="revenue_thread",
        )
        self.assertEqual(r1["status"], "PENDING")

        # Thread 2 (orders_thread) asks about overlapping S06-RCPT-2 -> deduplicated to r1, no second row, no dossier while pending
        r2 = orch.submit_verification_clarification(
            verification_id="ver_dedup", workflow_id="wf_dedup", business_id="biz_dedup", graph_version="v1",
            affected_record_ids=["S06-RCPT-2"],
            question_for_business_owner="Provide customer/order for INR 3,000 cash receipt S06-RCPT-2?",
            why_it_matters="Order linkage.", alternative_documents=[], priority="HIGH", materiality="HIGH",
            task_id="task_ord", thread_id="orders_thread",
        )
        self.assertTrue(r2.get("deduplicated"))
        self.assertEqual(r2["clarification_id"], r1["clarification_id"])
        self.assertEqual(len(self.db.scalars(select(ClarificationRequestRecord).where(ClarificationRequestRecord.verification_id == "ver_dedup")).all()), 1)
        self.assertIsNone(self.db.scalar(select(DossierVersionRecord).where(DossierVersionRecord.verification_id == "ver_dedup")))

        # Distinct claim S06-RCPT-3 still creates an independent concurrent clarification
        r3 = orch.submit_verification_clarification(
            verification_id="ver_dedup", workflow_id="wf_dedup", business_id="biz_dedup", graph_version="v1",
            affected_record_ids=["S06-RCPT-3"],
            question_for_business_owner="Who paid S06-RCPT-3?", why_it_matters="Separate receipt.",
            alternative_documents=[], priority="MEDIUM", materiality="MEDIUM",
            task_id="task_cp", thread_id="counterparties_thread",
        )
        self.assertFalse(r3.get("deduplicated", False))
        self.assertNotEqual(r3["clarification_id"], r1["clarification_id"])
        self.assertEqual(len(self.db.scalars(select(ClarificationRequestRecord).where(ClarificationRequestRecord.verification_id == "ver_dedup")).all()), 2)

        # Once r1 receives OWNER_UNAVAILABLE, re-asking S06-RCPT-2 on same graph_version is blocked (already_answered=True)
        orch.supply_owner_clarification_response(
            clarification_id=r1["clarification_id"], business_id="biz_dedup",
            owner_response="Do not remember.", responder_identity="Owner",
            disposition=ClarificationStatus.OWNER_UNAVAILABLE, verification_id="ver_dedup",
        )
        r4 = orch.submit_verification_clarification(
            verification_id="ver_dedup", workflow_id="wf_dedup", business_id="biz_dedup", graph_version="v1",
            affected_record_ids=["S06-RCPT-2"],
            question_for_business_owner="Ask again about S06-RCPT-2?", why_it_matters="Retry.",
            alternative_documents=[], priority="HIGH", materiality="HIGH",
            task_id="task_ord", thread_id="orders_thread",
        )
        self.assertTrue(r4.get("already_answered"))
        self.assertEqual(r4["status"], "OWNER_UNAVAILABLE")
        self.assertEqual(len(self.db.scalars(select(ClarificationRequestRecord).where(ClarificationRequestRecord.verification_id == "ver_dedup")).all()), 2)

    def test_mixed_provenance_bank_plus_owner_deduction_qualified_and_full_t2_verified(self) -> None:
        from agents.verification.tools.persistence_tools import (
            RecordInvestigationFindingInput,
            _record_investigation_finding,
        )
        from agents.verification.tools.registry import VerificationToolContext
        from app.db.models import InvestigationTaskRecord, VerificationRunRecord
        from app.graph.read_only import ReadOnlyEvidenceGraphReader
        from app.orchestrator.verification_orchestrator import VerificationOrchestratorService
        from app.services.dossier import DossierGeneratorService
        from app.services.verification_audit import VerificationAuditService

        run = VerificationRunRecord(
            verification_id="ver_mix", workflow_id="wf_mix", business_id="biz_mix", graph_version="v1", status="INVESTIGATING"
        )
        task = InvestigationTaskRecord(
            task_id="task_mix", verification_id="ver_mix", workflow_id="wf_mix", business_id="biz_mix",
            thread_id="revenue_thread", thread_type="revenue", graph_version="v1", status="RUNNING",
            objective="Reconcile.", reason="Variance.",
        )
        self.db.add_all([run, task])
        self.db.commit()

        orch = VerificationOrchestratorService(self.db)
        clar_res = orch.submit_verification_clarification(
            verification_id="ver_mix", workflow_id="wf_mix", business_id="biz_mix", graph_version="v1",
            affected_record_ids=["TXN-C2"],
            question_for_business_owner="Explain INR 2,500 variance between INV-2 (22,000) and TXN-C2 (19,500).",
            why_it_matters="Variance.", alternative_documents=[], priority="HIGH", materiality="HIGH",
            task_id="task_mix", thread_id="revenue_thread",
        )
        orch.supply_owner_clarification_response(
            clarification_id=clar_res["clarification_id"], business_id="biz_mix",
            owner_response="Customer deducted INR 2,500 for minor transit damage on INV-2.",
            responder_identity="Owner Mix", disposition=ClarificationStatus.OWNER_RESPONDED, verification_id="ver_mix",
        )
        self.db.commit()

        neo4j = _FakeNeo4jClient({
            "NODE-TXN-C2": {"node_id": "NODE-TXN-C2", "evidence_classification": "T2", "node_type": "Transaction"},
            "NODE-INV-2": {"node_id": "NODE-INV-2", "evidence_classification": "T4", "node_type": "Invoice"},
            "NODE-TXN-1": {"node_id": "NODE-TXN-1", "evidence_classification": "T2", "node_type": "Transaction"},
            "NODE-DOC-REM": {"node_id": "NODE-DOC-REM", "evidence_classification": "T2", "node_type": "Document", "document_type": "remittance_advice"},
            "NODE-INV-1": {"node_id": "NODE-INV-1", "evidence_classification": "T4", "node_type": "Invoice"},
        })
        ctx = VerificationToolContext(
            verification_id="ver_mix", workflow_id="wf_mix", business_id="biz_mix", graph_version="v1",
            db=self.db, graph_reader=ReadOnlyEvidenceGraphReader(neo4j),
            audit_service=VerificationAuditService(self.db), orchestrator=orch,
            task_id="task_mix", thread_id="revenue_thread",
        )

        # 1. Mixed T2 bank + T4 owner-only deduction cannot persist as VERIFIED / INDEPENDENTLY_CONFIRMED
        mixed_out = _record_investigation_finding(
            ctx,
            RecordInvestigationFindingInput(
                business_id="biz_mix", graph_version="v1", investigation_task_id="task_mix",
                claim_references=["TXN-C2", "INV-2"], supporting_evidence_references=["NODE-TXN-C2", "NODE-INV-2"],
                evidence_strength="INDEPENDENTLY_CONFIRMED",
                validity_assessment="VALID.",
                consistency_assessment="CONSISTENT.",
                integrity_assessment="NONE",
                finding_status="VERIFIED",
                reasoning_summary="Bank confirms 19,500; owner clarified 2,500 transit damage deduction.",
                limitations="Transit damage deduction of INR 2,500 is supported by owner statement (T4).",
            ),
        )
        self.assertEqual(mixed_out["evidence_strength"], "OWNER_STATEMENT")
        self.assertEqual(mixed_out["finding_status"], "QUALIFIED")
        self.assertEqual(mixed_out["integrity_assessment"], "DOCUMENTATION_GAP")
        self.assertIn("NODE-TXN-C2", mixed_out["supporting_evidence_refs_csv"])

        # 2. Fully independently corroborated reconciliation (T2 bank + T2 remittance advice) remains VERIFIED
        full_out = _record_investigation_finding(
            ctx,
            RecordInvestigationFindingInput(
                business_id="biz_mix", graph_version="v1", investigation_task_id="task_mix",
                claim_references=["TXN-1", "INV-1"], supporting_evidence_references=["NODE-TXN-1", "NODE-DOC-REM", "NODE-INV-1"],
                evidence_strength="THIRD_PARTY_CORROBORATED",
                validity_assessment="VALID.",
                consistency_assessment="CONSISTENT.",
                integrity_assessment="NONE",
                finding_status="VERIFIED",
                reasoning_summary="Full settlement confirmed by bank statement and remittance advice.",
                limitations="None.",
            ),
        )
        self.assertEqual(full_out["evidence_strength"], "THIRD_PARTY_CORROBORATED")
        self.assertEqual(full_out["finding_status"], "VERIFIED")
        self.assertEqual(full_out["integrity_assessment"], "NONE")

        # 3. OwnerResponseRecord remains OWNER_STATEMENT
        oresp = self.db.scalar(select(OwnerResponseRecord).where(OwnerResponseRecord.clarification_id == clar_res["clarification_id"]))
        self.assertEqual(oresp.provenance_classification, "OWNER_STATEMENT")

        # 4. Dossier separates verified full-T2 finding (Sec 2) from mixed-provenance finding (Sec 3 & Sec 5)
        dossier = DossierGeneratorService(self.db).generate_and_persist(
            verification_id="ver_mix", graph_version="v1", intake=None,
        )
        self.assertIn(full_out["finding_id"], dossier.section_2_verified_evidence)
        self.assertNotIn(mixed_out["finding_id"], dossier.section_2_verified_evidence)
        self.assertIn(mixed_out["finding_id"], dossier.section_3_qualified_evidence)
        self.assertIn("without independent third-party corroboration", dossier.section_3_qualified_evidence)
        self.assertIn(mixed_out["finding_id"], dossier.section_5_discrepancies_and_integrity)
