"""Deterministic Accrual COGS, Gross Profit, Operating Cash Surplus, and OACADS."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from app.schemas.appraisal import (
    CalculationAssumption,
    CalculationStatus,
    ExpenseCategory,
    MetricEvidenceRef,
    MetricResult,
)
from app.services.appraisal.evidence_mapper import FinancialEvidenceDataset
from app.services.appraisal.revenue import RevenueAnalysisOutput


@dataclass
class CashFlowProfitabilityOutput:
    metrics: list[MetricResult]
    assumptions: list[CalculationAssumption]
    operating_cash_surplus_total: Decimal | None
    monthly_operating_cash_surplus: Decimal | None
    oacads_total: Decimal | None
    monthly_oacads: Decimal | None


def analyze_profitability_and_cashflow(
    dataset: FinancialEvidenceDataset,
    revenue_out: RevenueAnalysisOutput,
    *,
    inventory_applicable: bool = True,
) -> CashFlowProfitabilityOutput:
    """Compute Accrual COGS/Gross Profit, Operating Cash Surplus, and OACADS without double-counting."""
    assumptions: list[CalculationAssumption] = []
    n_months = max(1, revenue_out.covered_months_count) if revenue_out.covered_months_count > 0 else None

    # Aggregate canonical debit buckets (never treating missing as zero)
    cash_cogs_items = [
        t for t in dataset.transactions
        if t.direction == "debit" and t.amount is not None and t.verification_state != "CONTRADICTED"
        and t.expense_category == ExpenseCategory.DIRECT_COGS
    ]
    cash_opex_items = [
        t for t in dataset.transactions
        if t.direction == "debit" and t.amount is not None and t.verification_state != "CONTRADICTED"
        and t.expense_category == ExpenseCategory.GENERAL_OPERATING_EXPENSE
    ]
    tax_items = [
        t for t in dataset.transactions
        if t.direction == "debit" and t.amount is not None and t.verification_state != "CONTRADICTED"
        and t.expense_category == ExpenseCategory.TAX_OUTFLOW
    ]
    maint_items = [
        t for t in dataset.transactions
        if t.direction == "debit" and t.amount is not None and t.verification_state != "CONTRADICTED"
        and t.expense_category == ExpenseCategory.ESSENTIAL_MAINTENANCE
    ]
    debt_items = [
        t for t in dataset.transactions
        if t.direction == "debit" and t.amount is not None and t.verification_state != "CONTRADICTED"
        and t.expense_category == ExpenseCategory.DEBT_SERVICE_OBLIGATION
    ]
    chit_items = [
        t for t in dataset.transactions
        if t.direction == "debit" and t.amount is not None and t.verification_state != "CONTRADICTED"
        and t.expense_category == ExpenseCategory.CHIT_SAVINGS_UNOBLIGATED
    ]
    withdrawal_items = [
        t for t in dataset.transactions
        if t.direction == "debit" and t.amount is not None and t.verification_state != "CONTRADICTED"
        and t.expense_category == ExpenseCategory.ACTUAL_OWNER_WITHDRAWAL
    ]
    unclassified_debits = [
        t for t in dataset.transactions
        if t.direction == "debit" and t.amount is not None and t.verification_state != "CONTRADICTED"
        and t.expense_category == ExpenseCategory.UNCLASSIFIED_OUTFLOW
    ]
    atm_withdrawals = [
        t for t in unclassified_debits
        if any(k in f"{t.description} {t.counterparty_name or ''}".lower() for k in ("atm cash", "atm wdl", "cash wdl", "cash withdrawal", "atm/"))
    ]
    atm_node_ids = {t.node_id for t in atm_withdrawals}
    other_unclassified_debits = [t for t in unclassified_debits if t.node_id not in atm_node_ids]
    capex_debits = [
        t for t in dataset.transactions
        if t.direction == "debit" and t.amount is not None and t.verification_state != "CONTRADICTED"
        and t.expense_category == ExpenseCategory.EXPANSION_CAPEX
    ]
    accrual_purchase_invoices = [
        i for i in dataset.invoices
        if i.direction == "debit" and i.amount is not None and i.verification_state != "CONTRADICTED"
    ]

    # 1. Accrual COGS & Gross Profit
    opening_inv = dataset.inventory_data.get("opening_inventory")
    closing_inv = dataset.inventory_data.get("closing_inventory")
    accrual_purchases = (
        sum((i.amount for i in accrual_purchase_invoices if i.amount is not None), Decimal("0.00"))
        if accrual_purchase_invoices
        else (sum((t.amount for t in cash_cogs_items if t.amount is not None), Decimal("0.00")) if cash_cogs_items else None)
    )

    gross_profit_val: Decimal | None = None
    gross_margin_pct: Decimal | None = None
    cogs_val: Decimal | None = None
    gp_limitations: list[str] = []

    if inventory_applicable:
        if opening_inv is not None and closing_inv is not None and accrual_purchases is not None and revenue_out.accrual_operating_revenue_total > 0:
            cogs_val = opening_inv + accrual_purchases - closing_inv
            gross_profit_val = revenue_out.accrual_operating_revenue_total - cogs_val
            gross_margin_pct = (
                (gross_profit_val / revenue_out.accrual_operating_revenue_total) * Decimal("100")
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            gp_status = CalculationStatus.CALCULATED
        elif accrual_purchases is not None:
            gp_status = CalculationStatus.PARTIALLY_CALCULATED
            gp_limitations.append(
                "Opening and/or closing inventory data is missing; purchases cannot be treated as 100% consumed COGS."
            )
            assumptions.append(
                CalculationAssumption(
                    metric_code="GROSS_PROFIT",
                    assumption_key="inventory_missing_no_full_consumption",
                    assumption_value="PARTIALLY_CALCULATED",
                    rationale="COGS requires Opening Inventory + Purchases - Closing Inventory.",
                    is_limitation=True,
                )
            )
        else:
            gp_status = CalculationStatus.NOT_ASSESSABLE
            gp_limitations.append("Inventory and direct purchase records are missing.")
    else:
        if cash_cogs_items and revenue_out.accrual_operating_revenue_total > 0:
            cogs_val = sum((t.amount for t in cash_cogs_items if t.amount is not None), Decimal("0.00"))
            gross_profit_val = revenue_out.accrual_operating_revenue_total - cogs_val
            gp_status = CalculationStatus.CALCULATED
        else:
            gp_status = CalculationStatus.NOT_ASSESSABLE
            gp_limitations.append("Direct service costs are missing.")

    # 2. Operating Cash Surplus (never treats missing opex/cogs as zero)
    has_cash_cogs = len(cash_cogs_items) > 0 or not inventory_applicable
    has_cash_opex = len(cash_opex_items) > 0
    cash_cogs_total = sum((t.amount for t in cash_cogs_items if t.amount is not None), Decimal("0.00"))
    cash_opex_total = sum((t.amount for t in cash_opex_items if t.amount is not None), Decimal("0.00"))
    tax_outflows_total = sum((t.amount for t in tax_items if t.amount is not None), Decimal("0.00"))
    maint_outflows_total = sum((t.amount for t in maint_items if t.amount is not None), Decimal("0.00"))
    debt_outflows_total = sum((t.amount for t in debt_items if t.amount is not None), Decimal("0.00"))
    chit_outflows_total = sum((t.amount for t in chit_items if t.amount is not None), Decimal("0.00"))
    owner_withdrawals_total = sum((t.amount for t in withdrawal_items if t.amount is not None), Decimal("0.00"))
    atm_withdrawals_total = sum((t.amount for t in atm_withdrawals if t.amount is not None), Decimal("0.00"))
    other_unclassified = sum((t.amount for t in other_unclassified_debits if t.amount is not None), Decimal("0.00"))
    capex_debits_total = sum((t.amount for t in capex_debits if t.amount is not None), Decimal("0.00"))
    total_debits_reconciled = (
        cash_cogs_total
        + cash_opex_total
        + capex_debits_total
        + tax_outflows_total
        + maint_outflows_total
        + debt_outflows_total
        + chit_outflows_total
        + owner_withdrawals_total
        + atm_withdrawals_total
        + other_unclassified
    )

    ocs_total: Decimal | None = None
    monthly_ocs: Decimal | None = None
    ocs_limitations: list[str] = []
    if atm_withdrawals_total > Decimal("0.00"):
        ocs_limitations.append(
            f"ATM/cash withdrawals totaling {atm_withdrawals_total} INR are excluded from operating expenses until business purpose is verified."
        )
    if other_unclassified > Decimal("0.00"):
        ocs_limitations.append(
            f"Unclassified bank debits totaling {other_unclassified} INR remain excluded from operating expenses."
        )

    if revenue_out.covered_months_count == 0 or revenue_out.cash_operating_inflows_total == Decimal("0.00"):
        ocs_status = CalculationStatus.NOT_ASSESSABLE
        ocs_limitations.append("Insufficient cash operating inflow coverage.")
    elif not has_cash_opex:
        ocs_status = CalculationStatus.NOT_ASSESSABLE
        ocs_limitations.append("Operating expense records are missing; missing expenses are never treated as zero.")
    elif inventory_applicable and not cash_cogs_items:
        ocs_status = CalculationStatus.PARTIALLY_CALCULATED
        ocs_limitations.append("Direct supplier/COGS cash outflows are missing.")
    else:
        ocs_total = revenue_out.cash_operating_inflows_total - (cash_cogs_total + cash_opex_total)
        monthly_ocs = (ocs_total / Decimal(n_months)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if n_months else None
        ocs_status = CalculationStatus.CALCULATED

    # 3. OACADS = Operating Cash Surplus - Taxes - Essential Maintenance - Essential Household Requirement
    taxes_total = (
        sum((t.amount for t in tax_items if t.amount is not None), Decimal("0.00"))
        if tax_items
        else dataset.taxes_total
    )
    maint_total = (
        sum((t.amount for t in maint_items if t.amount is not None), Decimal("0.00"))
        if maint_items
        else dataset.essential_maintenance_total
    )
    essential_hh_monthly = dataset.essential_household_requirement_monthly
    actual_withdrawals_total = sum((t.amount for t in withdrawal_items if t.amount is not None), Decimal("0.00"))

    oacads_total: Decimal | None = None
    monthly_oacads: Decimal | None = None
    oacads_limitations: list[str] = []
    missing_deductions: list[str] = []
    if taxes_total is None:
        missing_deductions.append("Taxes")
    if maint_total is None:
        missing_deductions.append("Essential Maintenance Expenditure")
    if essential_hh_monthly is None:
        missing_deductions.append("Essential Household Cash Requirement")

    if ocs_total is None or monthly_ocs is None:
        oacads_status = CalculationStatus.NOT_ASSESSABLE
        oacads_limitations.append("Operating Cash Surplus is not assessable.")
    elif missing_deductions:
        oacads_status = CalculationStatus.PARTIALLY_CALCULATED
        oacads_limitations.append(
            f"Missing OACADS deductions ({', '.join(missing_deductions)}); missing values are never treated as zero."
        )
    else:
        hh_total = essential_hh_monthly * Decimal(n_months)  # type: ignore[operator]
        oacads_total = ocs_total - taxes_total - maint_total - hh_total  # type: ignore[operator]
        monthly_oacads = (oacads_total / Decimal(n_months)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)  # type: ignore[operator]
        oacads_status = CalculationStatus.CALCULATED

    cogs_refs: list[MetricEvidenceRef] = [
        MetricEvidenceRef(
            neo4j_node_id=i.node_id,
            source_document_id=i.document_id,
            evidence_classification=i.evidence_classification,
            uncertainty_status=i.uncertainty_status,
            verification_state=i.verification_state,
            role_in_metric="INCLUDED_ACCRUAL_PURCHASE",
        )
        for i in accrual_purchase_invoices
    ]
    if not accrual_purchase_invoices and cash_cogs_items:
        cogs_refs.extend(
            MetricEvidenceRef(
                neo4j_node_id=t.node_id,
                source_document_id=t.document_id,
                evidence_classification=t.evidence_classification,
                uncertainty_status=t.uncertainty_status,
                verification_state=t.verification_state,
                role_in_metric="INCLUDED_DIRECT_COGS",
            )
            for t in cash_cogs_items
        )
    if dataset.business_node and (opening_inv is not None or closing_inv is not None):
        bnode = dataset.business_node
        cogs_refs.append(
            MetricEvidenceRef(
                neo4j_node_id=str(bnode.get("node_id")),
                source_document_id=str(bnode.get("node_id")),
                evidence_classification=str(bnode.get("evidence_classification") or "T4"),
                uncertainty_status=str(bnode.get("uncertainty_status") or "SUPPORTED"),
                verification_state="UNVERIFIED",
                role_in_metric="INCLUDED_DECLARED_INVENTORY",
            )
        )

    rev_metric = next((m for m in revenue_out.metrics if m.metric_code == "ACCRUAL_OPERATING_REVENUE"), None)
    gp_refs: list[MetricEvidenceRef] = []
    seen_gp: set[tuple[str | None, str]] = set()
    for r in (list(rev_metric.evidence_refs) if rev_metric else []) + cogs_refs:
        if r.role_in_metric == "EXCLUDED_PURCHASE_BILL":
            continue
        k = (r.neo4j_node_id, r.role_in_metric)
        if k not in seen_gp:
            seen_gp.add(k)
            gp_refs.append(r)

    oacads_refs: list[MetricEvidenceRef] = [
        MetricEvidenceRef(
            neo4j_node_id=t.node_id,
            source_document_id=t.document_id,
            evidence_classification=t.evidence_classification,
            uncertainty_status=t.uncertainty_status,
            verification_state=t.verification_state,
            role_in_metric="OBSERVED_OWNER_WITHDRAWAL",
        )
        for t in withdrawal_items
    ]
    oacads_refs.extend(
        MetricEvidenceRef(
            neo4j_node_id=t.node_id,
            source_document_id=t.document_id,
            evidence_classification=t.evidence_classification,
            uncertainty_status=t.uncertainty_status,
            verification_state=t.verification_state,
            role_in_metric="DEDUCTED_TAX",
        )
        for t in tax_items
    )
    oacads_refs.extend(
        MetricEvidenceRef(
            neo4j_node_id=t.node_id,
            source_document_id=t.document_id,
            evidence_classification=t.evidence_classification,
            uncertainty_status=t.uncertainty_status,
            verification_state=t.verification_state,
            role_in_metric="DEDUCTED_MAINTENANCE",
        )
        for t in maint_items
    )
    if dataset.business_node and essential_hh_monthly is not None:
        bnode = dataset.business_node
        oacads_refs.append(
            MetricEvidenceRef(
                neo4j_node_id=str(bnode.get("node_id")),
                source_document_id=str(bnode.get("node_id")),
                evidence_classification=str(bnode.get("evidence_classification") or "T4"),
                uncertainty_status=str(bnode.get("uncertainty_status") or "SUPPORTED"),
                verification_state="UNVERIFIED",
                role_in_metric="INCLUDED_DECLARED_HOUSEHOLD_REQUIREMENT",
            )
        )

    metrics = [
        MetricResult(
            metric_code="ACCRUAL_COGS",
            metric_name="Cost of Goods Sold (Accrual)",
            value_numeric=cogs_val,
            value_json={
                "opening_inventory": str(opening_inv) if opening_inv is not None else None,
                "purchases": str(accrual_purchases) if accrual_purchases is not None else None,
                "closing_inventory": str(closing_inv) if closing_inv is not None else None,
            },
            unit="INR",
            calculation_status=gp_status,
            formula_applied="Opening Inventory + Purchases - Closing Inventory",
            limitations=gp_limitations,
            evidence_refs=cogs_refs,
        ),
        MetricResult(
            metric_code="GROSS_PROFIT",
            metric_name="Gross Profit (Accrual)",
            value_numeric=gross_profit_val,
            value_json={"gross_margin_pct": str(gross_margin_pct) if gross_margin_pct is not None else None},
            unit="INR",
            calculation_status=gp_status,
            formula_applied="Accrual Operating Revenue - Accrual COGS",
            limitations=gp_limitations,
            evidence_refs=gp_refs,
        ),
        MetricResult(
            metric_code="OPERATING_CASH_SURPLUS",
            metric_name="Operating Cash Surplus",
            value_numeric=ocs_total,
            value_json={
                "cash_cogs": str(cash_cogs_total),
                "cash_general_opex": str(cash_opex_total),
                "capex_outflows": str(capex_debits_total),
                "classified_direct_costs": str(cash_cogs_total),
                "classified_operating_expenses": str(cash_opex_total),
                "classified_capex": str(capex_debits_total),
                "tax_outflows": str(tax_outflows_total),
                "essential_maintenance": str(maint_outflows_total),
                "debt_service_outflows": str(debt_outflows_total),
                "chit_savings_outflows": str(chit_outflows_total),
                "owner_withdrawals": str(owner_withdrawals_total),
                "atm_withdrawals_excluded": str(atm_withdrawals_total),
                "other_unclassified_debits_excluded": str(other_unclassified),
                "total_debits_reconciled": str(total_debits_reconciled),
                "monthly_average": str(monthly_ocs) if monthly_ocs is not None else None,
            },
            unit="INR",
            calculation_status=ocs_status,
            formula_applied="Cash Operating Inflows - (Cash DIRECT_COGS + Cash GENERAL_OPERATING_EXPENSE)",
            limitations=ocs_limitations,
            evidence_refs=[
                MetricEvidenceRef(
                    neo4j_node_id=t.node_id,
                    source_document_id=t.document_id,
                    evidence_classification=t.evidence_classification,
                    uncertainty_status=t.uncertainty_status,
                    verification_state=t.verification_state,
                    role_in_metric=f"DEDUCTED_{t.expense_category.value if t.expense_category else 'OPEX'}",
                )
                for t in (cash_cogs_items + cash_opex_items)
            ],
        ),
        MetricResult(
            metric_code="OACADS",
            metric_name="Owner-Adjusted Cash Available for Debt Service",
            value_numeric=monthly_oacads,
            value_json={
                "period_total": str(oacads_total) if oacads_total is not None else None,
                "monthly_oacads": str(monthly_oacads) if monthly_oacads is not None else None,
                "taxes_deducted": str(taxes_total) if taxes_total is not None else None,
                "essential_maintenance_deducted": str(maint_total) if maint_total is not None else None,
                "essential_household_monthly": str(essential_hh_monthly) if essential_hh_monthly is not None else None,
                "actual_owner_withdrawals_observed": str(actual_withdrawals_total),
                "missing_deductions": missing_deductions,
            },
            unit="INR/month",
            calculation_status=oacads_status,
            formula_applied="Operating Cash Surplus - Taxes - Essential Maintenance - Essential Household Cash Requirement",
            limitations=oacads_limitations,
            evidence_refs=oacads_refs,
        ),
    ]

    return CashFlowProfitabilityOutput(
        metrics=metrics,
        assumptions=assumptions,
        operating_cash_surplus_total=ocs_total,
        monthly_operating_cash_surplus=monthly_ocs,
        oacads_total=oacads_total,
        monthly_oacads=monthly_oacads,
    )
