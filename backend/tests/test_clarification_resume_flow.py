"""Deterministic regression tests for post-clarification coordinator resume."""

from datetime import datetime, timezone
from decimal import Decimal
import unittest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from agents.verification.runtime import VerificationAgentRuntime
from app.db.base import Base
from app.db.models import (
    ClarificationRequestRecord,
    CrossInvestigationConflictRecord,
    DossierVersionRecord,
    GraphVersionRecord,
    IntakePackageRecord,
    InvestigationFindingRecord,
    InvestigationTaskRecord,
    OwnerFinancialInterpretationRecord,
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
        if "ref_ids" in params:
            return _FakeNeo4jResult([{"ref_id": rid} for rid in params["ref_ids"]])
        if "RETURN n.node_id AS node_id" in query:
            return _FakeNeo4jResult(
                [{"node_id": params.get("node_id", "gv_v1"), "node_type": "GraphVersion"}]
            )
        return _FakeNeo4jResult([])


class _FakeNeo4jDriver:
    def session(self, database="neo4j"):
        return _FakeNeo4jSession()


class _FakeNeo4jClient:
    def __init__(self):
        self.driver = _FakeNeo4jDriver()
        self.database = "neo4j"


def _extract_field(prompt: str, key: str) -> str:
    for marker in (f"{key}='", f"{key} '", f"'{key}': '"):
        if marker in prompt:
            return prompt.split(marker, 1)[1].split("'", 1)[0]
    return ""


class _ScriptedVerificationLLM(LLMProviderAdapter):
    """Deterministic scripted LLM supporting initial, resume, conflict, escalation, and re-pause flows."""

    def __init__(self, mode: str = "normal"):
        self.mode = mode
        self.thread_calls: list[str] = []
        self.synthesized = False
        self.conflict_resolved = False
        self.clar_count = 0
        self.resumed_once = False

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
                text="Synthesizing final audit.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_interp",
                        name="record_owner_interpretation",
                        arguments={
                            "business_id": "biz_cr",
                            "graph_version": "v1",
                            "related_claims": ["claim_1"],
                            "supporting_transactions": ["txn_1"],
                            "supporting_documents": ["doc_1"],
                            "ai_interpretation_text": "Synthesized business interpretation.",
                            "based_on_observed_records": True,
                            "based_on_owner_statements": True,
                            "independent_corroboration_status": "Qualified; owner statement remains T4",
                        },
                    ),
                    ToolCallRequest(
                        id="tc_dos",
                        name="generate_verified_evidence_dossier",
                        arguments={"business_id": "biz_cr", "graph_version": "v1"},
                    ),
                ],
                usage=TokenUsage(total_tokens=10),
                provider="gemini", model="fake-gemini",
            )

        if "Resolve or classify OPEN cross-investigation conflicts" in last_user:
            self.conflict_resolved = True
            cid = _extract_field(last_user, "conflict_id")
            return LLMResponse(
                text="Preserving conflict as UNRESOLVED.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_conf",
                        name="update_conflict_resolution",
                        arguments={
                            "business_id": "biz_cr",
                            "conflict_id": cid,
                            "new_status": "UNRESOLVED",
                            "resolution_notes": "Preserved genuine cross-thread disagreement after resume.",
                        },
                    )
                ],
                usage=TokenUsage(total_tokens=10),
                provider="gemini", model="fake-gemini",
            )

        thread_id = _extract_field(last_user, "thread")
        task_id = _extract_field(last_user, "investigation_task_id")
        self.thread_calls.append(thread_id)

        is_resume = last_user.startswith("Resume investigation thread")
        has_tool_response = any(m.get("role") == "tool" for m in messages)

        # Resume path: first call get_owner_response, then record finding + decision
        if is_resume and not has_tool_response:
            clar_id = _extract_field(last_user, "clarification_id")
            return LLMResponse(
                text="Fetching owner response.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_get_resp",
                        name="get_owner_response",
                        arguments={"business_id": "biz_cr", "clarification_id": clar_id},
                    )
                ],
                usage=TokenUsage(total_tokens=10),
                provider="gemini", model="fake-gemini",
            )

        if is_resume and has_tool_response:
            self.resumed_once = True
            if self.mode == "second_clarification" and self.clar_count < 2:
                self.clar_count += 1
                return LLMResponse(
                    text="Need follow-up clarification.",
                    tool_calls=[
                        ToolCallRequest(
                            id="tc_clar_2",
                            name="create_owner_clarification",
                            arguments={
                                "business_id": "biz_cr",
                                "graph_version": "v1",
                                "related_claim_and_transaction_ids": ["claim_1"],
                                "specific_question": "Please provide supporting challan reference.",
                                "why_information_matters": "Follow-up detail needed.",
                            },
                        ),
                        ToolCallRequest(
                            id="tc_dec_clar_2",
                            name="record_investigation_decision",
                            arguments={
                                "business_id": "biz_cr",
                                "graph_version": "v1",
                                "task_id": task_id,
                                "decision_type": "REQUEST_OWNER_INPUT",
                                "rationale": "Follow-up owner input required.",
                                "resulting_action": "Await second owner response.",
                            },
                        ),
                    ],
                    usage=TokenUsage(total_tokens=10),
                    provider="gemini", model="fake-gemini",
                )

            if self.mode == "evidence_reassess":
                return LLMResponse(
                    text="Requesting evidence reassessment.",
                    tool_calls=[
                        ToolCallRequest(
                            id="tc_ev_reassess",
                            name="request_evidence_reassessment",
                            arguments={
                                "business_id": "biz_cr",
                                "graph_version": "v1",
                                "reassessment_type": "owner_claim_check",
                                "target_ids": ["txn_1"],
                                "investigation_question": "Re-check relationship provenance after owner statement.",
                                "reason_for_reassessment": "Owner statement requires graph check.",
                                "required_supporting_evidence": "Source document link.",
                            },
                        ),
                        ToolCallRequest(
                            id="tc_dec_ev",
                            name="record_investigation_decision",
                            arguments={
                                "business_id": "biz_cr",
                                "graph_version": "v1",
                                "task_id": task_id,
                                "decision_type": "CHALLENGE_EVIDENCE_AGENT",
                                "rationale": "Need Evidence Agent reassessment.",
                                "resulting_action": "Await Evidence Agent response.",
                            },
                        ),
                    ],
                    usage=TokenUsage(total_tokens=10),
                    provider="gemini", model="fake-gemini",
                )

            if self.mode == "resumed_escalates":
                return LLMResponse(
                    text="Escalating after owner response.",
                    tool_calls=[
                        ToolCallRequest(
                            id="tc_find_esc",
                            name="record_investigation_finding",
                            arguments={
                                "business_id": "biz_cr",
                                "graph_version": "v1",
                                "investigation_task_id": task_id,
                                "claim_references": ["claim_1"],
                                "supporting_evidence_references": ["doc_1"],
                                "evidence_strength": "UNSUPPORTED",
                                "validity_assessment": "CONTRADICTED. Owner claim conflicts with bank.",
                                "consistency_assessment": "CONTRADICTS. Cannot reconcile.",
                                "integrity_assessment": "CONFLICTING_DOCUMENTATION",
                                "finding_status": "ESCALATED",
                                "reasoning_summary": "Escalated after owner clarification.",
                            },
                        ),
                        ToolCallRequest(
                            id="tc_dec_esc",
                            name="record_investigation_decision",
                            arguments={
                                "business_id": "biz_cr",
                                "graph_version": "v1",
                                "task_id": task_id,
                                "decision_type": "ESCALATE_REVIEW",
                                "rationale": "Material contradiction remains.",
                                "resulting_action": "Escalate verification run.",
                            },
                        ),
                    ],
                    usage=TokenUsage(total_tokens=10),
                    provider="gemini", model="fake-gemini",
                )

            if self.mode == "resumed_conflict":
                return LLMResponse(
                    text="Recording contradicting finding after resume.",
                    tool_calls=[
                        ToolCallRequest(
                            id="tc_find_conf",
                            name="record_investigation_finding",
                            arguments={
                                "business_id": "biz_cr",
                                "graph_version": "v1",
                                "investigation_task_id": task_id,
                                "claim_references": ["claim_1"],
                                "supporting_evidence_references": ["doc_1"],
                                "evidence_strength": "UNSUPPORTED",
                                "validity_assessment": "CONTRADICTED. Owner response reveals personal loan.",
                                "consistency_assessment": "CONTRADICTS. Not operating revenue.",
                                "integrity_assessment": "NONE",
                                "finding_status": "DISPUTED",
                                "reasoning_summary": "Contradicts expenses_thread claim_1.",
                            },
                        ),
                        ToolCallRequest(
                            id="tc_dec_conf",
                            name="record_investigation_decision",
                            arguments={
                                "business_id": "biz_cr",
                                "graph_version": "v1",
                                "task_id": task_id,
                                "decision_type": "STOP_QUALIFIED",
                                "rationale": "Recorded resumed finding.",
                                "resulting_action": "Proceed to conflict resolution.",
                            },
                        ),
                    ],
                    usage=TokenUsage(total_tokens=10),
                    provider="gemini", model="fake-gemini",
                )

            # Default S04/S05/S06 resume: qualified finding keeping T4 provenance
            return LLMResponse(
                text="Recording qualified finding after owner response.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_find_res",
                        name="record_investigation_finding",
                        arguments={
                            "business_id": "biz_cr",
                            "graph_version": "v1",
                            "investigation_task_id": task_id,
                            "claim_references": ["claim_1"],
                            "supporting_evidence_references": ["doc_1"],
                            "evidence_strength": "OWNER_STATEMENT",
                            "validity_assessment": "QUALIFIED. Owner statement recorded as T4.",
                            "consistency_assessment": "CONSISTENT. Matches context but uncorroborated.",
                            "integrity_assessment": "NONE",
                            "finding_status": "QUALIFIED",
                            "reasoning_summary": "Owner statement remains T4.",
                        },
                    ),
                    ToolCallRequest(
                        id="tc_dec_res",
                        name="record_investigation_decision",
                        arguments={
                            "business_id": "biz_cr",
                            "graph_version": "v1",
                            "task_id": task_id,
                            "decision_type": "STOP_QUALIFIED",
                            "rationale": "Owner response incorporated as T4.",
                            "resulting_action": "Conclude thread.",
                        },
                    ),
                ],
                usage=TokenUsage(total_tokens=10),
                provider="gemini", model="fake-gemini",
            )

        # Initial run: revenue_thread asks clarification in non-normal modes
        if self.mode != "normal" and thread_id == "revenue_thread" and self.clar_count == 0:
            self.clar_count += 1
            return LLMResponse(
                text="Requesting owner clarification.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_clar_1",
                        name="create_owner_clarification",
                        arguments={
                            "business_id": "biz_cr",
                            "graph_version": "v1",
                            "related_claim_and_transaction_ids": ["claim_1"],
                            "specific_question": "Why does the invoice differ from the payment?",
                            "why_information_matters": "Determines revenue vs adjustment.",
                        },
                    ),
                    ToolCallRequest(
                        id="tc_dec_clar_1",
                        name="record_investigation_decision",
                        arguments={
                            "business_id": "biz_cr",
                            "graph_version": "v1",
                            "task_id": task_id,
                            "decision_type": "REQUEST_OWNER_INPUT",
                            "rationale": "Owner context needed.",
                            "resulting_action": "Pause for owner clarification.",
                        },
                    ),
                ],
                usage=TokenUsage(total_tokens=10),
                provider="gemini", model="fake-gemini",
            )

        # Pre-pause escalation on counterparties_thread when testing pre_pause_escalation
        if self.mode == "pre_pause_escalation" and thread_id == "counterparties_thread":
            return LLMResponse(
                text="Escalating counterparties thread.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_find_pre_esc",
                        name="record_investigation_finding",
                        arguments={
                            "business_id": "biz_cr",
                            "graph_version": "v1",
                            "investigation_task_id": task_id,
                            "claim_references": ["claim_2"],
                            "supporting_evidence_references": ["doc_1"],
                            "evidence_strength": "UNSUPPORTED",
                            "validity_assessment": "CONTRADICTED. Counterparty mismatch.",
                            "consistency_assessment": "CONTRADICTS. Unresolved.",
                            "integrity_assessment": "CONFLICTING_DOCUMENTATION",
                            "finding_status": "ESCALATED",
                            "reasoning_summary": "Pre-pause escalation.",
                        },
                    ),
                    ToolCallRequest(
                        id="tc_dec_pre_esc",
                        name="record_investigation_decision",
                        arguments={
                            "business_id": "biz_cr",
                            "graph_version": "v1",
                            "task_id": task_id,
                            "decision_type": "ESCALATE_REVIEW",
                            "rationale": "Pre-pause escalation.",
                            "resulting_action": "Escalate.",
                        },
                    ),
                ],
                usage=TokenUsage(total_tokens=10),
                provider="gemini", model="fake-gemini",
            )

        # Standard completed thread
        return LLMResponse(
            text="Recording verified finding.",
            tool_calls=[
                ToolCallRequest(
                    id=f"tc_find_{thread_id}",
                    name="record_investigation_finding",
                    arguments={
                        "business_id": "biz_cr",
                        "graph_version": "v1",
                        "investigation_task_id": task_id,
                        "claim_references": ["claim_1"],
                        "supporting_evidence_references": ["doc_1"],
                        "evidence_strength": "THIRD_PARTY_CORROBORATED",
                        "validity_assessment": "VALID. Corroborated by doc_1.",
                        "consistency_assessment": "CONSISTENT. Matches bank record.",
                        "integrity_assessment": "NONE",
                        "finding_status": "VERIFIED",
                        "reasoning_summary": "Verified.",
                    },
                ),
                ToolCallRequest(
                    id=f"tc_dec_{thread_id}",
                    name="record_investigation_decision",
                    arguments={
                        "business_id": "biz_cr",
                        "graph_version": "v1",
                        "task_id": task_id,
                        "decision_type": "STOP_QUALIFIED",
                        "rationale": "Thread complete.",
                        "resulting_action": "Stop.",
                    },
                ),
            ],
            usage=TokenUsage(total_tokens=10),
            provider="gemini", model="fake-gemini",
        )


