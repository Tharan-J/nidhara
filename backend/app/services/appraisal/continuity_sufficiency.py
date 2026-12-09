"""Deterministic Business Continuity and 7-Domain Evidence Sufficiency (no composite score)."""

from collections import Counter
from decimal import Decimal
from typing import Any

from app.schemas.appraisal import (
    CalculationStatus,
    DomainCoverageResult,
    ExpenseCategory,
    MetricEvidenceRef,
    MetricResult,
)
from app.services.appraisal.evidence_mapper import FinancialEvidenceDataset
from app.services.appraisal.revenue import RevenueAnalysisOutput


def _provenance_breakdown(records: list[Any]) -> dict[str, dict[str, int]]:
    tiers = Counter(getattr(r, "evidence_classification", "REQUIRES_REVIEW") for r in records)
    ver_states = Counter(getattr(r, "verification_state", "UNVERIFIED") for r in records)
    return {
        "evidence_classification": dict(tiers),
        "verification_state": dict(ver_states),
    }


def analyze_continuity_and_sufficiency(
    dataset: FinancialEvidenceDataset,
    revenue_out: RevenueAnalysisOutput,
) -> tuple[list[MetricResult], list[DomainCoverageResult]]:
    """Evaluate business continuity and 7-domain evidence sufficiency (completeness separate from provenance)."""
    months_observed = sorted({t.year_month for t in dataset.transactions if t.year_month})
    span_months = Decimal(len(months_observed))
    reg_docs = [
        d for d in dataset.documents
        if any(k in str((d.get("properties") or {}).get("document_type") or "").lower() for k in ("gst", "udyam", "license", "licence", "registration"))
    ]

    continuity_refs: list[MetricEvidenceRef] = []
    seen_months: set[str] = set()
    for t in dataset.transactions:
        if t.year_month and t.year_month not in seen_months:
            seen_months.add(t.year_month)
            continuity_refs.append(
                MetricEvidenceRef(
                    neo4j_node_id=t.node_id,
                    source_document_id=t.document_id,
                    evidence_classification=t.evidence_classification,
                    uncertainty_status=t.uncertainty_status,
                    verification_state=t.verification_state,
                    role_in_metric="OBSERVED_ACTIVE_MONTH_TRANSACTION",
                )
            )
    for d in reg_docs:
        dprops = d.get("properties") or {}
        continuity_refs.append(
            MetricEvidenceRef(
                neo4j_node_id=str(d.get("node_id")),
                source_document_id=str(dprops.get("document_id") or d.get("node_id")),
                evidence_classification=str(d.get("evidence_classification") or "T4"),
                uncertainty_status=str(d.get("uncertainty_status") or "SUPPORTED"),
                verification_state="UNVERIFIED",
                role_in_metric="BUSINESS_REGISTRATION_DOCUMENT",
            )
        )

    confirmed_cp_count = max(
        len(dataset.counterparties),
        len(dataset.confirmed_customer_names | dataset.confirmed_supplier_names),
    )
    continuity_metric = MetricResult(
        metric_code="BUSINESS_CONTINUITY",
        metric_name="Business Continuity & Operating Span",
        value_numeric=span_months if span_months > 0 else None,
        value_json={
            "active_transaction_months": len(months_observed),
            "first_observed_month": months_observed[0] if months_observed else None,
            "last_observed_month": months_observed[-1] if months_observed else None,
            "registration_documents_count": len(reg_docs),
            "counterparties_count": confirmed_cp_count,
        },
        unit="months",
        calculation_status=CalculationStatus.CALCULATED if span_months > 0 else CalculationStatus.NOT_ASSESSABLE,
        formula_applied="distinct_active_transaction_months",
        evidence_refs=continuity_refs,
    )

    # 7 Required Domains
    rev_recs = [t for t in dataset.transactions if t.direction == "credit"] + dataset.invoices
    cogs_recs = [t for t in dataset.transactions if t.expense_category == ExpenseCategory.DIRECT_COGS]
    opex_recs = [t for t in dataset.transactions if t.expense_category == ExpenseCategory.GENERAL_OPERATING_EXPENSE]
    bank_docs = [d for d in dataset.documents if "bank" in str((d.get("properties") or {}).get("document_type") or "").lower()]
    debt_recs = [t for t in dataset.transactions if t.expense_category == ExpenseCategory.DEBT_SERVICE_OBLIGATION]
    hh_recs = [t for t in dataset.transactions if t.expense_category == ExpenseCategory.ACTUAL_OWNER_WITHDRAWAL]

    domain_coverages: list[DomainCoverageResult] = []

    # 1. Revenue
    rev_missing = []
    if revenue_out.covered_months_count < 6:
        rev_missing.append("At least 6 full-coverage months for preliminary consistency")
    domain_coverages.append(
        DomainCoverageResult(
            domain_name="REVENUE",
            completeness_status="COMPLETE" if revenue_out.covered_months_count >= 6 else ("PARTIAL" if rev_recs else "MISSING"),
            missing_facts=rev_missing,
            provenance_breakdown=_provenance_breakdown(rev_recs),
        )
    )

    # 2. Direct Costs
    dc_missing = []
    if not cogs_recs:
        dc_missing.append("Direct COGS / supplier purchase records")
    if "opening_inventory" not in dataset.inventory_data or "closing_inventory" not in dataset.inventory_data:
        dc_missing.append("Opening and closing inventory valuations")
    domain_coverages.append(
        DomainCoverageResult(
            domain_name="DIRECT_COSTS",
            completeness_status="COMPLETE" if not dc_missing else ("PARTIAL" if cogs_recs else "MISSING"),
            missing_facts=dc_missing,
            provenance_breakdown=_provenance_breakdown(cogs_recs),
        )
    )

    # 3. Operating Expenses
    unclassified_debits = [
        t for t in dataset.transactions
        if t.direction == "debit" and t.expense_category == ExpenseCategory.UNCLASSIFIED_OUTFLOW
    ]
    opex_missing: list[str] = []
    if not opex_recs:
        opex_missing.append("General operating expense records (rent, utilities, salaries)")
    elif unclassified_debits:
        opex_missing.append("Unclassified bank debits / ATM cash withdrawals lack expense purpose verification")
    opex_status = (
        "COMPLETE"
        if (opex_recs and not unclassified_debits)
        else ("PARTIAL" if opex_recs else "MISSING")
    )
    domain_coverages.append(
        DomainCoverageResult(
            domain_name="OPERATING_EXPENSES",
            completeness_status=opex_status,
            missing_facts=opex_missing,
            provenance_breakdown=_provenance_breakdown(opex_recs),
        )
    )

    # 4. Banking
    bank_missing = [] if (bank_docs or dataset.transactions) else ["Bank / AA statement coverage"]
    domain_coverages.append(
        DomainCoverageResult(
            domain_name="BANKING",
            completeness_status="COMPLETE" if bank_docs else ("PARTIAL" if dataset.transactions else "MISSING"),
            missing_facts=bank_missing,
            provenance_breakdown=_provenance_breakdown(dataset.transactions),
        )
    )

    # 5. Liabilities
    liab_docs = [d for d in dataset.documents if "loan" in str((d.get("properties") or {}).get("document_type") or "").lower()]
    has_zero_liab_decl = dataset.explicit_zero_liabilities and not debt_recs and not dataset.declared_liabilities
    if has_zero_liab_decl:
        liab_missing: list[str] = []
        liab_status = "COMPLETE"
    else:
        liab_missing = [] if (debt_recs or liab_docs or dataset.declared_liabilities) else ["Existing loan schedules or declaration of zero liabilities"]
        liab_status = "COMPLETE" if (debt_recs and liab_docs) else ("PARTIAL" if (debt_recs or liab_docs or dataset.declared_liabilities) else "MISSING")
    domain_coverages.append(
        DomainCoverageResult(
            domain_name="LIABILITIES",
            completeness_status=liab_status,
            missing_facts=liab_missing,
            provenance_breakdown=_provenance_breakdown(debt_recs),
        )
    )

    # 6. Household Requirements
    hh_missing = []
    if dataset.essential_household_requirement_monthly is None:
        hh_missing.append("Essential monthly household cash requirement")
    domain_coverages.append(
        DomainCoverageResult(
            domain_name="HOUSEHOLD_REQUIREMENTS",
            completeness_status="COMPLETE" if not hh_missing else ("PARTIAL" if hh_recs else "MISSING"),
            missing_facts=hh_missing,
            provenance_breakdown=_provenance_breakdown(hh_recs),
        )
    )

    # 7. Business Continuity
    bc_missing = []
    if not reg_docs:
        bc_missing.append("Business registration / Udyam / GST certificate")
    if span_months < 2:
        bc_missing.append("At least 2 months of operating transaction history")
    domain_coverages.append(
        DomainCoverageResult(
            domain_name="BUSINESS_CONTINUITY",
            completeness_status="COMPLETE" if not bc_missing else ("PARTIAL" if (reg_docs or span_months > 0) else "MISSING"),
            missing_facts=bc_missing,
            provenance_breakdown={},
        )
    )

    sufficiency_refs = [
        MetricEvidenceRef(
            neo4j_node_id=str(d.get("node_id")),
            source_document_id=str((d.get("properties") or {}).get("document_id") or d.get("node_id")),
            evidence_classification=str(d.get("evidence_classification") or "T4"),
            uncertainty_status=str(d.get("uncertainty_status") or "SUPPORTED"),
            verification_state="UNVERIFIED",
            role_in_metric="ASSESSED_SOURCE_DOCUMENT",
        )
        for d in dataset.documents
    ]

    complete_count = sum(1 for d in domain_coverages if d.completeness_status == "COMPLETE")
    sufficiency_metric = MetricResult(
        metric_code="EVIDENCE_SUFFICIENCY",
        metric_name="Domain-Based Evidence Sufficiency",
        value_numeric=Decimal(complete_count),
        value_json={
            "domains_complete": complete_count,
            "domains_total": len(domain_coverages),
            "domain_statuses": {d.domain_name: d.completeness_status for d in domain_coverages},
        },
        unit="domains",
        calculation_status=CalculationStatus.CALCULATED,
        formula_applied="count(domains with completeness_status == COMPLETE)",
        evidence_refs=sufficiency_refs,
    )

    return [continuity_metric, sufficiency_metric], domain_coverages
