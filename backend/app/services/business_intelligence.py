from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
import statistics
from typing import Any, Optional
import uuid

import networkx as nx
from sqlalchemy.orm import Session

from app.core.observability import trace_node
from app.db.models import Receivable
from app.db.session import SessionLocal
from app.services.graph_store import EvidenceGraphView, load_graph_view

IST = timezone(timedelta(hours=5, minutes=30))
TIER_RANK = {
    "T1_source_attested": 1,
    "T2_owner_documentary": 2,
    "T3_self_declared": 3,
}
VALID_TIERS = set(TIER_RANK.keys())


class InvalidBIQueryError(ValueError):
    """Raised when BI date/tier parameters are malformed or invalid."""


def _ist_today(reference_date: Optional[date] = None) -> date:
    if reference_date is not None:
        return reference_date
    return datetime.now(IST).date()


def _fy_start(d: date) -> date:
    return date(d.year, 4, 1) if d.month >= 4 else date(d.year - 1, 4, 1)


def resolve_period(
    period: Optional[str] = None,
    start_date: Optional[str | date] = None,
    end_date: Optional[str | date] = None,
    reference_date: Optional[date] = None,
) -> dict[str, Any]:
    """
    Resolve named Indian business periods (including FY Apr 1 - Mar 31) or custom date ranges.
    Returns explicit current and previous comparison period boundaries.
    """
    today = _ist_today(reference_date)
    p = (period or "all_time").strip().lower()

    if start_date or end_date or p == "custom":
        try:
            s = (
                start_date
                if isinstance(start_date, date)
                else date.fromisoformat(str(start_date))
                if start_date
                else date(2000, 1, 1)
            )
            e = (
                end_date
                if isinstance(end_date, date)
                else date.fromisoformat(str(end_date))
                if end_date
                else today
            )
        except ValueError as exc:
            raise InvalidBIQueryError(f"Invalid date format (expected YYYY-MM-DD): {exc}") from exc
        if s > e:
            raise InvalidBIQueryError(f"start_date ({s}) cannot be after end_date ({e}).")
        span_days = (e - s).days + 1
        prev_e = s - timedelta(days=1)
        prev_s = prev_e - timedelta(days=span_days - 1)
        return {
            "period": "custom",
            "start_date": s,
            "end_date": e,
            "prev_period": "prior_custom",
            "prev_start_date": prev_s,
            "prev_end_date": prev_e,
        }

    if p == "today":
        y = today - timedelta(days=1)
        return {"period": "today", "start_date": today, "end_date": today, "prev_period": "yesterday", "prev_start_date": y, "prev_end_date": y}
    if p == "yesterday":
        y = today - timedelta(days=1)
        yb = today - timedelta(days=2)
        return {"period": "yesterday", "start_date": y, "end_date": y, "prev_period": "day_before", "prev_start_date": yb, "prev_end_date": yb}
    if p == "this_week":
        s = today - timedelta(days=today.weekday())
        prev_e = s - timedelta(days=1)
        prev_s = prev_e - timedelta(days=6)
        return {"period": "this_week", "start_date": s, "end_date": today, "prev_period": "last_week", "prev_start_date": prev_s, "prev_end_date": prev_e}
    if p == "last_week":
        this_mon = today - timedelta(days=today.weekday())
        prev_e = this_mon - timedelta(days=1)
        prev_s = prev_e - timedelta(days=6)
        prior_e = prev_s - timedelta(days=1)
        prior_s = prior_e - timedelta(days=6)
        return {"period": "last_week", "start_date": prev_s, "end_date": prev_e, "prev_period": "two_weeks_ago", "prev_start_date": prior_s, "prev_end_date": prior_e}
    if p == "this_month":
        s = today.replace(day=1)
        prev_e = s - timedelta(days=1)
        prev_s = prev_e.replace(day=1)
        return {"period": "this_month", "start_date": s, "end_date": today, "prev_period": "last_month", "prev_start_date": prev_s, "prev_end_date": prev_e}
    if p == "last_month":
        this_first = today.replace(day=1)
        e = this_first - timedelta(days=1)
        s = e.replace(day=1)
        prev_e = s - timedelta(days=1)
        prev_s = prev_e.replace(day=1)
        return {"period": "last_month", "start_date": s, "end_date": e, "prev_period": "two_months_ago", "prev_start_date": prev_s, "prev_end_date": prev_e}
    if p == "this_fy":
        s = _fy_start(today)
        prev_s = date(s.year - 1, 4, 1)
        prev_e = date(s.year, 3, 31)
        return {"period": "this_fy", "start_date": s, "end_date": today, "prev_period": "last_fy", "prev_start_date": prev_s, "prev_end_date": prev_e}
    if p == "last_fy":
        curr_s = _fy_start(today)
        s = date(curr_s.year - 1, 4, 1)
        e = date(curr_s.year, 3, 31)
        prev_s = date(s.year - 1, 4, 1)
        prev_e = date(s.year, 3, 31)
        return {"period": "last_fy", "start_date": s, "end_date": e, "prev_period": "prior_fy", "prev_start_date": prev_s, "prev_end_date": prev_e}
    if p == "all_time":
        return {"period": "all_time", "start_date": None, "end_date": None, "prev_period": None, "prev_start_date": None, "prev_end_date": None}

    raise InvalidBIQueryError(
        f"Unsupported period '{period}'. Supported: all_time, today, yesterday, this_week, last_week, this_month, last_month, this_fy, last_fy, custom."
    )


