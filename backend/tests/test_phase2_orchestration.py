import uuid
from datetime import date, datetime, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.agents.graph import build_orchestrator_graph
from app.agents.intake import IntakeExtractionOutput, handle_conversational_turn
from app.agents.lsp import DossierNarrativeResult, PrudenceCheckResult, PurposeClassificationResult
from app.agents.orchestrator import run_langgraph_workflow
from app.db.models import (
    AgentTrace,
    Business,
    Clarification,
    CollectionSession,
    ConversationSession,
    ConversationTurn,
    CounterpartyAlias,
    EvidenceGraph,
    Receivable,
    UploadedDocument,
    WorkflowExecution,
)
from app.db.session import SessionLocal
from app.main import app
from app.schemas.state import EvidenceNode
from app.services.business_intelligence import compute_business_intelligence
from app.services.collection import (
    DocumentClassificationAndExtraction,
    ExtractedTransactionItem,
)
from app.services.graph_store import EvidenceGraphManager, EvidenceGraphView, load_graph_view
from app.services.ingestion import ExtractionSchema


def _cleanup_user(user_id: str) -> None:
    uid = uuid.UUID(user_id)
    db = SessionLocal()
    try:
        sess_ids = [
            s.conversation_id
            for s in db.query(ConversationSession).filter(ConversationSession.user_id == uid).all()
        ]
        if sess_ids:
            db.query(ConversationTurn).filter(ConversationTurn.conversation_id.in_(sess_ids)).delete(
                synchronize_session=False
            )
        db.query(ConversationSession).filter(ConversationSession.user_id == uid).delete()
        db.query(UploadedDocument).filter(UploadedDocument.user_id == uid).delete()
        db.query(CollectionSession).filter(CollectionSession.user_id == uid).delete()
        db.query(Clarification).filter(Clarification.user_id == uid).delete()
        db.query(Receivable).filter(Receivable.user_id == uid).delete()
        db.query(CounterpartyAlias).filter(CounterpartyAlias.user_id == uid).delete()
        db.query(EvidenceGraph).filter(EvidenceGraph.user_id == uid).delete()
        db.query(AgentTrace).filter(AgentTrace.business_id == uid).delete()
        db.query(WorkflowExecution).filter(WorkflowExecution.business_id == uid).delete()
        db.query(Business).filter(Business.user_id == uid).delete()
        db.commit()
    finally:
        db.close()


def _create_biz(name: str = "Phase2 Test Store", sector: str = "retail") -> str:
    db = SessionLocal()
    try:
        uid = uuid.uuid4()
        db.add(
            Business(
                user_id=uid,
                name=name,
                owner_name="Test Owner",
                sector=sector,
                constitution="Proprietorship",
            )
        )
        db.commit()
        return str(uid)
    finally:
        db.close()


def test_corrupted_and_empty_file_rejected():
    client = TestClient(app)
    uid = _create_biz()
    try:
        empty = client.post(
            "/documents/upload",
            data={"user_id": uid},
            files={"file": ("empty.pdf", b"", "application/pdf")},
        )
        assert empty.status_code == 400

        bad_pdf = client.post(
            "/documents/upload",
            data={"user_id": uid},
            files={"file": ("broken.pdf", b"NOT_A_PDF", "application/pdf")},
        )
        assert bad_pdf.status_code == 400
    finally:
        _cleanup_user(uid)


