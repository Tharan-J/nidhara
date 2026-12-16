import uuid
from collections import defaultdict
from typing import Any, Optional
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agents.lsp import run_lsp_sequence, evaluate_scheme_rules, _compute_graph_stats
from app.db.models import Business, Clarification, Dossier, Receivable, Scheme
from app.services.charts import generate_all_dossier_charts
from app.services.graph_store import load_graph_view

DISCLAIMER_TEXT = (
    "Nidhara does not independently verify this evidence. It reflects owner-provided and "
    "system-corroborated information, tiered by source as shown above. Final appraisal and "
    "verification remain the lender's responsibility."
)


class DossierOutput(BaseModel):
    identity: dict[str, Any]
    business_in_evidence: Optional[dict[str, Any]] = None
    the_ask: dict[str, Any]
    financial_snapshot: Optional[dict[str, Any]] = None
    evidence_strength: dict[str, Any]
    visualizations: dict[str, str]
    scheme_fit: Optional[list[dict[str, Any]]] = None
    receivables_context: Optional[dict[str, Any]] = None
    clarification_summary: str
    lsp_narrative: dict[str, Any]
    disclaimer: str = DISCLAIMER_TEXT


def assemble_dossier(
    user_id: str,
    scheme_code: str,
    db: Session,
    stated_purpose: str = "working capital or business growth support",
    requested_amount: Optional[float] = None,
    session_id: Optional[str] = None,
) -> DossierOutput:
    uid = uuid.UUID(user_id)
    business = db.query(Business).filter(Business.user_id == uid).first()
    scheme = db.query(Scheme).filter(Scheme.scheme_code == scheme_code).first()
    graph_view = load_graph_view(user_id=user_id, db=db)

    # 1. Identity (omit absent fields)
    identity: dict[str, Any] = {"user_id": user_id}
    if business:
        if business.name:
            identity["name"] = business.name
        if business.category:
            identity["category"] = business.category
        if business.constitution:
            identity["constitution"] = business.constitution
        if business.date_of_establishment:
            identity["date_of_establishment"] = business.date_of_establishment.isoformat()
        if business.pan_number:
            identity["pan_number"] = business.pan_number
        if business.sector:
            identity["sector"] = business.sector
        if business.address:
            identity["address"] = business.address

    # 2. Business in evidence (only if photo URLs exist)
    nodes = graph_view.get_nodes()
    photos_by_type: dict[str, list[str]] = defaultdict(list)
    for n in nodes:
        if n.get("media_url"):
            photos_by_type[n.get("source_type", "photo")].append(n["media_url"])
    business_in_evidence = dict(photos_by_type) if photos_by_type else None

    # 3. Financial snapshot (only if numeric revenue/expense evidence exists)
    periods: dict[str, dict[str, float]] = defaultdict(lambda: {"revenue": 0.0, "expense": 0.0})
    has_financial = False
    for n in nodes:
        amt = n.get("amount")
        cat = n.get("category")
        if amt is not None and cat in {"revenue", "expense"}:
            has_financial = True
            ym = str(n.get("date") or "undated")[:7]
            periods[ym][cat] += float(amt)
    financial_snapshot = None
    if has_financial:
        snapshot_periods = {
            k: {
                "revenue": round(v["revenue"], 2),
                "expense": round(v["expense"], 2),
                "net_profit": round(v["revenue"] - v["expense"], 2),
            }
            for k, v in sorted(periods.items())
        }
        financial_snapshot = {"by_period": snapshot_periods}

    # 4. Evidence strength (always present)
    evidence_strength = graph_view.tier_breakdown()

    # 5. Visualizations (always generated)
    visualizations = generate_all_dossier_charts(user_id, graph_view)

    # 6. Receivables context (only if flagged receivables exist)
    flagged_recs = (
        db.query(Receivable)
        .filter(Receivable.user_id == uid)
        .all()
    )
    receivables_context = None
    if flagged_recs:
        receivables_context = {
            "count": len(flagged_recs),
            "total_amount_inr": round(sum(float(r.amount or 0) for r in flagged_recs), 2),
            "items": [
                {
                    "receivable_id": str(r.receivable_id),
                    "counterparty": r.counterparty,
                    "amount": float(r.amount or 0),
                    "direction_class": r.direction_class,
                    "status": r.status,
                }
                for r in flagged_recs
            ],
        }

    # 7. Clarification summary (always present)
    clars = db.query(Clarification).filter(Clarification.user_id == uid).all()
    if not clars:
        clarification_summary = "No clarifications were required."
    else:
        resolved = sum(1 for c in clars if c.owner_response is not None)
        clarification_summary = f"{len(clars)} clarification(s) raised; {resolved} resolved by owner."

    # 8. Run LSP sequence (purpose, prudence, eligibility, narrative)
    eff_req_amount = requested_amount
    if eff_req_amount is None and scheme and scheme.credit_facility_max_inr:
        eff_req_amount = min(float(scheme.credit_facility_max_inr), 100000.0)

    lsp_res = run_lsp_sequence(
        user_id=user_id,
        stated_purpose=stated_purpose,
        requested_amount=eff_req_amount,
        db=db,
        session_id=session_id,
    )

    # Filter or highlight targeted scheme in scheme_fit if eligibility ran
    scheme_fit = None
    if lsp_res["eligibility_results"] is not None:
        if scheme_code:
            targeted = [s for s in lsp_res["eligibility_results"] if s["scheme_code"] == scheme_code]
            others = [s for s in lsp_res["eligibility_results"] if s["scheme_code"] != scheme_code]
            scheme_fit = targeted + others
        else:
            scheme_fit = lsp_res["eligibility_results"]

    the_ask = {
        "amount": lsp_res["requested_amount"],
        "purpose": lsp_res["purpose_classification"],
        "scheme_targeted": scheme.scheme_name if scheme else scheme_code,
        "scheme_code": scheme_code,
        "prudence_decision": lsp_res["prudence_decision"],
    }

    dossier = DossierOutput(
        identity=identity,
        business_in_evidence=business_in_evidence,
        the_ask=the_ask,
        financial_snapshot=financial_snapshot,
        evidence_strength=evidence_strength,
        visualizations=visualizations,
        scheme_fit=scheme_fit,
        receivables_context=receivables_context,
        clarification_summary=clarification_summary,
        lsp_narrative=lsp_res["lsp_narrative"],
        disclaimer=DISCLAIMER_TEXT,
    )

    # Persist dossier row
    try:
        sess_uuid = uuid.UUID(session_id) if session_id else None
    except Exception:
        sess_uuid = None
    db.add(
        Dossier(
            dossier_id=uuid.uuid4(),
            user_id=uid,
            session_id=sess_uuid,
            scheme_code=scheme.scheme_code if scheme else None,
            dossier_json=dossier.model_dump(exclude_none=True),
        )
    )
    db.commit()

    return dossier
