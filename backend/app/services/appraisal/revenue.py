"""Deterministic Revenue Classification, Deduplication, 4-Channel Coverage & Consistency."""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from app.schemas.appraisal import (
    CalculationAssumption,
    CalculationStatus,
    MetricEvidenceRef,
    MetricResult,
    RevenuePeriodCoverage,
)
from app.services.appraisal.evidence_mapper import FinancialEvidenceDataset, MappedRecord

_NON_OPERATING_KEYWORDS = (
    "loan disbursement",
    "loan proceeds",
    "capital infusion",
    "owner contribution",
    "self transfer",
    "own account",
    "owner transfer",
    "internal transfer",
    "contra",
    "subsidy",
    "refund",
    "reversal",
)


def _is_non_operating_credit(rec: MappedRecord) -> bool:
    explicit = str(rec.properties.get("revenue_classification") or "").upper()
    if explicit == "NON_OPERATING":
        return True
    desc = rec.description.lower()
    return any(k in desc for k in _NON_OPERATING_KEYWORDS)


def _is_refund_debit(rec: MappedRecord) -> bool:
    explicit = str(rec.properties.get("transaction_subtype") or "").upper()
    if explicit == "REFUND":
        return True
    desc = rec.description.lower()
    return "refund" in desc or "reversal" in desc or "chargeback" in desc


@dataclass
class RevenueAnalysisOutput:
    metrics: list[MetricResult]
    assumptions: list[CalculationAssumption]
    period_coverages: list[RevenuePeriodCoverage]
    consistency_tier: str
    cash_operating_inflows_total: Decimal
    monthly_cash_operating_inflows: Decimal | None
    accrual_operating_revenue_total: Decimal
    covered_months_count: int


