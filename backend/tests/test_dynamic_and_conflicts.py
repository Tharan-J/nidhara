"""Focused unit tests for dynamic task dispatch, dependencies, and conflict resolution."""

from datetime import datetime, timezone
from decimal import Decimal
import unittest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from agents.verification.graph_flow import _evaluate_pair_conflict
from agents.verification.runtime import VerificationAgentRuntime
from app.db.base import Base
from app.db.models import (
    ConflictResolutionHistoryRecord,
    CrossInvestigationConflictRecord,
    DossierVersionRecord,
    GraphVersionRecord,
    IntakePackageRecord,
    InvestigationDecisionRecord,
    InvestigationFindingRecord,
    InvestigationTaskRecord,
    VerificationPackageRecord,
)
from app.llm.base import LLMProviderAdapter, LLMResponse, TokenUsage, ToolCallRequest, ToolDefinition
from app.schemas.evidence import ConstructionStatus, SourceOriginType, VerificationPackage
from app.schemas.intake import (
    BusinessProfile,
    ExtractedFinancialRecord,
    IntakeEntity,
    IntakePackage,
    PackageMetadata,
)
from app.services.verification_audit import VerificationAuditService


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
        if "count(n)" in query:
            return _FakeNeo4jResult([{"node_type": "Transaction", "cnt": 1}])
        if "ref_ids" in params:
            known = {"txn_1"}
            return _FakeNeo4jResult([{"ref_id": r} for r in params["ref_ids"] if r in known])
        return _FakeNeo4jResult([])


class _FakeNeo4jDriver:
    def session(self, database="neo4j"):
        return _FakeNeo4jSession()


class _FakeNeo4jClient:
    def __init__(self):
        self.driver = _FakeNeo4jDriver()
        self.database = "neo4j"