def test_collection_does_not_invoke_lsp_and_bi_is_deterministic():
    client = TestClient(app)
    uid = _create_biz("Meena Textiles", "tailoring")

    def fake_doc_llm(*, agent_name, messages, session_id=None, response_model=None, temperature=None):
        if agent_name == "document_classifier_extractor":
            return (
                DocumentClassificationAndExtraction(
                    document_category="bank_statement",
                    confidence="high",
                    summary="Bank statement",
                    transactions=[
                        ExtractedTransactionItem(
                            category="revenue",
                            amount="30000",
                            date="10/11/2026",
                            counterparty_name="Apex Boutique",
                            direction="in",
                            description="Uniform order",
                        ),
                        ExtractedTransactionItem(
                            category="expense",
                            amount="12000",
                            date="12/11/2026",
                            counterparty_name="Fabric Mart",
                            direction="out",
                            description="Cotton fabric",
                        ),
                    ],
                ),
                True,
            )
        return None, False

    try:
        with patch("app.services.collection.call_llm", side_effect=fake_doc_llm):
            up = client.post(
                "/documents/upload",
                data={"user_id": uid},
                files={"file": ("stmt.pdf", b"%PDF-1.4 valid", "application/pdf")},
            )
            assert up.status_code == 200

        with patch("app.agents.graph.lsp_node") as mock_lsp:
            comp = client.post(f"/collection/{uid}/complete")
            assert comp.status_code == 200
            data = comp.json()
            assert data["status"] == "completed"
            assert "lsp" not in data["agents_executed"]
            assert not mock_lsp.called

        # Business Intelligence deterministic calculations + no LSP + no collection restart
        db = SessionLocal()
        try:
            bi = compute_business_intelligence(uid, db, reference_date=date(2026, 11, 20))
            assert bi["totals"]["revenue_inr"] == 30000.0
            assert bi["totals"]["expense_inr"] == 12000.0
            assert bi["totals"]["approximate_profit_inr"] == 18000.0
            assert bi["provenance_breakdown"]["tier_counts"]["T1_source_attested"] == 2
            assert bi["top_cost_centres"][0]["cost_centre"] == "Fabric Mart"
        finally:
            db.close()

        # Conversational BI query
        with patch(
            "app.agents.intake.call_llm",
            side_effect=[
                (IntakeExtractionOutput(intent="business_intelligence"), True),
                ("Your revenue is ₹30,000, expenses ₹12,000, approximate profit ₹18,000 (T1 bank-attested).", True),
            ],
        ):
            bi_resp = client.post(
                "/conversations/message",
                json={"user_id": uid, "text": "What is my approximate profit?"},
            )
            assert bi_resp.status_code == 200
            body = bi_resp.json()
            assert body["agents_executed"] == ["business_intelligence"]
            assert "lsp" not in body["agents_executed"]
            assert "evidence" not in body["agents_executed"]
    finally:
        _cleanup_user(uid)


def test_loan_intent_activates_lsp_and_dossier_requires_explicit_intent():
    client = TestClient(app)
    uid = _create_biz("Kavi Tailoring", "tailoring")
    try:
        with patch(
            "app.agents.lsp.call_llm",
            side_effect=[
                (PurposeClassificationResult(purpose="working_capital_timing", requested_amount=50000.0), True),
                (PrudenceCheckResult(decision="proceed_to_eligibility", rationale="Proceed"), True),
                (DossierNarrativeResult(summary="Summary", strengths=[], gaps=[], recommendation_context="Ok"), True),
                (PurposeClassificationResult(purpose="working_capital_timing", requested_amount=50000.0), True),
                (PrudenceCheckResult(decision="proceed_to_eligibility", rationale="Proceed"), True),
                (DossierNarrativeResult(summary="Summary", strengths=[], gaps=[], recommendation_context="Ok"), True),
            ],
        ), patch(
            "app.agents.intake.call_llm",
            side_effect=[
                (IntakeExtractionOutput(intent="loan_inquiry", stated_purpose="working capital", requested_amount=50000.0), True),
                ("We checked your loan eligibility.", True),
                (IntakeExtractionOutput(intent="dossier_request", stated_purpose="working capital", requested_amount=50000.0), True),
                ("Prepared your dossier draft.", True),
            ],
        ):
            r1 = client.post(
                "/conversations/message",
                json={"user_id": uid, "text": "I need a 50000 loan for working capital"},
            )
            assert r1.status_code == 200
            d1 = r1.json()
            assert d1["agents_executed"] == ["lsp"]
            assert d1["findings"]["lsp_summary"]["dossier_draft"] is None

            r2 = client.post(
                "/conversations/message",
                json={
                    "user_id": uid,
                    "conversation_id": d1["conversation_id"],
                    "text": "Please generate my loan dossier now",
                },
            )
            assert r2.status_code == 200
            d2 = r2.json()
            assert d2["agents_executed"] == ["lsp"]
            assert d2["findings"]["lsp_summary"]["dossier_draft"] is not None
    finally:
        _cleanup_user(uid)


