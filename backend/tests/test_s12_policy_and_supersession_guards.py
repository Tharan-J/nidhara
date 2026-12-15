"""Deterministic regression tests for S12 policy guards and pre-clarification finding supersession."""

import json
import unittest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from agents.verification.prompts.system_prompt import VERIFICATION_AGENT_SYSTEM_PROMPT
from agents.verification.tools.persistence_tools import (
    RecordInvestigationFindingInput,
    _record_investigation_finding,
)
from agents.verification.tools.registry import VerificationToolContext
from app.db.base import Base
from app.db.models import (
    ClarificationRequestRecord,
    FindingHistoryRecord,
    InvestigationFindingRecord,
    InvestigationTaskRecord,
    VerificationRunRecord,
)
from app.graph.read_only import ReadOnlyEvidenceGraphReader
from app.orchestrator.verification_orchestrator import VerificationOrchestratorService
from app.services.dossier import DossierGeneratorService
from app.services.verification_audit import VerificationAuditService


class _FakeNeo4jResult:
    def __init__(self, rows=None):
        self._rows = rows or []

    def __iter__(self):
        return iter(self._rows)

    def single(self):
        return self._rows[0] if self._rows else None


class _FakeNeo4jSession:
    def __init__(self, nodes: dict[str, dict], rels: set[str] | None = None):
        self._nodes = nodes
        self._rels = rels or set()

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
            return _FakeNeo4jResult([{"outgoing": [], "incoming": []}])
        if "node_id IN $ref_ids" in query:
            ids = [i for i in params.get("ref_ids", []) if i in self._nodes]
            return _FakeNeo4jResult([{"ref_id": i} for i in ids])
        if "relationship_id IN $ref_ids" in query:
            ids = [i for i in params.get("ref_ids", []) if i in self._rels]
            return _FakeNeo4jResult([{"ref_id": i} for i in ids])
        return _FakeNeo4jResult([])


class _FakeNeo4jClient:
    def __init__(self, nodes: dict[str, dict], rels: set[str] | None = None):
        self._nodes = nodes
        self._rels = rels or set()
        self.driver = self
        self.database = "neo4j"

    def session(self, database=None):
        return _FakeNeo4jSession(self._nodes, self._rels)


