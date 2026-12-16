import uuid
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.agents.intake import IntakeExtractionOutput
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
from app.services.business_intelligence import compute_business_intelligence, resolve_period
from app.services.graph_store import EvidenceGraphManager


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


def _create_biz_with_sample_graph() -> tuple[str, str]:
    uid = str(uuid.uuid4())
    uid_obj = uuid.UUID(uid)
    db = SessionLocal()
    try:
        db.add(Business(user_id=uid_obj, name="Sri Lakshmi Mills", owner_name="Lakshmi", sector="tailoring"))
        db.commit()

        mgr = EvidenceGraphManager(user_id=uid, db=db)
        now = datetime.now(timezone.utc)

        # T1 bank revenue (Nov 2026)
        mgr.add_node(
            EvidenceNode(
                node_id="n_t1_rev",
                tier="T1_source_attested",
                category="revenue",
                amount=40000.0,
                date=date(2026, 11, 15),
                counterparty_raw="Apex Garments",
                counterparty_normalized="apex garments",
                direction="in",
                description="Uniform stitching batch",
                source_type="bank_statement",
                media_url="/media/stmt.pdf",
                created_at=now,
                last_modified_by="evidence_agent",
            )
        )
        # T3 invoice corroborating n_t1_rev -> must NOT be double counted!
        mgr.add_node(
            EvidenceNode(
                node_id="n_t3_corrob",
                tier="T3_owner_documentary",
                category="revenue",
                amount=40000.0,
                date=date(2026, 11, 15),
                counterparty_raw="Apex Garments",
                counterparty_normalized="apex garments",
                direction="in",
                description="Invoice #101",
                source_type="sales_invoice",
                media_url="/media/inv101.png",
                created_at=now,
                last_modified_by="evidence_agent",
            )
        )
        mgr.add_edge("n_t3_corrob", "n_t1_rev", relation="corroborates", score=1.0)

        # Conflicting corroborated pair (> 2% difference) -> flagged in conflicting_records
        mgr.add_node(
            EvidenceNode(
                node_id="n_t1_conf",
                tier="T1_source_attested",
                category="revenue",
                amount=10000.0,
                date=date(2026, 12, 5),
                counterparty_raw="Meena Boutique",
                counterparty_normalized="meena boutique",
                direction="in",
                description="Blouse order",
                source_type="bank_statement",
                created_at=now,
                last_modified_by="evidence_agent",
            )
        )
        mgr.add_node(
            EvidenceNode(
                node_id="n_t4_conf",
                tier="T4_self_declared",
                category="revenue",
                amount=12000.0,
                date=date(2026, 12, 5),
                counterparty_raw="Meena Boutique",
                counterparty_normalized="meena boutique",
                direction="in",
                description="Blouse order cash",
                source_type="voice_note",
                created_at=now,
                last_modified_by="evidence_agent",
            )
        )
        mgr.add_edge("n_t4_conf", "n_t1_conf", relation="corroborates", score=0.95)

        # Recurring T3 expenses across Nov & Dec 2026
        mgr.add_node(
            EvidenceNode(
                node_id="n_exp_nov",
                tier="T3_owner_documentary",
                category="expense",
                amount=15000.0,
                date=date(2026, 11, 10),
                counterparty_raw="Fabric Mart",
                counterparty_normalized="fabric mart",
                direction="out",
                description="Raw Material: Cotton",
                source_type="purchase_invoice",
                created_at=now,
                last_modified_by="evidence_agent",
            )
        )
        mgr.add_node(
            EvidenceNode(
                node_id="n_exp_dec",
                tier="T3_owner_documentary",
                category="expense",
                amount=18000.0,
                date=date(2026, 12, 8),
                counterparty_raw="Fabric Mart",
                counterparty_normalized="fabric mart",
                direction="out",
                description="Raw Material: Silk",
                source_type="purchase_invoice",
                created_at=now,
                last_modified_by="evidence_agent",
            )
        )
        mgr.save()

        # Receivables (one 45 days overdue, one 75 days overdue from same customer -> repeat late)
        db.add(
            Receivable(
                receivable_id=uuid.uuid4(),
                user_id=uid_obj,
                amount=8000.0,
                counterparty="Ramesh Stores",
                direction_class="A_individual",
                due_date=date(2026, 11, 1),
                status="flagged",
            )
        )
        db.add(
            Receivable(
                receivable_id=uuid.uuid4(),
                user_id=uid_obj,
                amount=12000.0,
                counterparty="Ramesh Stores",
                direction_class="A_individual",
                due_date=date(2026, 10, 1),
                status="reminder_sent",
            )
        )
        db.commit()
        return uid, str(uuid.uuid4())
    finally:
        db.close()


def test_fy_and_custom_period_resolution():
    fy = resolve_period("this_fy", reference_date=date(2026, 12, 16))
    assert fy["start_date"] == date(2026, 4, 1)
    assert fy["end_date"] == date(2026, 12, 16)

    fy_jan = resolve_period("this_fy", reference_date=date(2026, 2, 10))
    assert fy_jan["start_date"] == date(2025, 4, 1)

    last_fy = resolve_period("last_fy", reference_date=date(2026, 12, 16))
    assert last_fy["start_date"] == date(2025, 4, 1)
    assert last_fy["end_date"] == date(2026, 3, 31)

    custom = resolve_period(start_date="2026-11-01", end_date="2026-11-30")
    assert custom["start_date"] == date(2026, 11, 1)
    assert custom["end_date"] == date(2026, 11, 30)


