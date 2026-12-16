import uuid
from datetime import date, datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.llm import call_llm
from app.core.observability import trace_node
from app.db.models import Business, Receivable, Scheme
from app.db.session import SessionLocal
from app.services.graph_store import EvidenceGraphView, load_graph_view


class PurposeClassificationResult(BaseModel):
    purpose: Literal[
        "growth_asset", "debt_refinance", "working_capital_timing", "miscellaneous"
    ]
    confidence: Literal["high", "medium", "low"] = "high"
    requested_amount: Optional[float] = None
    clarifying_question: Optional[str] = None


class PrudenceCheckResult(BaseModel):
    decision: Literal[
        "proceed_to_eligibility", "recommend_collect_first", "not_yet_needs_more_history"
    ]
    rationale: str
    specific_gap: Optional[str] = None


class DossierNarrativeResult(BaseModel):
    summary: str
    strengths: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    recommendation_context: str


def _range_by_category(field_val: Any, rule_val: dict, category: str) -> bool:
    if field_val is None:
        return False
    cat_limits = rule_val.get(category) or rule_val.get("General") or {}
    lo = cat_limits.get("min", float("-inf"))
    hi = cat_limits.get("max", float("inf"))
    return lo <= float(field_val) <= hi


OPERATORS = {
    "IN": lambda field_val, rule_val: field_val in rule_val if field_val is not None else False,
    "GT": lambda field_val, rule_val: float(field_val) > float(rule_val) if field_val is not None else False,
    "GTE": lambda field_val, rule_val: float(field_val) >= float(rule_val) if field_val is not None else False,
    "LTE": lambda field_val, rule_val: float(field_val) <= float(rule_val) if field_val is not None else False,
    "RANGE": lambda field_val, rule_val: (
        rule_val.get("min", float("-inf")) <= float(field_val) <= rule_val.get("max", float("inf"))
        if field_val is not None
        else False
    ),
    "RANGE_BY_CATEGORY": lambda field_val, rule_val, category: _range_by_category(
        field_val, rule_val, category
    ),
    "MUST_BE": lambda field_val, rule_val: field_val == rule_val if field_val is not None else False,
    "REQUIRES": lambda field_val, rule_val: bool(field_val),
    "NONE_REQUIRED": lambda field_val, rule_val: True,
}


def evaluate_scheme_rules(
    scheme: Scheme, profile: dict[str, Any]
) -> dict[str, Any]:
    """Step 3: Generic rule-based evaluator over schemes.eligibility_rules_json."""
    rules = scheme.eligibility_rules_json or []
    checklist: list[dict[str, Any]] = []
    all_passed = True

    for rule in rules:
        field = rule.get("field")
        op_name = rule.get("operator", "NONE_REQUIRED")
        rule_val = rule.get("value")
        label = rule.get("label") or f"{field} {op_name} {rule_val}"
        field_val = profile.get(field)

        op_fn = OPERATORS.get(op_name)
        if op_fn is None:
            passed = False
        elif op_name == "RANGE_BY_CATEGORY":
            passed = op_fn(field_val, rule_val, profile.get("category") or "General")
        else:
            passed = op_fn(field_val, rule_val)

        if not passed:
            all_passed = False

        checklist.append(
            {
                "label": label,
                "field": field,
                "operator": op_name,
                "expected": rule_val,
                "actual": field_val,
                "met": bool(passed),
            }
        )

    return {
        "scheme_code": scheme.scheme_code,
        "scheme_name": scheme.scheme_name,
        "eligible": all_passed,
        "rules_met": sum(1 for c in checklist if c["met"]),
        "rules_total": len(checklist),
        "checklist": checklist,
    }


