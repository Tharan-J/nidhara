"""Regression tests for Stage 4 Dossier Quality Audit and Corrections."""

from decimal import Decimal
import unittest

from app.schemas.appraisal import AttributeProvenance
from app.services.appraisal.assessment_engine import (
    build_business_understanding_profile,
    evaluate_assessment_dimensions,
)
from app.services.appraisal.continuity_sufficiency import analyze_continuity_and_sufficiency
from app.services.appraisal.debt_service import analyze_debt_service
from app.services.appraisal.dossier_builder import build_case_dossier
from app.services.appraisal.evidence_mapper import (
    FinancialEvidenceDataset,
    MappedRecord,
    _determine_verification_state,
)
from app.services.appraisal.profitability_cashflow import analyze_profitability_and_cashflow
from app.services.appraisal.revenue import analyze_revenue


def _tx(node_id: str, ym: str = "2026-07") -> MappedRecord:
    return MappedRecord(
        node_id=node_id,
        node_type="Transaction",
        amount=Decimal("1000"),
        currency="INR",
        direction="credit",
        year_month=ym,
        transaction_date=f"{ym}-10",
        counterparty_id=None,
        counterparty_name=None,
        description="Test",
        document_id="DOC-005",
        evidence_classification="T4",
        uncertainty_status="SUPPORTED",
        verification_state="UNVERIFIED",
        expense_category=None,
        properties={},
        source_references=[],
    )


