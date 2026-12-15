"""Regression tests for Bravest system prompt structure, token optimization, and OWNER_UNAVAILABLE provenance."""

from datetime import datetime, timezone
from decimal import Decimal
import unittest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from agents.verification.prompts.system_prompt import SYSTEM_PROMPT_VERSION, VERIFICATION_AGENT_SYSTEM_PROMPT
from agents.verification.prompts.tool_guide import TOOL_GUIDE_VERSION, VERIFICATION_AGENT_TOOL_GUIDE
from agents.verification.runtime import VerificationAgentRuntime
from agents.verification.tools import build_verification_tool_registry
from agents.verification.tools.intake_comm_tools import GetOwnerResponseInput, _get_owner_response
from agents.verification.tools.registry import VerificationToolContext
from app.db.base import Base
from app.db.models import (
    ClarificationRequestRecord,
    GraphVersionRecord,
    IntakePackageRecord,
    InvestigationFindingRecord,
    OwnerResponseRecord,
    VerificationPackageRecord,
)
from app.graph.read_only import ReadOnlyEvidenceGraphReader
from app.llm.base import LLMProviderAdapter, LLMResponse, TokenUsage, ToolCallRequest, ToolDefinition
from app.orchestrator.verification_orchestrator import OrchestratorHandoffError, VerificationOrchestratorService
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
from app.services.verification_audit import VerificationAuditService, VerificationWorkflowError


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


class _InspectingLLM(LLMProviderAdapter):
    """Captures actual system_instruction and resume user prompts passed to the model."""

    def __init__(self) -> None:
        self.captured_system_instructions: list[str] = []
        self.captured_resume_prompts: list[str] = []

    def generate_with_tools(
        self,
        *,
        system_instruction: str,
        messages: list[dict],
        tools: list[ToolDefinition],
    ) -> LLMResponse:
        self.captured_system_instructions.append(system_instruction)
        last_user = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                last_user = m.get("content", "")
                break

        if "Synthesize final audit" in last_user:
            return LLMResponse(
                text="Synthesizing.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_interp",
                        name="record_owner_interpretation",
                        arguments={
                            "business_id": "biz_pr",
                            "graph_version": "v1",
                            "related_claims": ["claim_1"],
                            "supporting_transactions": ["txn_1"],
                            "supporting_documents": ["doc_1"],
                            "ai_interpretation_text": "Preserved unavailable gap.",
                            "based_on_observed_records": True,
                            "based_on_owner_statements": False,
                            "independent_corroboration_status": "UNSUPPORTED",
                        },
                    ),
                    ToolCallRequest(
                        id="tc_dos",
                        name="generate_verified_evidence_dossier",
                        arguments={"business_id": "biz_pr", "graph_version": "v1"},
                    ),
                ],
                usage=TokenUsage(total_tokens=10),
                provider="gemini",
                model="fake-gemini",
            )

        if "Resolve or classify OPEN cross-investigation conflicts" in last_user:
            return LLMResponse(
                text="Resolving conflict.",
                tool_calls=[],
                usage=TokenUsage(total_tokens=10),
                provider="gemini",
                model="fake-gemini",
            )

        is_resume = last_user.startswith("Resume investigation thread")
        has_tool_response = any(m.get("role") == "tool" for m in messages)
        if is_resume and not has_tool_response:
            self.captured_resume_prompts.append(last_user)
            clar_id = last_user.split("clarification_id='", 1)[1].split("'", 1)[0]
            return LLMResponse(
                text="Fetching response.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_get",
                        name="get_owner_response",
                        arguments={"business_id": "biz_pr", "clarification_id": clar_id},
                    )
                ],
                usage=TokenUsage(total_tokens=10),
                provider="gemini",
                model="fake-gemini",
            )

        task_id = last_user.split("investigation_task_id='", 1)[1].split("'", 1)[0]
        thread_id = last_user.split("thread '", 1)[1].split("'", 1)[0]
        if is_resume and has_tool_response:
            return LLMResponse(
                text="Recording unsupported gap.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_find_u",
                        name="record_investigation_finding",
                        arguments={
                            "business_id": "biz_pr",
                            "graph_version": "v1",
                            "investigation_task_id": task_id,
                            "claim_references": ["claim_1"],
                            "supporting_evidence_references": ["doc_1"],
                            "evidence_strength": "UNSUPPORTED",
                            "validity_assessment": "QUALIFIED. Owner unavailable; gap preserved.",
                            "consistency_assessment": "CONSISTENT. Observable gap.",
                            "integrity_assessment": "NONE",
                            "finding_status": "UNRESOLVED",
                            "reasoning_summary": "Owner unavailable; remains UNSUPPORTED.",
                        },
                    ),
                    ToolCallRequest(
                        id="tc_dec_u",
                        name="record_investigation_decision",
                        arguments={
                            "business_id": "biz_pr",
                            "graph_version": "v1",
                            "task_id": task_id,
                            "decision_type": "STOP_QUALIFIED",
                            "rationale": "Exhausted clarification.",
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
                            "business_id": "biz_pr",
                            "graph_version": "v1",
                            "related_claim_and_transaction_ids": ["claim_1"],
                            "specific_question": "Who paid this?",
                            "why_information_matters": "Material.",
                        },
                    ),
                    ToolCallRequest(
                        id="tc_dec_c",
                        name="record_investigation_decision",
                        arguments={
                            "business_id": "biz_pr",
                            "graph_version": "v1",
                            "task_id": task_id,
                            "decision_type": "REQUEST_OWNER_INPUT",
                            "rationale": "Clarify.",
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
                    id=f"tc_f_{thread_id}",
                    name="record_investigation_finding",
                    arguments={
                        "business_id": "biz_pr",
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
                    id=f"tc_d_{thread_id}",
                    name="record_investigation_decision",
                    arguments={
                        "business_id": "biz_pr",
                        "graph_version": "v1",
                        "task_id": task_id,
                        "decision_type": "STOP_QUALIFIED",
                        "rationale": "Done.",
                        "resulting_action": "Stop.",
                    },
                ),
            ],
            usage=TokenUsage(total_tokens=10),
            provider="gemini",
            model="fake-gemini",
        )