class TestClarificationResumeFlow(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = self.Session()
        self.neo4j = _FakeNeo4jClient()
        self._seed_package()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def _seed_package(self) -> None:
        now = datetime.now(timezone.utc)
        pkg = IntakePackage(
            metadata=PackageMetadata(
                package_id="pkg_cr",
                workflow_id="wf_cr",
                business_id="biz_cr",
                created_at=now,
                intake_agent_version="1.0.0",
            ),
            business_profile=BusinessProfile(
                business_id="biz_cr",
                legal_name="CR Traders",
                trade_name="CR Traders",
                owner_name="Owner A",
                industry="Retail",
                reporting_currency="INR",
            ),
            entities=[
                IntakeEntity(entity_id="cust_1", entity_type="Counterparty", name="Southern Motors"),
            ],
            extracted_documents=[
                ExtractedDocument(
                    document_id="doc_1",
                    document_type="BANK_STATEMENT",
                    source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                    is_authenticated=True,
                    original_source_ref="uploads/cr/bank_1.pdf",
                    raw_text_summary="NEFT 42,000 Southern Motors",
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
            workflow_id="wf_cr",
            business_id="biz_cr",
            graph_version="v1",
            construction_status=ConstructionStatus.COMPLETED,
            source_references=[
                SourceReference(
                    source_id="doc_1",
                    document_id="doc_1",
                    source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                )
            ],
            entities_created=["txn_1"],
        )
        self.db.add(IntakePackageRecord(workflow_id="wf_cr", package_id="pkg_cr", business_id="biz_cr", payload_json=pkg.model_dump(mode="json")))
        self.db.add(GraphVersionRecord(business_id="biz_cr", graph_version="v1", version_reason="Initial test graph"))
        self.db.add(VerificationPackageRecord(workflow_id="wf_cr", business_id="biz_cr", graph_version="v1", package_json=vp.model_dump(mode="json")))
        self.db.commit()

    def test_01_normal_initial_execution_unchanged(self) -> None:
        llm = _ScriptedVerificationLLM(mode="normal")
        rt = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        run = rt.start(workflow_id="wf_cr", llm=llm)
        self.assertEqual(run.status, "COMPLETED")
        self.assertEqual(run.active_dossier_version, "d1")
        self.assertTrue(llm.synthesized)
        tasks = self.db.scalars(select(InvestigationTaskRecord).where(InvestigationTaskRecord.verification_id == run.verification_id)).all()
        self.assertEqual(len(tasks), 5)

    def test_02_resume_executes_synthesis_preserves_t4_and_skips_completed_tasks(self) -> None:
        llm = _ScriptedVerificationLLM(mode="resume_ok")
        rt = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        run = rt.start(workflow_id="wf_cr", llm=llm)
        self.assertEqual(run.status, "AWAITING_CLARIFICATION")
        self.assertIsNotNone(run.pending_clarification_id)
        self.assertEqual(self.db.scalars(select(DossierVersionRecord)).all(), [])

        llm.thread_calls.clear()
        resumed = rt.resume_with_clarification(
            verification_id=run.verification_id,
            clarification_id=run.pending_clarification_id,
            owner_response="Customer rate was revised.",
            responder_identity="Owner A",
            disposition=ClarificationStatus.OWNER_RESPONDED,
            llm=llm,
        )
        self.assertEqual(resumed.status, "COMPLETED")
        self.assertIsNone(resumed.pending_clarification_id)
        self.assertEqual(resumed.active_dossier_version, "d1")
        self.assertTrue(llm.synthesized)
        # Only revenue_thread was re-invoked (2 LLM turns: get_owner_response + finding/decision);
        # completed tasks were NOT recreated or rerun.
        self.assertEqual(set(llm.thread_calls), {"revenue_thread"})
        self.assertEqual(len(llm.thread_calls), 2)
        tasks = self.db.scalars(select(InvestigationTaskRecord).where(InvestigationTaskRecord.verification_id == run.verification_id)).all()
        self.assertEqual(len(tasks), 5)

        interps = self.db.scalars(select(OwnerFinancialInterpretationRecord)).all()
        self.assertEqual(len(interps), 1)
        oresp = self.db.scalar(select(OwnerResponseRecord))
        self.assertIsNotNone(oresp)
        self.assertEqual(oresp.provenance_classification, "OWNER_STATEMENT")

    def test_03_resumed_finding_triggers_conflict_detection_and_resolution(self) -> None:
        llm = _ScriptedVerificationLLM(mode="resumed_conflict")
        rt = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        run = rt.start(workflow_id="wf_cr", llm=llm)
        resumed = rt.resume_with_clarification(
            verification_id=run.verification_id,
            clarification_id=run.pending_clarification_id,
            owner_response="Actually a personal loan.",
            responder_identity="Owner A",
            llm=llm,
        )
        self.assertEqual(resumed.status, "COMPLETED")
        self.assertTrue(llm.conflict_resolved)
        self.assertTrue(llm.synthesized)
        conflicts = self.db.scalars(select(CrossInvestigationConflictRecord)).all()
        self.assertGreaterEqual(len(conflicts), 1)
        self.assertTrue(any(c.resolution_status == "UNRESOLVED" for c in conflicts))

    def test_04_resumed_thread_escalation_sets_run_escalated(self) -> None:
        llm = _ScriptedVerificationLLM(mode="resumed_escalates")
        rt = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        run = rt.start(workflow_id="wf_cr", llm=llm)
        resumed = rt.resume_with_clarification(
            verification_id=run.verification_id,
            clarification_id=run.pending_clarification_id,
            owner_response="Cannot explain discrepancy.",
            responder_identity="Owner A",
            llm=llm,
        )
        self.assertEqual(resumed.status, "ESCALATED")
        self.assertEqual(resumed.active_dossier_version, "d1")

    def test_05_pre_pause_escalation_preserved_after_resume(self) -> None:
        llm = _ScriptedVerificationLLM(mode="pre_pause_escalation")
        rt = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        run = rt.start(workflow_id="wf_cr", llm=llm)
        self.assertEqual(run.status, "AWAITING_CLARIFICATION")
        resumed = rt.resume_with_clarification(
            verification_id=run.verification_id,
            clarification_id=run.pending_clarification_id,
            owner_response="Rate revised.",
            responder_identity="Owner A",
            llm=llm,
        )
        self.assertEqual(resumed.status, "ESCALATED")

    def test_06_resumed_thread_can_request_another_clarification(self) -> None:
        llm = _ScriptedVerificationLLM(mode="second_clarification")
        rt = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        run = rt.start(workflow_id="wf_cr", llm=llm)
        first_clar_id = run.pending_clarification_id

        resumed = rt.resume_with_clarification(
            verification_id=run.verification_id,
            clarification_id=first_clar_id,
            owner_response="Check with warehouse.",
            responder_identity="Owner A",
            llm=llm,
        )
        self.assertEqual(resumed.status, "AWAITING_CLARIFICATION")
        self.assertIsNotNone(resumed.pending_clarification_id)
        self.assertNotEqual(resumed.pending_clarification_id, first_clar_id)
        self.assertFalse(llm.synthesized)
        self.assertEqual(self.db.scalars(select(DossierVersionRecord)).all(), [])

    def test_07_resumed_workflow_can_request_evidence_reassessment(self) -> None:
        llm = _ScriptedVerificationLLM(mode="evidence_reassess")
        rt = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        run = rt.start(workflow_id="wf_cr", llm=llm)
        # No EvidenceRunRecord seeded -> dispatch_pending_evidence_messages leaves message PENDING -> AWAITING_EVIDENCE_RESPONSE
        resumed = rt.resume_with_clarification(
            verification_id=run.verification_id,
            clarification_id=run.pending_clarification_id,
            owner_response="Re-check document.",
            responder_identity="Owner A",
            llm=llm,
        )
        self.assertEqual(resumed.status, "AWAITING_EVIDENCE_RESPONSE")
        self.assertIsNotNone(resumed.pending_evidence_message_id)
        self.assertFalse(llm.synthesized)
        self.assertEqual(self.db.scalars(select(DossierVersionRecord)).all(), [])