def _compute_graph_stats(graph_view: EvidenceGraphView, business: Optional[Business]) -> dict[str, Any]:
    nodes = graph_view.get_nodes()
    tier_info = graph_view.tier_breakdown()
    t1_t2_months: set[str] = set()
    all_months: set[str] = set()

    for n in nodes:
        d_str = n.get("date")
        if d_str:
            ym = str(d_str)[:7]
            all_months.add(ym)
            if n.get("tier") in {"T1_source_attested", "T3_owner_documentary"} and n.get("category") == "revenue":
                t1_t2_months.add(ym)

    vintage_months = 0
    if business and business.date_of_establishment:
        days = (date.today() - business.date_of_establishment).days
        vintage_months = max(0, days // 30)

    return {
        "tier_breakdown": tier_info,
        "t1_t2_months": len(t1_t2_months),
        "history_months": max(len(all_months), vintage_months),
        "vintage_months": vintage_months,
        "has_t1": tier_info["counts"]["T1_source_attested"] > 0,
    }


def step_1_classify_purpose(
    stated_purpose: str, session_id: Optional[str] = None
) -> PurposeClassificationResult:
    prompt = (
        f"Business owner stated credit/support need: '{stated_purpose}'.\n"
        "Classify into one of: 'growth_asset', 'debt_refinance', 'working_capital_timing', 'miscellaneous'.\n"
        "Also extract any numeric requested_amount in INR if mentioned (else null).\n"
        "Return JSON: {\"purpose\": ..., \"confidence\": \"high\"|\"medium\"|\"low\", "
        "\"requested_amount\": number|null, \"clarifying_question\": string|null}"
    )
    parsed, ok = call_llm(
        agent_name="lsp_purpose_classifier",
        messages=[
            {"role": "system", "content": "Classify MSME credit purpose. Return ONLY valid JSON."},
            {"role": "user", "content": prompt},
        ],
        session_id=session_id,
        response_model=PurposeClassificationResult,
    )
    if ok and parsed:
        return parsed
    return PurposeClassificationResult(
        purpose="miscellaneous",
        confidence="low",
        clarifying_question="Could you clarify whether you need funds for buying equipment, managing delayed payments, or refinancing existing debt?",
    )


def step_2_prudence_check(
    purpose: str,
    requested_amount: float,
    stats: dict[str, Any],
    flagged_receivables_sum: float,
    session_id: Optional[str] = None,
) -> PrudenceCheckResult:
    """
    Step 2: Prudence check [LLM, with hard-coded guardrail rules].
    Enforces the 3 deterministic guardrails from §6 before/alongside LLM rationale.
    """
    t1_t2_months = stats["t1_t2_months"]
    history_months = stats["history_months"]

    # Hard-coded guardrail rules (§6)
    forced_decision: Optional[Literal["proceed_to_eligibility", "recommend_collect_first", "not_yet_needs_more_history"]] = None
    specific_gap: Optional[str] = None

    if purpose == "working_capital_timing" and flagged_receivables_sum >= requested_amount and requested_amount > 0:
        forced_decision = "recommend_collect_first"
    elif purpose == "debt_refinance" and t1_t2_months >= 3:
        forced_decision = "proceed_to_eligibility"
    elif purpose == "growth_asset" and history_months < 3:
        forced_decision = "not_yet_needs_more_history"
        specific_gap = f"Only {history_months} month(s) of evidence history available; at least 3 months recommended for growth asset financing."
    else:
        forced_decision = "proceed_to_eligibility"

    prompt = (
        f"Purpose: {purpose}, Requested Amount: ₹{requested_amount:,.0f}\n"
        f"Evidence tier breakdown: {stats['tier_breakdown']}\n"
        f"T1/T2 revenue months: {t1_t2_months}, Total history months: {history_months}\n"
        f"Flagged overdue receivables total: ₹{flagged_receivables_sum:,.0f}\n"
        f"MANDATORY GUARDRAIL DECISION: '{forced_decision}' (you MUST return this exact decision).\n"
        "Provide a concise rationale explaining why this decision applies."
    )
    parsed, ok = call_llm(
        agent_name="lsp_prudence_check",
        messages=[
            {"role": "system", "content": "MSME credit prudence advisor. Return ONLY valid JSON."},
            {"role": "user", "content": prompt},
        ],
        session_id=session_id,
        response_model=PrudenceCheckResult,
    )
    if ok and parsed:
        # Enforce hard guardrail even if LLM drifted
        parsed.decision = forced_decision
        if specific_gap and not parsed.specific_gap:
            parsed.specific_gap = specific_gap
        return parsed

    return PrudenceCheckResult(
        decision=forced_decision,
        rationale=f"Determined by prudence guardrail for purpose={purpose}.",
        specific_gap=specific_gap,
    )


def step_4_generate_narrative(
    business: Optional[Business],
    purpose: str,
    requested_amount: float,
    prudence: PrudenceCheckResult,
    stats: dict[str, Any],
    eligibility_results: Optional[list[dict[str, Any]]],
    session_id: Optional[str] = None,
) -> DossierNarrativeResult:
    prompt = (
        f"Business: {business.name if business else 'Unknown'} (sector={business.sector if business else 'Unknown'}, "
        f"PAN={'present' if (business and business.pan_number) else 'missing'})\n"
        f"Purpose: {purpose}, Requested Amount: ₹{requested_amount:,.0f}\n"
        f"Prudence Decision: {prudence.decision} — {prudence.rationale}\n"
        f"Evidence Strength: {stats['tier_breakdown']}\n"
        f"Eligibility Matches: {len(eligibility_results or [])} schemes evaluated.\n"
        "Generate an honest, lender-ready narrative JSON with keys: "
        "summary (string), strengths (list[str]), gaps (list[str]), recommendation_context (string)."
    )
    parsed, ok = call_llm(
        agent_name="lsp_dossier_narrative",
        messages=[
            {"role": "system", "content": "Write honest MSME credit dossier narrative. Return ONLY valid JSON."},
            {"role": "user", "content": prompt},
        ],
        session_id=session_id,
        response_model=DossierNarrativeResult,
    )
    if not ok or parsed is None:
        parsed = DossierNarrativeResult(
            summary=f"Credit readiness assessment for {business.name if business else 'business'} seeking ₹{requested_amount:,.0f} ({purpose}).",
            strengths=[f"Total evidence nodes: {stats['tier_breakdown']['total_nodes']}"],
            gaps=[],
            recommendation_context=prudence.rationale,
        )

    # Programmatic server-side validation of known gaps (§6 Step 4)
    gaps_lower = " ".join(parsed.gaps).lower()
    if not stats["has_t1"] and "t1" not in gaps_lower and "bank" not in gaps_lower:
        parsed.gaps.append("No T1 source-attested bank integration data is currently linked.")
    if (not business or not business.pan_number) and "pan" not in gaps_lower:
        parsed.gaps.append("Business PAN number is missing from profile.")
    if prudence.specific_gap and prudence.specific_gap not in parsed.gaps:
        parsed.gaps.append(prudence.specific_gap)

    return parsed


def run_lsp_sequence(
    user_id: str,
    stated_purpose: str,
    requested_amount: Optional[float],
    db: Session,
    session_id: Optional[str] = None,
) -> dict[str, Any]:
    """Runs the full 4-step LSP sequence synchronously and returns structured result."""
    uid = uuid.UUID(user_id)
    business = db.query(Business).filter(Business.user_id == uid).first()
    graph_view = load_graph_view(user_id=user_id, db=db)
    stats = _compute_graph_stats(graph_view, business)

    flagged_rows = (
        db.query(Receivable)
        .filter(Receivable.user_id == uid, Receivable.status == "flagged")
        .all()
    )
    flagged_sum = sum(float(r.amount or 0) for r in flagged_rows)

    # Step 1
    p_res = step_1_classify_purpose(stated_purpose, session_id=session_id)
    eff_amount = requested_amount if requested_amount is not None else (p_res.requested_amount or 50000.0)

    # Step 2
    prudence = step_2_prudence_check(
        purpose=p_res.purpose,
        requested_amount=eff_amount,
        stats=stats,
        flagged_receivables_sum=flagged_sum,
        session_id=session_id,
    )

    # Step 3 (only if proceed_to_eligibility)
    eligibility_results: Optional[list[dict[str, Any]]] = None
    if prudence.decision == "proceed_to_eligibility":
        profile = {
            "sector": (business.sector or "").lower() if business else "",
            "category": business.category if business else "General",
            "constitution": business.constitution if business else "Proprietorship",
            "has_pan": bool(business and business.pan_number),
            "requested_amount": eff_amount,
            "vintage_months": stats["vintage_months"],
            "t1_t2_months": stats["t1_t2_months"],
        }
        schemes = db.query(Scheme).all()
        eligibility_results = [evaluate_scheme_rules(s, profile) for s in schemes]

    # Step 4
    narrative = step_4_generate_narrative(
        business=business,
        purpose=p_res.purpose,
        requested_amount=eff_amount,
        prudence=prudence,
        stats=stats,
        eligibility_results=eligibility_results,
        session_id=session_id,
    )

    return {
        "purpose_classification": p_res.purpose,
        "purpose_confidence": p_res.confidence,
        "clarifying_question": p_res.clarifying_question if p_res.confidence == "low" else None,
        "requested_amount": eff_amount,
        "prudence_decision": prudence.decision,
        "prudence_rationale": prudence.rationale,
        "specific_gap": prudence.specific_gap,
        "eligibility_results": eligibility_results,
        "lsp_narrative": narrative.model_dump(),
    }


@trace_node("lsp", next_node_fn=lambda s, r: "END")
def lsp_node(state: dict[str, Any]) -> dict[str, Any]:
    raw_input = state.get("raw_input") or {}
    stated_purpose = raw_input.get("stated_purpose") or raw_input.get("text") or "working capital support"
    requested_amount = raw_input.get("requested_amount")

    db = SessionLocal()
    try:
        res = run_lsp_sequence(
            user_id=state["user_id"],
            stated_purpose=stated_purpose,
            requested_amount=requested_amount,
            db=db,
            session_id=state.get("session_id"),
        )
        return {
            "purpose_classification": res["purpose_classification"],
            "prudence_decision": res["prudence_decision"],
            "prudence_details": {
                "rationale": res["prudence_rationale"],
                "specific_gap": res["specific_gap"],
                "requested_amount": res["requested_amount"],
            },
            "eligibility_result": {
                "schemes": res["eligibility_results"],
            }
            if res["eligibility_results"] is not None
            else None,
            "dossier_draft": {
                "lsp_narrative": res["lsp_narrative"],
                "the_ask": {
                    "amount": res["requested_amount"],
                    "purpose": res["purpose_classification"],
                },
            }
            if state.get("explicit_dossier_request")
            else None,
        }
    finally:
        db.close()
