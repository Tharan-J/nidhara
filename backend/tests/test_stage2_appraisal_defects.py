"""Regression tests for Stage 2 appraisal calculation, liability, evidence-ref, and attribution fixes."""

from decimal import Decimal
import unittest

from app.schemas.appraisal import CalculationStatus, ExpenseCategory
from app.services.appraisal.assessment_engine import build_business_understanding_profile
from app.services.appraisal.debt_service import analyze_debt_service
from app.services.appraisal.evidence_mapper import FinancialEvidenceDataset, MappedRecord
from app.services.appraisal.profitability_cashflow import analyze_profitability_and_cashflow
from app.services.appraisal.revenue import analyze_revenue


def _rec(
    node_id: str,
    node_type: str,
    amount: str,
    *,
    direction: str = "credit",
    ym: str = "2026-07",
    doc_id: str = "DOC-1",
    desc: str = "",
    exp_cat: ExpenseCategory | None = None,
    cp_name: str | None = None,
    props: dict | None = None,
) -> MappedRecord:
    return MappedRecord(
        node_id=node_id,
        node_type=node_type,
        amount=Decimal(amount),
        currency="INR",
        direction=direction,
        year_month=ym,
        transaction_date=f"{ym}-10",
        counterparty_id=None,
        counterparty_name=cp_name,
        description=desc,
        document_id=doc_id,
        evidence_classification="T4",
        uncertainty_status="SUPPORTED",
        verification_state="UNVERIFIED",
        expense_category=exp_cat,
        properties=props or {},
        source_references=[],
    )


