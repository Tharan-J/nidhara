"""Automated tests for the Nidhara Lender Assessment Report service, charts, PDF, and API."""

from datetime import datetime, timezone
from decimal import Decimal
import html
import json
import string
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import (
    CaseAssessmentRecord,
    CaseAssessmentVersionRecord,
    CaseDossierVersionRecord,
    CaseMetricResultRecord,
    CaseRevenuePeriodCoverageRecord,
    CaseSchemeEvaluationRecord,
    IntakePackageRecord,
)
from app.db.session import get_db
from app.main import app
from app.schemas.lender_report import LenderReportModel
from app.services.lender_report import (
    build_lender_report_model,
    render_lender_report_html,
    render_lender_report_pdf,
)
from app.services.lender_report.i18n import SUPPORTED_LANGUAGES, get_language_pack
from app.services.lender_report.i18n.glossary import PROTECTED_OFFICIAL_TERMS
from app.services.lender_report.narrative_generator import (
    LenderNarrativeContext,
    NarrativeGenerationError,
    _invoke_gemini_narrative,
    build_narrative_system_prompt,
    generate_lender_narratives,
    generate_lender_narratives_with_meta,
)


class LenderReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = SessionLocal()

        self.case = CaseAssessmentRecord(
            case_id="case_lr_1",
            business_id="BIZ-LR-1",
            workflow_id="wf-lr-1",
            loan_purpose="Working capital",
            requested_amount=Decimal("300000"),
            requested_tenure_months=24,
            proposed_interest_rate_pct=Decimal("12.0"),
            latest_version_id="ver_lr_v2",
            status="UPDATED_COMPLETED",
        )
        self.db.add(self.case)

        self.ver_v1 = CaseAssessmentVersionRecord(
            version_id="ver_lr_v1",
            case_id="case_lr_1",
            business_id="BIZ-LR-1",
            version_number=1,
            assessment_stage="INITIAL",
            graph_version="v1",
            business_profile_json={
                "business_name": {"value": "Meenakshi Tailoring"},
                "business_type": {"value": "retail_tailoring"},
                "location": {"value": "Coimbatore, Tamil Nadu"},
                "proprietor_details": {"value": [{"name": "Meenakshi R", "role": "owner"}], "provenance": "OWNER_DECLARED"},
                "registrations": {"value": {"Udyam": "UDYAM-123"}},
                "products_services": {"value": "Tailoring"},
                "customers_summary": {"value": {"sales_invoices_count": 13, "unattributed_invoice_counterparty_names_count": 10}},
                "suppliers_summary": {"value": {"observed_suppliers": 3}},
                "inventory_assets_summary": {"value": {"opening_inventory": "38000", "closing_inventory": "52000"}},
                "household_requirements_summary": {"value": {"essential_monthly_inr": "14500"}},
                "liabilities_summary": {"value": {"related_parties": [{"name": "R Suresh", "role": "brother_lender"}]}},
            },
            is_locked=True,
        )
        self.ver_v2 = CaseAssessmentVersionRecord(
            version_id="ver_lr_v2",
            case_id="case_lr_1",
            business_id="BIZ-LR-1",
            version_number=2,
            assessment_stage="UPDATED",
            graph_version="v3",
            verification_id="ver_bravest_secret",
            business_profile_json=self.ver_v1.business_profile_json,
            is_locked=True,
        )
        self.db.add_all([self.ver_v1, self.ver_v2])

        for vid, rev_amt in (("ver_lr_v1", Decimal("100000")), ("ver_lr_v2", Decimal("118550"))):
            self.db.add_all([
                CaseMetricResultRecord(metric_result_id=f"m_cash_{vid}", version_id=vid, business_id="BIZ-LR-1", metric_code="CASH_OPERATING_INFLOWS", metric_name="Cash Operating Inflows", value_numeric=Decimal("33050"), unit="INR", calculation_status="PARTIALLY_CALCULATED", formula_applied="sum"),
                CaseMetricResultRecord(metric_result_id=f"m_acc_{vid}", version_id=vid, business_id="BIZ-LR-1", metric_code="ACCRUAL_OPERATING_REVENUE", metric_name="Accrual Operating Revenue", value_numeric=rev_amt, value_json={"excluded_purchase_bills_total": "209150.00"}, unit="INR", calculation_status="CALCULATED", formula_applied="sum"),
                CaseMetricResultRecord(metric_result_id=f"m_uncl_{vid}", version_id=vid, business_id="BIZ-LR-1", metric_code="UNCLASSIFIED_CREDITS", metric_name="Unclassified Credits", value_numeric=Decimal("307250"), unit="INR", calculation_status="CALCULATED", formula_applied="sum"),
                CaseMetricResultRecord(metric_result_id=f"m_cogs_{vid}", version_id=vid, business_id="BIZ-LR-1", metric_code="ACCRUAL_COGS", metric_name="Accrual COGS", value_numeric=Decimal("195150"), value_json={"opening_inventory": "38000", "purchases": "209150", "closing_inventory": "52000"}, unit="INR", calculation_status="CALCULATED", formula_applied="open+pur-close"),
                CaseMetricResultRecord(metric_result_id=f"m_gp_{vid}", version_id=vid, business_id="BIZ-LR-1", metric_code="GROSS_PROFIT", metric_name="Gross Profit", value_numeric=Decimal("-76600"), value_json={"gross_margin_pct": "-64.61"}, unit="INR", calculation_status="CALCULATED", formula_applied="rev-cogs"),
                CaseMetricResultRecord(metric_result_id=f"m_ocs_{vid}", version_id=vid, business_id="BIZ-LR-1", metric_code="OPERATING_CASH_SURPLUS", metric_name="Operating Cash Surplus", value_numeric=None, value_json={"cash_cogs": "4200", "cash_general_opex": "124500"}, unit="INR", calculation_status="NOT_ASSESSABLE", formula_applied="in-out"),
                CaseMetricResultRecord(metric_result_id=f"m_oac_{vid}", version_id=vid, business_id="BIZ-LR-1", metric_code="OACADS", metric_name="OACADS", value_numeric=None, value_json={"essential_household_monthly": "14500"}, unit="INR/month", calculation_status="NOT_ASSESSABLE", formula_applied="ocs-ded"),
                CaseMetricResultRecord(metric_result_id=f"m_debt_{vid}", version_id=vid, business_id="BIZ-LR-1", metric_code="EXISTING_MONTHLY_DEBT_SERVICE", metric_name="Existing Debt", value_numeric=Decimal("5000"), value_json={"declared_monthly_obligations": [{"lender": "SHG", "type": "Group loan", "monthly_installment_inr": "5000", "outstanding_claimed_inr": "42000"}], "outstanding_liabilities_unknown_schedule": [{"lender": "R Suresh", "type": "Personal borrowing", "outstanding_claimed_inr": "20000", "frequency": "Irregular"}]}, unit="INR/month", calculation_status="PARTIALLY_CALCULATED", formula_applied="debt"),
                CaseMetricResultRecord(metric_result_id=f"m_emi_{vid}", version_id=vid, business_id="BIZ-LR-1", metric_code="PROPOSED_EMI", metric_name="Proposed EMI", value_numeric=Decimal("14122.04"), unit="INR/month", calculation_status="CALCULATED", formula_applied="emi"),
                CaseMetricResultRecord(metric_result_id=f"m_cont_{vid}", version_id=vid, business_id="BIZ-LR-1", metric_code="BUSINESS_CONTINUITY", metric_name="Continuity", value_numeric=Decimal("6"), unit="months", calculation_status="CALCULATED", formula_applied="months"),
            ])

        self.db.add_all([
            CaseRevenuePeriodCoverageRecord(period_id="p_1", version_id="ver_lr_v2", year_month="2026-06", bank_statements_status="COVERED", upi_pos_status="MISSING", invoices_orders_status="COVERED", cash_sales_status="MISSING", applicable_channels_json=[], month_classification="PARTIAL_COVERAGE", observed_revenue=Decimal("5650")),
            CaseRevenuePeriodCoverageRecord(period_id="p_2", version_id="ver_lr_v2", year_month="2026-07", bank_statements_status="COVERED", upi_pos_status="MISSING", invoices_orders_status="COVERED", cash_sales_status="MISSING", applicable_channels_json=[], month_classification="PARTIAL_COVERAGE", observed_revenue=Decimal("5550")),
            CaseSchemeEvaluationRecord(evaluation_id="sc_1", version_id="ver_lr_v2", scheme_code="PMMY", scheme_name="Pradhan Mantri MUDRA Yojana", jurisdiction="CENTRAL", rule_version="1.0", source_reference="https://example.com", last_verified_date="2026-01-01", applicant_eligibility_status="ELIGIBLE", facility_eligibility_status="ELIGIBLE", benefit_eligibility_status="ELIGIBLE", overall_status="ELIGIBLE", matched_conditions_json=["Business activity 'retail_tailoring' aligns with ['non_farm_micro_enterprise', 'allied_agriculture_activities']"], unmet_conditions_json=[], missing_conditions_json=[], required_documents_json=[], explanation="Eligible"),
            IntakePackageRecord(
                workflow_id="wf-lr-1",
                package_id="pkg-1",
                business_id="BIZ-LR-1",
                payload_json={
                    "entities": [{"name": "Sri Venkateswara Textiles", "role": "supplier"}],
                    "financial_records": [
                        {"record_id": "ORD-001", "record_type": "order", "amount": "67500", "description": "School uniforms"},
                        {"record_id": "ORD-003", "record_type": "order", "amount": "108000", "description": "Uniform order for next term"},
                    ],
                },
            ),
        ])
        self.db.commit()

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        self.db.close()

    def test_model_preserves_values_charts_and_excludes_internal_ids(self) -> None:
        model = build_lender_report_model(self.db, case_id="case_lr_1")
        self.assertIsInstance(model, LenderReportModel)
        self.assertEqual(model.version_id, "ver_lr_v2")
        self.assertEqual(model.monthly_sales_chart.values, [5650.0, 5550.0])
        self.assertEqual(model.orders_chart.bars[0].value, 67500.0)
        self.assertEqual(model.revenue_composition_chart.bars[2].display_text, "Data N/A")
        self.assertEqual(model.obligations_chart.bars[2].value, 19122.04)

        html_out = render_lender_report_html(model)
        for internal_tok in ("ver_bravest_secret", "Bravest", "UNVERIFIED", "NOT_ASSESSABLE", "INSUFFICIENT_EVIDENCE", "POTENTIALLY_ELIGIBLE", "find_"):
            self.assertNotIn(internal_tok, html_out)
        for sec in ("1. Applicant Profile", "2. Business Profile", "3. Business Operations", "4. Revenue Assessment", "5. Expense and Profitability Assessment", "6. Cash Flow and Repayment Capacity", "7. Assets and Liabilities", "8. Government Scheme Opportunities", "9. Overall Business and Financial Position"):
            self.assertIn(sec, html_out)

    def test_language_pack_key_parity_and_rejection(self) -> None:
        en_pack = get_language_pack("en")
        self.assertEqual(SUPPORTED_LANGUAGES, ("en", "ta", "ml", "hi", "kn", "te"))
        for lang in SUPPORTED_LANGUAGES:
            pack = get_language_pack(lang)
            self.assertEqual(set(pack.strings.keys()), set(en_pack.strings.keys()), msg=f"Key mismatch in {lang}")
            self.assertEqual(
                set(pack.scheme_replacements.keys()),
                set(en_pack.scheme_replacements.keys()),
                msg=f"Scheme key mismatch in {lang}",
            )
            self.assertEqual(len(pack.months), 12)
            for k, v in pack.strings.items():
                self.assertTrue(v.strip(), msg=f"Empty string for {lang}.{k}")
                en_fields = {fname for _, fname, _, _ in string.Formatter().parse(en_pack.strings[k]) if fname}
                lang_fields = {fname for _, fname, _, _ in string.Formatter().parse(v) if fname}
                self.assertEqual(lang_fields, en_fields, msg=f"Placeholder mismatch in {lang}.{k}")
            if lang != "en":
                for k in ("doc_title", "sec_exec", "sec_1", "sec_4", "sec_9"):
                    self.assertNotEqual(pack.strings[k], en_pack.strings[k], msg=f"{lang}.{k} not localized")

        with self.assertRaises(ValueError):
            get_language_pack("fr")
        with self.assertRaises(ValueError):
            get_language_pack("")

    def test_all_six_languages_numeric_invariance_html_and_pdf(self) -> None:
        base_model = build_lender_report_model(self.db, case_id="case_lr_1", language="en")
        for lang in SUPPORTED_LANGUAGES:
            pack = get_language_pack(lang)
            model = build_lender_report_model(self.db, case_id="case_lr_1", language=lang)
            self.assertEqual(model.language, lang)
            self.assertEqual(model.monthly_sales_chart.values, base_model.monthly_sales_chart.values)
            self.assertEqual(
                [b.value for b in model.orders_chart.bars],
                [b.value for b in base_model.orders_chart.bars],
            )
            self.assertEqual(
                [b.value for b in model.obligations_chart.bars],
                [b.value for b in base_model.obligations_chart.bars],
            )
            self.assertEqual(
                [b.value for b in model.profitability_chart.bars],
                [b.value for b in base_model.profitability_chart.bars],
            )

            html_out = render_lender_report_html(model)
            self.assertIn(f'<html lang="{lang}">', html_out)
            self.assertIn(html.escape(pack.t("doc_title"), quote=False), html_out)
            self.assertIn(html.escape(pack.t("sec_exec"), quote=False), html_out)
            self.assertIn(html.escape(pack.t("sec_9"), quote=False), html_out)
            # Proper nouns, order IDs, registration, and scheme name preserved
            for token in ("Meenakshi R", "Meenakshi Tailoring", "Sri Venkateswara Textiles", "ORD-001", "ORD-003", "UDYAM-123", "Pradhan Mantri MUDRA Yojana"):
                self.assertIn(token, html_out)
            if lang != "en":
                self.assertNotIn("1. Applicant Profile", html_out)
                self.assertNotIn("Executive Summary", html_out)
                self.assertNotIn("Loan Request Summary", html_out)

            pdf_bytes = render_lender_report_pdf(model)
            self.assertTrue(pdf_bytes.startswith(b"%PDF-"), msg=f"Invalid PDF header for {lang}")
            self.assertGreater(len(pdf_bytes), 5000, msg=f"Unexpectedly small PDF for {lang}")

    def test_api_endpoint_auth_version_selection_and_errors(self) -> None:
        def _override_db():
            yield self.db

        app.dependency_overrides[get_db] = _override_db
        client = TestClient(app)

        # Valid default (latest v2)
        r = client.get("/api/v1/cases/case_lr_1/lender-report.pdf")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["content-type"], "application/pdf")
        self.assertIn("nidhara_lender_report_case_lr_1_v2.pdf", r.headers["content-disposition"])
        self.assertTrue(r.content.startswith(b"%PDF-"))

        # Historical version v1
        r_hist = client.get("/api/v1/cases/case_lr_1/lender-report.pdf?version_id=ver_lr_v1")
        self.assertEqual(r_hist.status_code, 200)
        self.assertIn("nidhara_lender_report_case_lr_1_v1.pdf", r_hist.headers["content-disposition"])

        # All 6 supported languages
        for lang in SUPPORTED_LANGUAGES:
            r_lang = client.get(f"/api/v1/cases/case_lr_1/lender-report.pdf?language={lang}")
            self.assertEqual(r_lang.status_code, 200, msg=f"API failed for language={lang}")
            self.assertEqual(r_lang.headers["content-type"], "application/pdf")
            self.assertTrue(r_lang.content.startswith(b"%PDF-"))

        # Unsupported language -> 422
        r_bad_lang = client.get("/api/v1/cases/case_lr_1/lender-report.pdf?language=fr")
        self.assertEqual(r_bad_lang.status_code, 422)

        # Unknown case -> 404
        r_404 = client.get("/api/v1/cases/case_missing/lender-report.pdf")
        self.assertEqual(r_404.status_code, 404)

        # Unauthorized business -> 403
        from app.core.auth import RequestIdentity, get_request_identity
        app.dependency_overrides[get_request_identity] = lambda: RequestIdentity(
            subject_id="restricted_user",
            is_admin=False,
            allowed_business_ids={"OTHER-BIZ"},
        )
        r_403 = client.get("/api/v1/cases/case_lr_1/lender-report.pdf")
        self.assertEqual(r_403.status_code, 403)

    def test_no_business_specific_hardcoding_in_static_i18n_packs(self) -> None:
        forbidden_tokens = (
            "tailor",
            "school",
            "uniform",
            "shg",
            "retail_tailoring",
            "garment",
            "fabric",
            "meenakshi",
            "suresh",
            "kovai",
        )
        for lang in SUPPORTED_LANGUAGES:
            pack = get_language_pack(lang)
            for key, val in pack.strings.items():
                low = val.lower()
                for tok in forbidden_tokens:
                    self.assertNotIn(tok, low, msg=f"Hardcoded token '{tok}' found in {lang}.strings[{key}]")
            for src, dst in pack.scheme_replacements.items():
                for tok in forbidden_tokens:
                    self.assertNotIn(tok, src.lower(), msg=f"Hardcoded token '{tok}' in {lang}.scheme_replacements key")
                    self.assertNotIn(tok, dst.lower(), msg=f"Hardcoded token '{tok}' in {lang}.scheme_replacements val")

    def test_narrative_generator_prompt_validation_and_leakage_rejection(self) -> None:
        prompt_ta = build_narrative_system_prompt("ta", "Tamil")
        self.assertIn("Language Code: ta", prompt_ta)
        self.assertIn("Language Name: Tamil", prompt_ta)
        self.assertIn("FINANCIAL INTEGRITY CONSTRAINT", prompt_ta)
        self.assertIn("NEVER assume the applicant operates a tailoring", prompt_ta)

        ctx = LenderNarrativeContext(
            applicant_name="Anitha K",
            business_name="Kaveri Dairy & Milk Chilling",
            business_category="dairy enterprise",
            location="Erode, Tamil Nadu",
            products_services="Raw milk chilling, curd, and ghee",
            registrations="FSSAI: FSSAI-2026-88",
            bookkeeping_method="Digital billing",
            operating_months=8,
            period_span="Apr 2026 – Nov 2026",
            requested_amount_display="₹4,50,000",
            requested_tenure_months=36,
            proposed_interest_rate_pct=11.5,
            loan_purpose="Milk chiller expansion",
            accrual_revenue_display="₹6,40,000",
            excluded_purchase_bills_display="₹3,10,000",
            cash_inflows_display="₹5,20,000",
            avg_monthly_inflow_display="₹65,000.00",
            observed_months_count=4,
            unattributed_credits_display="₹25,000",
            cogs_display="₹4,10,000",
            gross_profit_display="₹2,30,000",
            gross_profit_numeric=230000.0,
            gross_margin_pct="35.94",
            cash_outflows_display="₹3,80,000",
            cash_cogs_display="₹3,10,000",
            cash_opex_display="₹70,000",
            existing_monthly_debt_display="₹12,000",
            proposed_emi_display="₹14,839.20",
            total_indicative_obligations_display="₹26,839.20",
        )

        # Reject internal Bravest token leakage when allow_fallback=False
        def _leaky_llm(sys_p: str, user_j: str, lang: str):
            return {
                "executive_summary_points": ["Point 1 about dairy", "Point 2 Bravest check", "Point 3 summary"],
                "applicant_profile_note": "Anitha K operates Kaveri Dairy in Erode.",
                "business_profile_note": "Kaveri Dairy is a dairy enterprise.",
                "operations_narrative": "Daily milk collection and chilling operations.",
                "revenue_narrative": "Revenue from dairy sales invoices.",
                "profitability_narrative": "Positive gross margin of 35.94%.",
                "cashflow_narrative": "Operating inflows support ongoing obligations.",
                "assets_liabilities_scheme_narrative": "Equipment and cooperative loan details.",
                "overall_business_summary": "Active dairy enterprise in Erode.",
                "overall_financial_position": "Healthy documented gross profit.",
                "recommended_additional_info": "Collect daily UPI settlement logs.",
            }

        with self.assertRaises(NarrativeGenerationError):
            generate_lender_narratives(ctx, language="en", llm_caller=_leaky_llm, allow_fallback=False)

        # Reject malformed schema when allow_fallback=False
        with self.assertRaises(NarrativeGenerationError):
            generate_lender_narratives(ctx, language="ml", llm_caller=lambda s, u, l: {"bad": "json"}, allow_fallback=False)

    def _seed_synthetic_case(
        self,
        *,
        case_id: str,
        biz_id: str,
        wf_id: str,
        applicant_name: str,
        business_name: str,
        business_type: str,
        location: str,
        products: str,
        suppliers: list[str],
        loan_purpose: str,
        req_amt: str,
        gross_profit: str,
        gross_margin: str,
        lender_name: str,
        lender_type: str,
    ) -> None:
        vid = f"ver_{case_id}"
        self.db.add(
            CaseAssessmentRecord(
                case_id=case_id,
                business_id=biz_id,
                workflow_id=wf_id,
                loan_purpose=loan_purpose,
                requested_amount=Decimal(req_amt),
                requested_tenure_months=36,
                proposed_interest_rate_pct=Decimal("11.5"),
                latest_version_id=vid,
                status="UPDATED_COMPLETED",
            )
        )
        self.db.add(
            CaseAssessmentVersionRecord(
                version_id=vid,
                case_id=case_id,
                business_id=biz_id,
                version_number=1,
                assessment_stage="INITIAL",
                graph_version="v1",
                business_profile_json={
                    "business_name": {"value": business_name},
                    "business_type": {"value": business_type},
                    "location": {"value": location},
                    "proprietor_details": {"value": [{"name": applicant_name, "role": "owner"}], "provenance": "OWNER_DECLARED"},
                    "registrations": {"value": {"Udyam": f"UDYAM-{case_id.upper()}"}},
                    "products_services": {"value": products},
                    "customers_summary": {"value": {"sales_invoices_count": 24, "unattributed_invoice_counterparty_names_count": 14}},
                    "suppliers_summary": {"value": {"observed_suppliers": len(suppliers)}},
                    "inventory_assets_summary": {"value": {"opening_inventory": "45000", "closing_inventory": "60000"}},
                    "household_requirements_summary": {"value": {"essential_monthly_inr": "18000"}},
                    "liabilities_summary": {"value": {"related_parties": []}},
                },
                is_locked=True,
            )
        )
        self.db.add_all([
            CaseMetricResultRecord(metric_result_id=f"mc_{vid}", version_id=vid, business_id=biz_id, metric_code="CASH_OPERATING_INFLOWS", metric_name="Cash Inflows", value_numeric=Decimal("520000"), unit="INR", calculation_status="CALCULATED", formula_applied="sum"),
            CaseMetricResultRecord(metric_result_id=f"ma_{vid}", version_id=vid, business_id=biz_id, metric_code="ACCRUAL_OPERATING_REVENUE", metric_name="Accrual Revenue", value_numeric=Decimal("640000"), value_json={"excluded_purchase_bills_total": "310000"}, unit="INR", calculation_status="CALCULATED", formula_applied="sum"),
            CaseMetricResultRecord(metric_result_id=f"mu_{vid}", version_id=vid, business_id=biz_id, metric_code="UNCLASSIFIED_CREDITS", metric_name="Unclassified Credits", value_numeric=Decimal("25000"), unit="INR", calculation_status="CALCULATED", formula_applied="sum"),
            CaseMetricResultRecord(metric_result_id=f"mg_{vid}", version_id=vid, business_id=biz_id, metric_code="ACCRUAL_COGS", metric_name="Accrual COGS", value_numeric=Decimal("410000"), value_json={"opening_inventory": "45000", "purchases": "425000", "closing_inventory": "60000"}, unit="INR", calculation_status="CALCULATED", formula_applied="cogs"),
            CaseMetricResultRecord(metric_result_id=f"mp_{vid}", version_id=vid, business_id=biz_id, metric_code="GROSS_PROFIT", metric_name="Gross Profit", value_numeric=Decimal(gross_profit), value_json={"gross_margin_pct": gross_margin}, unit="INR", calculation_status="CALCULATED", formula_applied="gp"),
            CaseMetricResultRecord(metric_result_id=f"mo_{vid}", version_id=vid, business_id=biz_id, metric_code="OPERATING_CASH_SURPLUS", metric_name="OCS", value_numeric=None, value_json={"cash_cogs": "310000", "cash_general_opex": "70000"}, unit="INR", calculation_status="NOT_ASSESSABLE", formula_applied="ocs"),
            CaseMetricResultRecord(metric_result_id=f"md_{vid}", version_id=vid, business_id=biz_id, metric_code="EXISTING_MONTHLY_DEBT_SERVICE", metric_name="Existing Debt", value_numeric=Decimal("12000"), value_json={"declared_monthly_obligations": [{"lender": lender_name, "type": lender_type, "monthly_installment_inr": "12000", "outstanding_claimed_inr": "180000"}]}, unit="INR/month", calculation_status="CALCULATED", formula_applied="debt"),
            CaseMetricResultRecord(metric_result_id=f"me_{vid}", version_id=vid, business_id=biz_id, metric_code="PROPOSED_EMI", metric_name="EMI", value_numeric=Decimal("14839.20"), unit="INR/month", calculation_status="CALCULATED", formula_applied="emi"),
            CaseMetricResultRecord(metric_result_id=f"mt_{vid}", version_id=vid, business_id=biz_id, metric_code="BUSINESS_CONTINUITY", metric_name="Continuity", value_numeric=Decimal("8"), unit="months", calculation_status="CALCULATED", formula_applied="months"),
        ])
        self.db.add_all([
            CaseRevenuePeriodCoverageRecord(period_id=f"p1_{vid}", version_id=vid, year_month="2026-08", bank_statements_status="COVERED", upi_pos_status="COVERED", invoices_orders_status="COVERED", cash_sales_status="MISSING", applicable_channels_json=[], month_classification="PARTIAL_COVERAGE", observed_revenue=Decimal("125000")),
            CaseRevenuePeriodCoverageRecord(period_id=f"p2_{vid}", version_id=vid, year_month="2026-09", bank_statements_status="COVERED", upi_pos_status="COVERED", invoices_orders_status="COVERED", cash_sales_status="MISSING", applicable_channels_json=[], month_classification="PARTIAL_COVERAGE", observed_revenue=Decimal("135000")),
            CaseSchemeEvaluationRecord(evaluation_id=f"sc_{vid}", version_id=vid, scheme_code="PMMY", scheme_name="Pradhan Mantri MUDRA Yojana", jurisdiction="CENTRAL", rule_version="1.0", source_reference="https://example.com", last_verified_date="2026-01-01", applicant_eligibility_status="ELIGIBLE", facility_eligibility_status="ELIGIBLE", benefit_eligibility_status="ELIGIBLE", overall_status="ELIGIBLE", matched_conditions_json=[f"Business activity '{business_type}' aligns with ['MANUFACTURING', 'SERVICE', 'BUSINESS']"], unmet_conditions_json=[], missing_conditions_json=[], required_documents_json=[], explanation="Eligible"),
            IntakePackageRecord(
                workflow_id=wf_id,
                package_id=f"pkg_{vid}",
                business_id=biz_id,
                payload_json={
                    "entities": [{"name": s, "role": "supplier"} for s in suppliers],
                    "financial_records": [],
                },
            ),
        ])
        self.db.commit()

    def test_multi_business_categories_across_all_six_languages(self) -> None:
        self._seed_synthetic_case(
            case_id="case_dairy_1",
            biz_id="BIZ-DAIRY-1",
            wf_id="wf-dairy-1",
            applicant_name="Anitha K",
            business_name="Kaveri Dairy & Milk Chilling",
            business_type="dairy_enterprise",
            location="Erode, Tamil Nadu",
            products="Raw milk chilling, curd, and ghee",
            suppliers=["Cauvery Milk Producers Union", "Erode Cold Chain Supplies"],
            loan_purpose="Milk chiller unit expansion",
            req_amt="450000",
            gross_profit="230000",
            gross_margin="35.94",
            lender_name="Erode Cooperative Bank",
            lender_type="Cooperative Term Loan",
        )
        self._seed_synthetic_case(
            case_id="case_fab_1",
            biz_id="BIZ-FAB-1",
            wf_id="wf-fab-1",
            applicant_name="Karthik V",
            business_name="Bharath Metal Fabrication",
            business_type="metal_fabrication_workshop",
            location="Hosur, Tamil Nadu",
            products="Steel gates, trusses, and agricultural equipment frames",
            suppliers=["Salem Steel Traders", "Hosur Welding Consumables"],
            loan_purpose="CNC plasma cutter purchase",
            req_amt="450000",
            gross_profit="230000",
            gross_margin="35.94",
            lender_name="Sundaram Machinery Finance",
            lender_type="NBFC Equipment Loan",
        )

        categories = [
            ("case_dairy_1", "Anitha K", "Kaveri Dairy & Milk Chilling", "Raw milk chilling, curd, and ghee", "Cauvery Milk Producers Union", ("tailor", "school", "uniform", "shg", "fabrication", "steel")),
            ("case_fab_1", "Karthik V", "Bharath Metal Fabrication", "Steel gates, trusses, and agricultural equipment frames", "Salem Steel Traders", ("tailor", "school", "uniform", "shg", "dairy", "milk")),
        ]

        seen_prompt_langs: list[str] = []

        def _lang_checking_caller(sys_p: str, user_j: str, lang: str):
            seen_prompt_langs.append(lang)
            # Force data-driven fallback after verifying prompt received exact language
            raise RuntimeError("trigger_data_driven_fallback")

        for case_id, applicant, biz_name, products, supplier, forbidden in categories:
            for lang in SUPPORTED_LANGUAGES:
                pack = get_language_pack(lang)
                model = build_lender_report_model(
                    self.db,
                    case_id=case_id,
                    language=lang,
                    llm_caller=_lang_checking_caller,
                    allow_narrative_fallback=True,
                )
                self.assertEqual(model.language, lang)
                self.assertEqual(model.monthly_sales_chart.values, [125000.0, 135000.0])
                self.assertEqual(model.obligations_chart.bars[2].value, 26839.20)
                html_out = render_lender_report_html(model)
                low_html = html_out.lower()
                for tok in (applicant, biz_name, products, supplier, "₹4,50,000", "₹6,40,000"):
                    self.assertIn(html.escape(tok, quote=False), html_out, msg=f"Missing {tok} in {case_id}/{lang}")
                for bad in forbidden + ("bravest", "not_assessable", "find_"):
                    self.assertNotIn(bad, low_html, msg=f"Leaked '{bad}' in {case_id}/{lang}")
                if lang != "en":
                    self.assertNotIn("1. Applicant Profile", html_out)
                    self.assertNotIn("Executive Summary", html_out)
                self.assertIn(html.escape(pack.t("doc_title"), quote=False), html_out)
                pdf_bytes = render_lender_report_pdf(model)
                self.assertTrue(pdf_bytes.startswith(b"%PDF-"), msg=f"Bad PDF for {case_id}/{lang}")

        self.assertEqual(len(seen_prompt_langs), 12)
        self.assertEqual(set(seen_prompt_langs), set(SUPPORTED_LANGUAGES))

    def test_bounded_gemini_retry_and_error_classification(self) -> None:
        valid_payload = {
            "executive_summary_points": ["Point 1", "Point 2", "Point 3"],
            "applicant_profile_note": "Applicant profile note text.",
            "business_profile_note": "Business profile note text.",
            "operations_narrative": "Operations narrative text.",
            "revenue_narrative": "Revenue narrative text.",
            "profitability_narrative": "Profitability narrative text.",
            "cashflow_narrative": "Cashflow narrative text.",
            "assets_liabilities_scheme_narrative": "Assets and schemes text.",
            "overall_business_summary": "Overall business summary text.",
            "overall_financial_position": "Overall financial position text.",
            "recommended_additional_info": "Recommended additional info text.",
        }

        class _FakeModels:
            def __init__(self, outcomes):
                self._outcomes = list(outcomes)
                self.calls = 0

            def generate_content(self, **kwargs):
                self.calls += 1
                item = self._outcomes[self.calls - 1]
                if isinstance(item, Exception):
                    raise item
                return SimpleNamespace(text=json.dumps(item))

        class _FakeClient:
            def __init__(self, outcomes):
                self.models = _FakeModels(outcomes)

        # 1. First attempt 503, second succeeds (2 attempts)
        sleeps: list[float] = []
        c1 = _FakeClient([RuntimeError("503 UNAVAILABLE"), valid_payload])
        res1 = _invoke_gemini_narrative("sys", "{}", client=c1, sleeper=sleeps.append)
        self.assertEqual(c1.models.calls, 2)
        self.assertEqual(len(sleeps), 1)
        self.assertEqual(res1["applicant_profile_note"], "Applicant profile note text.")

        # 2. First two attempts 429 (with Retry-After), third succeeds (3 attempts)
        sleeps.clear()
        c2 = _FakeClient([
            RuntimeError("429 Too Many Requests retry-after: 2"),
            RuntimeError("429 rate limit retry-after: 3"),
            valid_payload,
        ])
        _invoke_gemini_narrative("sys", "{}", client=c2, sleeper=sleeps.append)
        self.assertEqual(c2.models.calls, 3)
        self.assertEqual(sleeps, [2.0, 3.0])

        # 3. All 3 attempts fail with 503 and allow_fallback=True
        ctx = LenderNarrativeContext(
            applicant_name="Anitha K",
            business_name="Kaveri Dairy",
            business_category="dairy enterprise",
            location="Erode, Tamil Nadu",
            products_services="Milk chilling",
            registrations="Udyam: UDYAM-1",
            bookkeeping_method="Digital",
            operating_months=6,
            period_span="Jun 2026 – Nov 2026",
            requested_amount_display="₹3,00,000",
            requested_tenure_months=24,
            proposed_interest_rate_pct=12.0,
            loan_purpose="Working capital",
            accrual_revenue_display="₹2,00,000",
            excluded_purchase_bills_display="₹50,000",
            cash_inflows_display="₹1,80,000",
            avg_monthly_inflow_display="₹30,000.00",
            observed_months_count=6,
            unattributed_credits_display="₹0",
            cogs_display="₹1,00,000",
            gross_profit_display="₹1,00,000",
            gross_profit_numeric=100000.0,
            gross_margin_pct="50.0",
            cash_outflows_display="₹90,000",
            cash_cogs_display="₹70,000",
            cash_opex_display="₹20,000",
            existing_monthly_debt_display="₹5,000",
            proposed_emi_display="₹14,122.04",
            total_indicative_obligations_display="₹19,122.04",
        )
        c3 = _FakeClient([RuntimeError("503 UNAVAILABLE")] * 3)
        with patch("app.services.lender_report.narrative_generator._invoke_gemini_narrative", side_effect=lambda s, j: _invoke_gemini_narrative(s, j, client=c3, sleeper=lambda _: None)):
            with patch("app.services.lender_report.narrative_generator.get_settings", return_value=SimpleNamespace(gemini_api_key="real-key", gemini_api_key_general="real-key", gemini_model="gemini-test", gemini_request_timeout_seconds=10, gemini_max_output_tokens=2048)):
                fb_res = generate_lender_narratives_with_meta(ctx, language="ta", allow_fallback=True)
                self.assertEqual(c3.models.calls, 3)
                self.assertTrue(fb_res.fallback_used)
                self.assertEqual(fb_res.generation_method, "deterministic_fallback")

        # 4. All 3 attempts fail with 503 and allow_fallback=False
        c4 = _FakeClient([RuntimeError("503 UNAVAILABLE")] * 3)
        with patch("app.services.lender_report.narrative_generator._invoke_gemini_narrative", side_effect=lambda s, j: _invoke_gemini_narrative(s, j, client=c4, sleeper=lambda _: None)):
            with patch("app.services.lender_report.narrative_generator.get_settings", return_value=SimpleNamespace(gemini_api_key="real-key", gemini_api_key_general="real-key", gemini_model="gemini-test", gemini_request_timeout_seconds=10, gemini_max_output_tokens=2048)):
                with self.assertRaises(NarrativeGenerationError):
                    generate_lender_narratives_with_meta(ctx, language="ta", allow_fallback=False)
                self.assertEqual(c4.models.calls, 3)

        # 5. Permanent auth/schema errors are NOT retried (1 attempt)
        c5 = _FakeClient([RuntimeError("401 Unauthorized invalid API key"), valid_payload])
        with self.assertRaises(RuntimeError):
            _invoke_gemini_narrative("sys", "{}", client=c5, sleeper=lambda _: None)
        self.assertEqual(c5.models.calls, 1)

        # 6. Successful generation makes exactly 1 request
        c6 = _FakeClient([valid_payload, valid_payload])
        _invoke_gemini_narrative("sys", "{}", client=c6, sleeper=lambda _: None)
        self.assertEqual(c6.models.calls, 1)

    def test_protected_terms_transliteration_guard_and_db_table_localization(self) -> None:
        prompt_ta = build_narrative_system_prompt("ta", "Tamil")
        for term in PROTECTED_OFFICIAL_TERMS:
            self.assertIn(term, prompt_ta)

        ctx = LenderNarrativeContext(
            applicant_name="Anitha K",
            business_name="Kaveri Dairy",
            business_category="dairy enterprise",
            location="Erode, Tamil Nadu",
            products_services="Milk chilling",
            registrations="Udyam: UDYAM-CASE-1",
            bookkeeping_method="Digital",
            operating_months=6,
            period_span="Jun 2026 – Nov 2026",
            requested_amount_display="₹3,00,000",
            requested_tenure_months=24,
            proposed_interest_rate_pct=12.0,
            loan_purpose="Milk chiller unit expansion",
            accrual_revenue_display="₹2,00,000",
            excluded_purchase_bills_display="₹50,000",
            cash_inflows_display="₹1,80,000",
            avg_monthly_inflow_display="₹30,000.00",
            observed_months_count=6,
            unattributed_credits_display="₹0",
            cogs_display="₹1,00,000",
            gross_profit_display="₹1,00,000",
            gross_profit_numeric=100000.0,
            gross_margin_pct="50.0",
            cash_outflows_display="₹90,000",
            cash_cogs_display="₹70,000",
            cash_opex_display="₹20,000",
            existing_monthly_debt_display="₹5,000",
            proposed_emi_display="₹14,122.04",
            total_indicative_obligations_display="₹19,122.04",
        )

        # Detect Tamil Udyam mistranslation ('உத்வேகம்')
        def _bad_udyam_llm(sys_p: str, user_j: str, lang: str):
            return {
                "executive_summary_points": ["உத்வேகம் பதிவு எண் UDYAM-CASE-1", "Point 2", "Point 3"],
                "applicant_profile_note": "Anitha K operates Kaveri Dairy.",
                "business_profile_note": "Kaveri Dairy is registered.",
                "operations_narrative": "Daily milk chilling operations.",
                "revenue_narrative": "Revenue from dairy sales.",
                "profitability_narrative": "Positive gross margin.",
                "cashflow_narrative": "Cash inflow details.",
                "assets_liabilities_scheme_narrative": "Assets and schemes.",
                "overall_business_summary": "Active dairy enterprise.",
                "overall_financial_position": "Healthy gross profit.",
                "recommended_additional_info": "Collect daily UPI logs.",
            }

        with self.assertRaises(NarrativeGenerationError):
            generate_lender_narratives_with_meta(ctx, language="ta", llm_caller=_bad_udyam_llm, allow_fallback=False)

        # Verify DB-derived table values localize while preserving proper nouns
        def _localized_db_llm(sys_p: str, user_j: str, lang: str):
            return {
                "executive_summary_points": ["1. Meenakshi R", "2. Sri Meenakshi", "3. PMMY"],
                "applicant_profile_note": "Meenakshi R உரிமையாளர்.",
                "business_profile_note": "Udyam: UDYAM-123 பதிவு.",
                "operations_narrative": "தொடர் செயல்பாடு.",
                "revenue_narrative": "வருவாய் மதிப்பீடு.",
                "profitability_narrative": "லாப மதிப்பீடு.",
                "cashflow_narrative": "ரொக்க ஓட்டம்.",
                "assets_liabilities_scheme_narrative": "சொத்து மற்றும் கடன்.",
                "overall_business_summary": "மொத்த வணிக நிலை.",
                "overall_financial_position": "நிதி நிலை.",
                "recommended_additional_info": "கூடுதல் ஆவணங்கள்.",
                "localized_loan_purpose": "நடைமுறை மூலதனம்",
                "localized_business_activity": "சில்லறை தையல் வணிகம்",
                "localized_products_services": "தையல் சேவைகள்",
                "localized_related_party_roles": [{"source": "brother lender", "translated": "சகோதரர் (கடன் வழங்கியவர்)"}],
                "localized_debt_types": [{"source": "Group loan", "translated": "குழுக் கடன்"}],
            }

        m_ta = build_lender_report_model(self.db, case_id="case_lr_1", language="ta", llm_caller=_localized_db_llm, allow_narrative_fallback=False)
        self.assertEqual(m_ta.loan_request_summary[1].value, "நடைமுறை மூலதனம்")
        self.assertEqual(m_ta.business_profile_rows[1].value, "சில்லறை தையல் வணிகம்")
        self.assertEqual(m_ta.business_profile_rows[5].value, "தையல் சேவைகள்")
        self.assertEqual(m_ta.applicant_profile_rows[4].value, "R Suresh (சகோதரர் (கடன் வழங்கியவர்))")
        self.assertIn("SHG (குழுக் கடன்)", [r["item"] for r in m_ta.assets_liabilities_rows])

    def test_unfamiliar_msme_models_across_all_six_languages(self) -> None:
        self._seed_synthetic_case(
            case_id="case_it_1",
            biz_id="BIZ-IT-1",
            wf_id="wf-it-1",
            applicant_name="Anand S",
            business_name="Anand Tech Consulting",
            business_type="freelance_it_services",
            location="Bengaluru, Karnataka",
            products="Custom web backend maintenance and cloud support",
            suppliers=["CloudHost India"],
            loan_purpose="Workstation and server upgrade",
            req_amt="250000",
            gross_profit="230000",
            gross_margin="35.94",
            lender_name="Canara Bank",
            lender_type="Term Loan",
        )
        self._seed_synthetic_case(
            case_id="case_veg_1",
            biz_id="BIZ-VEG-1",
            wf_id="wf-veg-1",
            applicant_name="Selvam P",
            business_name="Madurai Fresh Agro Traders",
            business_type="vegetable_wholesale_trader",
            location="Madurai, Tamil Nadu",
            products="Fresh vegetables, onions, and tomatoes wholesale",
            suppliers=["Oddanchatram Mandi Collective"],
            loan_purpose="Working capital for daily mandi procurement",
            req_amt="350000",
            gross_profit="230000",
            gross_margin="35.94",
            lender_name="Indian Bank",
            lender_type="Working Capital Loan",
        )
        self._seed_synthetic_case(
            case_id="case_rest_1",
            biz_id="BIZ-REST-1",
            wf_id="wf-rest-1",
            applicant_name="Lakshmi N",
            business_name="Annapoorna Tiffin & Catering",
            business_type="restaurant_catering_enterprise",
            location="Trichy, Tamil Nadu",
            products="Daily tiffin meals and corporate lunch catering",
            suppliers=["Kaveri Agro Grains", "Trichy Dairy Depot"],
            loan_purpose="Commercial kitchen steamer and refrigeration unit",
            req_amt="400000",
            gross_profit="230000",
            gross_margin="35.94",
            lender_name="State Bank of India",
            lender_type="Term Loan",
        )
        self._seed_synthetic_case(
            case_id="case_mob_1",
            biz_id="BIZ-MOB-1",
            wf_id="wf-mob-1",
            applicant_name="Prakash M",
            business_name="QuickFix Mobile Care",
            business_type="mobile_phone_repair_service",
            location="Salem, Tamil Nadu",
            products="Smartphone screen replacement, board repair, and accessories",
            suppliers=["Chennai Spares Hub"],
            loan_purpose="Micro-soldering diagnostic workstation",
            req_amt="180000",
            gross_profit="230000",
            gross_margin="35.94",
            lender_name="Union Bank",
            lender_type="Term Loan",
        )
        self._seed_synthetic_case(
            case_id="case_poultry_1",
            biz_id="BIZ-POULTRY-1",
            wf_id="wf-poultry-1",
            applicant_name="Ramesh K",
            business_name="GreenValley Poultry Farm",
            business_type="poultry_agricultural_enterprise",
            location="Namakkal, Tamil Nadu",
            products="Broiler poultry rearing and farm-gate wholesale",
            suppliers=["Namakkal Feed Mills", "VetCare Hatcheries"],
            loan_purpose="Automated poultry drinker and ventilation upgrade",
            req_amt="500000",
            gross_profit="230000",
            gross_margin="35.94",
            lender_name="Namakkal District Cooperative Bank",
            lender_type="Agricultural Term Loan",
        )

        for cid, applicant, biz, forbidden in [
            ("case_it_1", "Anand S", "Anand Tech Consulting", ("tailor", "dairy", "milk", "fabrication", "steel", "poultry", "tiffin")),
            ("case_veg_1", "Selvam P", "Madurai Fresh Agro Traders", ("tailor", "dairy", "milk", "fabrication", "software", "poultry", "smartphone")),
            ("case_rest_1", "Lakshmi N", "Annapoorna Tiffin & Catering", ("tailor", "fabrication", "steel", "software", "smartphone", "poultry")),
            ("case_mob_1", "Prakash M", "QuickFix Mobile Care", ("tailor", "dairy", "milk", "fabrication", "poultry", "tiffin")),
            ("case_poultry_1", "Ramesh K", "GreenValley Poultry Farm", ("tailor", "fabrication", "steel", "software", "smartphone", "tiffin")),
        ]:
            for lang in SUPPORTED_LANGUAGES:
                m = build_lender_report_model(
                    self.db,
                    case_id=cid,
                    language=lang,
                    llm_caller=lambda s, u, l: (_ for _ in ()).throw(RuntimeError("503")),
                    allow_narrative_fallback=True,
                )
                html_out = render_lender_report_html(m)
                low = html_out.lower()
                self.assertIn(html.escape(applicant, quote=False), html_out)
                self.assertIn(html.escape(biz, quote=False), html_out)
                for bad in forbidden:
                    self.assertNotIn(bad, low, msg=f"Leaked '{bad}' into {cid}/{lang}")
                pdf_bytes = render_lender_report_pdf(m)
                self.assertTrue(pdf_bytes.startswith(b"%PDF-"))

    def test_contextual_protected_term_validation(self) -> None:
        ctx = LenderNarrativeContext(
            applicant_name="Anitha K",
            business_name="Kaveri Dairy",
            business_category="dairy enterprise",
            location="Erode, Tamil Nadu",
            products_services="Milk chilling",
            registrations="Udyam: UDYAM-CASE-1",
            bookkeeping_method="Digital",
            operating_months=6,
            period_span="Jun 2026 – Nov 2026",
            requested_amount_display="₹3,00,000",
            requested_tenure_months=24,
            proposed_interest_rate_pct=12.0,
            loan_purpose="Milk chiller unit expansion",
            accrual_revenue_display="₹2,00,000",
            excluded_purchase_bills_display="₹50,000",
            cash_inflows_display="₹1,80,000",
            avg_monthly_inflow_display="₹30,000.00",
            observed_months_count=6,
            unattributed_credits_display="₹0",
            cogs_display="₹1,00,000",
            gross_profit_display="₹1,00,000",
            gross_profit_numeric=100000.0,
            gross_margin_pct="50.0",
            cash_outflows_display="₹90,000",
            cash_cogs_display="₹70,000",
            cash_opex_display="₹20,000",
            existing_monthly_debt_display="₹5,000",
            proposed_emi_display="₹14,122.04",
            total_indicative_obligations_display="₹19,122.04",
        )

        # Reject inflected Tamil 'உத்வேக' in registration context
        def _inflected_bad_llm(sys_p: str, user_j: str, lang: str):
            return {
                "executive_summary_points": ["இவரது உத்வேக பதிவு எண் UDYAM-CASE-1 ஆகும்.", "Point 2", "Point 3"],
                "applicant_profile_note": "Anitha K உரிமையாளர்.",
                "business_profile_note": "உத்வேகத்தின் பதிவு சான்றிதழ் உள்ளது.",
                "operations_narrative": "தொடர் செயல்பாடு.",
                "revenue_narrative": "வருவாய் மதிப்பீடு.",
                "profitability_narrative": "லாப மதிப்பீடு.",
                "cashflow_narrative": "ரொக்க ஓட்டம்.",
                "assets_liabilities_scheme_narrative": "சொத்து மற்றும் கடன்.",
                "overall_business_summary": "மொத்த வணிக நிலை.",
                "overall_financial_position": "நிதி நிலை.",
                "recommended_additional_info": "கூடுதல் ஆவணங்கள்.",
            }

        with self.assertRaises(NarrativeGenerationError):
            generate_lender_narratives_with_meta(ctx, language="ta", llm_caller=_inflected_bad_llm, allow_fallback=False)

        # Allow legitimate Tamil 'உத்வேகத்துடன்' (enthusiasm) when NOT in registration context
        def _legit_tamil_llm(sys_p: str, user_j: str, lang: str):
            return {
                "executive_summary_points": ["Udyam: UDYAM-CASE-1 பதிவு உள்ளது.", "நிறுவனம் உத்வேகத்துடன் செயல்படுகிறது.", "Point 3"],
                "applicant_profile_note": "Anitha K உரிமையாளர்.",
                "business_profile_note": "Udyam பதிவு எண் UDYAM-CASE-1.",
                "operations_narrative": "தொடர் செயல்பாடு.",
                "revenue_narrative": "வருவாய் மதிப்பீடு.",
                "profitability_narrative": "லாப மதிப்பீடு.",
                "cashflow_narrative": "ரொக்க ஓட்டம்.",
                "assets_liabilities_scheme_narrative": "சொத்து மற்றும் கடன்.",
                "overall_business_summary": "மொத்த வணிக நிலை.",
                "overall_financial_position": "நிதி நிலை.",
                "recommended_additional_info": "கூடுதல் ஆவணங்கள்.",
            }

        ok_res = generate_lender_narratives_with_meta(ctx, language="ta", llm_caller=_legit_tamil_llm, allow_fallback=False)
        self.assertEqual(ok_res.generation_method, "llm")

    def test_regional_fallback_source_marking_and_metadata(self) -> None:
        # In fallback mode for regional languages, unknown free-text DB fields must be marked
        # with localized source-text labels and recorded in metadata_internal.
        m_ta = build_lender_report_model(
            self.db,
            case_id="case_lr_1",
            language="ta",
            llm_caller=lambda s, u, l: (_ for _ in ()).throw(RuntimeError("503")),
            allow_narrative_fallback=True,
        )
        meta = m_ta.metadata_internal
        self.assertTrue(meta["narrative_fallback_used"])
        self.assertEqual(meta["narrative_generation_method"], "deterministic_fallback")
        self.assertTrue(meta["partially_localized"])
        self.assertEqual(meta["untranslated_source_fields_count"], 3)
        self.assertEqual(meta["untranslated_source_fields"], ["loan_purpose", "business_activity", "products_services"])
        # Deterministic mappings still localized:
        self.assertEqual(m_ta.applicant_profile_rows[4].value, "R Suresh (சகோதரர் (கடன் வழங்கியவர்))")
        self.assertIn("SHG (குழுக் கடன்)", [r["item"] for r in m_ta.assets_liabilities_rows])
        # Unseen free-text preserved & marked:
        self.assertIn("(மூல ஆங்கிலப் பதிவு)", m_ta.loan_request_summary[1].value)
        self.assertIn("Working capital", m_ta.loan_request_summary[1].value)

        # Verify API headers surface fallback & partial localization status
        def _override_db():
            yield self.db

        app.dependency_overrides[get_db] = _override_db
        client = TestClient(app)
        with patch("app.services.lender_report.narrative_generator._invoke_gemini_narrative", side_effect=RuntimeError("503")):
            with patch("app.services.lender_report.narrative_generator.get_settings", return_value=SimpleNamespace(gemini_api_key="real-key", gemini_api_key_general="real-key", gemini_model="gemini-test", gemini_request_timeout_seconds=10, gemini_max_output_tokens=2048)):
                r_fb = client.get("/api/v1/cases/case_lr_1/lender-report.pdf?language=hi&allow_fallback=true")
                self.assertEqual(r_fb.status_code, 200)
                self.assertEqual(r_fb.headers.get("x-nidhara-fallback-used"), "true")
                self.assertEqual(r_fb.headers.get("x-nidhara-partially-localized"), "true")
                self.assertEqual(r_fb.headers.get("x-nidhara-untranslated-fields-count"), "3")

                r_strict = client.get("/api/v1/cases/case_lr_1/lender-report.pdf?language=hi&allow_fallback=false")
                self.assertEqual(r_strict.status_code, 503)

    def test_missing_localization_field_recovery_and_status_separation(self) -> None:
        # Case A: Partial LLM output omits loan_purpose and related_party_roles; recovery succeeds.
        calls_a = {"n": 0}

        def _partial_then_recover(sys_p: str, user_j: str, lang: str):
            calls_a["n"] += 1
            if calls_a["n"] == 1:
                return {
                    "executive_summary_points": ["1. Meenakshi R", "2. Sri Meenakshi", "3. PMMY"],
                    "applicant_profile_note": "Meenakshi R உரிமையாளர்.",
                    "business_profile_note": "Udyam: UDYAM-123 பதிவு.",
                    "operations_narrative": "தொடர் செயல்பாடு.",
                    "revenue_narrative": "வருவாய் மதிப்பீடு.",
                    "profitability_narrative": "லாப மதிப்பீடு.",
                    "cashflow_narrative": "ரொக்க ஓட்டம்.",
                    "assets_liabilities_scheme_narrative": "சொத்து மற்றும் கடன்.",
                    "overall_business_summary": "மொத்த வணிக நிலை.",
                    "overall_financial_position": "நிதி நிலை.",
                    "recommended_additional_info": "கூடுதல் ஆவணங்கள்.",
                    "localized_business_activity": "சில்லறை தையல் வணிகம்",
                    "localized_products_services": "தையல் சேவைகள்",
                    "localized_debt_types": [
                        {"source": "Group loan", "translated": "குழுக் கடன்"},
                        {"source": "Personal borrowing", "translated": "தனிப்பட்ட கடன்"},
                    ],
                }
            return {
                "localized_loan_purpose": "நடைமுறை மூலதனம்",
                "localized_related_party_roles": [{"source": "brother lender", "translated": "சகோதரர் (கடன் வழங்கியவர்)"}],
            }

        m_rec = build_lender_report_model(
            self.db,
            case_id="case_lr_1",
            language="ta",
            llm_caller=_partial_then_recover,
            allow_narrative_fallback=False,
        )
        self.assertEqual(calls_a["n"], 2)
        self.assertEqual(m_rec.metadata_internal["narrative_generation_method"], "llm")
        self.assertFalse(m_rec.metadata_internal["narrative_fallback_used"])
        self.assertTrue(m_rec.metadata_internal["localization_recovery_attempted"])
        self.assertEqual(m_rec.metadata_internal["localization_recovered_fields"], ["loan_purpose", "related_party_roles"])
        self.assertEqual(m_rec.metadata_internal["localization_status"], "fully_localized")
        self.assertEqual(m_rec.metadata_internal["untranslated_source_fields_count"], 0)
        self.assertEqual(m_rec.loan_request_summary[1].value, "நடைமுறை மூலதனம்")

        # Case B: LLM succeeds, omits products_services, and recovery returns malformed JSON.
        # Generation method remains 'llm' (fallback_used=false), while localization_status is 'partially_localized'.
        calls_b = {"n": 0}

        def _partial_then_malformed(sys_p: str, user_j: str, lang: str):
            calls_b["n"] += 1
            if calls_b["n"] == 1:
                return {
                    "executive_summary_points": ["1. Meenakshi R", "2. Sri Meenakshi", "3. PMMY"],
                    "applicant_profile_note": "Meenakshi R உரிமையாளர்.",
                    "business_profile_note": "Udyam: UDYAM-123 பதிவு.",
                    "operations_narrative": "தொடர் செயல்பாடு.",
                    "revenue_narrative": "வருவாய் மதிப்பீடு.",
                    "profitability_narrative": "லாப மதிப்பீடு.",
                    "cashflow_narrative": "ரொக்க ஓட்டம்.",
                    "assets_liabilities_scheme_narrative": "சொத்து மற்றும் கடன்.",
                    "overall_business_summary": "மொத்த வணிக நிலை.",
                    "overall_financial_position": "நிதி நிலை.",
                    "recommended_additional_info": "கூடுதல் ஆவணங்கள்.",
                    "localized_loan_purpose": "நடைமுறை மூலதனம்",
                    "localized_business_activity": "சில்லறை தையல் வணிகம்",
                    "localized_related_party_roles": [{"source": "brother lender", "translated": "சகோதரர் (கடன் வழங்கியவர்)"}],
                    "localized_debt_types": [
                        {"source": "Group loan", "translated": "குழுக் கடன்"},
                        {"source": "Personal borrowing", "translated": "தனிப்பட்ட கடன்"},
                    ],
                }
            return "{malformed json"

        m_part = build_lender_report_model(
            self.db,
            case_id="case_lr_1",
            language="ta",
            llm_caller=_partial_then_malformed,
            allow_narrative_fallback=False,
        )
        self.assertEqual(m_part.metadata_internal["narrative_generation_method"], "llm")
        self.assertFalse(m_part.metadata_internal["narrative_fallback_used"])
        self.assertEqual(m_part.metadata_internal["localization_status"], "partially_localized")
        self.assertEqual(m_part.metadata_internal["untranslated_source_fields"], ["products_services"])
        self.assertIn("(மூல ஆங்கிலப் பதிவு)", m_part.business_profile_rows[5].value)

        # Verify API headers distinguish LLM generation from partial localization
        def _override_db():
            yield self.db

        app.dependency_overrides[get_db] = _override_db
        client = TestClient(app)
        calls_b["n"] = 0
        calls_api = {"n": 0}

        def _api_partial(sys_p: str, ctx_j: str, **kwargs):
            calls_api["n"] += 1
            if calls_api["n"] == 1:
                return _partial_then_malformed(sys_p, ctx_j, "ta")
            raise RuntimeError("recovery failed")

        with patch("app.services.lender_report.narrative_generator._invoke_gemini_narrative", side_effect=_api_partial):
            with patch("app.services.lender_report.narrative_generator.get_settings", return_value=SimpleNamespace(gemini_api_key="real-key", gemini_api_key_general="real-key", gemini_model="gemini-test", gemini_request_timeout_seconds=10, gemini_max_output_tokens=2048)):
                r_part = client.get("/api/v1/cases/case_lr_1/lender-report.pdf?language=ta&allow_fallback=false")
                self.assertEqual(r_part.status_code, 200)
                self.assertEqual(r_part.headers.get("x-nidhara-narrative-method"), "llm")
                self.assertEqual(r_part.headers.get("x-nidhara-fallback-used"), "false")
                self.assertEqual(r_part.headers.get("x-nidhara-localization-status"), "partially_localized")
                self.assertEqual(r_part.headers.get("x-nidhara-untranslated-fields"), "products_services")
                self.assertEqual(r_part.headers.get("x-nidhara-untranslated-fields-count"), "1")

    def test_business_generalization_structural_scenarios(self) -> None:
        # Scenario 1: Manufactures & installs products, NO inventory, NO COGS, NO formal invoices, new 2-month business
        cid1, biz1, wf1, vid1 = "case_solar_1", "BIZ-SOLAR-1", "wf-solar-1", "ver_case_solar_1"
        self.db.add(CaseAssessmentRecord(
            case_id=cid1, business_id=biz1, workflow_id=wf1,
            loan_purpose="Installation toolkit and testing meter",
            requested_amount=Decimal("200000"), requested_tenure_months=24,
            proposed_interest_rate_pct=Decimal("12.0"), latest_version_id=vid1, status="COMPLETED",
        ))
        self.db.add(CaseAssessmentVersionRecord(
            version_id=vid1, case_id=cid1, business_id=biz1, version_number=1,
            assessment_stage="INITIAL", graph_version="v1", is_locked=True,
            business_profile_json={
                "business_name": {"value": "SolarCraft Installations"},
                "business_type": {"value": "solar_manufacturing_and_installation"},
                "location": {"value": "Coimbatore, Tamil Nadu"},
                "proprietor_details": {"value": [{"name": "Deepak R", "role": "owner"}], "provenance": "OWNER_DECLARED"},
                "registrations": {"value": {"Udyam": "UDYAM-SOLAR-1"}},
                "products_services": {"value": "Solar water heater fabrication and rooftop installation"},
                "customers_summary": {"value": {"sales_invoices_count": 0, "unattributed_invoice_counterparty_names_count": 0}},
                "suppliers_summary": {"value": {"observed_suppliers": 0}},
                "inventory_assets_summary": {"value": {}},
                "household_requirements_summary": {"value": {}},
                "liabilities_summary": {"value": {"related_parties": []}},
            },
        ))
        self.db.add_all([
            CaseMetricResultRecord(metric_result_id=f"mc_{vid1}", version_id=vid1, business_id=biz1, metric_code="CASH_OPERATING_INFLOWS", metric_name="Cash Inflows", value_numeric=Decimal("95000"), unit="INR", calculation_status="CALCULATED", formula_applied="sum"),
            CaseMetricResultRecord(metric_result_id=f"me_{vid1}", version_id=vid1, business_id=biz1, metric_code="PROPOSED_EMI", metric_name="EMI", value_numeric=Decimal("9414.69"), unit="INR/month", calculation_status="CALCULATED", formula_applied="emi"),
            CaseMetricResultRecord(metric_result_id=f"mt_{vid1}", version_id=vid1, business_id=biz1, metric_code="BUSINESS_CONTINUITY", metric_name="Continuity", value_numeric=Decimal("2"), unit="months", calculation_status="CALCULATED", formula_applied="months"),
            CaseRevenuePeriodCoverageRecord(period_id=f"p1_{vid1}", version_id=vid1, year_month="2026-10", bank_statements_status="COVERED", upi_pos_status="COVERED", invoices_orders_status="MISSING", cash_sales_status="MISSING", applicable_channels_json=[], month_classification="PARTIAL_COVERAGE", observed_revenue=Decimal("45000")),
            CaseRevenuePeriodCoverageRecord(period_id=f"p2_{vid1}", version_id=vid1, year_month="2026-11", bank_statements_status="COVERED", upi_pos_status="COVERED", invoices_orders_status="MISSING", cash_sales_status="MISSING", applicable_channels_json=[], month_classification="PARTIAL_COVERAGE", observed_revenue=Decimal("50000")),
        ])

        # Scenario 2: Seasonal mixed service & product sales with irregular monthly activity (zeros in off-season)
        cid2, biz2, wf2, vid2 = "case_seas_1", "BIZ-SEAS-1", "wf-seas-1", "ver_case_seas_1"
        self.db.add(CaseAssessmentRecord(
            case_id=cid2, business_id=biz2, workflow_id=wf2,
            loan_purpose="Seasonal stock and pump repair tools",
            requested_amount=Decimal("300000"), requested_tenure_months=24,
            proposed_interest_rate_pct=Decimal("12.0"), latest_version_id=vid2, status="COMPLETED",
        ))
        self.db.add(CaseAssessmentVersionRecord(
            version_id=vid2, case_id=cid2, business_id=biz2, version_number=1,
            assessment_stage="INITIAL", graph_version="v1", is_locked=True,
            business_profile_json={
                "business_name": {"value": "Cauvery Seasonal Agro & Repair"},
                "business_type": {"value": "seasonal_agro_inputs_and_pump_repair"},
                "location": {"value": "Thanjavur, Tamil Nadu"},
                "proprietor_details": {"value": [{"name": "Murugan T", "role": "owner"}], "provenance": "OWNER_DECLARED"},
                "registrations": {"value": {}},
                "products_services": {"value": "Harvest-season agro supplies and irrigation pump servicing"},
                "customers_summary": {"value": {"sales_invoices_count": 8, "unattributed_invoice_counterparty_names_count": 5}},
                "suppliers_summary": {"value": {"observed_suppliers": 2}},
                "inventory_assets_summary": {"value": {}},
                "household_requirements_summary": {"value": {}},
                "liabilities_summary": {"value": {"related_parties": []}},
            },
        ))
        self.db.add_all([
            CaseMetricResultRecord(metric_result_id=f"mc_{vid2}", version_id=vid2, business_id=biz2, metric_code="CASH_OPERATING_INFLOWS", metric_name="Cash Inflows", value_numeric=Decimal("340000"), unit="INR", calculation_status="CALCULATED", formula_applied="sum"),
            CaseMetricResultRecord(metric_result_id=f"me_{vid2}", version_id=vid2, business_id=biz2, metric_code="PROPOSED_EMI", metric_name="EMI", value_numeric=Decimal("14122.04"), unit="INR/month", calculation_status="CALCULATED", formula_applied="emi"),
            CaseMetricResultRecord(metric_result_id=f"mt_{vid2}", version_id=vid2, business_id=biz2, metric_code="BUSINESS_CONTINUITY", metric_name="Continuity", value_numeric=Decimal("6"), unit="months", calculation_status="CALCULATED", formula_applied="months"),
        ])
        for idx, (ym, rev) in enumerate([("2026-06", "0"), ("2026-07", "0"), ("2026-08", "145000"), ("2026-09", "180000"), ("2026-10", "15000"), ("2026-11", "0")], 1):
            self.db.add(CaseRevenuePeriodCoverageRecord(
                period_id=f"p{idx}_{vid2}", version_id=vid2, year_month=ym,
                bank_statements_status="COVERED", upi_pos_status="MISSING", invoices_orders_status="COVERED",
                cash_sales_status="MISSING", applicable_channels_json=[], month_classification="PARTIAL_COVERAGE",
                observed_revenue=Decimal(rev),
            ))
        self.db.commit()

        for lang in SUPPORTED_LANGUAGES:
            m1 = build_lender_report_model(self.db, case_id=cid1, language=lang, llm_caller=lambda s, u, l: (_ for _ in ()).throw(RuntimeError("503")), allow_narrative_fallback=True)
            self.assertIsNone(m1.profitability_chart)
            self.assertEqual(m1.revenue_composition_chart.bars[0].display_text, get_language_pack(lang).t("data_na_short"))
            self.assertEqual(m1.monthly_sales_chart.values, [45000.0, 50000.0])
            pdf1 = render_lender_report_pdf(m1)
            self.assertTrue(pdf1.startswith(b"%PDF-"))

            m2 = build_lender_report_model(self.db, case_id=cid2, language=lang, llm_caller=lambda s, u, l: (_ for _ in ()).throw(RuntimeError("503")), allow_narrative_fallback=True)
            self.assertEqual(m2.monthly_sales_chart.values, [0.0, 0.0, 145000.0, 180000.0, 15000.0, 0.0])
            pdf2 = render_lender_report_pdf(m2)
            self.assertTrue(pdf2.startswith(b"%PDF-"))


if __name__ == "__main__":
    unittest.main()
