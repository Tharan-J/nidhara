"""Deterministic cross-section consistency validation for Case assessments and dossiers."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from app.schemas.appraisal import DomainCoverageResult, MetricResult
from app.services.appraisal.evidence_mapper import FinancialEvidenceDataset
from app.services.appraisal.revenue import RevenueAnalysisOutput


@dataclass(frozen=True)
class ConsistencyIssue:
    severity: str  # "ERROR" | "WARNING"
    code: str
    message: str


def validate_case_consistency(
    *,
    dataset: FinancialEvidenceDataset,
    revenue_out: RevenueAnalysisOutput,
    metrics: list[MetricResult],
    domain_coverages: list[DomainCoverageResult],
    target_graph_version: str,
    expected_verification_id: str | None = None,
    dossier_sections: dict[str, Any] | None = None,
) -> list[ConsistencyIssue]:
    """Validate cross-section financial, provenance, dependency, and version consistency before publishing."""
    issues: list[ConsistencyIssue] = []
    metric_map = {m.metric_code: m for m in metrics}
    cov_map = {d.domain_name: d for d in domain_coverages}

    # 1. Version consistency
    if dataset.graph_version != target_graph_version:
        issues.append(
            ConsistencyIssue(
                severity="ERROR",
                code="GRAPH_VERSION_MISMATCH",
                message=f"Dataset graph_version '{dataset.graph_version}' != target '{target_graph_version}'.",
            )
        )
    if expected_verification_id and dataset.verification_id != expected_verification_id:
        issues.append(
            ConsistencyIssue(
                severity="ERROR",
                code="VERIFICATION_VERSION_MISMATCH",
                message=f"Dataset verification_id '{dataset.verification_id}' != expected '{expected_verification_id}'.",
            )
        )

    # 2. Revenue double-counting check against reconciled settlements
    accrual_m = metric_map.get("ACCRUAL_OPERATING_REVENUE")
    cash_m = metric_map.get("CASH_OPERATING_INFLOWS")
    if accrual_m and accrual_m.value_numeric is not None and cash_m and cash_m.value_numeric is not None:
        settled_sum = sum(
            (Decimal(str(s.get("payment_amount") or "0")) for s in dataset.reconciled_settlements),
            Decimal("0.00"),
        )
        sales_inv_total = Decimal(str((accrual_m.value_json or {}).get("sales_invoices_total") or "0.00"))
        if settled_sum > Decimal("0.00") and accrual_m.value_numeric >= (cash_m.value_numeric + sales_inv_total) and sales_inv_total > Decimal("0.00"):
            issues.append(
                ConsistencyIssue(
                    severity="ERROR",
                    code="REVENUE_DOUBLE_COUNTING",
                    message=(
                        f"Accrual revenue ({accrual_m.value_numeric}) appears to double-count "
                        f"settled invoices ({sales_inv_total}) already included in cash inflows ({cash_m.value_numeric})."
                    ),
                )
            )

    # 3. Unclassified credits consistency
    uncl_m = metric_map.get("UNCLASSIFIED_CREDITS")
    if uncl_m and uncl_m.value_numeric is not None:
        breakdown = (uncl_m.value_json or {}).get("credit_classification_breakdown") or {}
        unres_amt = Decimal(str((breakdown.get("unresolved_credits") or {}).get("amount") or "0.00"))
        if abs(uncl_m.value_numeric - unres_amt) > Decimal("0.01"):
            issues.append(
                ConsistencyIssue(
                    severity="ERROR",
                    code="UNCLASSIFIED_CREDITS_MISMATCH",
                    message=f"UNCLASSIFIED_CREDITS ({uncl_m.value_numeric}) != unresolved_credits ({unres_amt}).",
                )
            )

    # 4. Explicit zero liabilities must never be reported as MISSING
    liab_cov = cov_map.get("LIABILITIES")
    if dataset.explicit_zero_liabilities and liab_cov and liab_cov.completeness_status == "MISSING":
        issues.append(
            ConsistencyIssue(
                severity="ERROR",
                code="ZERO_LIABILITY_MARKED_MISSING",
                message="Explicit zero-liability declaration exists, but LIABILITIES coverage is marked MISSING.",
            )
        )

    # 5. Customer concentration consistency (significant unattributed revenue when confirmed customers exist)
    conc_m = metric_map.get("CUSTOMER_CONCENTRATION")
    if conc_m and len(dataset.confirmed_customer_names) > 0:
        unattr = Decimal(str((conc_m.value_json or {}).get("unattributed_revenue") or "0.00"))
        if cash_m and cash_m.value_numeric and cash_m.value_numeric > Decimal("0.00"):
            unattr_ratio = unattr / cash_m.value_numeric
            if unattr_ratio > Decimal("0.50"):
                issues.append(
                    ConsistencyIssue(
                        severity="WARNING",
                        code="CUSTOMER_ATTRIBUTION_GAP",
                        message=(
                            f"Confirmed customers exist ({len(dataset.confirmed_customer_names)}), yet "
                            f"{(unattr_ratio * Decimal('100')).quantize(Decimal('0.01'))}% of cash operating inflows remain unattributed."
                        ),
                    )
                )

    # 6. Debit bucket reconciliation & ATM exclusion mutual exclusivity
    ocs_m = metric_map.get("OPERATING_CASH_SURPLUS")
    if ocs_m and ocs_m.value_json:
        vj = ocs_m.value_json
        if "unclassified_debits_excluded" in vj and "atm_withdrawals_excluded" in vj:
            issues.append(
                ConsistencyIssue(
                    severity="ERROR",
                    code="ATM_EXCLUSION_OVERLAP",
                    message="OPERATING_CASH_SURPLUS exposes overlapping atm_withdrawals_excluded and unclassified_debits_excluded.",
                )
            )
        if "total_debits_reconciled" in vj:
            reconciled_debits = Decimal(str(vj.get("total_debits_reconciled") or "0.00"))
            actual_debits = sum(
                (
                    t.amount
                    for t in dataset.transactions
                    if t.direction == "debit" and t.amount is not None and t.verification_state != "CONTRADICTED"
                ),
                Decimal("0.00"),
            )
            if abs(reconciled_debits - actual_debits) > Decimal("0.01"):
                issues.append(
                    ConsistencyIssue(
                        severity="ERROR",
                        code="DEBIT_RECONCILIATION_MISMATCH",
                        message=f"Reconciled debit buckets ({reconciled_debits}) != non-contradicted bank debits ({actual_debits}).",
                    )
                )

    # 7. Duplicate financial event detection in settlements
    seen_pairs: set[tuple[str, str]] = set()
    for s in dataset.reconciled_settlements:
        pair = (str(s.get("invoice_id") or ""), str(s.get("transaction_id") or ""))
        if pair in seen_pairs:
            issues.append(
                ConsistencyIssue(
                    severity="ERROR",
                    code="DUPLICATE_FINANCIAL_EVENT",
                    message=f"Duplicate settlement pair detected: invoice={pair[0]}, tx={pair[1]}.",
                )
            )
        seen_pairs.add(pair)

    # 8. CapEx exclusion invariant (CapEx/purchase nodes must not enter operating expenses or operating revenue)
    capex_tx_ids = {
        t.node_id
        for t in dataset.transactions
        if t.direction == "debit" and t.expense_category and t.expense_category.value == "EXPANSION_CAPEX"
    } | set(dataset.capex_or_purchase_node_ids)
    if ocs_m:
        for ref in ocs_m.evidence_refs:
            if ref.neo4j_node_id in capex_tx_ids and ref.role_in_metric == "DEDUCTED_GENERAL_OPERATING_EXPENSE":
                issues.append(
                    ConsistencyIssue(
                        severity="ERROR",
                        code="CAPEX_IN_OPEX_OR_REVENUE",
                        message=f"CapEx/purchase node {ref.neo4j_node_id} was included in operating expenses.",
                    )
                )
    if accrual_m:
        for ref in accrual_m.evidence_refs:
            if ref.neo4j_node_id in dataset.capex_or_purchase_node_ids and ref.role_in_metric == "INCLUDED_ACCRUAL_RECEIVABLE":
                issues.append(
                    ConsistencyIssue(
                        severity="ERROR",
                        code="CAPEX_IN_OPEX_OR_REVENUE",
                        message=f"CapEx/purchase node {ref.neo4j_node_id} was included in accrual operating revenue.",
                    )
                )

    # 9. Counterparty / Bravest classification conflicts
    if dataset.bravest_classification_conflicts:
        issues.append(
            ConsistencyIssue(
                severity="WARNING",
                code="COUNTERPARTY_CLASSIFICATION_CONFLICT",
                message=f"{len(dataset.bravest_classification_conflicts)} unresolved equal-rank Bravest classification conflict(s) preserved.",
            )
        )

    # 10. Asset evidence & provenance consistency
    if dataset.declared_assets and not dataset.supported_assets:
        issues.append(
            ConsistencyIssue(
                severity="WARNING",
                code="ASSET_PROVENANCE_GAP",
                message="Owner-declared assets exist without third-party or documentary Asset/Machinery graph support.",
            )
        )

    # 11. Reporting-period coverage consistency
    full_cov_months = sum(
        1 for p in revenue_out.period_coverages if p.month_classification in {"FULL_COVERAGE", "CONFIRMED_ZERO_REVENUE"}
    )
    if revenue_out.covered_months_count != full_cov_months:
        issues.append(
            ConsistencyIssue(
                severity="ERROR",
                code="REPORTING_PERIOD_COVERAGE_MISMATCH",
                message=f"covered_months_count ({revenue_out.covered_months_count}) != full-coverage periods ({full_cov_months}).",
            )
        )

    # 12. Metric dependency propagation
    oacads_m = metric_map.get("OACADS")
    dscr_m = metric_map.get("CASH_DSCR")
    cogs_m = metric_map.get("ACCRUAL_COGS")
    gp_m = metric_map.get("GROSS_PROFIT")
    if ocs_m and oacads_m and ocs_m.calculation_status.value == "NOT_ASSESSABLE" and oacads_m.calculation_status.value == "CALCULATED":
        issues.append(
            ConsistencyIssue(
                severity="ERROR",
                code="METRIC_DEPENDENCY_VIOLATION",
                message="OACADS cannot be CALCULATED when OPERATING_CASH_SURPLUS is NOT_ASSESSABLE.",
            )
        )
    if oacads_m and dscr_m and oacads_m.calculation_status.value == "NOT_ASSESSABLE" and dscr_m.calculation_status.value == "CALCULATED":
        issues.append(
            ConsistencyIssue(
                severity="ERROR",
                code="METRIC_DEPENDENCY_VIOLATION",
                message="CASH_DSCR cannot be CALCULATED when OACADS is NOT_ASSESSABLE.",
            )
        )
    if cogs_m and gp_m and cogs_m.calculation_status.value == "NOT_ASSESSABLE" and gp_m.calculation_status.value == "CALCULATED":
        issues.append(
            ConsistencyIssue(
                severity="ERROR",
                code="METRIC_DEPENDENCY_VIOLATION",
                message="GROSS_PROFIT cannot be CALCULATED when ACCRUAL_COGS is NOT_ASSESSABLE.",
            )
        )

    # 13. Dossier-to-assessment value consistency
    if dossier_sections is not None:
        sec_rev = dossier_sections.get("5_revenue_analysis") or {}
        if isinstance(sec_rev, dict) and cash_m and cash_m.value_numeric is not None:
            dos_cash = (sec_rev.get("cash_operating_inflows") or {}).get("value")
            if dos_cash is not None and abs(Decimal(str(dos_cash)) - cash_m.value_numeric) > Decimal("0.01"):
                issues.append(
                    ConsistencyIssue(
                        severity="ERROR",
                        code="DOSSIER_ASSESSMENT_MISMATCH",
                        message=f"Dossier cash_operating_inflows ({dos_cash}) != assessed metric ({cash_m.value_numeric}).",
                    )
                )

    return issues
