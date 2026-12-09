"""16-section lender-ready Case Dossier Generator (Initial & Updated versions)."""

from typing import Any

from app.schemas.appraisal import (
    AssessmentDimensionResult,
    BusinessUnderstandingProfile,
    CaseFinding,
    DomainCoverageResult,
    MetricResult,
    RevenuePeriodCoverage,
    SchemeEvaluationResult,
    StressScenarioResult,
)


def build_case_dossier(
    *,
    case_id: str,
    business_id: str,
    version_number: int,
    assessment_stage: str,
    graph_version: str,
    verification_id: str | None,
    verification_graph_version: str | None,
    profile: BusinessUnderstandingProfile,
    metrics: list[MetricResult],
    dimensions: dict[str, AssessmentDimensionResult],
    domain_coverages: list[DomainCoverageResult],
    period_coverages: list[RevenuePeriodCoverage],
    stress_scenarios: list[StressScenarioResult],
    findings: list[CaseFinding],
    schemes: list[SchemeEvaluationResult],
    bravest_findings: list[dict[str, Any]],
    post_verification_unverified_node_ids: list[str],
    prior_metrics: dict[str, MetricResult] | None = None,
) -> tuple[dict[str, Any], dict[str, Any] | None, str]:
    """Generate the 16-section Case Dossier JSON, comparison summary, and Markdown."""
    metric_map = {m.metric_code: m for m in metrics}

    def _fmt_metric(code: str) -> dict[str, Any]:
        m = metric_map.get(code)
        if not m:
            return {"status": "NOT_ASSESSABLE", "value": None}
        return {
            "metric_name": m.metric_name,
            "value": str(m.value_numeric) if m.value_numeric is not None else None,
            "unit": m.unit,
            "reporting_period": m.assessment_period,
            "formula": m.formula_applied,
            "status": m.calculation_status.value,
            "limitations": m.limitations,
            "details": m.value_json,
            "evidence_count": len(m.evidence_refs),
        }

    bravest_section: dict[str, Any]
    if assessment_stage == "INITIAL" or not verification_id:
        bravest_section = {
            "status": "PENDING",
            "verification_label": "PRELIMINARY — NOT INDEPENDENTLY VERIFIED",
            "note": "PRELIMINARY — NOT INDEPENDENTLY VERIFIED: Bravest independent verification has not yet completed for this assessment.",
            "findings": [],
        }
    else:
        findings_formatted = []
        for f in bravest_findings:
            f_status = str(f.get("finding_status") or "")
            strength = str(f.get("evidence_strength") or "")
            if f_status == "VERIFIED" and strength == "INTERNALLY_CORROBORATED":
                display_label = (
                    "VERIFIED (Internally Corroborated — User-Uploaded Records; "
                    "Not Independently Customer-Confirmed)"
                )
            elif f_status == "QUALIFIED" and strength == "OWNER_STATEMENT":
                display_label = "QUALIFIED (Owner-Declared T4 Statement; Uncorroborated)"
            elif f_status == "UNRESOLVED":
                display_label = "UNRESOLVED (Requires Independent Supporting Evidence)"
            else:
                display_label = f"{f_status} ({strength})" if strength else f_status
            findings_formatted.append(
                {
                    "finding_id": f.get("finding_id"),
                    "finding_status": f_status,
                    "evidence_strength": strength,
                    "display_label": display_label,
                    "reasoning_summary": f.get("reasoning_summary"),
                    "limitations": f.get("limitations"),
                }
            )

        bravest_section = {
            "status": "COMPLETED",
            "verification_id": verification_id,
            "verified_graph_version": verification_graph_version,
            "findings_count": len(bravest_findings),
            "findings": findings_formatted,
            "post_verification_unverified_evidence": {
                "count": len(post_verification_unverified_node_ids),
                "node_ids": post_verification_unverified_node_ids,
                "notice": (
                    f"Evidence added in graph version '{graph_version}' after Bravest verification "
                    f"(verified on '{verification_graph_version}') is NOT verified by that earlier run."
                    if post_verification_unverified_node_ids
                    else (
                        f"Dossier evaluated graph version '{graph_version}' while Bravest verification completed on '{verification_graph_version}' (ancestor snapshot; no post-verification nodes)."
                        if verification_graph_version and graph_version != verification_graph_version
                        else "No post-verification unverified evidence."
                    )
                ),
            },
        }

    comparison_summary: dict[str, Any] | None = None
    if assessment_stage == "UPDATED" and prior_metrics is not None:
        changed_metrics: list[dict[str, Any]] = []
        unchanged_codes: list[str] = []
        for code, cur in metric_map.items():
            prev = prior_metrics.get(code)
            if prev is None or prev.value_numeric != cur.value_numeric or prev.calculation_status != cur.calculation_status:
                changed_metrics.append(
                    {
                        "metric_code": code,
                        "prior_value": str(prev.value_numeric) if prev and prev.value_numeric is not None else None,
                        "prior_status": prev.calculation_status.value if prev else None,
                        "updated_value": str(cur.value_numeric) if cur.value_numeric is not None else None,
                        "updated_status": cur.calculation_status.value,
                    }
                )
            else:
                unchanged_codes.append(code)
        comparison_summary = {
            "prior_stage": "INITIAL",
            "updated_stage": "UPDATED",
            "changed_metrics": changed_metrics,
            "unchanged_metric_codes": unchanged_codes,
            "bravest_findings_applied": len(bravest_findings),
            "post_verification_unverified_nodes": len(post_verification_unverified_node_ids),
        }

    sections = {
        "1_executive_summary": {
            "case_id": case_id,
            "business_id": business_id,
            "version_number": version_number,
            "assessment_stage": assessment_stage,
            "graph_version": graph_version,
            "financial_health": dimensions["financial_health"].model_dump(),
            "repayment_capacity": dimensions["repayment_capacity"].model_dump(),
        },
        "2_applicant_and_business_profile": profile.model_dump(),
        "3_business_operations_and_history": {
            "products_services": profile.products_services.model_dump(),
            "operating_process": profile.operating_process.model_dump(),
            "customers_summary": profile.customers_summary.model_dump(),
            "suppliers_summary": profile.suppliers_summary.model_dump(),
            "continuity": _fmt_metric("BUSINESS_CONTINUITY"),
        },
        "4_financial_evidence_overview": {
            "domain_coverages": [d.model_dump() for d in domain_coverages],
            "monthly_revenue_coverages": [p.model_dump(mode="json") for p in period_coverages],
        },
        "5_revenue_analysis": {
            "cash_operating_inflows": _fmt_metric("CASH_OPERATING_INFLOWS"),
            "accrual_operating_revenue": _fmt_metric("ACCRUAL_OPERATING_REVENUE"),
            "unclassified_credits": _fmt_metric("UNCLASSIFIED_CREDITS"),
            "revenue_consistency": _fmt_metric("REVENUE_CONSISTENCY"),
            "customer_concentration": _fmt_metric("CUSTOMER_CONCENTRATION"),
        },
        "6_expense_and_profitability_analysis": {
            "accrual_cogs": _fmt_metric("ACCRUAL_COGS"),
            "gross_profit": _fmt_metric("GROSS_PROFIT"),
        },
        "7_cash_flow_analysis": {
            "operating_cash_surplus": _fmt_metric("OPERATING_CASH_SURPLUS"),
            "oacads": _fmt_metric("OACADS"),
        },
        "8_existing_liabilities": _fmt_metric("EXISTING_MONTHLY_DEBT_SERVICE"),
        "9_repayment_capacity": {
            "proposed_emi": _fmt_metric("PROPOSED_EMI"),
            "cash_dscr": _fmt_metric("CASH_DSCR"),
            "debt_service_to_operating_cash_inflows": _fmt_metric("DEBT_SERVICE_TO_OPERATING_CASH_INFLOWS"),
            "debt_service_to_oacads": _fmt_metric("DEBT_SERVICE_TO_OACADS"),
            "stress_scenarios": [s.model_dump(mode="json") for s in stress_scenarios],
        },
        "10_assets_and_business_resources": profile.inventory_assets_summary.model_dump(),
        "11_business_viability_and_risk_assessment": {
            "business_viability": dimensions["business_viability"].model_dump(),
            "findings": [f.model_dump() for f in findings],
        },
        "12_government_scheme_eligibility": [s.model_dump(mode="json") for s in schemes],
        "13_evidence_register_and_provenance": {
            "evidence_sufficiency": _fmt_metric("EVIDENCE_SUFFICIENCY"),
        },
        "14_bravest_verification_findings": bravest_section,
        "15_missing_information_and_limitations": {
            "evidence_sufficiency_dimension": dimensions["evidence_sufficiency"].model_dump(),
        },
        "16_overall_financial_assessment": {
            "dimensions": {k: v.model_dump() for k, v in dimensions.items()},
            "comparison_with_initial": comparison_summary,
            "lender_notice": "This dossier is an explainable financial assessment. Final credit sanction rests with the lender.",
        },
    }

    md_lines = [
        f"# Nidhara Case Assessment Dossier — {case_id} ({assessment_stage} v{version_number})",
        f"- **Business ID**: `{business_id}` | **Graph Version**: `{graph_version}`",
        "",
        "## 1. Executive Summary",
        f"- **Financial Health**: {dimensions['financial_health'].status} — {dimensions['financial_health'].summary}",
        f"- **Repayment Capacity**: {dimensions['repayment_capacity'].status} — {dimensions['repayment_capacity'].summary}",
        f"- **Business Viability**: {dimensions['business_viability'].status} — {dimensions['business_viability'].summary}",
        f"- **Evidence Sufficiency**: {dimensions['evidence_sufficiency'].status} — {dimensions['evidence_sufficiency'].summary}",
        "",
        "## 2. Applicant and Business Profile",
        f"- **Business Name**: `{profile.business_name.value}` (`{profile.business_name.provenance.value}`, refs: `{profile.business_name.source_refs}`)",
        f"- **Business Type**: `{profile.business_type.value}` | **Location**: `{profile.location.value}`",
        f"- **Proprietor**: `{profile.proprietor_details.value}` (`{profile.proprietor_details.provenance.value}`, refs: `{profile.proprietor_details.source_refs}`)",
        f"- **Registrations**: `{profile.registrations.value}` (`{profile.registrations.provenance.value}`, refs: `{profile.registrations.source_refs}`)",
        "",
        "## 3. Business Operations and History",
        f"- **Products & Services**: `{profile.products_services.value}` (`{profile.products_services.provenance.value}`)",
        f"- **Customers**: `{profile.customers_summary.value}` ({profile.customers_summary.notes or 'OK'})",
        f"- **Suppliers**: `{profile.suppliers_summary.value}` (refs: `{profile.suppliers_summary.source_refs}`)",
        f"- **Continuity**: `{_fmt_metric('BUSINESS_CONTINUITY').get('value')}` months (evidence refs: `{_fmt_metric('BUSINESS_CONTINUITY').get('evidence_count')}`)",
        "",
        "## 4. Financial Evidence Overview",
    ]
    for dc in domain_coverages:
        md_lines.append(f"- **{dc.domain_name}**: `{dc.completeness_status}` (missing: {dc.missing_facts or 'None'})")

    md_lines.extend(["", "## 5–9. Revenue, Profitability, Cash Flow, Liabilities & Repayment Capacity"])
    for code in (
        "CASH_OPERATING_INFLOWS",
        "ACCRUAL_OPERATING_REVENUE",
        "UNCLASSIFIED_CREDITS",
        "REVENUE_CONSISTENCY",
        "CUSTOMER_CONCENTRATION",
        "ACCRUAL_COGS",
        "GROSS_PROFIT",
        "OPERATING_CASH_SURPLUS",
        "OACADS",
        "EXISTING_MONTHLY_DEBT_SERVICE",
        "PROPOSED_EMI",
        "CASH_DSCR",
        "DEBT_SERVICE_TO_OPERATING_CASH_INFLOWS",
        "DEBT_SERVICE_TO_OACADS",
    ):
        m = metric_map.get(code)
        if m:
            md_lines.append(
                f"- **{m.metric_name}** (`{m.metric_code}`): `{m.value_numeric}` {m.unit} | Status: `{m.calculation_status.value}` | Refs: `{len(m.evidence_refs)}` | Formula: `{m.formula_applied}`"
            )

    md_lines.extend([
        "",
        "## 10. Assets and Business Resources",
        f"- **Inventory**: `{profile.inventory_assets_summary.value}` (`{profile.inventory_assets_summary.provenance.value}`, refs: `{profile.inventory_assets_summary.source_refs}`)",
        "",
        "## 11. Business Viability and Risk Assessment",
        f"- **Viability**: `{dimensions['business_viability'].status}` — {dimensions['business_viability'].summary}",
    ])
    for f in findings:
        md_lines.append(f"- **[{f.severity}] {f.category}**: {f.description}")

    md_lines.extend(["", "## 12. Government Scheme Eligibility"])
    for s in schemes:
        md_lines.append(
            f"- **{s.scheme_name}** ({s.jurisdiction}, Rule {s.rule_version}): `{s.overall_status.value}` — {s.explanation}"
        )

    md_lines.extend([
        "",
        "## 13. Evidence Register and Provenance",
        f"- **Evidence Sufficiency**: `{_fmt_metric('EVIDENCE_SUFFICIENCY').get('value')}` / 7 domains complete (document refs: `{_fmt_metric('EVIDENCE_SUFFICIENCY').get('evidence_count')}`)",
        "",
        "## 14. Bravest Verification Findings",
        f"- **Verification Label**: `{bravest_section.get('verification_label', 'VERIFIED_OR_QUALIFIED')}`",
        f"- **Status**: `{bravest_section['status']}` (Verification ID: `{verification_id}`, Verified Graph: `{verification_graph_version}`)",
    ])
    for bf in bravest_section.get("findings", []):
        md_lines.append(
            f"- **`{bf.get('finding_id')}`** [{bf.get('display_label')}]: {bf.get('reasoning_summary')}"
        )
    if post_verification_unverified_node_ids:
        md_lines.append(
            f"- **Post-Verification Unverified Evidence**: {len(post_verification_unverified_node_ids)} record(s) added in `{graph_version}` after verification on `{verification_graph_version}`."
        )

    md_lines.extend([
        "",
        "## 15. Missing Information and Limitations",
        f"- **Evidence Gaps**: {dimensions['evidence_sufficiency'].unknown or 'None'}",
        "",
        "## 16. Overall Financial Assessment",
        "- **Lender Notice**: This dossier is an explainable financial assessment separating owner declarations from independently supported evidence. Final credit sanction rests with the lender.",
    ])

    return sections, comparison_summary, "\n".join(md_lines)