def test_bi_deduplication_conflicts_provenance_ageing_and_charts():
    uid, _ = _create_biz_with_sample_graph()
    client = TestClient(app)
    try:
        db = SessionLocal()
        try:
            bi = compute_business_intelligence(uid, db, reference_date=date(2026, 12, 16))
            # Corroborated 40,000 + 10,000 = 50,000 (NOT 40k+40k+10k+12k!)
            assert bi["totals"]["revenue_inr"] == 50000.0
            assert bi["totals"]["expense_inr"] == 33000.0
            assert bi["totals"]["estimated_profit_inr"] == 17000.0
            assert bi["totals"]["cash_inflows_inr"] == 50000.0
            assert bi["totals"]["cash_outflows_inr"] == 33000.0
            assert bi["totals"]["net_cash_movement_inr"] == 17000.0
            # Conflicting corroborated pair detected -> verified_profit_inr must be None
            assert len(bi["conflicting_records"]) == 1
            assert bi["totals"]["verified_profit_inr"] is None
            assert bi["totals"]["profit_status"] == "estimated"
            # Recurring supplier detected
            assert bi["expense_intelligence"]["recurring_expenses"][0]["supplier"] == "Fabric Mart"
            # Receivables ageing & repeat late customer
            assert bi["receivables_intelligence"]["overdue_amount_inr"] == 20000.0
            assert bi["receivables_intelligence"]["ageing_buckets"]["31_60"] == 8000.0
            assert bi["receivables_intelligence"]["ageing_buckets"]["61_90"] == 12000.0
            assert bi["receivables_intelligence"]["repeat_late_customers"][0]["counterparty"] == "Ramesh Stores"
            # Charts match calculations
            assert sum(pt["amount_inr"] for pt in bi["charts"]["revenue_over_time"]) == 50000.0
        finally:
            db.close()

        # HTTP endpoints + tier filter + user isolation
        r_rev = client.get(f"/bi/{uid}/revenue", params={"start_date": "2026-11-01", "end_date": "2026-11-30"})
        assert r_rev.status_code == 200
        assert r_rev.json()["revenue"]["total_inr"] == 40000.0

        r_tier = client.get(f"/bi/{uid}", params={"tier": "T3_owner_documentary"})
        assert r_tier.status_code == 200
        assert r_tier.json()["totals"]["expense_inr"] == 33000.0

        r_charts = client.get(f"/bi/{uid}/charts")
        assert r_charts.status_code == 200
        assert len(r_charts.json()["charts"]["monthly_comparison"]) == 2

        # Missing data not treated as zero for empty future period
        r_empty = client.get(f"/bi/{uid}", params={"start_date": "2027-01-01", "end_date": "2027-01-31"})
        assert r_empty.status_code == 200
        assert r_empty.json()["has_any_data"] is False
        assert r_empty.json()["totals"]["profit_status"] == "insufficient_data"
        assert r_empty.json()["revenue_intelligence"]["growth_pct"] is None

        # User isolation: unknown UUID returns 404
        r_404 = client.get(f"/bi/{uuid.uuid4()}")
        assert r_404.status_code == 404
    finally:
        _cleanup_user(uid)


def test_conversational_bi_followup_ambiguity_and_agent_isolation():
    uid, _ = _create_biz_with_sample_graph()
    client = TestClient(app)
    try:
        with patch("app.agents.graph.lsp_node") as mock_lsp, patch(
            "app.agents.graph.evidence_node"
        ) as mock_ev, patch("app.agents.graph.readiness_coach_node") as mock_rc, patch(
            "app.agents.intake.call_llm",
            side_effect=[
                # Turn 1: Ambiguous BI query -> Intake asks clarification
                (IntakeExtractionOutput(intent="business_intelligence"), True),
                # Turn 2: Specific revenue query for last_month
                (IntakeExtractionOutput(intent="business_intelligence", bi_metric="revenue", bi_period="last_month"), True),
                ("Your recorded revenue last month was ₹40,000.", True),
                # Turn 3: Follow-up "What about this month?" -> preserves bi_metric="revenue"
                (IntakeExtractionOutput(intent="general_greeting", bi_period="this_month"), True),
                ("This month's recorded revenue is ₹10,000.", True),
            ],
        ):
            t1 = client.post("/conversations/message", json={"user_id": uid, "text": "How much was it?"})
            assert t1.status_code == 200
            assert t1.json()["status"] == "awaiting_user_input"
            cid = t1.json()["conversation_id"]

            t2 = client.post(
                "/conversations/message",
                json={"user_id": uid, "conversation_id": cid, "text": "How much did I earn last month?"},
            )
            assert t2.status_code == 200
            assert t2.json()["agents_executed"] == ["business_intelligence"]

            t3 = client.post(
                "/conversations/message",
                json={"user_id": uid, "conversation_id": cid, "text": "What about this month?"},
            )
            assert t3.status_code == 200
            assert t3.json()["agents_executed"] == ["business_intelligence"]

            assert not mock_lsp.called
            assert not mock_ev.called
            assert not mock_rc.called
    finally:
        _cleanup_user(uid)