class TestPromptAndPolicyRules(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = self.Session()
        self.neo4j = _FakeNeo4jClient()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_prompt_contains_all_11_sections_and_required_reasoning_principles(self) -> None:
        for heading in (
            "## 1. ROLE, IDENTITY AND RESPONSIBILITIES",
            "## 2. INDEPENDENCE AND BOUNDARIES",
            "## 3. EVIDENCE HIERARCHY AND PROVENANCE",
            "## 4. CORROBORATION AND EVIDENCE SUFFICIENCY",
            "## 5. FINANCIAL AND COMMERCIAL INTERPRETATION",
            "## 6. CONTRADICTION AND CONFLICT ANALYSIS",
            "## 7. MATERIALITY AND INVESTIGATION DECISIONS",
            "## 8. OWNER CLARIFICATION DECISIONS",
            "## 9. ESCALATION CONDITIONS",
            "## 10. INVESTIGATION COMPLETION CRITERIA",
            "## 11. DOSSIER AND OUTPUT REQUIREMENTS",
        ):
            self.assertIn(heading, VERIFICATION_AGENT_SYSTEM_PROMPT)

        # Required domain principles (no scenario IDs or ground truth)
        for phrase in (
            "commercial purpose",
            "invoice is not independently authenticated merely because it exists",
            "cannot** independently corroborate",
            "order reference alone does not establish invoice-level settlement",
            "invoice revision",
            "capital contributions",
            "related-party transfers",
            "Partial invoice settlements",
            "duplicate or uncertain bank statement entries",
            "OWNER_UNAVAILABLE",
            "UNSUPPORTED",
            "ESCALATE_REVIEW",
        ):
            self.assertIn(phrase, VERIFICATION_AGENT_SYSTEM_PROMPT)

        # No scenario ID leakage
        for sid in ("S01", "S02", "S04", "S05", "S06", "S07", "S09", "S12"):
            self.assertNotIn(sid, VERIFICATION_AGENT_SYSTEM_PROMPT)
            self.assertNotIn(sid, VERIFICATION_AGENT_TOOL_GUIDE)

    def test_prompt_token_efficiency_improved_over_baseline(self) -> None:
        combined = (
            f"[Nidhara Verification Agent System Prompt v{SYSTEM_PROMPT_VERSION} | "
            f"Tool Guide v{TOOL_GUIDE_VERSION}]\n\n"
            f"{VERIFICATION_AGENT_SYSTEM_PROMPT}\n\n"
            f"{VERIFICATION_AGENT_TOOL_GUIDE}"
        )
        # Baseline combined length was 10,302 chars (~2,576 est tokens)
        self.assertLess(len(combined), 10302)
        self.assertLess(len(VERIFICATION_AGENT_TOOL_GUIDE), 2832)

    def test_owner_unavailable_preserves_t4_provenance_and_unsupported_claim(self) -> None:
        now = datetime.now(timezone.utc)
        pkg = IntakePackage(
            metadata=PackageMetadata(package_id="pkg_pr", workflow_id="wf_pr", business_id="biz_pr", created_at=now),
            business_profile=BusinessProfile(
                business_id="biz_pr", legal_name="PR Traders", trade_name="PR Traders", owner_name="Owner PR", industry="Retail", reporting_currency="INR"
            ),
            entities=[IntakeEntity(entity_id="c1", entity_type="Counterparty", name="Buyer")],
            extracted_documents=[
                ExtractedDocument(
                    document_id="doc_1", document_type="BANK_STATEMENT", source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED, is_authenticated=True, original_source_ref="bank.pdf"
                )
            ],
            financial_records=[
                ExtractedFinancialRecord(
                    record_id="txn_1", record_type="transaction", amount=Decimal("3000.00"), currency="INR", date="2026-10-09", source_document_id="doc_1", source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED, description="Cash"
                )
            ],
            claims=["claim_1"],
        )
        vp = VerificationPackage(
            workflow_id="wf_pr",
            business_id="biz_pr",
            graph_version="v1",
            construction_status=ConstructionStatus.COMPLETED,
            source_references=[SourceReference(source_id="doc_1", document_id="doc_1", source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED)],
            entities_created=["txn_1"],
        )
        self.db.add(IntakePackageRecord(workflow_id="wf_pr", package_id="pkg_pr", business_id="biz_pr", payload_json=pkg.model_dump(mode="json")))
        self.db.add(GraphVersionRecord(business_id="biz_pr", graph_version="v1", version_reason="Test"))
        self.db.add(VerificationPackageRecord(workflow_id="wf_pr", business_id="biz_pr", graph_version="v1", package_json=vp.model_dump(mode="json")))
        self.db.commit()

        llm = _InspectingLLM()
        rt = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        run = rt.start(workflow_id="wf_pr", llm=llm)
        self.assertEqual(run.status, "AWAITING_CLARIFICATION")

        literal_response = (
            "I do not remember which customer paid the INR 3,000 cash entry "
            "and I have no other notebook or bill for it."
        )
        resumed = rt.resume_with_clarification(
            verification_id=run.verification_id,
            clarification_id=run.pending_clarification_id,
            owner_response=literal_response,
            responder_identity="Balasubramanian K",
            disposition=ClarificationStatus.OWNER_UNAVAILABLE,
            llm=llm,
        )
        self.assertEqual(resumed.status, "COMPLETED")
        oresp = self.db.scalar(select(OwnerResponseRecord))
        self.assertIsNotNone(oresp)
        self.assertEqual(oresp.disposition, "OWNER_UNAVAILABLE")
        self.assertEqual(oresp.provenance_classification, "OWNER_STATEMENT")
        self.assertEqual(oresp.original_statement, literal_response)
        self.assertTrue(
            any(
                "preserve the literal response as a T4 OWNER_STATEMENT" in p
                and "evidence_strength=UNSUPPORTED with independent_corroboration=NONE" in p
                and "do not re-ask the same question without new evidence" in p
                for p in llm.captured_resume_prompts
            )
        )

        # Only one clarification requested (not re-asked), and underlying finding remains UNSUPPORTED/UNRESOLVED
        clars = self.db.scalars(select(ClarificationRequestRecord)).all()
        self.assertEqual(len(clars), 1)
        rev_finding = self.db.scalar(
            select(InvestigationFindingRecord).where(InvestigationFindingRecord.evidence_strength == "UNSUPPORTED")
        )
        self.assertIsNotNone(rev_finding)
        self.assertEqual(rev_finding.finding_status, "UNRESOLVED")

        # Direct tool check: _get_owner_response reports OWNER_STATEMENT provenance with NONE corroboration
        ctx = VerificationToolContext(
            verification_id=run.verification_id,
            workflow_id="wf_pr",
            business_id="biz_pr",
            graph_version="v1",
            db=self.db,
            graph_reader=ReadOnlyEvidenceGraphReader(self.neo4j),
            audit_service=VerificationAuditService(self.db),
            orchestrator=VerificationOrchestratorService(self.db),
        )
        tool_out = _get_owner_response(ctx, GetOwnerResponseInput(business_id="biz_pr", clarification_id=oresp.clarification_id))
        self.assertEqual(tool_out["disposition"], "OWNER_UNAVAILABLE")
        self.assertEqual(tool_out["provenance_classification"], "OWNER_STATEMENT")
        self.assertEqual(tool_out["original_owner_statement"], literal_response)
        self.assertEqual(tool_out["independent_corroboration"], "NONE")
        self.assertEqual(tool_out["underlying_support_status"], "UNSUPPORTED")
        self.assertIn("UNSUPPORTED/UNRESOLVED", tool_out["independent_verification_note"])

    def test_expired_and_pending_clarifications_not_represented_as_owner_statements(self) -> None:
        now = datetime.now(timezone.utc)
        pkg = IntakePackage(
            metadata=PackageMetadata(package_id="pkg_ep", workflow_id="wf_ep", business_id="biz_pr", created_at=now),
            business_profile=BusinessProfile(
                business_id="biz_pr", legal_name="EP Traders", trade_name="EP Traders", owner_name="Owner EP", industry="Retail", reporting_currency="INR"
            ),
            entities=[],
            extracted_documents=[],
            financial_records=[],
            claims=["claim_1"],
        )
        vp = VerificationPackage(
            workflow_id="wf_ep",
            business_id="biz_pr",
            graph_version="v1",
            construction_status=ConstructionStatus.COMPLETED,
            source_references=[],
            entities_created=[],
        )
        self.db.add(IntakePackageRecord(workflow_id="wf_ep", package_id="pkg_ep", business_id="biz_pr", payload_json=pkg.model_dump(mode="json")))
        self.db.add(GraphVersionRecord(business_id="biz_pr", graph_version="v1", version_reason="Test"))
        self.db.add(VerificationPackageRecord(workflow_id="wf_ep", business_id="biz_pr", graph_version="v1", package_json=vp.model_dump(mode="json")))
        self.db.commit()

        llm = _InspectingLLM()
        rt = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        run = rt.start(workflow_id="wf_ep", llm=llm)
        clar_id = run.pending_clarification_id
        self.assertIsNotNone(clar_id)

        orch = VerificationOrchestratorService(self.db)
        ctx = VerificationToolContext(
            verification_id=run.verification_id,
            workflow_id="wf_ep",
            business_id="biz_pr",
            graph_version="v1",
            db=self.db,
            graph_reader=ReadOnlyEvidenceGraphReader(self.neo4j),
            audit_service=VerificationAuditService(self.db),
            orchestrator=orch,
        )

        # Case C: PENDING must not be treated as an owner response or OWNER_STATEMENT
        pending_out = _get_owner_response(ctx, GetOwnerResponseInput(business_id="biz_pr", clarification_id=clar_id))
        self.assertEqual(pending_out["status"], "PENDING")
        self.assertEqual(pending_out["disposition"], "PENDING")
        self.assertIsNone(pending_out["provenance_classification"])
        self.assertIsNone(pending_out["original_owner_statement"])
        with self.assertRaises(OrchestratorHandoffError):
            orch.supply_owner_clarification_response(
                clarification_id=clar_id,
                business_id="biz_pr",
                owner_response="ignored",
                responder_identity="system",
                disposition=ClarificationStatus.PENDING,
            )

        # Case B: EXPIRED_OR_CANCELLED must not create a fabricated OwnerResponseRecord / OWNER_STATEMENT
        clar_rec = orch.supply_owner_clarification_response(
            clarification_id=clar_id,
            business_id="biz_pr",
            owner_response="",
            responder_identity="system",
            disposition=ClarificationStatus.EXPIRED_OR_CANCELLED,
            verification_id=run.verification_id,
        )
        self.db.commit()
        self.assertEqual(clar_rec.status, "EXPIRED_OR_CANCELLED")
        self.assertIsNone(clar_rec.owner_response)
        self.assertIsNone(self.db.scalar(select(OwnerResponseRecord).where(OwnerResponseRecord.clarification_id == clar_id)))

        exp_out = _get_owner_response(ctx, GetOwnerResponseInput(business_id="biz_pr", clarification_id=clar_id))
        self.assertEqual(exp_out["status"], "EXPIRED_OR_CANCELLED")
        self.assertEqual(exp_out["disposition"], "EXPIRED_OR_CANCELLED")
        self.assertIsNone(exp_out["provenance_classification"])
        self.assertIsNone(exp_out["original_owner_statement"])
        self.assertEqual(exp_out["independent_corroboration"], "NONE")
        self.assertEqual(exp_out["underlying_support_status"], "UNSUPPORTED")
        self.assertIn("Do not fabricate an OWNER_STATEMENT", exp_out["independent_verification_note"])

        with self.assertRaises(VerificationWorkflowError):
            VerificationAuditService(self.db).record_owner_response_structured(
                clarification_id=clar_id,
                workflow_id="wf_ep",
                business_id="biz_pr",
                original_statement="fabricated",
                normalized_response="fabricated",
                responder_identity="system",
                attachment_refs=[],
                related_claim_ids=[],
                disposition="EXPIRED_OR_CANCELLED",
                responded_at=now,
            )
