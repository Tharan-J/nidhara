"""Deterministic Stress Testing over baseline financial figures (never mutates baseline)."""

from decimal import Decimal, ROUND_HALF_UP

from app.schemas.appraisal import CalculationStatus, StressScenarioResult
from app.services.appraisal.debt_service import DebtServiceOutput, compute_proposed_emi
from app.services.appraisal.profitability_cashflow import CashFlowProfitabilityOutput
from app.services.appraisal.revenue import RevenueAnalysisOutput


def run_stress_tests(
    *,
    revenue_out: RevenueAnalysisOutput,
    cf_out: CashFlowProfitabilityOutput,
    debt_out: DebtServiceOutput,
    requested_amount: Decimal,
    annual_interest_rate_pct: Decimal,
    tenure_months: int,
) -> list[StressScenarioResult]:
    """Run deterministic downside scenarios without mutating baseline metrics."""
    scenarios = [
        ("REVENUE_DROP_15_PCT", {"revenue_shock_pct": "-15", "opex_shock_pct": "0", "rate_shock_bps": 0}),
        ("REVENUE_DROP_25_PCT", {"revenue_shock_pct": "-25", "opex_shock_pct": "0", "rate_shock_bps": 0}),
        ("OPEX_INCREASE_15_PCT", {"revenue_shock_pct": "0", "opex_shock_pct": "+15", "rate_shock_bps": 0}),
        ("RATE_SHOCK_200_BPS", {"revenue_shock_pct": "0", "opex_shock_pct": "0", "rate_shock_bps": 200}),
    ]

    results: list[StressScenarioResult] = []
    n_months = max(1, revenue_out.covered_months_count) if revenue_out.covered_months_count > 0 else 1

    for name, params in scenarios:
        if cf_out.monthly_oacads is None or revenue_out.monthly_cash_operating_inflows is None:
            results.append(
                StressScenarioResult(
                    scenario_name=name,
                    parameters=params,
                    results={"reason": "Baseline OACADS or inflows not assessable."},
                    status=CalculationStatus.NOT_ASSESSABLE,
                )
            )
            continue

        rev_factor = Decimal("1") + (Decimal(params["revenue_shock_pct"]) / Decimal("100"))
        opex_factor = Decimal("1") + (Decimal(params["opex_shock_pct"]) / Decimal("100"))
        shocked_rate = annual_interest_rate_pct + (Decimal(params["rate_shock_bps"]) / Decimal("100"))

        rev_delta_monthly = revenue_out.monthly_cash_operating_inflows * (rev_factor - Decimal("1"))
        # Estimate monthly cash opex+cogs from baseline inflows - baseline ocs
        monthly_ocs = cf_out.monthly_operating_cash_surplus or Decimal("0")
        baseline_monthly_op_outflow = max(Decimal("0"), revenue_out.monthly_cash_operating_inflows - monthly_ocs)
        opex_delta_monthly = baseline_monthly_op_outflow * (opex_factor - Decimal("1"))

        stressed_monthly_oacads = (cf_out.monthly_oacads + rev_delta_monthly - opex_delta_monthly).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        stressed_emi = compute_proposed_emi(
            principal=requested_amount,
            annual_interest_rate_pct=shocked_rate,
            tenure_months=tenure_months,
        )
        total_debt = debt_out.existing_monthly_debt_service + stressed_emi
        stressed_dscr = (
            (stressed_monthly_oacads / total_debt).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            if total_debt > Decimal("0")
            else None
        )

        results.append(
            StressScenarioResult(
                scenario_name=name,
                parameters=params,
                results={
                    "stressed_monthly_oacads": str(stressed_monthly_oacads),
                    "stressed_proposed_emi": str(stressed_emi),
                    "stressed_cash_dscr": str(stressed_dscr) if stressed_dscr is not None else None,
                    "dscr_delta": (
                        str((stressed_dscr - debt_out.cash_dscr).quantize(Decimal("0.0001")))
                        if (stressed_dscr is not None and debt_out.cash_dscr is not None)
                        else None
                    ),
                },
                status=CalculationStatus.CALCULATED,
            )
        )

    return results
