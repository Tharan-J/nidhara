"""Deterministic Existing Liabilities, Proposed EMI, Cash DSCR, and Dual Burden Ratios."""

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
from app.services.appraisal.profitability_cashflow import CashFlowProfitabilityOutput
from app.services.appraisal.revenue import RevenueAnalysisOutput


@dataclass
class DebtServiceOutput:
    metrics: list[MetricResult]
    assumptions: list[CalculationAssumption]
    existing_monthly_debt_service: Decimal
    proposed_monthly_emi: Decimal
    cash_dscr: Decimal | None


def compute_proposed_emi(
    *, principal: Decimal, annual_interest_rate_pct: Decimal, tenure_months: int
) -> Decimal:
    """Deterministic annuity EMI formula."""
    if principal <= Decimal("0") or tenure_months <= 0:
        raise ValueError("Principal and tenure_months must be positive.")
    if annual_interest_rate_pct == Decimal("0"):
        return (principal / Decimal(tenure_months)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    monthly_rate = annual_interest_rate_pct / Decimal("1200")
    one_plus_r_n = (Decimal("1") + monthly_rate) ** tenure_months
    emi = (principal * monthly_rate * one_plus_r_n) / (one_plus_r_n - Decimal("1"))
    return emi.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def analyze_debt_service(
    dataset: FinancialEvidenceDataset,
    revenue_out: RevenueAnalysisOutput,
    cf_out: CashFlowProfitabilityOutput,
    *,
    requested_amount: Decimal,
    annual_interest_rate_pct: Decimal,
    tenure_months: int,
) -> DebtServiceOutput:
    """Compute existing debt service (with chit guard), proposed EMI, Cash DSCR, and dual burden ratios."""
    assumptions: list[CalculationAssumption] = []

    debt_txs = [
        t for t in dataset.transactions
        if t.direction == "debit" and t.amount is not None and t.verification_state != "CONTRADICTED"
        and t.expense_category == ExpenseCategory.DEBT_SERVICE_OBLIGATION
    ]
    chit_savings_txs = [
        t for t in dataset.transactions
        if t.direction == "debit" and t.amount is not None
        and t.expense_category == ExpenseCategory.CHIT_SAVINGS_UNOBLIGATED
    ]

    n_months = max(1, revenue_out.covered_months_count) if revenue_out.covered_months_count > 0 else 1
    existing_total = sum((t.amount for t in debt_txs if t.amount is not None), Decimal("0.00"))
    verified_monthly = (existing_total / Decimal(n_months)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    declared_monthly_total = Decimal("0.00")
    declared_monthly_obligations: list[dict] = []
    unknown_schedule_liabilities: list[dict] = []
    debt_limitations: list[str] = []
    supporting_doc_refs: list[str] = []

    for item in dataset.declared_liabilities:
        lender = str(item.get("lender") or "Unknown lender")
        ltype = str(item.get("type") or "Declared liability")
        raw_inst = item.get("monthly_installment_inr")
        raw_out = item.get("outstanding_claimed_inr")
        supp_doc = item.get("supporting_document")
        if supp_doc:
            supporting_doc_refs.append(str(supp_doc))
        inst_dec: Decimal | None = None
        if raw_inst is not None:
            try:
                inst_dec = Decimal(str(raw_inst)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            except Exception:
                inst_dec = None
        if inst_dec is not None and inst_dec > Decimal("0"):
            declared_monthly_total += inst_dec
            declared_monthly_obligations.append(
                {
                    "lender": lender,
                    "type": ltype,
                    "monthly_installment_inr": str(inst_dec),
                    "outstanding_claimed_inr": str(raw_out) if raw_out is not None else None,
                    "supporting_document": supp_doc,
                    "verification_status": "OWNER_DECLARED_UNVERIFIED",
                }
            )
        else:
            unknown_schedule_liabilities.append(
                {
                    "lender": lender,
                    "type": ltype,
                    "outstanding_claimed_inr": str(raw_out) if raw_out is not None else None,
                    "frequency": item.get("frequency"),
                    "supporting_document": supp_doc,
                    "note": "No monthly installment established; not converted to an invented monthly payment.",
                }
            )

    if declared_monthly_obligations:
        debt_limitations.append(
            f"Owner-declared monthly debt service of INR {declared_monthly_total} has no extracted repayment transactions in the Evidence Graph."
        )
    if unknown_schedule_liabilities:
        debt_limitations.append(
            f"{len(unknown_schedule_liabilities)} declared outstanding liability item(s) lack an established repayment schedule."
        )

    if debt_txs and not dataset.declared_liabilities:
        existing_monthly_val: Decimal | None = verified_monthly
        existing_debt_status = CalculationStatus.CALCULATED
        effective_existing_monthly = verified_monthly
    elif declared_monthly_total > Decimal("0"):
        existing_monthly_val = (verified_monthly + declared_monthly_total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        existing_debt_status = CalculationStatus.PARTIALLY_CALCULATED
        effective_existing_monthly = existing_monthly_val
    elif unknown_schedule_liabilities and verified_monthly == Decimal("0"):
        existing_monthly_val = None
        existing_debt_status = CalculationStatus.NOT_ASSESSABLE
        effective_existing_monthly = Decimal("0.00")
    else:
        existing_monthly_val = verified_monthly
        existing_debt_status = CalculationStatus.CALCULATED
        effective_existing_monthly = verified_monthly

    debt_refs: list[MetricEvidenceRef] = [
        MetricEvidenceRef(
            neo4j_node_id=t.node_id,
            source_document_id=t.document_id,
            evidence_classification=t.evidence_classification,
            uncertainty_status=t.uncertainty_status,
            verification_state=t.verification_state,
            role_in_metric="INCLUDED_VERIFIED_DEBT_SERVICE",
        )
        for t in debt_txs
    ]
    if dataset.declared_liabilities and dataset.business_node:
        bnode = dataset.business_node
        debt_refs.append(
            MetricEvidenceRef(
                neo4j_node_id=str(bnode.get("node_id")),
                source_document_id=str(bnode.get("node_id")),
                evidence_classification="T4",
                uncertainty_status="CANDIDATE",
                verification_state="UNVERIFIED",
                role_in_metric="OWNER_DECLARED_EXISTING_LIABILITIES",
            )
        )
    if supporting_doc_refs:
        supp_set = {s.lower() for s in supporting_doc_refs}
        for doc in dataset.documents:
            dprops = doc.get("properties") or {}
            orig = str(dprops.get("original_source_ref") or "").lower()
            ext_fn = str((dprops.get("extracted_fields") or {}).get("file_name") or "").lower()
            if orig in supp_set or ext_fn in supp_set:
                debt_refs.append(
                    MetricEvidenceRef(
                        neo4j_node_id=str(doc.get("node_id")),
                        source_document_id=str(dprops.get("document_id") or doc.get("node_id")),
                        evidence_classification=str(doc.get("evidence_classification") or "T4"),
                        uncertainty_status=str(doc.get("uncertainty_status") or "SUPPORTED"),
                        verification_state="UNVERIFIED",
                        role_in_metric="DECLARED_LIABILITY_SUPPORTING_DOC_UNEXTRACTED",
                    )
                )

    proposed_emi = compute_proposed_emi(
        principal=requested_amount,
        annual_interest_rate_pct=annual_interest_rate_pct,
        tenure_months=tenure_months,
    )
    total_monthly_debt = effective_existing_monthly + proposed_emi

    # Cash DSCR = OACADS / (Existing Monthly Debt Service + Proposed EMI)
    cash_dscr: Decimal | None = None
    dscr_limitations: list[str] = []
    if cf_out.monthly_oacads is None:
        dscr_status = CalculationStatus.NOT_ASSESSABLE
        dscr_limitations.append("OACADS is not assessable.")
    elif total_monthly_debt <= Decimal("0"):
        dscr_status = CalculationStatus.NOT_APPLICABLE
        dscr_limitations.append("Total monthly debt service is zero or negative.")
    else:
        cash_dscr = (cf_out.monthly_oacads / total_monthly_debt).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        dscr_status = CalculationStatus.CALCULATED

    # Dual Burden Indicators (no universal FOIR label)
    burden_inflows: Decimal | None = None
    if revenue_out.monthly_cash_operating_inflows and revenue_out.monthly_cash_operating_inflows > Decimal("0"):
        burden_inflows = (total_monthly_debt / revenue_out.monthly_cash_operating_inflows).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )
        burden_inflows_status = CalculationStatus.CALCULATED
    else:
        burden_inflows_status = CalculationStatus.NOT_ASSESSABLE

    burden_oacads: Decimal | None = None
    if cf_out.monthly_oacads is None:
        burden_oacads_status = CalculationStatus.NOT_ASSESSABLE
    elif cf_out.monthly_oacads <= Decimal("0"):
        burden_oacads_status = CalculationStatus.NOT_APPLICABLE
    else:
        burden_oacads = (total_monthly_debt / cf_out.monthly_oacads).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )
        burden_oacads_status = CalculationStatus.CALCULATED

    if chit_savings_txs:
        assumptions.append(
            CalculationAssumption(
                metric_code="EXISTING_MONTHLY_DEBT_SERVICE",
                assumption_key="undrawn_chit_excluded_from_debt_service",
                assumption_value=str(len(chit_savings_txs)),
                rationale="Un-drawn chit contributions are informal savings, not unconditional debt service.",
                is_limitation=False,
            )
        )

    metrics = [
        MetricResult(
            metric_code="EXISTING_MONTHLY_DEBT_SERVICE",
            metric_name="Existing Monthly Debt Service",
            value_numeric=existing_monthly_val,
            value_json={
                "period_total": str(existing_total),
                "verified_monthly_debt_service": str(verified_monthly),
                "owner_declared_monthly_debt_service": str(declared_monthly_total),
                "declared_monthly_obligations": declared_monthly_obligations,
                "outstanding_liabilities_unknown_schedule": unknown_schedule_liabilities,
                "missing_evidence_and_limitations": debt_limitations,
                "undrawn_chit_records_excluded": len(chit_savings_txs),
            },
            unit="INR/month",
            calculation_status=existing_debt_status,
            formula_applied="verified(sum(DEBT_SERVICE_OBLIGATION) / covered_months) + owner_declared_monthly_installments",
            limitations=debt_limitations,
            evidence_refs=debt_refs,
        ),
        MetricResult(
            metric_code="PROPOSED_EMI",
            metric_name="Proposed Monthly EMI",
            value_numeric=proposed_emi,
            value_json={
                "principal": str(requested_amount),
                "annual_interest_rate_pct": str(annual_interest_rate_pct),
                "tenure_months": tenure_months,
            },
            unit="INR/month",
            calculation_status=CalculationStatus.CALCULATED,
            formula_applied="P * r * (1+r)^n / ((1+r)^n - 1)",
        ),
        MetricResult(
            metric_code="CASH_DSCR",
            metric_name="Cash Debt Service Coverage Ratio",
            value_numeric=cash_dscr,
            unit="ratio",
            calculation_status=dscr_status,
            formula_applied="Monthly OACADS / (Existing Monthly Debt Service + Proposed EMI)",
            limitations=dscr_limitations,
        ),
        MetricResult(
            metric_code="DEBT_SERVICE_TO_OPERATING_CASH_INFLOWS",
            metric_name="Debt Service / Operating Cash Inflows",
            value_numeric=burden_inflows,
            unit="ratio",
            calculation_status=burden_inflows_status,
            formula_applied="(Existing Monthly Debt Service + Proposed EMI) / Monthly Operating Cash Inflows",
            limitations=["Ignores operating outflows; overstates capacity for low-margin businesses."],
        ),
        MetricResult(
            metric_code="DEBT_SERVICE_TO_OACADS",
            metric_name="Debt Service / OACADS",
            value_numeric=burden_oacads,
            unit="ratio",
            calculation_status=burden_oacads_status,
            formula_applied="(Existing Monthly Debt Service + Proposed EMI) / Monthly OACADS",
        ),
    ]

    return DebtServiceOutput(
        metrics=metrics,
        assumptions=assumptions,
        existing_monthly_debt_service=effective_existing_monthly,
        proposed_monthly_emi=proposed_emi,
        cash_dscr=cash_dscr,
    )