class Stage2AppraisalDefectRegressionTests(unittest.TestCase):
    def test_accrual_revenue_excludes_purchase_bills_deducts_refunds_and_computes_gross_profit(self) -> None:
        ds = FinancialEvidenceDataset(
            business_id="BIZ-T1",
            graph_version="v1",
            business_node={
                "node_id": "BIZ-T1",
                "node_type": "Business",
                "evidence_classification": "T4",
                "uncertainty_status": "SUPPORTED",
                "properties": {"business_type": "retail_tailoring", "declared_attributes": {"opening_inventory": 10000, "closing_inventory": 15000}},
            },
            invoices=[
                _rec("INV-S1", "Invoice", "50000", direction="credit", doc_id="DOC-SALES"),
                _rec("INV-S2", "Invoice", "20000", direction="credit", doc_id="DOC-SALES"),
                _rec("PUR-B1", "Invoice", "90000", direction="debit", doc_id="DOC-PUR"),
            ],
            transactions=[
                _rec("TX-REF-1", "Transaction", "5000", direction="debit", doc_id="DOC-BANK", desc="Customer refund"),
                _rec("TX-UNCL-1", "Transaction", "12000", direction="credit", doc_id="DOC-BANK", desc="UPI credit"),
            ],
            inventory_data={"opening_inventory": Decimal("10000"), "closing_inventory": Decimal("15000")},
            essential_household_requirement_monthly=Decimal("8000"),
        )
        rev = analyze_revenue(ds)
        # Sales invoices (70,000) - refund (5,000) = 65,000; purchase bill (90,000) excluded
        self.assertEqual(rev.accrual_operating_revenue_total, Decimal("65000.00"))
        acc_metric = next(m for m in rev.metrics if m.metric_code == "ACCRUAL_OPERATING_REVENUE")
        self.assertEqual(acc_metric.value_json["sales_invoices_total"], "70000.00")
        self.assertEqual(acc_metric.value_json["excluded_purchase_bills_total"], "90000.00")
        self.assertTrue(any(r.neo4j_node_id == "PUR-B1" and r.role_in_metric == "EXCLUDED_PURCHASE_OR_CAPEX_BILL" for r in acc_metric.evidence_refs))
        self.assertTrue(any(r.neo4j_node_id == "INV-S1" for r in acc_metric.evidence_refs))
        self.assertTrue(any(r.neo4j_node_id == "TX-REF-1" and r.role_in_metric == "NETTED_REFUND" for r in acc_metric.evidence_refs))

        uncl_metric = next(m for m in rev.metrics if m.metric_code == "UNCLASSIFIED_CREDITS")
        self.assertEqual(uncl_metric.value_numeric, Decimal("12000.00"))
        self.assertEqual([r.neo4j_node_id for r in uncl_metric.evidence_refs], ["TX-UNCL-1"])

        cf = analyze_profitability_and_cashflow(ds, rev)
        cogs_m = next(m for m in cf.metrics if m.metric_code == "ACCRUAL_COGS")
        gp_m = next(m for m in cf.metrics if m.metric_code == "GROSS_PROFIT")
        oacads_m = next(m for m in cf.metrics if m.metric_code == "OACADS")
        # COGS = 10,000 + 90,000 - 15,000 = 85,000; Gross profit = 65,000 - 85,000 = -20,000
        self.assertEqual(cogs_m.value_numeric, Decimal("85000.00"))
        self.assertEqual(gp_m.value_numeric, Decimal("-20000.00"))
        self.assertTrue(any(r.neo4j_node_id == "PUR-B1" for r in cogs_m.evidence_refs))
        self.assertTrue(any(r.neo4j_node_id == "INV-S1" for r in gp_m.evidence_refs))
        # OACADS is NOT_ASSESSABLE and must not fabricate refs for missing Taxes/Maintenance
        self.assertEqual(oacads_m.calculation_status, CalculationStatus.NOT_ASSESSABLE)
        self.assertFalse(any(r.role_in_metric in {"DEDUCTED_TAX", "DEDUCTED_MAINTENANCE"} for r in oacads_m.evidence_refs))
        self.assertTrue(any(r.role_in_metric == "INCLUDED_DECLARED_HOUSEHOLD_REQUIREMENT" for r in oacads_m.evidence_refs))

    def test_declared_liabilities_shg_and_unknown_personal_borrowing(self) -> None:
        ds = FinancialEvidenceDataset(
            business_id="BIZ-T2",
            graph_version="v1",
            business_node={"node_id": "BIZ-T2", "node_type": "Business", "evidence_classification": "T4", "uncertainty_status": "SUPPORTED", "properties": {}},
            documents=[{"node_id": "DOC-008", "properties": {"document_id": "DOC-008", "original_source_ref": "SHG_passbook_pages.pdf"}}],
            declared_liabilities=[
                {"lender": "Self Help Group", "type": "Group loan", "monthly_installment_inr": 5000, "outstanding_claimed_inr": 42000, "supporting_document": "SHG_passbook_pages.pdf"},
                {"lender": "R Suresh", "type": "Personal borrowing", "monthly_installment_inr": None, "outstanding_claimed_inr": 20000},
            ],
        )
        rev = analyze_revenue(ds)
        cf = analyze_profitability_and_cashflow(ds, rev)
        debt = analyze_debt_service(ds, rev, cf, requested_amount=Decimal("300000"), annual_interest_rate_pct=Decimal("12.0"), tenure_months=24)
        m = next(x for x in debt.metrics if x.metric_code == "EXISTING_MONTHLY_DEBT_SERVICE")
        self.assertEqual(m.calculation_status, CalculationStatus.PARTIALLY_CALCULATED)
        self.assertEqual(m.value_numeric, Decimal("5000.00"))
        self.assertEqual(m.value_json["verified_monthly_debt_service"], "0.00")
        self.assertEqual(m.value_json["owner_declared_monthly_debt_service"], "5000.00")
        self.assertEqual(len(m.value_json["outstanding_liabilities_unknown_schedule"]), 1)
        self.assertEqual(m.value_json["outstanding_liabilities_unknown_schedule"][0]["lender"], "R Suresh")
        self.assertTrue(any(r.role_in_metric == "OWNER_DECLARED_EXISTING_LIABILITIES" for r in m.evidence_refs))
        self.assertTrue(any(r.neo4j_node_id == "DOC-008" for r in m.evidence_refs))

    def test_unknown_schedule_only_does_not_produce_false_zero(self) -> None:
        ds = FinancialEvidenceDataset(
            business_id="BIZ-T3",
            graph_version="v1",
            declared_liabilities=[{"lender": "R Suresh", "type": "Personal borrowing", "monthly_installment_inr": None, "outstanding_claimed_inr": 20000}],
        )
        rev = analyze_revenue(ds)
        cf = analyze_profitability_and_cashflow(ds, rev)
        debt = analyze_debt_service(ds, rev, cf, requested_amount=Decimal("100000"), annual_interest_rate_pct=Decimal("12.0"), tenure_months=12)
        m = next(x for x in debt.metrics if x.metric_code == "EXISTING_MONTHLY_DEBT_SERVICE")
        self.assertEqual(m.calculation_status, CalculationStatus.NOT_ASSESSABLE)
        self.assertIsNone(m.value_numeric)

    def test_verified_and_declared_liabilities_remain_distinguishable(self) -> None:
        ds = FinancialEvidenceDataset(
            business_id="BIZ-T4",
            graph_version="v1",
            transactions=[
                _rec("TX-EMI-1", "Transaction", "3000", direction="debit", ym="2026-07", exp_cat=ExpenseCategory.DEBT_SERVICE_OBLIGATION),
                _rec("TX-EMI-2", "Transaction", "3000", direction="debit", ym="2026-08", exp_cat=ExpenseCategory.DEBT_SERVICE_OBLIGATION),
            ],
            declared_liabilities=[{"lender": "SHG", "type": "Group loan", "monthly_installment_inr": 5000}],
        )
        rev = analyze_revenue(ds)
        cf = analyze_profitability_and_cashflow(ds, rev)
        debt = analyze_debt_service(ds, rev, cf, requested_amount=Decimal("100000"), annual_interest_rate_pct=Decimal("12.0"), tenure_months=12)
        m = next(x for x in debt.metrics if x.metric_code == "EXISTING_MONTHLY_DEBT_SERVICE")
        self.assertEqual(m.calculation_status, CalculationStatus.PARTIALLY_CALCULATED)
        self.assertEqual(m.value_json["verified_monthly_debt_service"], "6000.00")
        self.assertEqual(m.value_json["owner_declared_monthly_debt_service"], "5000.00")

    def test_customer_attribution_not_confirmed_when_only_unlinked_names_exist(self) -> None:
        ds = FinancialEvidenceDataset(
            business_id="BIZ-T5",
            graph_version="v1",
            invoices=[_rec("INV-1", "Invoice", "5000", direction="credit", cp_name="Lakshmi")],
        )
        profile = build_business_understanding_profile(ds)
        self.assertEqual(profile.customers_summary.value["observed_customers"], 0)
        self.assertEqual(profile.customers_summary.value["customer_attribution_status"], "UNATTRIBUTED")
        self.assertEqual(profile.customers_summary.provenance.value, "UNKNOWN")
        self.assertIn("cannot be confirmed", profile.customers_summary.notes)


if __name__ == "__main__":
    unittest.main()
