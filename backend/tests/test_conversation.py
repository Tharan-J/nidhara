import uuid
from unittest.mock import patch
from fastapi.testclient import TestClient

from app.main import app
from app.agents.intake import IntakeExtractionOutput, handle_conversational_turn
from app.agents.orchestrator import run_conversational_orchestrator
from app.db.session import SessionLocal
from app.db.models import Business, ConversationSession, ConversationTurn
from app.schemas.state import (
    ClarificationRequirement,
    OrchestratorFindings,
    OrchestratorRequest,
)
from app.services.graph_store import load_graph_view


def _create_test_business() -> str:
    db = SessionLocal()
    try:
        uid = uuid.uuid4()
        db.add(Business(user_id=uid, name="Meena Rice Depot", sector="retail"))
        db.commit()
        return str(uid)
    finally:
        db.close()


def test_multi_turn_kumar_stores_conversation_and_idempotency():
    user_id = _create_test_business()
    db = SessionLocal()

    # Deterministic mock LLM outputs for each turn
    nlu_outputs = [
        IntakeExtractionOutput(
            intent="record_transaction",
            item="rice",
            counterparty="Kumar Stores",
        ),
        IntakeExtractionOutput(
            intent="record_transaction",
            amount=4500.0,
        ),
        IntakeExtractionOutput(
            intent="record_transaction",
            payment_status="credit_receivable",
            due_date_text="next week",
        ),
    ]
    nlu_iter = iter(nlu_outputs)

    def fake_call_llm(agent_name, messages, session_id=None, response_model=None, temperature=None):
        if agent_name == "intake_nlu":
            return next(nlu_iter), True
        if agent_name == "intake_response":
            return "Recorded your ₹4,500 credit sale of rice to Kumar Stores (payable next week).", True
        if agent_name == "evidence_extraction":
            from app.services.ingestion import ExtractionSchema
            return (
                ExtractionSchema(
                    document_type="receivable",
                    amount="4500",
                    date="next week",
                    counterparty_name="Kumar Stores",
                    direction="in",
                    description="50 kg rice sold on credit to Kumar Stores",
                    confidence="medium",
                ),
                True,
            )
        return None, False

    try:
        with patch("app.agents.intake.call_llm", side_effect=fake_call_llm), patch(
            "app.services.ingestion.call_llm", side_effect=fake_call_llm
        ):
            # Turn 1: Incomplete claim -> Intake asks for amount/details, Evidence NOT called
            t1 = handle_conversational_turn(
                db,
                user_id=user_id,
                user_text="I sold rice to Kumar Stores.",
                idempotency_key="turn-1-key",
            )
            conv_id = t1["conversation_id"]
            assert t1["status"] == "awaiting_user_input"
            assert t1["agents_executed"] == []
            assert t1["completeness"]["transaction_complete"] is False
            assert t1["completeness"]["evidence_complete"] is False
            assert "amount" in t1["missing_fields"]
            assert load_graph_view(user_id=user_id, db=db).node_count() == 0

            # Duplicate Turn 1 with same idempotency_key -> returns cached payload, no extra turn
            t1_dup = handle_conversational_turn(
                db,
                user_id=user_id,
                user_text="I sold rice to Kumar Stores.",
                conversation_id=conv_id,
                idempotency_key="turn-1-key",
            )
            assert t1_dup["turn_id"] == t1["turn_id"]
            assert (
                db.query(ConversationTurn)
                .filter(ConversationTurn.conversation_id == uuid.UUID(conv_id))
                .count()
                == 2
            )

            # Turn 2: Amount provided -> asks only for payment_status (cash vs pay later)
            t2 = handle_conversational_turn(
                db,
                user_id=user_id,
                user_text="50 kg for 4500 rupees.",
                conversation_id=conv_id,
                idempotency_key="turn-2-key",
            )
            assert t2["status"] == "awaiting_user_input"
            assert t2["missing_fields"] == ["payment_status"]
            assert "cash" in t2["assistant_reply"].lower() or "pay later" in t2["assistant_reply"].lower()
            assert load_graph_view(user_id=user_id, db=db).node_count() == 0

            # Turn 3: Payment status provided -> Orchestrator runs evidence + readiness_coach + receivables_monitor (NOT lsp)
            t3 = handle_conversational_turn(
                db,
                user_id=user_id,
                user_text="They will pay next week.",
                conversation_id=conv_id,
                idempotency_key="turn-3-key",
            )
            assert t3["status"] == "completed"
            assert t3["completeness"]["transaction_complete"] is True
            assert "evidence" in t3["agents_executed"]
            assert "readiness_coach" in t3["agents_executed"]
            assert "receivables_monitor" in t3["agents_executed"]
            assert "lsp" not in t3["agents_executed"]
            # Distinct IDs
            assert len({t3["conversation_id"], t3["turn_id"], t3["workflow_id"]}) == 3
            assert load_graph_view(user_id=user_id, db=db).node_count() == 1
    finally:
        db.close()


