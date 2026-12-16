from datetime import date, datetime, timezone
import networkx as nx

from app.schemas.state import EvidenceNode
from app.services.graph_store import EvidenceGraphView
from app.services.ingestion import (
    normalize_amount,
    normalize_date,
    normalize_counterparty,
    stage_4_assign_tier,
    stage_5_link_corroborations,
)
from app.agents.lsp import evaluate_scheme_rules
from app.agents.receivables_monitor import compute_samadhaan_interest
from app.db.models import Scheme


def test_normalize_amount_indian_and_devanagari():
    assert normalize_amount("₹12,500/-") == (12500.0, None)
    assert normalize_amount("Rs. 4,200.50") == (4200.5, None)
    assert normalize_amount("१२५००") == (12500.0, None)
    val, flag = normalize_amount("unclear")
    assert val is None and flag == "amount_parse_failed"


def test_normalize_date_formats_and_inferred_year():
    ts = datetime(2026, 12, 16, tzinfo=timezone.utc)
    assert normalize_date("15/11/2026", ts) == (date(2026, 11, 15), None)
    assert normalize_date("05-10-2026", ts) == (date(2026, 10, 5), None)
    d, flag = normalize_date("14/08", ts)
    assert d == date(2026, 8, 14) and flag == "date_year_inferred"


def test_normalize_counterparty_honorifics():
    cp, flag = normalize_counterparty("M/s Sri Ganesh   Textiles", "00000000-0000-0000-0000-000000000001", db=None)
    assert cp == "ganesh textiles"
    assert flag is None


def test_tier_assignment_rules():
    assert stage_4_assign_tier("bank_integration", "high") == "T1_source_attested"
    assert stage_4_assign_tier("invoice_photo", "medium") == "T2_owner_documentary"
    assert stage_4_assign_tier("invoice_photo", "low") == "T3_self_declared"
    assert stage_4_assign_tier("voice_note", "high") == "T3_self_declared"
    assert stage_4_assign_tier("invoice_photo", "high", extraction_failed=True) == "T3_self_declared"


def test_corroboration_linking():
    g = nx.DiGraph()
    g.add_node(
        "n1",
        tier="T1_source_attested",
        category="revenue",
        amount=10000.0,
        date="2026-11-10",
        counterparty_normalized="ganesh textiles",
    )
    view = EvidenceGraphView(g)
    assert not hasattr(view, "add_node")
    assert not hasattr(view, "save")

    n2 = EvidenceNode(
        node_id="n2",
        tier="T2_owner_documentary",
        category="revenue",
        amount=10100.0,  # within 2%
        date=date(2026, 11, 12),  # within 3 days
        counterparty_normalized="shri ganesh textiles",  # token_sort_ratio >= 80
        source_type="invoice_photo",
        created_at=datetime.now(timezone.utc),
        last_modified_by="evidence_agent",
    )
    edges = stage_5_link_corroborations(n2, view)
    assert len(edges) == 1
    assert edges[0][0] == "n2" and edges[0][1] == "n1"
    assert edges[0][2]["relation"] == "corroborates"


def test_eligibility_evaluator():
    scheme = Scheme(
        scheme_code="PMMY_KISHORE",
        scheme_name="Mudra Kishore",
        eligibility_rules_json=[
            {"field": "sector", "operator": "IN", "value": ["tailoring", "dairy"], "label": "Sector"},
            {"field": "requested_amount", "operator": "RANGE", "value": {"min": 50001, "max": 500000}, "label": "Amount"},
            {"field": "has_pan", "operator": "REQUIRES", "value": True, "label": "PAN"},
        ],
    )
    res_ok = evaluate_scheme_rules(scheme, {"sector": "tailoring", "requested_amount": 150000, "has_pan": True})
    assert res_ok["eligible"] is True
    assert res_ok["rules_met"] == 3

    res_fail = evaluate_scheme_rules(scheme, {"sector": "tailoring", "requested_amount": 30000, "has_pan": False})
    assert res_fail["eligible"] is False
    assert res_fail["rules_met"] == 1


def test_samadhaan_interest_math():
    interest = compute_samadhaan_interest(100000.0, 60)
    assert interest > 0
    assert abs(interest - round(100000.0 * 3.0 * 0.0675 * (60 / 365.0), 2)) < 0.01