class Stage4DossierAuditTests(unittest.TestCase):
    def test_proprietor_excludes_related_party_and_provenance_is_accurate(self) -> None:
        ds = FinancialEvidenceDataset(
            business_id="BIZ-A1",
            graph_version="v1",
            business_node={
                "node_id": "BIZ-A1",
                "node_type": "Business",
                "evidence_classification": "T4",
                "uncertainty_status": "SUPPORTED",
                "properties": {
                    "trade_name": "Sri Meenakshi Tailoring",
                    "business_type": "retail_tailoring",
                    "industry": "Blouse stitching",
                    "registration_numbers": {"Udyam": "UDYAM-123"},
                    "declared_attributes": {"opening_inventory": 38000, "closing_inventory": 52000},
                },
            },
            persons=[
                {"node_id": "ENT-OWNER", "properties": {"name": "Meenakshi R", "role": "owner"}},
                {"node_id": "ENT-SURESH", "properties": {"name": "R Suresh", "role": "brother_lender"}},
            ],
            documents=[
                {
                    "node_id": "DOC-003",
                    "evidence_classification": "T4",
                    "uncertainty_status": "SUPPORTED",
                    "properties": {"document_id": "DOC-003", "document_type": "Business registration", "is_authenticated": False},
                }
            ],
            transactions=[_tx("TX-1", "2026-06"), _tx("TX-2", "2026-07")],
            inventory_data={"opening_inventory": Decimal("38000"), "closing_inventory": Decimal("52000")},
            declared_liabilities=[{"lender": "R Suresh", "type": "Personal borrowing", "outstanding_claimed_inr": 20000}],
        )
        profile = build_business_understanding_profile(ds)
        # Proprietor must NOT include R Suresh
        self.assertEqual(profile.proprietor_details.value, [{"name": "Meenakshi R", "role": "owner"}])
        self.assertEqual(profile.proprietor_details.provenance, AttributeProvenance.OWNER_DECLARED)
        self.assertIn("R Suresh [brother_lender]", profile.proprietor_details.notes)
        self.assertEqual(profile.liabilities_summary.value["related_parties"][0]["name"], "R Suresh")

        # Registrations with unauthenticated T4 doc must NOT be upgraded to THIRD_PARTY_SUPPORTED
        self.assertEqual(profile.registrations.provenance, AttributeProvenance.OWNER_DECLARED)
        self.assertIn("DOC-003", profile.registrations.source_refs)

        # Inventory & products_services provenance and source_refs
        self.assertEqual(profile.inventory_assets_summary.provenance, AttributeProvenance.OWNER_DECLARED)
        self.assertEqual(profile.inventory_assets_summary.source_refs, ["BIZ-A1"])
        self.assertEqual(profile.products_services.provenance, AttributeProvenance.OWNER_DECLARED)
        self.assertEqual(profile.products_services.source_refs, ["BIZ-A1"])

        # BUSINESS_CONTINUITY and EVIDENCE_SUFFICIENCY have non-zero evidence_refs
        rev = analyze_revenue(ds)
        cont_metrics, _ = analyze_continuity_and_sufficiency(ds, rev)
        bc = next(m for m in cont_metrics if m.metric_code == "BUSINESS_CONTINUITY")
        es = next(m for m in cont_metrics if m.metric_code == "EVIDENCE_SUFFICIENCY")
        self.assertGreater(len(bc.evidence_refs), 0)
        self.assertGreater(len(es.evidence_refs), 0)

    def test_post_verification_detection_only_flags_genuinely_newer_versions(self) -> None:
        node_v1 = {"node_id": "TX-1", "graph_version": "v1", "properties": {}}
        # Target v1 vs Bravest v3 -> ancestor snapshot, NOT post-verification
        st_old, is_post_old = _determine_verification_state(
            node_v1,
            target_graph_version="v1",
            verification_graph_version="v3",
            contradicted_ids=set(),
            verified_ids=set(),
            qualified_ids=set(),
        )
        self.assertFalse(is_post_old)
        self.assertEqual(st_old, "UNVERIFIED")

        # Target v4 with node created in v4 vs Bravest v3 -> genuinely post-verification
        node_v4 = {"node_id": "TX-NEW", "graph_version": "v4", "properties": {"origin_graph_version": "v4"}}
        st_new, is_post_new = _determine_verification_state(
            node_v4,
            target_graph_version="v4",
            verification_graph_version="v3",
            contradicted_ids=set(),
            verified_ids=set(),
            qualified_ids=set(),
        )
        self.assertTrue(is_post_new)
        self.assertEqual(st_new, "UNVERIFIED_POST_BRAVEST")

    def test_dossier_renders_all_16_sections_and_clarifies_internally_corroborated_verified(self) -> None:
        ds = FinancialEvidenceDataset(
            business_id="BIZ-A2",
            graph_version="v3",
            business_node={"node_id": "BIZ-A2", "node_type": "Business", "evidence_classification": "T4", "uncertainty_status": "SUPPORTED", "properties": {"trade_name": "Test"}},
            transactions=[_tx("TX-1", "2026-06")],
        )
        profile = build_business_understanding_profile(ds)
        rev = analyze_revenue(ds)
        cf = analyze_profitability_and_cashflow(ds, rev)
        debt = analyze_debt_service(ds, rev, cf, requested_amount=Decimal("100000"), annual_interest_rate_pct=Decimal("12"), tenure_months=12)
        cont, domains = analyze_continuity_and_sufficiency(ds, rev)
        all_metrics = rev.metrics + cf.metrics + debt.metrics + cont
        dims = evaluate_assessment_dimensions(metrics=all_metrics, domain_coverages=domains, findings=[])

        sections, _, md = build_case_dossier(
            case_id="case_test",
            business_id="BIZ-A2",
            version_number=2,
            assessment_stage="UPDATED",
            graph_version="v3",
            verification_id="ver_1",
            verification_graph_version="v3",
            profile=profile,
            metrics=all_metrics,
            dimensions=dims,
            domain_coverages=domains,
            period_coverages=rev.period_coverages,
            stress_scenarios=[],
            findings=[],
            schemes=[],
            bravest_findings=[
                {
                    "finding_id": "find_ord",
                    "finding_status": "VERIFIED",
                    "evidence_strength": "INTERNALLY_CORROBORATED",
                    "reasoning_summary": "ORD-001 verified across internal documents.",
                }
            ],
            post_verification_unverified_node_ids=[],
        )
        self.assertEqual(len(sections), 16)
        self.assertIn(
            "Internally Corroborated — User-Uploaded Records; Not Independently Customer-Confirmed",
            sections["14_bravest_verification_findings"]["findings"][0]["display_label"],
        )
        for heading in (
            "## 1. Executive Summary",
            "## 2. Applicant and Business Profile",
            "## 3. Business Operations and History",
            "## 4. Financial Evidence Overview",
            "## 5–9. Revenue, Profitability, Cash Flow, Liabilities & Repayment Capacity",
            "## 10. Assets and Business Resources",
            "## 11. Business Viability and Risk Assessment",
            "## 12. Government Scheme Eligibility",
            "## 13. Evidence Register and Provenance",
            "## 14. Bravest Verification Findings",
            "## 15. Missing Information and Limitations",
            "## 16. Overall Financial Assessment",
        ):
            self.assertIn(heading, md)


if __name__ == "__main__":
    unittest.main()