def test_uploaded_photo_is_not_blocked_by_missing_fields():
    user_id = _create_test_business()
    db = SessionLocal()
    try:
        with patch("app.agents.intake.call_llm", return_value=(IntakeExtractionOutput(intent="record_transaction"), True)), patch(
            "app.agents.intake.run_conversational_orchestrator"
        ) as mock_orch:
            mock_orch.return_value = OrchestratorFindings(
                workflow_id=str(uuid.uuid4()),
                status="clarification_required",
                agents_executed=["evidence", "readiness_coach"],
                evidence_node_ids=[str(uuid.uuid4())],
                clarification_requirements=[
                    ClarificationRequirement(
                        exchange_id=str(uuid.uuid4()),
                        raised_by="readiness_coach",
                        question="What was the total amount on this bill?",
                    )
                ],
            )
            res = handle_conversational_turn(
                db,
                user_id=user_id,
                user_text="Uploaded receipt photo",
                source_type="invoice_photo",
                media_url="/media/test.jpg",
            )
            assert mock_orch.called
            assert res["status"] == "clarification_required"
            assert res["agents_executed"] == ["evidence", "readiness_coach"]
    finally:
        db.close()


def test_orchestrator_conditional_routing_loan_and_receivables():
    user_id = _create_test_business()

    with patch("app.agents.graph.lsp_node") as mock_lsp, patch(
        "app.agents.graph.evidence_node"
    ) as mock_ev, patch("app.agents.graph.receivables_monitor_node") as mock_rec:
        mock_lsp.return_value = {
            "purpose_classification": "working_capital",
            "prudence_decision": "recommend_collect_first",
            "prudence_details": {},
            "eligibility_result": None,
            "dossier_draft": None,
            "completed_nodes": ["lsp"],
        }
        loan_findings = run_conversational_orchestrator(
            OrchestratorRequest(
                conversation_id=str(uuid.uuid4()),
                turn_id=str(uuid.uuid4()),
                workflow_id=str(uuid.uuid4()),
                user_id=user_id,
                intent="loan_inquiry",
                collected_context={"stated_purpose": "working capital"},
            )
        )
        assert loan_findings.agents_executed == ["lsp"]
        assert not mock_ev.called
        assert not mock_rec.called

        mock_rec.return_value = {"receivables_result": [], "completed_nodes": ["receivables_monitor"]}
        rec_findings = run_conversational_orchestrator(
            OrchestratorRequest(
                conversation_id=str(uuid.uuid4()),
                turn_id=str(uuid.uuid4()),
                workflow_id=str(uuid.uuid4()),
                user_id=user_id,
                intent="receivables_inquiry",
            )
        )
        assert rec_findings.agents_executed == ["receivables_monitor"]


def test_conversation_http_endpoints_and_admin_trace():
    client = TestClient(app)
    uid = _create_test_business()
    with patch(
        "app.agents.intake.call_llm",
        return_value=(IntakeExtractionOutput(intent="general_greeting", natural_greeting_reply="Namaste! How can I help?"), True),
    ):
        resp = client.post(
            "/conversations/message",
            json={"user_id": uid, "text": "Hello", "idempotency_key": "http-1"},
        )
    assert resp.status_code == 200
    body = resp.json()
    cid = body["conversation_id"]
    assert body["assistant_reply"] == "Namaste! How can I help?"

    get_resp = client.get(f"/conversations/{cid}")
    assert get_resp.status_code == 200
    assert len(get_resp.json()["turns"]) == 2

    from app.core.auth import create_admin_token
    token = create_admin_token(email="admin@test.local", role="ADMIN")
    trace_resp = client.get(
        f"/api/v1/admin/conversations/{cid}/trace",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert trace_resp.status_code == 200
    assert trace_resp.json()["conversation"]["conversation_id"] == cid