def test_clarification_pause_multi_round_resume_with_photo_and_restart_survival():
    client = TestClient(app)
    uid = _create_biz("Raja Dairy", "dairy")
    wf_id = str(uuid.uuid4())
    try:
        # 1. Start workflow with missing amount -> Readiness Coach pauses at intake interrupt()
        with patch(
            "app.services.ingestion.call_llm",
            return_value=(
                ExtractionSchema(
                    document_type="revenue",
                    amount=None,
                    date="10/11/2026",
                    counterparty_name="City Dairy",
                    direction="in",
                    description="Bulk milk sale",
                    confidence="medium",
                ),
                True,
            ),
        ):
            out1 = run_langgraph_workflow(
                workflow_id=wf_id,
                workflow_type="transaction_ingest",
                user_id=uid,
                raw_input={"source_type": "manual_text", "text": "Sold milk to City Dairy"},
            )
            assert out1["status"] == "clarification_required"
            ex1 = out1["clarification"]["questions"][0]
            node_id = ex1["related_node_id"]

        # Simulate backend restart: compile a fresh LangGraph instance from PostgresSaver
        fresh_graph = build_orchestrator_graph(with_checkpointer=True)
        snap = fresh_graph.get_state({"configurable": {"thread_id": wf_id}})
        assert snap.next  # Checkpoint persisted in PostgreSQL!

        # 2. Round 1: Owner answers with amount=15000 (T4 >= 10000 -> Readiness Coach asks for photo!)
        r_round1 = client.post(
            f"/clarifications/{ex1['exchange_id']}/answer",
            json={"owner_response": "15000 rupees", "corrected_amount": 15000.0},
        )
        assert r_round1.status_code == 200
        d1 = r_round1.json()
        assert d1["session_id"] == wf_id
        assert d1["status"] == "clarification_required"
        ex2 = d1["clarification"]["questions"][0]

        # 3. Round 2: Owner provides supporting photo -> upgrades tier to T3_owner_documentary & completes!
        r_round2 = client.post(
            f"/clarifications/{ex2['exchange_id']}/answer",
            json={
                "owner_response": "Here is the receipt photo",
                "supporting_photo_provided": True,
            },
        )
        assert r_round2.status_code == 200
        d2 = r_round2.json()
        assert d2["session_id"] == wf_id
        assert d2["status"] == "resumed_and_completed"
        assert d2["resolution"] == "tier_upgraded"

        db = SessionLocal()
        try:
            node = load_graph_view(uid, db).get_node(node_id)
            assert node["amount"] == 15000.0
            assert node["tier"] == "T3_owner_documentary"
            wf_row = db.query(WorkflowExecution).filter(WorkflowExecution.workflow_id == uuid.UUID(wf_id)).first()
            assert wf_row.status == "COMPLETED"
        finally:
            db.close()
    finally:
        _cleanup_user(uid)


def test_agent_boundaries_and_failed_workflow_status():
    uid = _create_biz()
    wf_id = str(uuid.uuid4())
    try:
        # Read-only EvidenceGraphView has no mutation methods
        view = EvidenceGraphView(load_graph_view(uid, SessionLocal())._graph)
        for attr in ("add_node", "update_node", "add_edge", "save"):
            assert not hasattr(view, attr)

        # Failed stage marks WorkflowExecution as FAILED (never COMPLETED)
        with patch("app.agents.evidence.EvidenceGraphManager", side_effect=RuntimeError("db write error")):
            try:
                run_langgraph_workflow(
                    workflow_id=wf_id,
                    workflow_type="transaction_ingest",
                    user_id=uid,
                    raw_input={"source_type": "manual_text", "text": "test"},
                )
                assert False, "Expected RuntimeError"
            except RuntimeError:
                pass

        db = SessionLocal()
        try:
            wf_row = db.query(WorkflowExecution).filter(WorkflowExecution.workflow_id == uuid.UUID(wf_id)).first()
            assert wf_row is not None
            assert wf_row.status == "FAILED"
            assert "RuntimeError" in (wf_row.error_message or "")
        finally:
            db.close()
    finally:
        _cleanup_user(uid)