def _deduplicate_corroborated_nodes(
    graph_view: EvidenceGraphView,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Deduplicate corroborated BTEG clusters so corroborated transactions are not double-counted.
    Selects the highest-strength tier node (T1 > T2 > T3) per cluster and records conflicts if amounts differ > 2%.
    """
    nodes = graph_view.get_nodes()
    node_map = {n["node_id"]: n for n in nodes}
    ug = nx.Graph()
    for nid in node_map:
        ug.add_node(nid)
    for edge in graph_view.get_edges():
        if edge.get("relation") == "corroborates":
            ug.add_edge(edge["source"], edge["target"])

    canonical_nodes: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []

    for comp in nx.connected_components(ug):
        members = [node_map[nid] for nid in comp if nid in node_map]
        if not members:
            continue
        members.sort(key=lambda n: TIER_RANK.get(n.get("tier", "T3_self_declared"), 99))
        primary = dict(members[0])
        primary["corroborated_node_ids"] = [m["node_id"] for m in members]
        primary["source_media_urls"] = list(
            dict.fromkeys(m["media_url"] for m in members if m.get("media_url"))
        )
        canonical_nodes.append(primary)

        if len(members) > 1:
            amts = [float(m["amount"]) for m in members if m.get("amount") is not None]
            if len(amts) >= 2 and max(amts) > 0:
                if (max(amts) - min(amts)) / max(amts) > 0.02:
                    conflicts.append(
                        {
                            "primary_node_id": primary["node_id"],
                            "node_ids": [m["node_id"] for m in members],
                            "amounts": amts,
                            "tiers": [m.get("tier") for m in members],
                            "reason": "Corroborated records have differing amounts (>2%).",
                        }
                    )

    return canonical_nodes, conflicts


def _growth_pct(current: float, curr_count: int, previous: Optional[float], prev_count: int) -> Optional[float]:
    if curr_count == 0 or previous is None or prev_count == 0 or previous == 0:
        return None
    return round(((current - previous) / previous) * 100.0, 2)


def _parse_node_date(n: dict[str, Any]) -> Optional[date]:
    d_raw = n.get("date")
    if not d_raw:
        return None
    try:
        return date.fromisoformat(str(d_raw)[:10])
    except ValueError:
        return None


def compute_business_intelligence(
    user_id: str,
    db: Session,
    query: Optional[str] = None,
    reference_date: Optional[date] = None,
    period: Optional[str] = None,
    start_date: Optional[str | date] = None,
    end_date: Optional[str | date] = None,
    tier: Optional[str] = None,
) -> dict[str, Any]:
    """
    Deterministic Business Intelligence over persisted BTEG and Receivable records.
    Read-only: never writes to BTEG, never restarts onboarding, never invokes LSP.
    Distinguishes T1 (source-attested), T2 (owner-documented), and T3 (self-declared),
    avoids double-counting corroborated evidence, and never treats missing data as zero.
    """
    if tier and tier not in VALID_TIERS:
        raise InvalidBIQueryError(f"Invalid tier '{tier}'. Valid tiers: {sorted(VALID_TIERS)}")

    today = _ist_today(reference_date)
    period_info = resolve_period(period, start_date, end_date, reference_date=today)
    p_start: Optional[date] = period_info["start_date"]
    p_end: Optional[date] = period_info["end_date"]
    prev_start: Optional[date] = period_info["prev_start_date"]
    prev_end: Optional[date] = period_info["prev_end_date"]

    graph_view = load_graph_view(user_id=user_id, db=db)
    canonical_nodes, conflicts = _deduplicate_corroborated_nodes(graph_view)

    # Filter nodes for current period & optional tier
    filtered_nodes: list[dict[str, Any]] = []
    prev_nodes: list[dict[str, Any]] = []
    undated_count = 0

    for n in canonical_nodes:
        n_tier = n.get("tier", "T3_self_declared")
        if tier and n_tier != tier:
            continue
        nd = _parse_node_date(n)
        if p_start and p_end:
            if nd is None:
                undated_count += 1
                continue
            if p_start <= nd <= p_end:
                filtered_nodes.append(n)
            elif prev_start and prev_end and prev_start <= nd <= prev_end:
                prev_nodes.append(n)
        else:
            if nd is None:
                undated_count += 1
            filtered_nodes.append(n)

    # Core aggregations
    revenue_total = 0.0
    expense_total = 0.0
    rev_count = 0
    exp_count = 0
    cash_inflows = 0.0
    cash_outflows = 0.0
    receivables_graph_total = 0.0
    payables_graph_total = 0.0
    supporting_tx_count = 0
    source_refs: list[str] = []

    tier_counts = {k: 0 for k in VALID_TIERS}
    by_tier = {
        "T1_source_attested": {"revenue": 0.0, "expense": 0.0, "receivable": 0.0},
        "T2_owner_documentary": {"revenue": 0.0, "expense": 0.0, "receivable": 0.0},
        "T3_self_declared": {"revenue": 0.0, "expense": 0.0, "receivable": 0.0},
    }

    rev_by_customer: dict[str, float] = defaultdict(float)
    rev_by_item: dict[str, float] = defaultdict(float)
    exp_by_supplier: dict[str, float] = defaultdict(float)
    exp_by_category: dict[str, float] = defaultdict(float)
    exp_supplier_months: dict[str, set[str]] = defaultdict(set)
    exp_supplier_amounts: dict[str, list[float]] = defaultdict(list)

    daily: dict[str, dict[str, float]] = defaultdict(lambda: {"revenue": 0.0, "expense": 0.0})
    weekly_series: dict[str, dict[str, float]] = defaultdict(lambda: {"revenue": 0.0, "expense": 0.0})
    monthly: dict[str, dict[str, float]] = defaultdict(lambda: {"revenue": 0.0, "expense": 0.0})
    yearly: dict[str, dict[str, float]] = defaultdict(lambda: {"revenue": 0.0, "expense": 0.0})
    all_amounts: list[tuple[dict[str, Any], float]] = []

    for n in filtered_nodes:
        n_tier = n.get("tier", "T3_self_declared")
        if n_tier not in by_tier:
            n_tier = "T3_self_declared"
        tier_counts[n_tier] += 1
        for ref in n.get("source_media_urls") or []:
            if ref not in source_refs:
                source_refs.append(ref)

        amt_raw = n.get("amount")
        if amt_raw is None:
            continue
        amt = float(amt_raw)
        supporting_tx_count += 1
        all_amounts.append((n, amt))

        cat = n.get("category")
        direction = n.get("direction")
        cp = str(n.get("counterparty_raw") or n.get("counterparty_normalized") or "Unspecified")
        desc = str(n.get("description") or "General")

        if direction == "in" or cat == "revenue":
            cash_inflows += amt
        elif direction == "out" or cat == "expense":
            cash_outflows += amt

        if cat == "revenue":
            revenue_total += amt
            rev_count += 1
            by_tier[n_tier]["revenue"] += amt
            rev_by_customer[cp] += amt
            rev_by_item[desc] += amt
        elif cat == "expense":
            expense_total += amt
            exp_count += 1
            by_tier[n_tier]["expense"] += amt
            exp_by_supplier[cp] += amt
            exp_cat = desc.split(":")[0][:40] if desc else "General Expense"
            exp_by_category[exp_cat] += amt
            exp_supplier_amounts[cp].append(amt)
        elif cat == "receivable":
            receivables_graph_total += amt
            by_tier[n_tier]["receivable"] += amt
        elif cat == "payable":
            payables_graph_total += amt

        nd = _parse_node_date(n)
        if nd and cat in ("revenue", "expense"):
            day_k = nd.isoformat()
            iso_y, iso_w, _ = nd.isocalendar()
            wk_k = f"{iso_y}-W{iso_w:02d}"
            ym_k = nd.strftime("%Y-%m")
            yr_k = str(nd.year)
            daily[day_k][cat] += amt
            weekly_series[wk_k][cat] += amt
            monthly[ym_k][cat] += amt
            yearly[yr_k][cat] += amt
            if cat == "expense":
                exp_supplier_months[cp].add(ym_k)

    # Previous period totals for growth comparison
    prev_rev = 0.0
    prev_exp = 0.0
    prev_rev_cnt = 0
    prev_exp_cnt = 0
    for pn in prev_nodes:
        amt_raw = pn.get("amount")
        if amt_raw is None:
            continue
        amt = float(amt_raw)
        if pn.get("category") == "revenue":
            prev_rev += amt
            prev_rev_cnt += 1
        elif pn.get("category") == "expense":
            prev_exp += amt
            prev_exp_cnt += 1

    # Receivables & Ageing (from Receivable rows + graph receivables)
    uid = uuid.UUID(str(user_id))
    rec_rows = db.query(Receivable).filter(Receivable.user_id == uid).all()
    ageing_buckets = {"0_30": 0.0, "31_60": 0.0, "61_90": 0.0, "90_plus": 0.0}
    customer_rec_balances: dict[str, float] = defaultdict(float)
    late_counts: dict[str, int] = defaultdict(int)
    overdue_customers: list[dict[str, Any]] = []
    resolved_count = 0

    for r in rec_rows:
        amt = float(r.amount or 0)
        cp = r.counterparty or "Unknown Buyer"
        if r.status == "resolved":
            resolved_count += 1
            continue
        customer_rec_balances[cp] += amt
        days_past = (today - r.due_date).days if r.due_date else 0
        if days_past > 0:
            late_counts[cp] += 1
        if days_past <= 30:
            ageing_buckets["0_30"] += amt
        elif days_past <= 60:
            ageing_buckets["31_60"] += amt
        elif days_past <= 90:
            ageing_buckets["61_90"] += amt
        else:
            ageing_buckets["90_plus"] += amt

        overdue_customers.append(
            {
                "receivable_id": str(r.receivable_id),
                "counterparty": cp,
                "amount_inr": round(amt, 2),
                "due_date": r.due_date.isoformat() if r.due_date else None,
                "days_overdue": max(0, days_past),
                "status": r.status,
                "direction_class": r.direction_class,
            }
        )

    overdue_total = round(sum(c["amount_inr"] for c in overdue_customers), 2)
    repeat_late_customers = [
        {"counterparty": k, "late_count": v}
        for k, v in late_counts.items()
        if v >= 2
    ]

    # Top breakdowns
    sorted_cost_centres = [
        {"cost_centre": k, "amount_inr": round(v, 2)}
        for k, v in sorted(exp_by_supplier.items(), key=lambda kv: kv[1], reverse=True)[:5]
    ]
    top_customers = [
        {"customer": k, "revenue_inr": round(v, 2)}
        for k, v in sorted(rev_by_customer.items(), key=lambda kv: kv[1], reverse=True)[:5]
    ]
    top_products = [
        {"product_or_service": k, "revenue_inr": round(v, 2)}
        for k, v in sorted(rev_by_item.items(), key=lambda kv: kv[1], reverse=True)[:5]
    ]
    recurring_expenses = [
        {
            "supplier": k,
            "months_active": len(months),
            "total_inr": round(sum(exp_supplier_amounts[k]), 2),
        }
        for k, months in exp_supplier_months.items()
        if len(months) >= 2
    ]

    monthly_series = {
        ym: {
            "revenue_inr": round(vals["revenue"], 2),
            "expense_inr": round(vals["expense"], 2),
            "profit_inr": round(vals["revenue"] - vals["expense"], 2),
        }
        for ym, vals in sorted(monthly.items())
    }

    sorted_months = sorted(monthly_series.keys())
    month_comparison = None
    if len(sorted_months) >= 2:
        prev_m, curr_m = sorted_months[-2], sorted_months[-1]
        month_comparison = {
            "previous_month": prev_m,
            "current_month": curr_m,
            "revenue_delta_inr": round(
                monthly_series[curr_m]["revenue_inr"] - monthly_series[prev_m]["revenue_inr"], 2
            ),
            "expense_delta_inr": round(
                monthly_series[curr_m]["expense_inr"] - monthly_series[prev_m]["expense_inr"], 2
            ),
            "profit_delta_inr": round(
                monthly_series[curr_m]["profit_inr"] - monthly_series[prev_m]["profit_inr"], 2
            ),
        }

    highest_rev_period = max(monthly_series.items(), key=lambda kv: kv[1]["revenue_inr"])[0] if monthly_series else None
    lowest_rev_period = min(monthly_series.items(), key=lambda kv: kv[1]["revenue_inr"])[0] if monthly_series else None

    # Unusual transactions (> 3x median when >= 3 transactions)
    unusual_transactions: list[dict[str, Any]] = []
    if len(all_amounts) >= 3:
        med = statistics.median(a for _, a in all_amounts)
        if med > 0:
            for n, amt in all_amounts:
                if amt > med * 3.0:
                    unusual_transactions.append(
                        {
                            "node_id": n["node_id"],
                            "category": n.get("category"),
                            "amount_inr": round(amt, 2),
                            "counterparty": n.get("counterparty_raw"),
                            "date": n.get("date"),
                        }
                    )

    # Provenance & profit status
    verified_rev = by_tier["T1_source_attested"]["revenue"] + by_tier["T2_owner_documentary"]["revenue"]
    self_declared_rev = by_tier["T3_self_declared"]["revenue"]
    has_any_data = len(filtered_nodes) > 0
    has_verified = (tier_counts["T1_source_attested"] + tier_counts["T2_owner_documentary"]) > 0
    only_t4 = has_any_data and not has_verified

    missing_warnings: list[str] = []
    if not has_any_data:
        missing_warnings.append("No financial evidence recorded for the requested period/filter.")
    if only_t4:
        missing_warnings.append("All figures are self-declared (T3) estimates; no T1/T2 documentary evidence.")
    if expense_total == 0 and revenue_total > 0:
        missing_warnings.append("No recorded expenses for this period; profit cannot be verified as net profit.")
    if undated_count > 0:
        missing_warnings.append(f"{undated_count} evidence node(s) lack a date and were excluded from dated period filters.")
    if conflicts:
        missing_warnings.append(f"{len(conflicts)} corroborated transaction cluster(s) have conflicting amounts.")

    approx_profit = round(revenue_total - expense_total, 2)
    is_verified_profit = has_verified and not only_t4 and expense_total > 0 and not conflicts and self_declared_rev == 0
    profit_status = (
        "insufficient_data"
        if not has_any_data
        else ("verified" if is_verified_profit else "estimated")
    )

    # Structured Chart Data derived from exact same deterministic aggregations
    charts = {
        "revenue_over_time": [
            {"period": k, "amount_inr": v["revenue_inr"]}
            for k, v in monthly_series.items()
        ],
        "expenses_over_time": [
            {"period": k, "amount_inr": v["expense_inr"]}
            for k, v in monthly_series.items()
        ],
        "profit_trend": [
            {"period": k, "profit_inr": v["profit_inr"]}
            for k, v in monthly_series.items()
        ],
        "expense_by_category": [
            {"category": k, "amount_inr": round(v, 2)}
            for k, v in sorted(exp_by_category.items(), key=lambda kv: kv[1], reverse=True)
        ],
        "customer_receivables": [
            {"customer": k, "amount_inr": round(v, 2)}
            for k, v in sorted(customer_rec_balances.items(), key=lambda kv: kv[1], reverse=True)
        ],
        "monthly_comparison": [
            {"month": k, **v} for k, v in monthly_series.items()
        ],
        "evidence_tier_distribution": [
            {"tier": k, "count": tier_counts[k]} for k in ("T1_source_attested", "T2_owner_documentary", "T3_self_declared")
        ],
    }

    return {
        "user_id": str(user_id),
        "currency": "INR",
        "timezone": "Asia/Kolkata",
        "query": query,
        "period": {
            "name": period_info["period"],
            "start_date": p_start.isoformat() if p_start else None,
            "end_date": p_end.isoformat() if p_end else None,
            "previous_period": period_info["prev_period"],
            "previous_start_date": prev_start.isoformat() if prev_start else None,
            "previous_end_date": prev_end.isoformat() if prev_end else None,
        },
        "tier_filter": tier,
        "supporting_transactions_count": supporting_tx_count,
        "source_document_references": source_refs,
        "has_any_data": has_any_data,
        "has_verified_or_documented_data": has_verified,
        "insufficient_data_reason": missing_warnings[0] if missing_warnings else None,
        "missing_data_warnings": missing_warnings,
        "conflicting_records": conflicts,
        "totals": {
            "revenue_inr": round(revenue_total, 2),
            "expense_inr": round(expense_total, 2),
            "recorded_expenses_inr": round(expense_total, 2),
            "approximate_profit_inr": approx_profit,
            "estimated_profit_inr": approx_profit,
            "verified_profit_inr": approx_profit if is_verified_profit else None,
            "profit_status": profit_status,
            "cash_inflows_inr": round(cash_inflows, 2),
            "cash_outflows_inr": round(cash_outflows, 2),
            "net_cash_movement_inr": round(cash_inflows - cash_outflows, 2),
            "receivables_owed_inr": round(max(receivables_graph_total, overdue_total), 2),
            "payables_inr": round(payables_graph_total, 2),
            "overdue_receivables_inr": overdue_total,
        },
        "provenance_breakdown": {
            "tier_counts": tier_counts,
            "tier_amounts": {
                k: {m: round(val, 2) for m, val in metrics.items()}
                for k, metrics in by_tier.items()
            },
            "verified_or_documented_revenue_inr": round(verified_rev, 2),
            "self_declared_revenue_inr": round(self_declared_rev, 2),
        },
        "revenue_intelligence": {
            "total_inr": round(revenue_total, 2),
            "growth_pct": _growth_pct(revenue_total, rev_count, prev_rev, prev_rev_cnt),
            "by_customer": top_customers,
            "by_product_or_service": top_products,
            "daily": {k: round(v["revenue"], 2) for k, v in sorted(daily.items())},
            "weekly": {k: round(v["revenue"], 2) for k, v in sorted(weekly_series.items())},
            "monthly": {k: v["revenue_inr"] for k, v in monthly_series.items()},
            "yearly": {k: round(v["revenue"], 2) for k, v in sorted(yearly.items())},
            "highest_period": highest_rev_period,
            "lowest_period": lowest_rev_period,
        },
        "expense_intelligence": {
            "total_inr": round(expense_total, 2),
            "growth_pct": _growth_pct(expense_total, exp_count, prev_exp, prev_exp_cnt),
            "by_category": [
                {"category": k, "amount_inr": round(v, 2)}
                for k, v in sorted(exp_by_category.items(), key=lambda kv: kv[1], reverse=True)
            ],
            "by_supplier": sorted_cost_centres,
            "recurring_expenses": recurring_expenses,
            "monthly": {k: v["expense_inr"] for k, v in monthly_series.items()},
        },
        "receivables_intelligence": {
            "total_outstanding_inr": round(max(receivables_graph_total, overdue_total), 2),
            "overdue_amount_inr": overdue_total,
            "resolved_count": resolved_count,
            "ageing_buckets": {k: round(v, 2) for k, v in ageing_buckets.items()},
            "customer_balances": [
                {"customer": k, "amount_inr": round(v, 2)}
                for k, v in sorted(customer_rec_balances.items(), key=lambda kv: kv[1], reverse=True)
            ],
            "repeat_late_customers": repeat_late_customers,
        },
        "performance_intelligence": {
            "top_customer": top_customers[0]["customer"] if top_customers else None,
            "customer_concentration_pct": round((top_customers[0]["revenue_inr"] / revenue_total) * 100.0, 1)
            if top_customers and revenue_total > 0
            else None,
            "top_supplier": sorted_cost_centres[0]["cost_centre"] if sorted_cost_centres else None,
            "supplier_concentration_pct": round((sorted_cost_centres[0]["amount_inr"] / expense_total) * 100.0, 1)
            if sorted_cost_centres and expense_total > 0
            else None,
            "unusual_transactions": unusual_transactions,
        },
        "top_cost_centres": sorted_cost_centres,
        "overdue_customers": overdue_customers,
        "monthly_performance": monthly_series,
        "month_over_month_comparison": month_comparison,
        "charts": charts,
    }


@trace_node("business_intelligence", next_node_fn=lambda s, r: "END")
def business_intelligence_node(state: dict[str, Any]) -> dict[str, Any]:
    db = SessionLocal()
    try:
        raw = state.get("raw_input") or {}
        res = compute_business_intelligence(
            user_id=state["user_id"],
            db=db,
            query=state.get("bi_query") or raw.get("text"),
            period=raw.get("bi_period"),
            start_date=raw.get("bi_start_date"),
            end_date=raw.get("bi_end_date"),
            tier=raw.get("bi_tier"),
        )
        return {"bi_result": res}
    finally:
        db.close()