def analyze_revenue(
    dataset: FinancialEvidenceDataset,
    *,
    applicable_channels: list[str] | None = None,
) -> RevenueAnalysisOutput:
    """Compute classified, deduplicated cash/accrual revenue, 4-channel coverage, consistency, and concentration."""
    channels = applicable_channels or ["bank_statements", "upi_pos", "invoices_orders"]
    assumptions: list[CalculationAssumption] = []
    evidence_refs: list[MetricEvidenceRef] = []
    accrual_refs: list[MetricEvidenceRef] = []
    unclassified_refs: list[MetricEvidenceRef] = []

    # 1. Build settlement map from TransactionAllocationRecord + Neo4j SETTLES/PAYS edges
    tx_to_inv_alloc: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    inv_to_tx_alloc: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    settled_tx_ids: set[str] = set()
    settled_inv_ids: set[str] = set()
    allocation_warnings: list[str] = []

    for alloc in dataset.allocations:
        if str(alloc.get("status") or "").upper() in {"REJECTED", "CONTRADICTED"}:
            continue
        tx_id = str(alloc["transaction_id"])
        inv_id = str(alloc["invoice_id"])
        amt = Decimal(str(alloc["allocated_amount"]))
        tx_to_inv_alloc[tx_id] += amt
        inv_to_tx_alloc[inv_id] += amt
        settled_tx_ids.add(tx_id)
        settled_inv_ids.add(inv_id)

    for rel in dataset.relationships:
        if rel.get("relationship_type") in {"SETTLES", "PAYS"} and rel.get("uncertainty_status") != "CONTRADICTED":
            if rel.get("source_node_type") == "Transaction" and rel.get("target_node_type") == "Invoice":
                settled_tx_ids.add(str(rel["source_node_id"]))
                settled_inv_ids.add(str(rel["target_node_id"]))

    for s in dataset.reconciled_settlements:
        if s.get("source") in {"UPSTREAM_ALLOCATION", "GRAPH_EDGE"}:
            continue
        tx_id = str(s.get("transaction_id") or "")
        inv_id = str(s.get("invoice_id") or "")
        if tx_id and inv_id:
            settled_tx_ids.add(tx_id)
            settled_inv_ids.add(inv_id)
            amt = Decimal(str(s.get("payment_amount") or "0"))
            tx_to_inv_alloc[tx_id] += amt
            inv_to_tx_alloc[inv_id] += amt

    # Track Orders & Receipts relationships
    order_settled_tx_ids: set[str] = {
        str(rel["source_node_id"])
        for rel in dataset.relationships
        if rel.get("relationship_type") in {"SETTLES", "PAYS"}
        and rel.get("source_node_type") == "Transaction"
        and rel.get("target_node_type") == "Order"
        and rel.get("uncertainty_status") != "CONTRADICTED"
    }
    settled_receipt_ids: set[str] = {
        str(rel["source_node_id"])
        for rel in dataset.relationships
        if rel.get("relationship_type") in {"SETTLES", "REFERENCES"}
        and rel.get("source_node_type") == "Receipt"
        and rel.get("target_node_type") == "Invoice"
        and rel.get("uncertainty_status") != "CONTRADICTED"
    }
    receipt_with_evidence_ids: set[str] = {
        str(rel["source_node_id"])
        for rel in dataset.relationships
        if rel.get("relationship_type") in {"INVOLVES", "SUPPORTED_BY"}
        and rel.get("source_node_type") == "Receipt"
        and rel.get("uncertainty_status") != "CONTRADICTED"
    }
    tx_backed_receipt_ids: set[str] = set()
    fulfilled_order_ids: set[str] = set()
    for rel in dataset.relationships:
        if rel.get("uncertainty_status") == "CONTRADICTED":
            continue
        rtype = rel.get("relationship_type")
        s_type = rel.get("source_node_type")
        t_type = rel.get("target_node_type")
        s_id = str(rel.get("source_node_id") or "")
        t_id = str(rel.get("target_node_id") or "")
        if rtype in {"SUPPORTED_BY", "REFERENCES"}:
            if s_type == "Receipt" and t_type == "Transaction":
                tx_backed_receipt_ids.add(s_id)
            elif s_type == "Transaction" and t_type == "Receipt":
                tx_backed_receipt_ids.add(t_id)
        if rtype in {"REFERENCES", "ASSOCIATED_WITH"}:
            if s_type == "Invoice" and t_type == "Order":
                fulfilled_order_ids.add(t_id)
            elif s_type == "Order" and t_type == "Invoice":
                fulfilled_order_ids.add(s_id)
        if rtype in {"SETTLES", "PAYS"} and s_type == "Transaction" and t_type == "Order":
            fulfilled_order_ids.add(t_id)

    # Validate allocation caps
    tx_map = {t.node_id: t for t in dataset.transactions}
    inv_map = {i.node_id: i for i in dataset.invoices}
    for tx_id, alloc_sum in tx_to_inv_alloc.items():
        tx = tx_map.get(tx_id)
        if tx and tx.amount is not None and alloc_sum > tx.amount:
            allocation_warnings.append(f"Over-allocation detected on transaction {tx_id}: {alloc_sum} > {tx.amount}")
    for inv_id, alloc_sum in inv_to_tx_alloc.items():
        inv = inv_map.get(inv_id)
        if inv and inv.amount is not None and alloc_sum > inv.amount:
            allocation_warnings.append(f"Over-allocation detected on invoice {inv_id}: {alloc_sum} > {inv.amount}")

    # 2. Classify & deduplicate credits
    cash_inflows_by_month: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    digital_inflows = Decimal("0.00")
    cash_only_inflows = Decimal("0.00")
    unclassified_credits = Decimal("0.00")
    refunds_total = Decimal("0.00")
    cash_total = Decimal("0.00")
    accrual_total = Decimal("0.00")
    customer_rev: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    unattributed_rev = Decimal("0.00")

    # Refunds linked via ASSOCIATED_WITH
    refund_tx_ids: set[str] = {
        str(rel["source_node_id"])
        for rel in dataset.relationships
        if rel.get("relationship_type") == "ASSOCIATED_WITH"
        and rel.get("source_node_type") == "Transaction"
        and rel.get("target_node_type") == "Transaction"
    }

    # Accrual: count operating sales invoices once (exclude debit-side supplier purchase bills,
    # CapEx/machinery invoices reclassified by Bravest or properties, and unknown-direction invoices)
    sales_invoices_total = Decimal("0.00")
    excluded_purchase_bills_total = Decimal("0.00")
    excluded_unknown_invoices_total = Decimal("0.00")
    for inv in dataset.invoices:
        if inv.amount is None or inv.verification_state == "CONTRADICTED":
            continue
        inv_role = str(inv.properties.get("invoice_role") or inv.properties.get("classification") or "").strip().upper()
        is_capex_or_purchase = (
            inv.direction == "debit"
            or inv.node_id in dataset.capex_or_purchase_node_ids
            or inv_role in {"PURCHASE", "CAPEX", "CAPITAL_EXPENDITURE", "EXPENSE"}
        )
        if is_capex_or_purchase:
            excluded_purchase_bills_total += inv.amount
            excl_ref = MetricEvidenceRef(
                neo4j_node_id=inv.node_id,
                source_document_id=inv.document_id,
                evidence_classification=inv.evidence_classification,
                uncertainty_status=inv.uncertainty_status,
                verification_state=inv.verification_state,
                role_in_metric="EXCLUDED_PURCHASE_OR_CAPEX_BILL",
            )
            evidence_refs.append(excl_ref)
            accrual_refs.append(excl_ref)
            assumptions.append(
                CalculationAssumption(
                    metric_code="ACCRUAL_OPERATING_REVENUE",
                    assumption_key=f"excluded_purchase_or_capex_{inv.node_id}",
                    assumption_value=str(inv.amount),
                    rationale=f"Invoice {inv.node_id} excluded from operating revenue (classified as purchase bill / capital expenditure).",
                    is_limitation=False,
                )
            )
            continue
        if inv.direction != "credit":
            excluded_unknown_invoices_total += inv.amount
            unk_ref = MetricEvidenceRef(
                neo4j_node_id=inv.node_id,
                source_document_id=inv.document_id,
                evidence_classification=inv.evidence_classification,
                uncertainty_status=inv.uncertainty_status,
                verification_state=inv.verification_state,
                role_in_metric="EXCLUDED_UNKNOWN_DIRECTION_INVOICE",
            )
            evidence_refs.append(unk_ref)
            accrual_refs.append(unk_ref)
            assumptions.append(
                CalculationAssumption(
                    metric_code="ACCRUAL_OPERATING_REVENUE",
                    assumption_key=f"excluded_unknown_direction_{inv.node_id}",
                    assumption_value=str(inv.amount),
                    rationale=f"Invoice {inv.node_id} has direction='{inv.direction}' and cannot be counted as sales revenue without explicit sales confirmation.",
                    is_limitation=True,
                )
            )
            continue
        accrual_total += inv.amount
        sales_invoices_total += inv.amount
        role = "DEDUPLICATED_OUT_CASH" if inv.node_id in settled_inv_ids else "INCLUDED_ACCRUAL_RECEIVABLE"
        inv_ref = MetricEvidenceRef(
            neo4j_node_id=inv.node_id,
            source_document_id=inv.document_id,
            evidence_classification=inv.evidence_classification,
            uncertainty_status=inv.uncertainty_status,
            verification_state=inv.verification_state,
            role_in_metric=role,
        )
        evidence_refs.append(inv_ref)
        accrual_refs.append(inv_ref)

    # Cash: evaluate credit transactions + refunds
    customer_advances_total = Decimal("0.00")
    pending_orders_total = Decimal("0.00")
    for ord_rec in dataset.orders:
        if ord_rec.amount is None or ord_rec.verification_state == "CONTRADICTED":
            continue
        if ord_rec.node_id in fulfilled_order_ids:
            evidence_refs.append(
                MetricEvidenceRef(
                    neo4j_node_id=ord_rec.node_id,
                    source_document_id=ord_rec.document_id,
                    evidence_classification=ord_rec.evidence_classification,
                    uncertainty_status=ord_rec.uncertainty_status,
                    verification_state=ord_rec.verification_state,
                    role_in_metric="EXCLUDED_FULFILLED_ORDER",
                )
            )
            continue
        pending_orders_total += ord_rec.amount
        evidence_refs.append(
            MetricEvidenceRef(
                neo4j_node_id=ord_rec.node_id,
                source_document_id=ord_rec.document_id,
                evidence_classification=ord_rec.evidence_classification,
                uncertainty_status=ord_rec.uncertainty_status,
                verification_state=ord_rec.verification_state,
                role_in_metric="EXCLUDED_PENDING_ORDER",
            )
        )

    unlinked_cash_receipts_total = Decimal("0.00")

    for rcpt in dataset.receipts:
        if rcpt.amount is None or rcpt.verification_state == "CONTRADICTED":
            continue
        if rcpt.node_id in settled_receipt_ids or rcpt.node_id in tx_backed_receipt_ids:
            evidence_refs.append(
                MetricEvidenceRef(
                    neo4j_node_id=rcpt.node_id,
                    source_document_id=rcpt.document_id,
                    evidence_classification=rcpt.evidence_classification,
                    uncertainty_status=rcpt.uncertainty_status,
                    verification_state=rcpt.verification_state,
                    role_in_metric=(
                        "DEDUPLICATED_OUT_INVOICE_RECEIPT"
                        if rcpt.node_id in settled_receipt_ids
                        else "DEDUPLICATED_OUT_TX_BACKED_RECEIPT"
                    ),
                )
            )
            continue
        if rcpt.node_id in receipt_with_evidence_ids or rcpt.counterparty_id:
            unlinked_cash_receipts_total += rcpt.amount
            cash_total += rcpt.amount
            accrual_total += rcpt.amount
            cash_only_inflows += rcpt.amount
            if rcpt.year_month:
                cash_inflows_by_month[rcpt.year_month] += rcpt.amount
            if rcpt.counterparty_id:
                customer_rev[rcpt.counterparty_id] += rcpt.amount
            else:
                unattributed_rev += rcpt.amount
            rcpt_ref = MetricEvidenceRef(
                neo4j_node_id=rcpt.node_id,
                source_document_id=rcpt.document_id,
                evidence_classification=rcpt.evidence_classification,
                uncertainty_status=rcpt.uncertainty_status,
                verification_state=rcpt.verification_state,
                role_in_metric="INCLUDED_UNLINKED_CASH_RECEIPT",
            )
            evidence_refs.append(rcpt_ref)
            accrual_refs.append(rcpt_ref)

    credit_buckets: dict[str, dict[str, Any]] = {
        "customer_receipts": {"count": 0, "amount": Decimal("0.00"), "evidence_tier": "T3/T4"},
        "owner_transfers": {"count": 0, "amount": Decimal("0.00"), "evidence_tier": "T3"},
        "loans": {"count": 0, "amount": Decimal("0.00"), "evidence_tier": "T3"},
        "refunds": {"count": 0, "amount": Decimal("0.00"), "evidence_tier": "T3"},
        "other_identifiable_credits": {"count": 0, "amount": Decimal("0.00"), "evidence_tier": "T3"},
        "unresolved_credits": {"count": 0, "amount": Decimal("0.00"), "evidence_tier": "UNVERIFIED"},
    }

    for tx in dataset.transactions:
        if tx.amount is None or tx.verification_state == "CONTRADICTED":
            continue

        if tx.direction == "debit" and (_is_refund_debit(tx) or tx.node_id in refund_tx_ids):
            if _is_refund_debit(tx):
                refunds_total += tx.amount
                if tx.year_month:
                    cash_inflows_by_month[tx.year_month] -= tx.amount
                ref_refund = MetricEvidenceRef(
                    neo4j_node_id=tx.node_id,
                    source_document_id=tx.document_id,
                    evidence_classification=tx.evidence_classification,
                    uncertainty_status=tx.uncertainty_status,
                    verification_state=tx.verification_state,
                    role_in_metric="NETTED_REFUND",
                )
                evidence_refs.append(ref_refund)
                accrual_refs.append(ref_refund)
            continue

        if tx.direction != "credit":
            continue

        desc_lower = tx.description.lower()
        cp_lower = (tx.counterparty_name or "").strip().lower()

        if _is_non_operating_credit(tx):
            if any(k in desc_lower for k in ("own account", "self transfer", "owner", "capital")):
                bucket_key = "owner_transfers"
            elif any(k in desc_lower for k in ("loan", "disbursement", "nbfc", "mudra")):
                bucket_key = "loans"
            elif any(k in desc_lower for k in ("refund", "reversal", "cashback")):
                bucket_key = "refunds"
            else:
                bucket_key = "other_identifiable_credits"
            credit_buckets[bucket_key]["count"] += 1
            credit_buckets[bucket_key]["amount"] += tx.amount
            evidence_refs.append(
                MetricEvidenceRef(
                    neo4j_node_id=tx.node_id,
                    source_document_id=tx.document_id,
                    evidence_classification=tx.evidence_classification,
                    uncertainty_status=tx.uncertainty_status,
                    verification_state=tx.verification_state,
                    role_in_metric="EXCLUDED_NON_OPERATING",
                )
            )
            continue

        has_invoice_link = tx.node_id in settled_tx_ids
        has_order_advance = (tx.node_id in order_settled_tx_ids) and not has_invoice_link
        if has_order_advance:
            customer_advances_total += tx.amount
        is_confirmed_bravest_customer = bool(
            cp_lower and any(c in cp_lower or cp_lower in c for c in dataset.confirmed_customer_names)
        )
        is_explicit_unresolved_cp = bool(
            cp_lower and any(u in cp_lower or cp_lower in u for u in dataset.unresolved_counterparty_names)
        )
        has_customer_or_pos = bool(
            (tx.counterparty_id and not is_explicit_unresolved_cp)
            or is_confirmed_bravest_customer
            or has_order_advance
            or str(tx.properties.get("revenue_classification") or "").upper() == "OPERATING_REVENUE"
            or str(tx.properties.get("payment_method") or "").lower() in {"pos", "cash_register"}
        )

        # Bank credit without invoice/order/customer evidence is NOT automatically classified as revenue
        if not has_invoice_link and not has_customer_or_pos:
            unclassified_credits += tx.amount
            credit_buckets["unresolved_credits"]["count"] += 1
            credit_buckets["unresolved_credits"]["amount"] += tx.amount
            uncl_ref = MetricEvidenceRef(
                neo4j_node_id=tx.node_id,
                source_document_id=tx.document_id,
                evidence_classification=tx.evidence_classification,
                uncertainty_status=tx.uncertainty_status,
                verification_state=tx.verification_state,
                role_in_metric="EXCLUDED_UNCLASSIFIED_CREDIT",
            )
            evidence_refs.append(uncl_ref)
            unclassified_refs.append(uncl_ref)
            continue

        credit_buckets["customer_receipts"]["count"] += 1
        credit_buckets["customer_receipts"]["amount"] += tx.amount

        # Operating cash inflow
        cash_total += tx.amount
        if not has_invoice_link:
            accrual_total += tx.amount  # unbilled cash sale also counts once in total assessed revenue
            accrual_refs.append(
                MetricEvidenceRef(
                    neo4j_node_id=tx.node_id,
                    source_document_id=tx.document_id,
                    evidence_classification=tx.evidence_classification,
                    uncertainty_status=tx.uncertainty_status,
                    verification_state=tx.verification_state,
                    role_in_metric="INCLUDED_UNBILLED_CASH_SALE",
                )
            )

        pm = str(tx.properties.get("payment_method") or "").lower()
        if not pm:
            if any(k in desc_lower for k in ("upi/", "neft/", "imps/", "rtgs/", "pos/")):
                pm = "digital"
        if pm in {"upi", "neft", "rtgs", "imps", "bank", "pos", "card", "digital"}:
            digital_inflows += tx.amount
        else:
            cash_only_inflows += tx.amount

        if tx.year_month:
            cash_inflows_by_month[tx.year_month] += tx.amount

        if tx.counterparty_id:
            customer_rev[tx.counterparty_id] += tx.amount
        elif is_confirmed_bravest_customer and not is_explicit_unresolved_cp and cp_lower:
            customer_rev[cp_lower] += tx.amount
        else:
            unattributed_rev += tx.amount

        evidence_refs.append(
            MetricEvidenceRef(
                neo4j_node_id=tx.node_id,
                source_document_id=tx.document_id,
                evidence_classification=tx.evidence_classification,
                uncertainty_status=tx.uncertainty_status,
                verification_state=tx.verification_state,
                role_in_metric="INCLUDED_CASH_OPERATING",
            )
        )

    cash_total_net = max(Decimal("0.00"), cash_total - refunds_total)
    accrual_total_net = max(Decimal("0.00"), accrual_total - refunds_total)

    # 3. Build 4-channel monthly coverage
    doc_months_by_channel: dict[str, set[str]] = defaultdict(set)
    for doc in dataset.documents:
        props = doc.get("properties") or {}
        dtype = str(props.get("document_type") or "").lower()
        ext = props.get("extracted_fields") or {}
        months = ext.get("covered_months") or []
        if isinstance(months, str):
            months = [m.strip() for m in months.split(",") if m.strip()]
        for ym in months:
            if "bank" in dtype:
                doc_months_by_channel["bank_statements"].add(ym)
            elif "upi" in dtype or "pos" in dtype:
                doc_months_by_channel["upi_pos"].add(ym)
            elif "invoice" in dtype or "order" in dtype:
                doc_months_by_channel["invoices_orders"].add(ym)
            elif "cash" in dtype:
                doc_months_by_channel["cash_sales_records"].add(ym)

    # Infer coverage from observed transactions/invoices when explicit covered_months absent
    for tx in dataset.transactions:
        if tx.year_month:
            pm = str(tx.properties.get("payment_method") or "").lower()
            if pm in {"upi", "pos", "card"}:
                doc_months_by_channel["upi_pos"].add(tx.year_month)
            elif pm == "cash":
                doc_months_by_channel["cash_sales_records"].add(tx.year_month)
            else:
                doc_months_by_channel["bank_statements"].add(tx.year_month)
    for inv in dataset.invoices:
        if inv.year_month:
            doc_months_by_channel["invoices_orders"].add(inv.year_month)

    all_months = sorted(
        set(cash_inflows_by_month.keys())
        | doc_months_by_channel["bank_statements"]
        | doc_months_by_channel["upi_pos"]
        | doc_months_by_channel["invoices_orders"]
        | doc_months_by_channel["cash_sales_records"]
    )

    period_coverages: list[RevenuePeriodCoverage] = []
    full_coverage_values: list[Decimal] = []
    for ym in all_months:
        b_st = "COVERED" if ym in doc_months_by_channel["bank_statements"] else "MISSING"
        u_st = "COVERED" if ym in doc_months_by_channel["upi_pos"] else "MISSING"
        i_st = "COVERED" if ym in doc_months_by_channel["invoices_orders"] else "MISSING"
        c_st = "COVERED" if ym in doc_months_by_channel["cash_sales_records"] else "MISSING"

        status_map = {
            "bank_statements": b_st,
            "upi_pos": u_st,
            "invoices_orders": i_st,
            "cash_sales_records": c_st,
        }
        app_statuses = [status_map[ch] for ch in channels if ch in status_map]
        obs_rev = max(Decimal("0.00"), cash_inflows_by_month.get(ym, Decimal("0.00")))

        if app_statuses and all(s == "COVERED" for s in app_statuses):
            m_class = "CONFIRMED_ZERO_REVENUE" if obs_rev == Decimal("0.00") else "FULL_COVERAGE"
            full_coverage_values.append(obs_rev)
        elif any(s == "COVERED" for s in app_statuses):
            m_class = "PARTIAL_COVERAGE"
        else:
            m_class = "MISSING_COVERAGE"

        period_coverages.append(
            RevenuePeriodCoverage(
                year_month=ym,
                bank_statements_status=b_st,  # type: ignore[arg-type]
                upi_pos_status=u_st,  # type: ignore[arg-type]
                invoices_orders_status=i_st,  # type: ignore[arg-type]
                cash_sales_status=c_st,  # type: ignore[arg-type]
                applicable_channels=channels,
                month_classification=m_class,  # type: ignore[arg-type]
                observed_revenue=obs_rev,
            )
        )

    # 4. Consistency Tiers (only FULL_COVERAGE / CONFIRMED_ZERO_REVENUE months count)
    n_full = len(full_coverage_values)
    if n_full < 2:
        consistency_tier = "INSUFFICIENT_DATA"
        consistency_status = CalculationStatus.NOT_ASSESSABLE
        cov_val: Decimal | None = None
    else:
        if n_full < 6:
            consistency_tier = "DESCRIPTIVE_ONLY"
            consistency_status = CalculationStatus.PARTIALLY_CALCULATED
        elif n_full < 12:
            consistency_tier = "PRELIMINARY_CONSISTENCY"
            consistency_status = CalculationStatus.CALCULATED
        else:
            consistency_tier = "PREFERRED_SEASONAL"
            consistency_status = CalculationStatus.CALCULATED

        mean_rev = sum(full_coverage_values) / Decimal(n_full)
        if mean_rev > Decimal("0"):
            variance = sum((x - mean_rev) ** 2 for x in full_coverage_values) / Decimal(n_full)
            std_dev = variance.sqrt()
            cov_val = (std_dev / mean_rev).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        else:
            cov_val = Decimal("0.0000")

    monthly_cash_avg = (
        (cash_total_net / Decimal(n_full)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if n_full > 0
        else None
    )

    # 5. Customer concentration
    total_attributed = sum(customer_rev.values())
    if cash_total_net > Decimal("0") and total_attributed > Decimal("0"):
        sorted_cust = sorted(customer_rev.values(), reverse=True)
        top1_pct = ((sorted_cust[0] / cash_total_net) * Decimal("100")).quantize(Decimal("0.01"))
        top3_pct = ((sum(sorted_cust[:3]) / cash_total_net) * Decimal("100")).quantize(Decimal("0.01"))
        conc_status = (
            CalculationStatus.PARTIALLY_CALCULATED
            if unattributed_rev > (cash_total_net * Decimal("0.30"))
            else CalculationStatus.CALCULATED
        )
    else:
        top1_pct = None
        top3_pct = None
        conc_status = CalculationStatus.NOT_ASSESSABLE

    assumptions.append(
        CalculationAssumption(
            metric_code="CASH_OPERATING_INFLOWS",
            assumption_key="applicable_revenue_channels",
            assumption_value=",".join(channels),
            rationale="Monthly coverage evaluated independently across applicable source channels.",
            is_limitation=False,
        )
    )
    if unclassified_credits > Decimal("0"):
        assumptions.append(
            CalculationAssumption(
                metric_code="UNCLASSIFIED_CREDITS",
                assumption_key="bank_credits_not_auto_revenue",
                assumption_value=str(unclassified_credits),
                rationale="Unlinked bank credits excluded from operating revenue until invoice/customer evidence is supplied.",
                is_limitation=True,
            )
        )

    metrics = [
        MetricResult(
            metric_code="CASH_OPERATING_INFLOWS",
            metric_name="Cash Operating Inflows (Deduplicated Net)",
            value_numeric=cash_total_net if (cash_total_net > 0 or n_full > 0) else None,
            value_json={
                "digital_inflows": str(digital_inflows),
                "cash_inflows": str(cash_only_inflows),
                "customer_advances_on_orders": str(customer_advances_total),
                "pending_orders_not_counted_as_revenue": str(pending_orders_total),
                "unlinked_cash_receipts": str(unlinked_cash_receipts_total),
                "monthly_average": str(monthly_cash_avg) if monthly_cash_avg is not None else None,
                "allocation_warnings": allocation_warnings,
            },
            unit="INR",
            assessment_period=f"{n_full} full-coverage months",
            calculation_status=(
                CalculationStatus.CALCULATED
                if n_full > 0 and not allocation_warnings
                else (CalculationStatus.PARTIALLY_CALCULATED if cash_total_net > 0 else CalculationStatus.NOT_ASSESSABLE)
            ),
            formula_applied="sum(settled_and_cash_operating_credits) - sum(refunds)",
            limitations=allocation_warnings,
            evidence_refs=evidence_refs,
        ),
        MetricResult(
            metric_code="ACCRUAL_OPERATING_REVENUE",
            metric_name="Accrual Operating Revenue (Deduplicated Net)",
            value_numeric=accrual_total_net if (accrual_total_net > 0 or n_full > 0) else None,
            value_json={
                "sales_invoices_total": str(sales_invoices_total),
                "excluded_purchase_bills_total": str(excluded_purchase_bills_total),
                "excluded_unknown_direction_invoices_total": str(excluded_unknown_invoices_total),
                "unlinked_cash_receipts_total": str(unlinked_cash_receipts_total),
                "refunds_deducted": str(refunds_total),
            },
            unit="INR",
            assessment_period=f"{n_full} full-coverage months",
            calculation_status=(
                CalculationStatus.CALCULATED if accrual_total_net > 0 else CalculationStatus.NOT_ASSESSABLE
            ),
            formula_applied="sum(sales_operating_invoices) + sum(unbilled_cash_sales) - sum(refunds)",
            evidence_refs=accrual_refs,
        ),
        MetricResult(
            metric_code="UNCLASSIFIED_CREDITS",
            metric_name="Unclassified Bank Credits",
            value_numeric=unclassified_credits,
            value_json={
                "credit_classification_breakdown": {
                    k: {"count": v["count"], "amount": str(v["amount"]), "evidence_tier": v["evidence_tier"]}
                    for k, v in credit_buckets.items()
                }
            },
            unit="INR",
            calculation_status=CalculationStatus.CALCULATED,
            formula_applied="sum(credit_transactions_without_operating_evidence)",
            evidence_refs=unclassified_refs,
        ),
        MetricResult(
            metric_code="REVENUE_CONSISTENCY",
            metric_name="Revenue Consistency (CoV)",
            value_numeric=cov_val,
            value_json={
                "consistency_tier": consistency_tier,
                "full_coverage_months": n_full,
                "partial_coverage_months": sum(1 for p in period_coverages if p.month_classification == "PARTIAL_COVERAGE"),
                "missing_coverage_months": sum(1 for p in period_coverages if p.month_classification == "MISSING_COVERAGE"),
            },
            unit="ratio",
            assessment_period=f"{n_full} full-coverage months",
            calculation_status=consistency_status,
            formula_applied="std_dev(full_coverage_monthly_revenue) / mean(full_coverage_monthly_revenue)",
        ),
        MetricResult(
            metric_code="CUSTOMER_CONCENTRATION",
            metric_name="Customer Concentration (Top-1 / Top-3)",
            value_numeric=top1_pct,
            value_json={
                "top1_pct": str(top1_pct) if top1_pct is not None else None,
                "top3_pct": str(top3_pct) if top3_pct is not None else None,
                "unattributed_revenue": str(unattributed_rev),
            },
            unit="percent",
            calculation_status=conc_status,
            formula_applied="max_customer_revenue / total_cash_operating_inflows * 100",
        ),
    ]

    return RevenueAnalysisOutput(
        metrics=metrics,
        assumptions=assumptions,
        period_coverages=period_coverages,
        consistency_tier=consistency_tier,
        cash_operating_inflows_total=cash_total_net,
        monthly_cash_operating_inflows=monthly_cash_avg,
        accrual_operating_revenue_total=accrual_total_net,
        covered_months_count=n_full,
    )