class TestS12PolicyAndSupersessionGuards(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:", future=True)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, future=True)
        self.db = self.Session()

        run = VerificationRunRecord(
            verification_id="ver_s12_t",
            workflow_id="wf_s12_t",
            business_id="biz_s12_t",
            graph_version="v1",
            status="INVESTIGATING",
        )
        task = InvestigationTaskRecord(
            task_id="task_rev",
            verification_id="ver_s12_t",
            workflow_id="wf_s12_t",
            business_id="biz_s12_t",
            thread_id="revenue_thread",
            thread_type="revenue",
            graph_version="v1",
            status="RUNNING",
            objective="Investigate revenue claims",
            reason="Initial audit",
        )
        self.db.add_all([run, task])
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def _make_ctx(self, nodes: dict[str, dict], rels: set[str] | None = None) -> VerificationToolContext:
        return VerificationToolContext(
            verification_id="ver_s12_t",
            workflow_id="wf_s12_t",
            business_id="biz_s12_t",
            graph_version="v1",
            db=self.db,
            graph_reader=ReadOnlyEvidenceGraphReader(_FakeNeo4jClient(nodes, rels)),
            audit_service=VerificationAuditService(self.db),
            orchestrator=VerificationOrchestratorService(self.db),
            task_id="task_rev",
            thread_id="revenue_thread",
        )

    def test_owner_statement_and_weak_provenance_never_verified(self) -> None:
        ctx = self._make_ctx({
            "NODE-TXN-REL": {"node_id": "NODE-TXN-REL", "node_type": "Transaction", "evidence_classification": "T2"},
            "NODE-TXN-GEN": {"node_id": "NODE-TXN-GEN", "node_type": "Transaction", "evidence_classification": "T2"},
        })
        # 1. OWNER_STATEMENT + VERIFIED + NONE -> OWNER_STATEMENT / QUALIFIED / DOCUMENTATION_GAP
        out_owner = _record_investigation_finding(
            ctx,
            RecordInvestigationFindingInput(
                business_id="biz_s12_t",
                graph_version="v1",
                investigation_task_id="task_rev",
                claim_references=["S12-TXN-REL"],
                supporting_evidence_references=["NODE-TXN-REL"],
                evidence_strength="OWNER_STATEMENT",
                validity_assessment="VALID.",
                consistency_assessment="CONSISTENT.",
                integrity_assessment="NONE",
                finding_status="VERIFIED",
                reasoning_summary="Aravind transfer excluded from revenue per owner.",
                limitations="",
            ),
        )
        self.assertEqual(out_owner["evidence_strength"], "OWNER_STATEMENT")
        self.assertEqual(out_owner["finding_status"], "QUALIFIED")
        self.assertEqual(out_owner["integrity_assessment"], "DOCUMENTATION_GAP")
        self.assertEqual(out_owner["supporting_evidence_refs_csv"], "NODE-TXN-REL")
        rec_owner = self.db.scalar(
            select(InvestigationFindingRecord).where(
                InvestigationFindingRecord.finding_id == out_owner["finding_id"]
            )
        )
        self.assertIn("T4 OWNER_STATEMENT", rec_owner.limitations)

        # 2a. AGENT_INFERENCE + VERIFIED -> QUALIFIED / DOCUMENTATION_GAP
        out_inf = _record_investigation_finding(
            ctx,
            RecordInvestigationFindingInput(
                business_id="biz_s12_t",
                graph_version="v1",
                investigation_task_id="task_rev",
                claim_references=["S12-TXN-INF"],
                supporting_evidence_references=["NODE-TXN-REL"],
                evidence_strength="AGENT_INFERENCE",
                validity_assessment="VALID.",
                consistency_assessment="CONSISTENT.",
                integrity_assessment="NONE",
                finding_status="VERIFIED",
                reasoning_summary="Inferred non-operating transfer.",
            ),
        )
        self.assertEqual(out_inf["finding_status"], "QUALIFIED")
        self.assertEqual(out_inf["integrity_assessment"], "DOCUMENTATION_GAP")

        # 2b. UNSUPPORTED + VERIFIED -> UNRESOLVED / DOCUMENTATION_GAP
        out_unsup = _record_investigation_finding(
            ctx,
            RecordInvestigationFindingInput(
                business_id="biz_s12_t",
                graph_version="v1",
                investigation_task_id="task_rev",
                claim_references=["S12-TXN-UNS"],
                supporting_evidence_references=["NODE-TXN-REL"],
                evidence_strength="UNSUPPORTED",
                validity_assessment="VALID.",
                consistency_assessment="CONSISTENT.",
                integrity_assessment="NONE",
                finding_status="VERIFIED",
                reasoning_summary="Unsupported claim.",
            ),
        )
        self.assertEqual(out_unsup["finding_status"], "UNRESOLVED")
        self.assertEqual(out_unsup["integrity_assessment"], "DOCUMENTATION_GAP")

        # 3. Genuine THIRD_PARTY_CORROBORATED + VERIFIED remains VERIFIED even with owner clar elsewhere
        clar_elsewhere = ClarificationRequestRecord(
            clarification_id="clar_other",
            workflow_id="wf_s12_t",
            verification_id="ver_s12_t",
            task_id="task_rev",
            thread_id="revenue_thread",
            business_id="biz_s12_t",
            affected_record_ids_json=["S12-TXN-REL"],
            ambiguity_description="?",
            possible_interpretations_json=[],
            question_for_business_owner="Explain?",
            required_context="?",
            status="OWNER_RESPONDED",
            requested_by_agent="verification_agent",
            graph_version="v1",
            why_it_matters="?",
        )
        self.db.add(clar_elsewhere)
        self.db.commit()
        out_gen = _record_investigation_finding(
            ctx,
            RecordInvestigationFindingInput(
                business_id="biz_s12_t",
                graph_version="v1",
                investigation_task_id="task_rev",
                claim_references=["S12-TXN-GEN"],
                supporting_evidence_references=["NODE-TXN-GEN"],
                evidence_strength="THIRD_PARTY_CORROBORATED",
                validity_assessment="VALID.",
                consistency_assessment="CONSISTENT.",
                integrity_assessment="NONE",
                finding_status="VERIFIED",
                reasoning_summary="Independently confirmed bank inflow.",
            ),
        )
        self.assertEqual(out_gen["evidence_strength"], "THIRD_PARTY_CORROBORATED")
        self.assertEqual(out_gen["finding_status"], "VERIFIED")
        self.assertEqual(out_gen["integrity_assessment"], "NONE")

    def test_duplicate_t2_transactions_do_not_imply_manipulation_while_genuine_contradiction_can_escalate(self) -> None:
        self.assertIn("CONTRADICTED_BY", VERIFICATION_AGENT_SYSTEM_PROMPT)
        self.assertIn("POTENTIAL_MANIPULATION_INDICATOR", VERIFICATION_AGENT_SYSTEM_PROMPT)

        bank_ref = json.dumps([{"source_id": "S12-DOC-BANK-1", "document_id": "S12-DOC-BANK-1"}])
        other_ref = json.dumps([{"source_id": "S12-DOC-INV-ALT", "document_id": "S12-DOC-INV-ALT"}])
        ctx = self._make_ctx(
            nodes={
                "NODE-TXN-UNK1": {
                    "node_id": "NODE-TXN-UNK1",
                    "node_type": "Transaction",
                    "evidence_classification": "T2",
                    "properties_json": json.dumps({"amount": 7500, "reference_number": "UPI-UNK-12"}),
                    "source_references_json": bank_ref,
                },
                "NODE-TXN-UNK2": {
                    "node_id": "NODE-TXN-UNK2",
                    "node_type": "Transaction",
                    "evidence_classification": "T2",
                    "properties_json": json.dumps({"amount": 7500, "reference_number": "UPI-UNK-12"}),
                    "source_references_json": bank_ref,
                },
                "NODE-INV-ALT": {
                    "node_id": "NODE-INV-ALT",
                    "node_type": "Invoice",
                    "evidence_classification": "T3",
                    "source_references_json": other_ref,
                },
            },
            rels={"NODE-TXN-UNK1:CONTRADICTED_BY:NODE-TXN-UNK2:v1"},
        )

        # 4. Single-source T2 duplicate-candidate transactions -> UNRESOLVED / UNRESOLVED_AMBIGUITY
        out_dup = _record_investigation_finding(
            ctx,
            RecordInvestigationFindingInput(
                business_id="biz_s12_t",
                graph_version="v1",
                investigation_task_id="task_rev",
                claim_references=["S12-TXN-UNK1", "S12-TXN-UNK2"],
                supporting_evidence_references=[
                    "NODE-TXN-UNK1",
                    "NODE-TXN-UNK2",
                    "NODE-TXN-UNK1:CONTRADICTED_BY:NODE-TXN-UNK2:v1",
                ],
                evidence_strength="THIRD_PARTY_CORROBORATED",
                validity_assessment="CONTRADICTED.",
                consistency_assessment="INCONSISTENT.",
                integrity_assessment="POTENTIAL_MANIPULATION_INDICATOR",
                finding_status="DISPUTED",
                reasoning_summary="Duplicate UPI entries.",
            ),
        )
        self.assertEqual(out_dup["finding_status"], "UNRESOLVED")
        self.assertEqual(out_dup["integrity_assessment"], "UNRESOLVED_AMBIGUITY")

        # 5. Genuine independent contradiction involving conflicting Invoice/Document can still escalate
        out_esc = _record_investigation_finding(
            ctx,
            RecordInvestigationFindingInput(
                business_id="biz_s12_t",
                graph_version="v1",
                investigation_task_id="task_rev",
                claim_references=["S12-INV-ALT"],
                supporting_evidence_references=["NODE-TXN-UNK1", "NODE-INV-ALT"],
                evidence_strength="THIRD_PARTY_CORROBORATED",
                validity_assessment="CONTRADICTED.",
                consistency_assessment="INCONSISTENT.",
                integrity_assessment="POTENTIAL_MANIPULATION_INDICATOR",
                finding_status="ESCALATED",
                reasoning_summary="Independent conflicting document.",
            ),
        )
        self.assertEqual(out_esc["finding_status"], "ESCALATED")
        self.assertEqual(out_esc["integrity_assessment"], "POTENTIAL_MANIPULATION_INDICATOR")

    def test_post_clarification_finding_supersedes_pre_clarification_disputed_and_updates_dossier(self) -> None:
        ctx = self._make_ctx({
            "NODE-TXN-UNK1": {"node_id": "NODE-TXN-UNK1", "node_type": "Transaction", "evidence_classification": "T2"},
            "NODE-TXN-UNK2": {"node_id": "NODE-TXN-UNK2", "node_type": "Transaction", "evidence_classification": "T2"},
            "NODE-TXN-OTHER": {"node_id": "NODE-TXN-OTHER", "node_type": "Transaction", "evidence_classification": "T2"},
        })

        # Pre-clarification DISPUTED finding for UNK1/UNK2
        pre_out = _record_investigation_finding(
            ctx,
            RecordInvestigationFindingInput(
                business_id="biz_s12_t",
                graph_version="v1",
                investigation_task_id="task_rev",
                claim_references=["S12-TXN-UNK1", "S12-TXN-UNK2"],
                supporting_evidence_references=["NODE-TXN-UNK1", "NODE-TXN-UNK2"],
                evidence_strength="THIRD_PARTY_CORROBORATED",
                validity_assessment="CONTRADICTED.",
                consistency_assessment="INCONSISTENT.",
                integrity_assessment="POTENTIAL_MANIPULATION_INDICATOR",
                finding_status="DISPUTED",
                reasoning_summary="Pre-clarification disputed duplicate UPI.",
            ),
        )
        # Unrelated claim finding that must NOT be superseded
        other_out = _record_investigation_finding(
            ctx,
            RecordInvestigationFindingInput(
                business_id="biz_s12_t",
                graph_version="v1",
                investigation_task_id="task_rev",
                claim_references=["S12-TXN-OTHER"],
                supporting_evidence_references=["NODE-TXN-OTHER"],
                evidence_strength="THIRD_PARTY_CORROBORATED",
                validity_assessment="VALID.",
                consistency_assessment="CONSISTENT.",
                integrity_assessment="NONE",
                finding_status="VERIFIED",
                reasoning_summary="Separate verified claim.",
            ),
        )

        # Clarification answered partially (UNK1/UNK2 unanswered)
        clar = ClarificationRequestRecord(
            clarification_id="clar_s12",
            workflow_id="wf_s12_t",
            verification_id="ver_s12_t",
            task_id="task_rev",
            thread_id="revenue_thread",
            business_id="biz_s12_t",
            affected_record_ids_json=["S12-TXN-UNK1", "S12-TXN-UNK2"],
            ambiguity_description="?",
            possible_interpretations_json=[],
            question_for_business_owner="Explain UPI?",
            required_context="?",
            status="OWNER_RESPONDED",
            requested_by_agent="verification_agent",
            graph_version="v1",
            why_it_matters="?",
            provenance_json={"answered_claims": [], "unanswered_claims": ["S12-TXN-UNK1", "S12-TXN-UNK2"]},
        )
        self.db.add(clar)
        self.db.commit()

        # 6. Post-clarification UNRESOLVED finding for same claim set
        post_out = _record_investigation_finding(
            ctx,
            RecordInvestigationFindingInput(
                business_id="biz_s12_t",
                graph_version="v1",
                investigation_task_id="task_rev",
                claim_references=["S12-TXN-UNK1", "S12-TXN-UNK2"],
                supporting_evidence_references=["NODE-TXN-UNK1", "NODE-TXN-UNK2"],
                evidence_strength="THIRD_PARTY_CORROBORATED",
                validity_assessment="QUALIFIED.",
                consistency_assessment="INCONSISTENT.",
                integrity_assessment="UNRESOLVED_AMBIGUITY",
                finding_status="UNRESOLVED",
                reasoning_summary="Post-clarification unresolved duplicate UPI.",
                limitations="Owner did not address UNK1/UNK2.",
            ),
        )
        self.db.commit()

        pre_rec = self.db.scalar(
            select(InvestigationFindingRecord).where(
                InvestigationFindingRecord.finding_id == pre_out["finding_id"]
            )
        )
        post_rec = self.db.scalar(
            select(InvestigationFindingRecord).where(
                InvestigationFindingRecord.finding_id == post_out["finding_id"]
            )
        )
        other_rec = self.db.scalar(
            select(InvestigationFindingRecord).where(
                InvestigationFindingRecord.finding_id == other_out["finding_id"]
            )
        )
        self.assertEqual(pre_rec.finding_status, "SUPERSEDED")
        self.assertEqual(post_rec.finding_status, "UNRESOLVED")
        # 8. Different claims are not superseded
        self.assertEqual(other_rec.finding_status, "VERIFIED")

        # 7. Original finding remains accessible in audit history
        hist = list(
            self.db.scalars(
                select(FindingHistoryRecord)
                .where(FindingHistoryRecord.finding_id == pre_out["finding_id"])
                .order_by(FindingHistoryRecord.id)
            ).all()
        )
        self.assertEqual(len(hist), 2)
        self.assertEqual((hist[0].previous_status, hist[0].new_status), ("NONE", "DISPUTED"))
        self.assertEqual((hist[1].previous_status, hist[1].new_status), ("DISPUTED", "SUPERSEDED"))
        self.assertIn(post_out["finding_id"], hist[1].change_reason)

        # 9. Dossier contains only the current effective finding for superseded claims
        dossier = DossierGeneratorService(self.db).generate_and_persist(
            verification_id="ver_s12_t",
            graph_version="v1",
        )
        self.assertNotIn(pre_out["finding_id"], dossier.section_5_discrepancies_and_integrity)
        self.assertIn(post_out["finding_id"], dossier.section_5_discrepancies_and_integrity)
        self.assertIn(post_out["finding_id"], dossier.section_6_evidence_gaps_and_limitations)
        self.assertIn(other_out["finding_id"], dossier.section_2_verified_evidence)