class _DynamicAndConflictLLM(LLMProviderAdapter):
    """Drives dynamic task creation, dependency chaining, and conflict resolution outcomes."""

    def __init__(self, *, resolution_mode: str = "RESOLVED"):
        self.resolution_mode = resolution_mode
        self.created_dynamic = False
        self.executed_tasks: list[str] = []

    def generate_with_tools(
        self,
        *,
        system_instruction: str,
        messages: list[dict],
        tools: list[ToolDefinition],
    ) -> LLMResponse:
        last_user = messages[-1]["content"] if messages[-1]["role"] == "user" else ""

        if "Resolve or classify OPEN cross-investigation conflicts" in last_user:
            # Extract all conflict_ids from prompt
            tcs = []
            for idx, part in enumerate(last_user.split("'conflict_id': '")[1:]):
                cid = part.split("'")[0]
                tcs.append(
                    ToolCallRequest(
                        id=f"tc_res_{idx}",
                        name="update_conflict_resolution",
                        arguments={
                            "business_id": "biz_dc",
                            "conflict_id": cid,
                            "resolution_status": self.resolution_mode,
                            "resolution_notes": f"Handled via mode={self.resolution_mode}.",
                            "resolved_by": "verification_agent_coordinator",
                        },
                    )
                )
            return LLMResponse(
                text="Updating conflict resolution.",
                tool_calls=tcs,
                usage=TokenUsage(prompt_tokens=5, completion_tokens=5, total_tokens=10),
                model="gemini-3.5-flash-lite",
                provider="gemini",
            )

        if "Synthesize final audit" in last_user:
            return LLMResponse(
                text="Synthesizing.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_dos",
                        name="generate_verified_evidence_dossier",
                        arguments={"business_id": "biz_dc", "graph_version": "v1"},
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
            self.executed_tasks.append(task_id)

            if "revenue_thread" in last_user and not self.created_dynamic:
                self.created_dynamic = True
                return LLMResponse(
                    text="Creating dynamic follow-up task with dependency on revenue task.",
                    tool_calls=[
                        ToolCallRequest(
                            id="tc_dyn",
                            name="create_investigation_task",
                            arguments={
                                "business_id": "biz_dc",
                                "graph_version": "v1",
                                "investigation_thread": "DYNAMIC",
                                "target_entities": ["txn_1"],
                                "objective": "Follow up on txn_1 provenance",
                                "reason": "Verify lead from revenue thread",
                                "priority": "HIGH",
                                "dependencies": [task_id],
                            },
                        ),
                        ToolCallRequest(
                            id="tc_f_rev",
                            name="record_investigation_finding",
                            arguments={
                                "business_id": "biz_dc",
                                "graph_version": "v1",
                                "investigation_task_id": task_id,
                                "claim_references": ["claim_x"],
                                "supporting_evidence_references": ["txn_1"],
                                "evidence_strength": "SOURCE_ATTESTED",
                                "validity_assessment": "VALID",
                                "consistency_assessment": "CONSISTENT",
                                "integrity_assessment": "NONE",
                                "finding_status": "VERIFIED",
                                "reasoning_summary": "Revenue thread verified claim_x.",
                                "limitations": "None.",
                            },
                        ),
                    ],
                    usage=TokenUsage(prompt_tokens=5, completion_tokens=5, total_tokens=10),
                    model="gemini-3.5-flash-lite",
                    provider="gemini",
                )

            if "expenses_thread" in last_user:
                return LLMResponse(
                    text="Expenses thread disputes claim_x.",
                    tool_calls=[
                        ToolCallRequest(
                            id="tc_f_exp",
                            name="record_investigation_finding",
                            arguments={
                                "business_id": "biz_dc",
                                "graph_version": "v1",
                                "investigation_task_id": task_id,
                                "claim_references": ["claim_x"],
                                "supporting_evidence_references": ["txn_1"],
                                "evidence_strength": "UNSUPPORTED",
                                "validity_assessment": "INVALID_AMOUNT_MISMATCH",
                                "consistency_assessment": "INCONSISTENT",
                                "integrity_assessment": "CONFIRMED_DISCREPANCY",
                                "finding_status": "DISPUTED",
                                "reasoning_summary": "Expenses thread found mismatch on claim_x.",
                                "limitations": "Missing receipt.",
                            },
                        )
                    ],
                    usage=TokenUsage(prompt_tokens=5, completion_tokens=5, total_tokens=10),
                    model="gemini-3.5-flash-lite",
                    provider="gemini",
                )

            return LLMResponse(
                text="Other thread completed.",
                tool_calls=[
                    ToolCallRequest(
                        id="tc_f_other",
                        name="record_investigation_finding",
                        arguments={
                            "business_id": "biz_dc",
                            "graph_version": "v1",
                            "investigation_task_id": task_id,
                            "claim_references": ["claim_other"],
                            "supporting_evidence_references": ["txn_1"],
                            "evidence_strength": "INTERNALLY_CORROBORATED",
                            "validity_assessment": "VALID",
                            "consistency_assessment": "CONSISTENT",
                            "integrity_assessment": "NONE",
                            "finding_status": "QUALIFIED",
                            "reasoning_summary": "Qualified on claim_other.",
                            "limitations": "Sample.",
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


class TestDynamicDispatchAndConflicts(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:", future=True)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.Session()
        self.neo4j = _FakeNeo4jClient()

        now = datetime.now(timezone.utc)
        intake = IntakePackage(
            metadata=PackageMetadata(
                workflow_id="wf_dc",
                package_id="pkg_dc",
                business_id="biz_dc",
                created_at=now,
            ),
            business_profile=BusinessProfile(
                business_id="biz_dc",
                trade_name="DC Traders",
                owner_name="Owner",
            ),
            extracted_documents=[],
            financial_records=[
                ExtractedFinancialRecord(
                    record_id="txn_1",
                    record_type="transaction",
                    direction="credit",
                    amount=Decimal("1000.00"),
                    transaction_date=now,
                    source_origin=SourceOriginType.BANK_API,
                    is_authenticated=True,
                )
            ],
            entities=[IntakeEntity(entity_id="ent_1", entity_type="Business", name="DC Traders")],
        )
        self.db.add(
            IntakePackageRecord(
                workflow_id="wf_dc",
                package_id="pkg_dc",
                business_id="biz_dc",
                payload_json=intake.model_dump(mode="json"),
            )
        )
        self.db.add(
            GraphVersionRecord(
                business_id="biz_dc",
                graph_version="v1",
                parent_graph_version=None,
                version_reason="Initial v1",
                submitted_for_verification=True,
            )
        )
        vp = VerificationPackage(
            business_id="biz_dc",
            workflow_id="wf_dc",
            graph_version="v1",
            construction_status=ConstructionStatus.COMPLETED,
            entities_created=["ent_1"],
            transactions_processed=["txn_1"],
        )
        self.db.add(
            VerificationPackageRecord(
                workflow_id="wf_dc",
                business_id="biz_dc",
                graph_version="v1",
                package_json=vp.model_dump(mode="json"),
            )
        )
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def test_1_2_3_dynamic_task_dependency_and_no_duplicate_dispatch(self):
        llm = _DynamicAndConflictLLM(resolution_mode="RESOLVED")
        runtime = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        run = runtime.start(workflow_id="wf_dc", llm=llm)
        self.assertEqual(run.status, "COMPLETED")

        tasks = self.db.scalars(
            select(InvestigationTaskRecord).order_by(InvestigationTaskRecord.id)
        ).all()
        # 5 default tasks + 1 dynamic task = 6
        self.assertEqual(len(tasks), 6)
        dyn_task = [t for t in tasks if t.thread_type == "DYNAMIC"][0]
        self.assertIn(dyn_task.status, {"COMPLETED", "COMPLETED_QUALIFIED"})
        # Prerequisite task ran BEFORE dynamic task
        prereq_id = dyn_task.dependency_task_ids_csv
        self.assertTrue(prereq_id)
        self.assertLess(
            llm.executed_tasks.index(prereq_id),
            llm.executed_tasks.index(dyn_task.task_id),
        )
        # No duplicate dispatch of any task
        self.assertEqual(len(llm.executed_tasks), len(set(llm.executed_tasks)))

        # Task deduplication in VerificationAuditService.create_task
        audit = VerificationAuditService(self.db)
        dup = audit.create_task(
            verification_id=run.verification_id,
            workflow_id="wf_dc",
            business_id="biz_dc",
            thread_id="coordinator",
            thread_type="DYNAMIC",
            target_entities=["txn_1"],
            objective="Follow up on txn_1 provenance",
            reason="Duplicate",
            priority="HIGH",
            dependencies=[prereq_id],
            graph_version="v1",
        )
        self.assertEqual(dup.task_id, dyn_task.task_id)

    def test_4_and_5_semantic_conflict_detection_vs_non_conflicting(self):
        fa = InvestigationFindingRecord(
            finding_id="f_a",
            verification_id="v1",
            task_id="t_a",
            business_id="b1",
            thread_id="revenue_thread",
            claim_references_csv="claim_1",
            supporting_evidence_refs_csv="txn_1",
            evidence_strength="INTERNALLY_CORROBORATED",
            validity_assessment="VALID",
            consistency_assessment="CONSISTENT",
            integrity_assessment="NONE",
            finding_status="VERIFIED",
            reasoning_summary="Valid.",
            limitations="",
            graph_version="v1",
        )
        fb_compatible = InvestigationFindingRecord(
            finding_id="f_b",
            verification_id="v1",
            task_id="t_b",
            business_id="b1",
            thread_id="orders_thread",
            claim_references_csv="claim_1",
            supporting_evidence_refs_csv="txn_1",
            evidence_strength="INTERNALLY_CORROBORATED",
            validity_assessment="VALID_WITH_SAMPLE_LIMIT",
            consistency_assessment="CONSISTENT",
            integrity_assessment="NONE",
            finding_status="QUALIFIED",
            reasoning_summary="Qualified only due to sample size.",
            limitations="Single month.",
            graph_version="v1",
        )
        # Different status (VERIFIED vs QUALIFIED) but compatible -> NOT a conflict
        self.assertIsNone(_evaluate_pair_conflict(fa, fb_compatible))

        fb_factual = InvestigationFindingRecord(
            finding_id="f_c",
            verification_id="v1",
            task_id="t_c",
            business_id="b1",
            thread_id="expenses_thread",
            claim_references_csv="claim_1",
            supporting_evidence_refs_csv="txn_1",
            evidence_strength="UNSUPPORTED",
            validity_assessment="INVALID_MISMATCH",
            consistency_assessment="INCONSISTENT",
            integrity_assessment="CONFIRMED_DISCREPANCY",
            finding_status="DISPUTED",
            reasoning_summary="Invalid amount.",
            limitations="",
            graph_version="v1",
        )
        res = _evaluate_pair_conflict(fa, fb_factual)
        self.assertIsNotNone(res)
        self.assertEqual(res[0], "FACTUAL")

    def test_6_conflict_resolved_and_history_preserved(self):
        llm = _DynamicAndConflictLLM(resolution_mode="RESOLVED")
        runtime = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        runtime.start(workflow_id="wf_dc", llm=llm)

        conflicts = self.db.scalars(select(CrossInvestigationConflictRecord)).all()
        self.assertGreaterEqual(len(conflicts), 1)
        self.assertTrue(all(c.resolution_status == "RESOLVED" for c in conflicts))
        hist = self.db.scalars(select(ConflictResolutionHistoryRecord)).all()
        self.assertEqual(len(hist), len(conflicts))

    def test_7_conflict_remains_unresolved(self):
        llm = _DynamicAndConflictLLM(resolution_mode="UNRESOLVED")
        runtime = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        runtime.start(workflow_id="wf_dc", llm=llm)

        conflicts = self.db.scalars(select(CrossInvestigationConflictRecord)).all()
        self.assertGreaterEqual(len(conflicts), 1)
        self.assertTrue(all(c.resolution_status == "UNRESOLVED" for c in conflicts))

    def test_8_escalated_conflict_appears_in_final_dossier(self):
        llm = _DynamicAndConflictLLM(resolution_mode="ESCALATED")
        runtime = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        runtime.start(workflow_id="wf_dc", llm=llm)

        dossier = self.db.scalar(select(DossierVersionRecord))
        self.assertIsNotNone(dossier)
        self.assertIn("ESCALATED", dossier.section_5_discrepancies_and_integrity)
        self.assertIn("ESCALATED", dossier.section_8_audit_traceability)

    def test_9_parallel_independent_session_visibility(self):
        """Regression test: parallel workers using independent SessionLocal sessions see planned tasks."""
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "parallel_vis.db"
            file_engine = create_engine(
                f"sqlite:///{db_path}",
                connect_args={"check_same_thread": False},
                future=True,
            )
            Base.metadata.create_all(file_engine)
            FileSession = sessionmaker(bind=file_engine, expire_on_commit=False)

            with FileSession() as seed_db:
                now = datetime.now(timezone.utc)
                intake = IntakePackage(
                    metadata=PackageMetadata(
                        workflow_id="wf_dc", package_id="pkg_par", business_id="biz_dc", created_at=now
                    ),
                    business_profile=BusinessProfile(
                        business_id="biz_dc", trade_name="Parallel Traders", owner_name="Owner"
                    ),
                    extracted_documents=[],
                    financial_records=[
                        ExtractedFinancialRecord(
                            record_id="txn_1", record_type="transaction", direction="credit",
                            amount=Decimal("1000.00"), transaction_date=now,
                            source_origin=SourceOriginType.BANK_API, is_authenticated=True,
                        )
                    ],
                    entities=[IntakeEntity(entity_id="ent_1", entity_type="Business", name="Parallel Traders")],
                )
                seed_db.add(
                    IntakePackageRecord(
                        workflow_id="wf_dc", package_id="pkg_par", business_id="biz_dc",
                        payload_json=intake.model_dump(mode="json"),
                    )
                )
                seed_db.add(
                    GraphVersionRecord(
                        business_id="biz_dc", graph_version="v1", parent_graph_version=None,
                        version_reason="Initial v1", submitted_for_verification=True,
                    )
                )
                vp = VerificationPackage(
                    business_id="biz_dc", workflow_id="wf_dc", graph_version="v1",
                    construction_status=ConstructionStatus.COMPLETED,
                    entities_created=["ent_1"], transactions_processed=["txn_1"],
                )
                seed_db.add(
                    VerificationPackageRecord(
                        workflow_id="wf_dc", business_id="biz_dc", graph_version="v1",
                        package_json=vp.model_dump(mode="json"),
                    )
                )
                seed_db.commit()

            with FileSession() as coord_db:
                llm = _DynamicAndConflictLLM(resolution_mode="RESOLVED")
                runtime = VerificationAgentRuntime(db=coord_db, neo4j_client=self.neo4j)
                run = runtime.start(workflow_id="wf_dc", llm=llm, session_factory=FileSession)
                self.assertEqual(run.status, "COMPLETED")

                tasks = coord_db.scalars(select(InvestigationTaskRecord)).all()
                self.assertGreaterEqual(len(tasks), 5)
                self.assertTrue(all(t.status in {"COMPLETED", "COMPLETED_QUALIFIED", "ESCALATED"} for t in tasks))

                findings = coord_db.scalars(select(InvestigationFindingRecord)).all()
                self.assertGreaterEqual(len(findings), 5)

                dossier = coord_db.scalar(select(DossierVersionRecord))
                self.assertIsNotNone(dossier)
            file_engine.dispose()

    def test_10_long_descriptive_assessment_persistence(self):
        """Regression test: validity_assessment and consistency_assessment store >64-char sentences."""
        from app.db.models import VerificationRunRecord

        run = VerificationRunRecord(
            verification_id="ver_long_assess",
            workflow_id="wf_dc",
            business_id="biz_dc",
            graph_version="v1",
            status="RUNNING",
        )
        self.db.add(run)
        self.db.flush()

        audit = VerificationAuditService(self.db)
        task = audit.create_task(
            verification_id="ver_long_assess",
            workflow_id="wf_dc",
            business_id="biz_dc",
            thread_id="revenue_thread",
            thread_type="REVENUE",
            target_entities=["txn_1"],
            objective="Verify revenue",
            reason="Test long assessments",
            priority="HIGH",
            dependencies=[],
            graph_version="v1",
        )
        long_validity = (
            "Valid. The documentation trail spans customer order, sales invoice, "
            "delivery challan, and third-party confirmed bank statement without gaps."
        )
        long_consistency = (
            "Consistent. Total bank credits of INR 15,000 across two UPI installments "
            "exactly match the issued sales invoice INV-S01-1 and order ORD-S01-1."
        )
        self.assertGreater(len(long_validity), 64)
        self.assertGreater(len(long_consistency), 64)

        finding = audit.record_finding(
            verification_id="ver_long_assess",
            workflow_id="wf_dc",
            business_id="biz_dc",
            task_id=task.task_id,
            thread_id="revenue_thread",
            claim_references=["claim_1"],
            supporting_evidence_refs=["txn_1"],
            evidence_strength="THIRD_PARTY_CORROBORATED",
            validity_assessment=long_validity,
            consistency_assessment=long_consistency,
            integrity_assessment="NONE",
            finding_status="VERIFIED",
            reasoning_summary="Full match.",
            limitations="None.",
            graph_version="v1",
        )
        self.db.commit()

        fetched = self.db.scalar(
            select(InvestigationFindingRecord).where(
                InvestigationFindingRecord.finding_id == finding.finding_id
            )
        )
        self.assertEqual(fetched.validity_assessment, long_validity)
        self.assertEqual(fetched.consistency_assessment, long_consistency)

    def test_11_long_decision_resulting_action_persistence(self) -> None:
        """Regression test: InvestigationDecisionRecord.resulting_action stores >128-char text."""
        from app.db.models import VerificationRunRecord

        run = VerificationRunRecord(
            verification_id="ver_long_dec",
            workflow_id="wf_dc",
            business_id="biz_dc",
            graph_version="v1",
            status="RUNNING",
        )
        self.db.add(run)
        self.db.flush()

        audit = VerificationAuditService(self.db)
        long_action = (
            "Terminate transactions_thread investigation task with verified finding and "
            "proceed to dossier compilation or next workflow steps."
        )
        self.assertGreater(len(long_action), 128)

        decision = audit.record_decision(
            verification_id="ver_long_dec",
            workflow_id="wf_dc",
            business_id="biz_dc",
            thread_id="transactions_thread",
            decision_type="STOP_QUALIFIED",
            rationale="Payment allocation reconciled with bank records.",
            evidence_refs=["S01-ORD-1", "S01-INV-1"],
            alternatives_considered="Checked for duplicate payments.",
            resulting_action=long_action,
            graph_version="v1",
        )
        self.db.commit()

        fetched = self.db.scalar(
            select(InvestigationDecisionRecord).where(
                InvestigationDecisionRecord.decision_id == decision.decision_id
            )
        )
        self.assertEqual(fetched.resulting_action, long_action)

    def test_12_dynamic_dispatch_above_25_cumulative_iterations_and_loop_guard(self):
        """Five threads exceeding 25 cumulative iterations still dispatch dynamic tasks, while per-thread and round caps hold."""
        from agents.verification.graph_flow import _MAX_DYNAMIC_DISPATCH_ROUNDS

        class _MultiIterDynamicLLM(LLMProviderAdapter):
            def __init__(self):
                self.iter_by_task: dict[str, int] = {}
                self.executed_tasks: list[str] = []
                self.dynamic_spawns = 0

            def generate_with_tools(self, *, system_instruction, messages, tools):
                last_user = messages[-1]["content"] if messages[-1]["role"] == "user" else ""
                first_user = messages[0]["content"]
                if "investigation_task_id='" not in first_user:
                    return LLMResponse(
                        text="Generating dossier.",
                        tool_calls=[
                            ToolCallRequest(
                                id="tc_dos",
                                name="generate_verified_evidence_dossier",
                                arguments={"business_id": "biz_dc", "graph_version": "v1"},
                            )
                        ],
                        usage=TokenUsage(prompt_tokens=5, completion_tokens=5, total_tokens=10),
                        model="gemini-3.5-flash-lite",
                        provider="gemini",
                    )

                first_user = messages[0]["content"]
                task_id = first_user.split("investigation_task_id='")[1].split("'")[0]
                if task_id not in self.executed_tasks:
                    self.executed_tasks.append(task_id)
                count = self.iter_by_task.get(task_id, 0) + 1
                self.iter_by_task[task_id] = count

                # Force each of the 5 initial threads to take 6 iterations (30 total > 25)
                if "dynamic" not in first_user.lower() and count < 6:
                    tcs = [
                        ToolCallRequest(
                            id=f"tc_g_{task_id}_{count}",
                            name="get_graph_overview",
                            arguments={"business_id": "biz_dc", "graph_version": "v1"},
                        )
                    ]
                    if "revenue_thread" in first_user and count == 5:
                        tcs.append(
                            ToolCallRequest(
                                id="tc_spawn_dyn",
                                name="create_investigation_task",
                                arguments={
                                    "business_id": "biz_dc",
                                    "graph_version": "v1",
                                    "investigation_thread": "DYNAMIC",
                                    "target_entities": ["txn_1"],
                                    "objective": "Verify txn_1 after >25 cumulative iters",
                                    "reason": "Regression check",
                                    "priority": "HIGH",
                                    "dependencies": [task_id],
                                },
                            )
                        )
                    return LLMResponse(
                        text=f"Step {count}",
                        tool_calls=tcs,
                        usage=TokenUsage(prompt_tokens=5, completion_tokens=5, total_tokens=10),
                        model="gemini-3.5-flash-lite",
                        provider="gemini",
                    )

                # If a dynamic task tries to spawn another dynamic task in a loop,
                # _MAX_DYNAMIC_DISPATCH_ROUNDS stops unbounded rounds.
                if ("DYNAMIC" in first_user or "DYN_" in first_user) and self.dynamic_spawns < 5:
                    self.dynamic_spawns += 1
                    return LLMResponse(
                        text="Finish dynamic and spawn another.",
                        tool_calls=[
                            ToolCallRequest(
                                id=f"tc_loop_{self.dynamic_spawns}",
                                name="create_investigation_task",
                                arguments={
                                    "business_id": "biz_dc",
                                    "graph_version": "v1",
                                    "investigation_thread": f"DYN_{self.dynamic_spawns}",
                                    "target_entities": [f"txn_loop_{self.dynamic_spawns}"],
                                    "objective": f"Loop check {self.dynamic_spawns}",
                                    "reason": "Loop guard test",
                                    "priority": "LOW",
                                    "dependencies": [],
                                },
                            ),
                            ToolCallRequest(
                                id=f"tc_f_{task_id}",
                                name="record_investigation_finding",
                                arguments={
                                    "business_id": "biz_dc",
                                    "graph_version": "v1",
                                    "investigation_task_id": task_id,
                                    "claim_references": ["claim_loop"],
                                    "supporting_evidence_references": ["txn_1"],
                                    "evidence_strength": "SOURCE_ATTESTED",
                                    "validity_assessment": "VALID",
                                    "consistency_assessment": "CONSISTENT",
                                    "integrity_assessment": "NONE",
                                    "finding_status": "VERIFIED",
                                    "reasoning_summary": "Verified.",
                                    "limitations": "None.",
                                },
                            ),
                            ToolCallRequest(
                                id=f"tc_d_{task_id}",
                                name="record_investigation_decision",
                                arguments={
                                    "business_id": "biz_dc",
                                    "graph_version": "v1",
                                    "decision_type": "STOP_QUALIFIED",
                                    "rationale": "Done.",
                                    "evidence_references": ["txn_1"],
                                    "resulting_action": "Stop dynamic thread.",
                                    "task_id": task_id,
                                },
                            ),
                        ],
                        usage=TokenUsage(prompt_tokens=5, completion_tokens=5, total_tokens=10),
                        model="gemini-3.5-flash-lite",
                        provider="gemini",
                    )

                return LLMResponse(
                    text="Done.",
                    tool_calls=[
                        ToolCallRequest(
                            id=f"tc_f_{task_id}",
                            name="record_investigation_finding",
                            arguments={
                                "business_id": "biz_dc",
                                "graph_version": "v1",
                                "investigation_task_id": task_id,
                                "claim_references": ["claim_ok"],
                                "supporting_evidence_references": ["txn_1"],
                                "evidence_strength": "SOURCE_ATTESTED",
                                "validity_assessment": "VALID",
                                "consistency_assessment": "CONSISTENT",
                                "integrity_assessment": "NONE",
                                "finding_status": "VERIFIED",
                                "reasoning_summary": "Verified.",
                                "limitations": "None.",
                            },
                        )
                    ],
                    usage=TokenUsage(prompt_tokens=5, completion_tokens=5, total_tokens=10),
                    model="gemini-3.5-flash-lite",
                    provider="gemini",
                )

        llm = _MultiIterDynamicLLM()
        runtime = VerificationAgentRuntime(db=self.db, neo4j_client=self.neo4j)
        run = runtime.start(workflow_id="wf_dc", llm=llm)
        self.assertEqual(run.status, "COMPLETED")
        self.assertGreater(run.iterations, 25)

        tasks = self.db.scalars(
            select(InvestigationTaskRecord).order_by(InvestigationTaskRecord.id)
        ).all()
        dyn_task = [t for t in tasks if t.thread_type == "DYNAMIC"][0]
        self.assertIn(dyn_task.status, {"COMPLETED", "COMPLETED_QUALIFIED"})
        # No task dispatched twice
        self.assertEqual(len(llm.executed_tasks), len(set(llm.executed_tasks)))
        # Infinite loop prevented by _MAX_DYNAMIC_DISPATCH_ROUNDS
        self.assertLessEqual(llm.dynamic_spawns, _MAX_DYNAMIC_DISPATCH_ROUNDS)

    def test_13_supporting_evidence_references_validation_and_dossier_section2(self):
        """Regression test: valid refs persist & render in Dossier Section 2; missing/invalid refs are rejected."""
        from agents.verification.tools.persistence_tools import register_persistence_tools
        from agents.verification.tools.registry import VerificationToolContext, VerificationToolRegistry
        from app.db.models import VerificationRunRecord
        from app.graph.read_only import ReadOnlyEvidenceGraphReader
        from app.services.dossier import DossierGeneratorService

        run = VerificationRunRecord(
            verification_id="ver_refs",
            workflow_id="wf_dc",
            business_id="biz_dc",
            graph_version="v1",
            status="RUNNING",
        )
        self.db.add(run)
        self.db.flush()

        audit = VerificationAuditService(self.db)
        task = audit.create_task(
            verification_id="ver_refs",
            workflow_id="wf_dc",
            business_id="biz_dc",
            thread_id="revenue_thread",
            thread_type="REVENUE",
            target_entities=["txn_1"],
            objective="Verify revenue",
            reason="Test refs",
            priority="HIGH",
            dependencies=[],
            graph_version="v1",
        )

        registry = VerificationToolRegistry()
        register_persistence_tools(registry)
        ctx = VerificationToolContext(
            verification_id="ver_refs",
            workflow_id="wf_dc",
            business_id="biz_dc",
            graph_version="v1",
            db=self.db,
            graph_reader=ReadOnlyEvidenceGraphReader(self.neo4j),
            audit_service=audit,
            thread_id="revenue_thread",
        )

        # 1. Missing supporting_evidence_references -> rejected
        missing_res = registry.execute(
            ctx=ctx,
            tool_name="record_investigation_finding",
            raw_args={
                "business_id": "biz_dc",
                "graph_version": "v1",
                "investigation_task_id": task.task_id,
                "claim_references": ["INV-1"],
                "supporting_evidence_references": [],
                "evidence_strength": "THIRD_PARTY_CORROBORATED",
                "validity_assessment": "Valid.",
                "consistency_assessment": "Consistent.",
                "integrity_assessment": "NONE",
                "finding_status": "VERIFIED",
                "reasoning_summary": "Test missing refs.",
            },
            iteration=1,
        )
        self.assertIn("error", missing_res)

        # 2. Invalid/non-existent graph reference -> rejected, claim_references not copied
        invalid_res = registry.execute(
            ctx=ctx,
            tool_name="record_investigation_finding",
            raw_args={
                "business_id": "biz_dc",
                "graph_version": "v1",
                "investigation_task_id": task.task_id,
                "claim_references": ["INV-1"],
                "supporting_evidence_references": ["NON_EXISTENT_NODE"],
                "evidence_strength": "THIRD_PARTY_CORROBORATED",
                "validity_assessment": "Valid.",
                "consistency_assessment": "Consistent.",
                "integrity_assessment": "NONE",
                "finding_status": "VERIFIED",
                "reasoning_summary": "Test invalid refs.",
            },
            iteration=2,
        )
        self.assertIn("error", invalid_res)
        self.assertIn("NON_EXISTENT_NODE", invalid_res["error"])

        # 3. Valid graph reference -> persisted separately from claim_references & shown in Dossier Section 2
        valid_res = registry.execute(
            ctx=ctx,
            tool_name="record_investigation_finding",
            raw_args={
                "business_id": "biz_dc",
                "graph_version": "v1",
                "investigation_task_id": task.task_id,
                "claim_references": ["INV-1"],
                "supporting_evidence_references": ["txn_1"],
                "evidence_strength": "THIRD_PARTY_CORROBORATED",
                "validity_assessment": "Valid.",
                "consistency_assessment": "Consistent.",
                "integrity_assessment": "NONE",
                "finding_status": "VERIFIED",
                "reasoning_summary": "Verified with txn_1.",
            },
            iteration=3,
        )
        self.assertNotIn("error", valid_res)

        finding = self.db.scalar(
            select(InvestigationFindingRecord).where(
                InvestigationFindingRecord.finding_id == valid_res["finding_id"]
            )
        )
        self.assertEqual(finding.claim_references_csv, "INV-1")
        self.assertEqual(finding.supporting_evidence_refs_csv, "txn_1")

        dossier = DossierGeneratorService(self.db).generate_and_persist(
            verification_id="ver_refs",
            graph_version="v1",
        )
        self.assertIn("Refs: txn_1", dossier.section_2_verified_evidence)

    def test_14_duplicate_task_prevention_vs_distinct_scope(self):
        """Prevent duplicate self-spawning for active/completed thread+scope while allowing distinct scopes."""
        from app.db.models import VerificationRunRecord

        run = VerificationRunRecord(
            verification_id="ver_dup_guard",
            workflow_id="wf_dc",
            business_id="biz_dc",
            graph_version="v1",
            status="RUNNING",
        )
        self.db.add(run)
        self.db.flush()

        audit = VerificationAuditService(self.db)
        initial = audit.create_task(
            verification_id="ver_dup_guard",
            workflow_id="wf_dc",
            business_id="biz_dc",
            thread_id="orders_thread",
            thread_type="ORDERS",
            target_entities=["ORD-1"],
            objective="Investigate order lifecycle.",
            reason="Initial plan",
            priority="HIGH",
            dependencies=[],
            graph_version="v1",
        )

        # 1. Same thread & empty/overlapping scope while PENDING -> returns existing task
        dup_pending = audit.create_task(
            verification_id="ver_dup_guard",
            workflow_id="wf_dc",
            business_id="biz_dc",
            thread_id="orders_thread",
            thread_type="orders_thread",
            target_entities=[],
            objective="Investigate order lifecycle for ORD-1",
            reason="Self-spawn duplicate",
            priority="HIGH",
            dependencies=[],
            graph_version="v1",
        )
        self.assertEqual(dup_pending.task_id, initial.task_id)

        # 2. Mark completed -> same thread & overlapping scope still deduplicated
        audit.update_task_status(
            business_id="biz_dc",
            task_id=initial.task_id,
            status="COMPLETED_QUALIFIED",
            outcome_summary="Done",
        )
        dup_completed = audit.create_task(
            verification_id="ver_dup_guard",
            workflow_id="wf_dc",
            business_id="biz_dc",
            thread_id="orders_thread",
            thread_type="ORDERS",
            target_entities=["ORD-1"],
            objective="Re-check ORD-1",
            reason="Duplicate after completion",
            priority="MEDIUM",
            dependencies=[],
            graph_version="v1",
        )
        self.assertEqual(dup_completed.task_id, initial.task_id)

        # 3. Distinct scope (new target entity ORD-2) -> creates new PENDING task eligible for dispatch
        distinct_scope = audit.create_task(
            verification_id="ver_dup_guard",
            workflow_id="wf_dc",
            business_id="biz_dc",
            thread_id="orders_thread",
            thread_type="ORDERS",
            target_entities=["ORD-2"],
            objective="Investigate newly discovered order ORD-2",
            reason="New entity discovered",
            priority="HIGH",
            dependencies=[],
            graph_version="v1",
        )
        self.assertNotEqual(distinct_scope.task_id, initial.task_id)
        self.assertEqual(distinct_scope.status, "PENDING")

    def test_15_long_independent_corroboration_status_persistence(self):
        """Regression test: independent_corroboration_status stores >64-char descriptive text."""
        from app.db.models import OwnerFinancialInterpretationRecord, VerificationRunRecord

        run = VerificationRunRecord(
            verification_id="ver_long_interp",
            workflow_id="wf_dc",
            business_id="biz_dc",
            graph_version="v1",
            status="RUNNING",
        )
        self.db.add(run)
        self.db.flush()

        long_status = (
            "Fully corroborated via third-party bank statements and source documents "
            "with zero unresolved discrepancies."
        )
        self.assertGreater(len(long_status), 64)

        audit = VerificationAuditService(self.db)
        interp = audit.record_owner_interpretation(
            verification_id="ver_long_interp",
            workflow_id="wf_dc",
            business_id="biz_dc",
            graph_version="v1",
            related_claims=["INV-1"],
            supporting_transactions=["TXN-1"],
            supporting_documents=["DOC-1"],
            ai_interpretation_text="Supported trade revenue.",
            based_on_observed_records=True,
            based_on_owner_statements=False,
            independent_corroboration_status=long_status,
        )
        self.db.commit()

        fetched = self.db.scalar(
            select(OwnerFinancialInterpretationRecord).where(
                OwnerFinancialInterpretationRecord.interpretation_id == interp.interpretation_id
            )
        )
        self.assertEqual(fetched.independent_corroboration_status, long_status)


if __name__ == "__main__":
    unittest.main()
