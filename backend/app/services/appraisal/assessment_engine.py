"""Case Appraisal Engine: Business Understanding, 4-Dimension Assessment, Selective Reassessment & Persistence."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import CaseAssessmentError, CaseVersionImmutableError
from app.db.models import (
    CaseAssessmentFindingRecord,
    CaseAssessmentRecord,
    CaseAssessmentVersionRecord,
    CaseBravestReassessmentItemRecord,
    CaseBravestReassessmentRecord,
    CaseCalculationAssumptionRecord,
    CaseDomainCoverageRecord,
    CaseDossierVersionRecord,
    CaseMetricEvidenceRefRecord,
    CaseMetricResultRecord,
    CaseRevenuePeriodCoverageRecord,
    CaseSchemeEvaluationRecord,
    CaseStressScenarioRecord,
    GraphVersionRecord,
    TransactionAllocationRecord,
    VerificationRunRecord,
)
from app.graph.read_only import ReadOnlyEvidenceGraphReader
from app.schemas.appraisal import (
    AssessmentDimensionResult,
    AttributeProvenance,
    BusinessUnderstandingProfile,
    CalculationStatus,
    CaseFinding,
    MetricResult,
    ProfileAttribute,
)
from app.services.appraisal.continuity_sufficiency import analyze_continuity_and_sufficiency
from app.services.appraisal.debt_service import analyze_debt_service
from app.services.appraisal.dossier_builder import build_case_dossier
from app.services.appraisal.evidence_mapper import FinancialEvidenceDataset, build_financial_evidence_dataset
from app.services.appraisal.profitability_cashflow import analyze_profitability_and_cashflow
from app.services.appraisal.revenue import analyze_revenue
from app.services.appraisal.scheme_engine import evaluate_schemes
from app.services.appraisal.scheme_repository import SchemeRepository
from app.services.appraisal.stress_testing import run_stress_tests
from app.services.verification_audit import VerificationAuditService


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _decl_val(decl: dict[str, Any], *keys: str) -> Any:
    for k in keys:
        if k in decl:
            v = decl[k]
            val = v.get("value") if isinstance(v, dict) else v
            if val not in (None, "", []):
                return val
    return None


def build_business_understanding_profile(dataset: FinancialEvidenceDataset) -> BusinessUnderstandingProfile:
    """Construct a structured BusinessUnderstandingProfile with explicit per-attribute provenance."""
    bnode = dataset.business_node or {}
    bprops = bnode.get("properties") or {}
    b_src = [str(bnode.get("node_id"))] if bnode.get("node_id") else []
    b_prov = (
        AttributeProvenance.THIRD_PARTY_SUPPORTED
        if bnode.get("evidence_classification") in {"T1", "T2"}
        else (AttributeProvenance.OWNER_DECLARED if bnode else AttributeProvenance.UNKNOWN)
    )
    decl = bprops.get("declared_attributes") or {}

    customers = [c for c in dataset.counterparties.values() if "customer" in str((c.get("properties") or {}).get("role") or "").lower()]
    suppliers = [c for c in dataset.counterparties.values() if "supplier" in str((c.get("properties") or {}).get("role") or "").lower()]
    sales_invoices = [i for i in dataset.invoices if i.direction != "debit"]
    unlinked_customer_names = sorted(
        {i.counterparty_name for i in sales_invoices if not i.counterparty_id and i.counterparty_name}
    )
    owner_persons = [
        p for p in dataset.persons
        if any(k in str((p.get("properties") or {}).get("role") or "").lower() for k in ("owner", "proprietor", "applicant"))
    ]
    related_persons = [
        p for p in dataset.persons
        if p not in owner_persons
    ]
    reg_docs = [
        d for d in dataset.documents
        if any(k in str((d.get("properties") or {}).get("document_type") or "").lower() for k in ("gst", "udyam", "license", "licence", "registration"))
    ]
    reg_doc_ids = [str(d.get("node_id")) for d in reg_docs if d.get("node_id")]
    reg_has_authenticated = any(
        bool((d.get("properties") or {}).get("is_authenticated"))
        or str(d.get("evidence_classification") or "") in {"T1", "T2"}
        for d in reg_docs
    )
    supplier_ids = [str(c.get("node_id")) for c in suppliers if c.get("node_id")]
    doc_ids = [str(d.get("node_id")) for d in dataset.documents if d.get("node_id")]
    credits = [t for t in dataset.transactions if t.direction == "credit"]
    debits = [t for t in dataset.transactions if t.direction == "debit"]
    payment_modes = sorted({str(t.properties.get("payment_method") or "unknown").lower() for t in dataset.transactions})
    debt_txs = [t for t in debits if t.expense_category and t.expense_category.value == "DEBT_SERVICE_OBLIGATION"]
    months_obs = sorted({t.year_month for t in dataset.transactions if t.year_month})

    return BusinessUnderstandingProfile(
        business_id=dataset.business_id,
        graph_version=dataset.graph_version,
        business_name=ProfileAttribute(
            value=bprops.get("trade_name") or bprops.get("legal_name") or _decl_val(decl, "business_identity.trade_name", "business_identity.legal_name"),
            provenance=(
                b_prov
                if (bprops.get("trade_name") or bprops.get("legal_name"))
                else (AttributeProvenance.OWNER_DECLARED if _decl_val(decl, "business_identity.trade_name", "business_identity.legal_name") else AttributeProvenance.UNKNOWN)
            ),
            source_refs=b_src,
        ),
        business_type=ProfileAttribute(
            value=bprops.get("business_type") or bprops.get("industry"),
            provenance=b_prov if (bprops.get("business_type") or bprops.get("industry")) else AttributeProvenance.UNKNOWN,
            source_refs=b_src,
        ),
        proprietor_details=ProfileAttribute(
            value=(
                bprops.get("owner_name")
                or (
                    decl.get("owner_identity.full_name", {}).get("value")
                    if isinstance(decl.get("owner_identity.full_name"), dict)
                    else decl.get("owner_identity.full_name")
                )
                or [
                    {
                        "name": (
                            (p.get("properties") or {}).get("name")
                            or (p.get("properties") or {}).get("full_name")
                            or (
                                decl.get("owner_identity.full_name", {}).get("value")
                                if isinstance(decl.get("owner_identity.full_name"), dict)
                                else decl.get("owner_identity.full_name")
                            )
                        ),
                        "role": (p.get("properties") or {}).get("role") or "owner",
                    }
                    for p in owner_persons
                ]
                or None
            ),
            provenance=(
                b_prov
                if (bprops.get("owner_name") or decl.get("owner_identity.full_name"))
                else (AttributeProvenance.OWNER_DECLARED if owner_persons else AttributeProvenance.UNKNOWN)
            ),
            source_refs=list(dict.fromkeys(b_src + [str(p.get("node_id")) for p in owner_persons if p.get("node_id")])),
            notes=(
                "Proprietor represented from declared ownership profile; related persons ("
                + ", ".join(
                    f"{(p.get('properties') or {}).get('name')} [{(p.get('properties') or {}).get('role') or 'related_party'}]"
                    for p in related_persons
                )
                + ") are excluded from proprietorship."
                if related_persons
                else ("" if (bprops.get("owner_name") or decl.get("owner_identity.full_name") or owner_persons) else "Ownership not established in profile.")
            ),
        ),
        location=ProfileAttribute(
            value=(
                bprops.get("location")
                or bprops.get("address")
                or bprops.get("city")
                or _decl_val(
                    decl,
                    "business_location.address",
                    "business_location.city",
                    "business_location.city_town",
                    "business_location.town",
                    "business_location.district",
                    "business_location.state",
                )
            ),
            provenance=(
                b_prov
                if (
                    bprops.get("location")
                    or bprops.get("address")
                    or bprops.get("city")
                    or _decl_val(
                        decl,
                        "business_location.address",
                        "business_location.city",
                        "business_location.city_town",
                        "business_location.town",
                        "business_location.district",
                        "business_location.state",
                    )
                )
                else AttributeProvenance.UNKNOWN
            ),
            source_refs=b_src,
        ),
        commencement_date=ProfileAttribute(
            value=decl.get("commencement_date"),
            provenance=AttributeProvenance.OWNER_DECLARED if decl.get("commencement_date") else AttributeProvenance.UNKNOWN,
            source_refs=b_src if decl.get("commencement_date") else [],
        ),
        registrations=ProfileAttribute(
            value=bprops.get("registration_numbers") or {},
            provenance=(
                AttributeProvenance.THIRD_PARTY_SUPPORTED
                if (bprops.get("registration_numbers") and reg_has_authenticated)
                else (AttributeProvenance.OWNER_DECLARED if bprops.get("registration_numbers") else AttributeProvenance.UNKNOWN)
            ),
            source_refs=list(dict.fromkeys(b_src + reg_doc_ids)) if bprops.get("registration_numbers") else [],
            notes=(
                "User-uploaded registration documents (unauthenticated T4); not independently registry-verified."
                if (bprops.get("registration_numbers") and not reg_has_authenticated)
                else ""
            ),
        ),
        products_services=ProfileAttribute(
            value=decl.get("products_services") or bprops.get("industry"),
            provenance=(
                AttributeProvenance.OWNER_DECLARED
                if (decl.get("products_services") or bprops.get("industry"))
                else AttributeProvenance.UNKNOWN
            ),
            source_refs=b_src if (decl.get("products_services") or bprops.get("industry")) else [],
        ),
        customers_summary=ProfileAttribute(
            value={
                "observed_customers": max(len(customers), len(dataset.confirmed_customer_names)),
                "confirmed_customer_names": sorted(dataset.confirmed_customer_names),
                "sales_invoices_count": len(sales_invoices),
                "unattributed_invoice_counterparty_names_count": len(unlinked_customer_names) if not dataset.confirmed_customer_names else 0,
                "customer_attribution_status": "CONFIRMED" if (customers or dataset.confirmed_customer_names) else "UNATTRIBUTED",
            },
            provenance=(
                AttributeProvenance.OBSERVED
                if customers
                else (AttributeProvenance.THIRD_PARTY_SUPPORTED if dataset.confirmed_customer_names else AttributeProvenance.UNKNOWN)
            ),
            notes=(
                ""
                if (customers or dataset.confirmed_customer_names)
                else (
                    f"{len(sales_invoices)} sales invoices exist with {len(unlinked_customer_names)} unlinked "
                    "counterparty name(s), but 0 confirmed customer Counterparty nodes are established in the "
                    "Evidence Graph; customer attribution cannot be confirmed."
                )
            ),
        ),
        suppliers_summary=ProfileAttribute(
            value={
                "observed_suppliers": max(len(suppliers), len(dataset.confirmed_supplier_names)),
                "confirmed_supplier_names": sorted(dataset.confirmed_supplier_names),
            },
            provenance=(
                AttributeProvenance.OBSERVED
                if suppliers
                else (AttributeProvenance.THIRD_PARTY_SUPPORTED if dataset.confirmed_supplier_names else AttributeProvenance.UNKNOWN)
            ),
            source_refs=supplier_ids,
        ),
        inventory_assets_summary=ProfileAttribute(
            value={
                "opening_inventory": str(dataset.inventory_data.get("opening_inventory")) if dataset.inventory_data.get("opening_inventory") is not None else None,
                "closing_inventory": str(dataset.inventory_data.get("closing_inventory")) if dataset.inventory_data.get("closing_inventory") is not None else None,
                "declared_assets": dataset.declared_assets,
                "supported_assets": dataset.supported_assets,
            },
            provenance=(
                AttributeProvenance.OWNER_DECLARED
                if (
                    dataset.inventory_data
                    and ("opening_inventory" in decl or "closing_inventory" in decl)
                )
                else (AttributeProvenance.OBSERVED if dataset.inventory_data else AttributeProvenance.UNKNOWN)
            ),
            source_refs=b_src if dataset.inventory_data else [],
            notes=(
                "Opening and closing inventory figures are owner-declared (T4) without independent stock count or movement ledger."
                if dataset.inventory_data
                else ""
            ),
        ),
        household_requirements_summary=ProfileAttribute(
            value={"essential_monthly_inr": str(dataset.essential_household_requirement_monthly)} if dataset.essential_household_requirement_monthly is not None else None,
            provenance=AttributeProvenance.OWNER_DECLARED if dataset.essential_household_requirement_monthly is not None else AttributeProvenance.UNKNOWN,
            source_refs=b_src if dataset.essential_household_requirement_monthly is not None else [],
        ),
        revenue_sources=ProfileAttribute(
            value={"credit_transactions": len(credits), "sales_invoices": len(sales_invoices)},
            provenance=AttributeProvenance.OBSERVED if (credits or sales_invoices) else AttributeProvenance.UNKNOWN,
            source_refs=list(dict.fromkeys(r.document_id for r in (credits + sales_invoices) if r.document_id)),
        ),
        payment_modes_summary=ProfileAttribute(
            value=payment_modes,
            provenance=AttributeProvenance.OBSERVED if payment_modes else AttributeProvenance.UNKNOWN,
            source_refs=list(dict.fromkeys(t.document_id for t in dataset.transactions if t.document_id)),
        ),
        purchases_expenses_summary=ProfileAttribute(
            value={"debit_transactions": len(debits)},
            provenance=AttributeProvenance.OBSERVED if debits else AttributeProvenance.UNKNOWN,
            source_refs=list(dict.fromkeys(t.document_id for t in debits if t.document_id)),
        ),
        liabilities_summary=ProfileAttribute(
            value={
                "debt_service_records": len(debt_txs),
                "declared_liabilities_count": len(dataset.declared_liabilities),
                "related_parties": [
                    {
                        "node_id": p.get("node_id"),
                        "name": (p.get("properties") or {}).get("name"),
                        "role": (p.get("properties") or {}).get("role") or "related_party",
                    }
                    for p in related_persons
                ],
            },
            provenance=(
                AttributeProvenance.OBSERVED
                if debt_txs
                else (AttributeProvenance.OWNER_DECLARED if dataset.declared_liabilities else AttributeProvenance.UNKNOWN)
            ),
            source_refs=b_src if dataset.declared_liabilities else [],
            notes=(
                "Owner-declared liabilities present without extracted repayment transactions."
                if (not debt_txs and dataset.declared_liabilities)
                else ""
            ),
        ),
        operating_continuity=ProfileAttribute(
            value={"active_months": len(months_obs), "span": months_obs[:1] + months_obs[-1:] if months_obs else []},
            provenance=AttributeProvenance.OBSERVED if months_obs else AttributeProvenance.UNKNOWN,
            source_refs=list(dict.fromkeys(t.document_id for t in dataset.transactions if t.document_id)),
        ),
        available_records_summary=ProfileAttribute(
            value={
                "transactions": len(dataset.transactions),
                "invoices": len(dataset.invoices),
                "orders": len(dataset.orders),
                "receipts": len(dataset.receipts),
                "documents": len(dataset.documents),
            },
            provenance=AttributeProvenance.OBSERVED,
            source_refs=doc_ids,
        ),
    )


def evaluate_assessment_dimensions(
    *,
    metrics: list[MetricResult],
    domain_coverages: list[Any],
    findings: list[CaseFinding],
) -> dict[str, AssessmentDimensionResult]:
    """Evaluate the 4 required assessment dimensions without conflating missing docs with poor performance."""
    mmap = {m.metric_code: m for m in metrics}
    ocs = mmap.get("OPERATING_CASH_SURPLUS")
    oacads = mmap.get("OACADS")
    dscr = mmap.get("CASH_DSCR")
    rev = mmap.get("CASH_OPERATING_INFLOWS")
    conc = mmap.get("CUSTOMER_CONCENTRATION")

    # 1. Financial Health
    fh_est, fh_part, fh_unk, fh_risk = [], [], [], []
    if rev and rev.calculation_status == CalculationStatus.CALCULATED:
        fh_est.append(f"Net cash operating inflows: INR {rev.value_numeric}")
    else:
        fh_unk.append("Complete operating revenue coverage")
    if ocs and ocs.calculation_status == CalculationStatus.CALCULATED:
        fh_est.append(f"Operating cash surplus: INR {ocs.value_numeric}")
        if ocs.value_numeric is not None and ocs.value_numeric <= 0:
            fh_risk.append("Non-positive operating cash surplus")
    elif ocs and ocs.calculation_status == CalculationStatus.PARTIALLY_CALCULATED:
        fh_part.append("Operating cash surplus partially calculated due to incomplete expense records")
    else:
        fh_unk.append("Operating cash surplus (missing expense/revenue data)")

    fh_status = "ESTABLISHED" if (ocs and ocs.calculation_status == CalculationStatus.CALCULATED) else "INSUFFICIENT_EVIDENCE"
    financial_health = AssessmentDimensionResult(
        dimension="Financial Health",
        status=fh_status,
        established=fh_est,
        partially_established=fh_part,
        unknown=fh_unk,
        risks=fh_risk,
        summary="Evaluates revenue quality, accrual profitability, and operating cash surplus.",
    )

    # 2. Repayment Capacity
    rc_est, rc_part, rc_unk, rc_risk = [], [], [], []
    if oacads and oacads.calculation_status == CalculationStatus.CALCULATED:
        rc_est.append(f"Monthly OACADS: INR {oacads.value_numeric}")
    elif oacads and oacads.calculation_status == CalculationStatus.PARTIALLY_CALCULATED:
        rc_part.append("OACADS partially established (missing taxes, maintenance, or essential household requirement)")
    else:
        rc_unk.append("OACADS")

    if dscr and dscr.calculation_status == CalculationStatus.CALCULATED and dscr.value_numeric is not None:
        rc_est.append(f"Cash DSCR: {dscr.value_numeric}x")
        if dscr.value_numeric < Decimal("1.0"):
            rc_risk.append(f"Cash DSCR below 1.0x ({dscr.value_numeric}x)")
        rc_status = "ASSESSED"
    else:
        rc_unk.append("Cash DSCR")
        rc_status = "INSUFFICIENT_EVIDENCE"

    repayment_capacity = AssessmentDimensionResult(
        dimension="Repayment Capacity",
        status=rc_status,
        established=rc_est,
        partially_established=rc_part,
        unknown=rc_unk,
        risks=rc_risk,
        summary="Evaluates OACADS against existing debt service and proposed EMI.",
    )

    # 3. Business Viability
    bv_risk = [f.description for f in findings if f.category in {"CONCENTRATION", "CONTINUITY", "CONTRADICTION"}]
    if conc and conc.value_numeric is not None and conc.value_numeric >= Decimal("50"):
        bv_risk.append(f"High top-1 customer concentration ({conc.value_numeric}%)")
    business_viability = AssessmentDimensionResult(
        dimension="Business Viability",
        status="ASSESSED" if not bv_risk else "ASSESSED_WITH_RISKS",
        risks=bv_risk,
        summary="Evaluates operating continuity, customer/supplier dependency, and structural risks.",
    )

    # 4. Evidence Sufficiency
    missing_domains = [d.domain_name for d in domain_coverages if d.completeness_status != "COMPLETE"]
    evidence_sufficiency = AssessmentDimensionResult(
        dimension="Evidence Sufficiency",
        status="COMPLETE" if not missing_domains else "INCOMPLETE_DOCUMENTATION",
        unknown=missing_domains,
        summary="Separates missing documentation from poor business performance.",
    )

    return {
        "financial_health": financial_health,
        "repayment_capacity": repayment_capacity,
        "business_viability": business_viability,
        "evidence_sufficiency": evidence_sufficiency,
    }


class CaseAppraisalService:
    """Orchestrates deterministic graph exploration, appraisal calculation, and immutable persistence."""

    def __init__(self, db: Session, graph_reader: ReadOnlyEvidenceGraphReader) -> None:
        self.db = db
        self.graph_reader = graph_reader
        self.audit_svc = VerificationAuditService(db)

    def _fetch_paginated_graph(
        self, *, business_id: str, graph_version: str
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
        nodes: list[dict[str, Any]] = []
        offset = 0
        while True:
            page = self.graph_reader.list_nodes_paginated(
                business_id=business_id, graph_version=graph_version, offset=offset, limit=100
            )
            nodes.extend(page["items"])
            if not page["has_more"]:
                break
            offset += page["limit"]

        rels: list[dict[str, Any]] = []
        offset = 0
        while True:
            page = self.graph_reader.list_relationships_paginated(
                business_id=business_id, graph_version=graph_version, offset=offset, limit=100
            )
            rels.extend(page["items"])
            if not page["has_more"]:
                break
            offset += page["limit"]

        manifest = {
            "business_id": business_id,
            "graph_version": graph_version,
            "nodes_retrieved": len(nodes),
            "relationships_retrieved": len(rels),
        }
        return nodes, rels, manifest

    def run_assessment(
        self,
        *,
        case_id: str,
        target_graph_version: str,
        assessment_stage: str,
        verification_id: str | None = None,
        applicable_channels: list[str] | None = None,
        agent_understanding: dict[str, Any] | None = None,
        agent_findings: list[dict[str, Any]] | None = None,
        agent_interpreter: Any | None = None,
    ) -> CaseAssessmentVersionRecord:
        """Execute full deterministic appraisal and persist a new locked CaseAssessmentVersion."""
        case = self.db.scalar(select(CaseAssessmentRecord).where(CaseAssessmentRecord.case_id == case_id))
        if case is None:
            raise CaseAssessmentError(f"Case '{case_id}' not found.")

        # Validate GraphVersion exists
        gv_rec = self.db.scalar(
            select(GraphVersionRecord).where(
                GraphVersionRecord.business_id == case.business_id,
                GraphVersionRecord.graph_version == target_graph_version,
            )
        )
        if gv_rec is None:
            raise CaseAssessmentError(
                f"Graph version '{target_graph_version}' not found for business '{case.business_id}'."
            )

        prior_version: CaseAssessmentVersionRecord | None = None
        prior_metrics_map: dict[str, MetricResult] | None = None
        if case.latest_version_id:
            prior_version = self.db.scalar(
                select(CaseAssessmentVersionRecord).where(
                    CaseAssessmentVersionRecord.version_id == case.latest_version_id
                )
            )
            if prior_version:
                prior_rows = list(
                    self.db.scalars(
                        select(CaseMetricResultRecord).where(
                            CaseMetricResultRecord.version_id == prior_version.version_id
                        )
                    )
                )
                prior_metrics_map = {
                    r.metric_code: MetricResult(
                        metric_code=r.metric_code,
                        metric_name=r.metric_name,
                        value_numeric=r.value_numeric,
                        value_json=r.value_json,
                        unit=r.unit,
                        assessment_period=r.assessment_period,
                        calculation_status=CalculationStatus(r.calculation_status),
                        formula_applied=r.formula_applied,
                        limitations=r.limitations_json,
                    )
                    for r in prior_rows
                }

        # Bravest findings if UPDATED
        ver_graph_version: str | None = None
        bravest_findings: list[dict[str, Any]] = []
        bravest_conflicts: list[dict[str, Any]] = []
        owner_interps: list[dict[str, Any]] = []
        if verification_id:
            vrun = self.db.scalar(
                select(VerificationRunRecord).where(VerificationRunRecord.verification_id == verification_id)
            )
            if vrun is None or vrun.business_id != case.business_id:
                raise CaseAssessmentError(f"Verification run '{verification_id}' not found for business.")
            from app.services.structured_findings import finding_record_to_case_dict

            ver_graph_version = vrun.graph_version
            bravest_findings = [
                finding_record_to_case_dict(f)
                for f in self.audit_svc.list_findings_for_verification(
                    verification_id=verification_id, business_id=case.business_id
                )
            ]
            bravest_conflicts = [
                {"conflict_id": c.conflict_id, "description": c.description, "resolution_status": c.resolution_status}
                for c in self.audit_svc.list_conflicts_for_verification(
                    verification_id=verification_id, business_id=case.business_id
                )
            ]
            owner_interps = [
                {"interpretation_id": i.interpretation_id, "ai_interpretation_text": i.ai_interpretation_text}
                for i in self.audit_svc.list_owner_interpretations_for_verification(
                    verification_id=verification_id, business_id=case.business_id
                )
            ]

        nodes, rels, manifest = self._fetch_paginated_graph(
            business_id=case.business_id, graph_version=target_graph_version
        )
        alloc_rows = [
            {
                "transaction_id": a.transaction_id,
                "invoice_id": a.invoice_id,
                "allocated_amount": a.allocated_amount,
                "currency": a.currency,
                "status": a.status,
            }
            for a in self.db.scalars(
                select(TransactionAllocationRecord).where(
                    TransactionAllocationRecord.business_id == case.business_id,
                    TransactionAllocationRecord.graph_version == target_graph_version,
                )
            )
        ]

        dataset = build_financial_evidence_dataset(
            business_id=case.business_id,
            graph_version=target_graph_version,
            nodes=nodes,
            relationships=rels,
            allocations=alloc_rows,
            verification_id=verification_id,
            verification_graph_version=ver_graph_version,
            bravest_findings=bravest_findings,
            bravest_conflicts=bravest_conflicts,
            owner_interpretations=owner_interps,
        )

        profile = build_business_understanding_profile(dataset)
        if agent_understanding:
            agent_refs = [str(r) for r in (agent_understanding.get("source_refs") or []) if str(r).strip()]
            if agent_understanding.get("products_services") and profile.products_services.provenance == AttributeProvenance.UNKNOWN:
                profile.products_services = ProfileAttribute(
                    value=agent_understanding["products_services"],
                    provenance=AttributeProvenance.OBSERVED,
                    source_refs=agent_refs,
                )
            if agent_understanding.get("operating_process"):
                profile.operating_process = ProfileAttribute(
                    value=agent_understanding["operating_process"],
                    provenance=AttributeProvenance.OBSERVED,
                    source_refs=agent_refs,
                )
            if agent_understanding.get("operating_capacity"):
                profile.operating_capacity = ProfileAttribute(
                    value=agent_understanding["operating_capacity"],
                    provenance=AttributeProvenance.OBSERVED,
                    source_refs=agent_refs,
                )
            if agent_understanding.get("sales_channels"):
                profile.sales_channels = ProfileAttribute(
                    value=agent_understanding["sales_channels"],
                    provenance=AttributeProvenance.OBSERVED,
                    source_refs=agent_refs,
                )
            if agent_understanding.get("seasonal_patterns"):
                profile.seasonal_patterns = ProfileAttribute(
                    value=agent_understanding["seasonal_patterns"],
                    provenance=AttributeProvenance.OBSERVED,
                    source_refs=agent_refs,
                )
        rev_out = analyze_revenue(dataset, applicable_channels=applicable_channels)
        btype_l = str(profile.business_type.value or "").lower()
        inv_applicable = not any(
            kw in btype_l for kw in ("pure_service", "consulting", "coaching", "salon", "repair_service")
        )
        cf_out = analyze_profitability_and_cashflow(
            dataset, rev_out, inventory_applicable=inv_applicable
        )
        debt_out = analyze_debt_service(
            dataset,
            rev_out,
            cf_out,
            requested_amount=case.requested_amount,
            annual_interest_rate_pct=case.proposed_interest_rate_pct,
            tenure_months=case.requested_tenure_months,
        )
        cont_metrics, domain_coverages = analyze_continuity_and_sufficiency(dataset, rev_out)
        stress_results = run_stress_tests(
            revenue_out=rev_out,
            cf_out=cf_out,
            debt_out=debt_out,
            requested_amount=case.requested_amount,
            annual_interest_rate_pct=case.proposed_interest_rate_pct,
            tenure_months=case.requested_tenure_months,
        )
        schemes = evaluate_schemes(
            profile=profile,
            requested_amount=case.requested_amount,
            loan_purpose=case.loan_purpose,
            scheme_repo=SchemeRepository(self.db),
        )
        if not schemes:
            findings_extra_note = True
        else:
            findings_extra_note = False

        all_metrics = rev_out.metrics + cf_out.metrics + debt_out.metrics + cont_metrics
        all_assumptions = rev_out.assumptions + cf_out.assumptions + debt_out.assumptions

        # Cross-section consistency validation before publishing assessment & dossier
        from app.services.appraisal.consistency_validator import validate_case_consistency

        consistency_issues = validate_case_consistency(
            dataset=dataset,
            revenue_out=rev_out,
            metrics=all_metrics,
            domain_coverages=domain_coverages,
            target_graph_version=target_graph_version,
            expected_verification_id=verification_id,
        )

        # Build structured, auditable findings
        findings: list[CaseFinding] = []
        for ci in consistency_issues:
            findings.append(
                CaseFinding(
                    finding_id=_id("cf_cons"),
                    category="CONSISTENCY_CHECK",
                    severity="WARNING" if ci.severity == "WARNING" else "CRITICAL",
                    description=f"[{ci.severity}/{ci.code}] {ci.message}",
                    evidence_refs=[],
                    graph_version=target_graph_version,
                    assessment_status="INVESTIGATED",
                    explanation=ci.message,
                    recommended_next_action="Resolve material consistency gap before final dossier release." if ci.severity == "ERROR" else "",
                )
            )
        for af in (agent_findings or []):
            findings.append(
                CaseFinding(
                    finding_id=str(af.get("finding_id") or _id("cf")),
                    category=str(af.get("category") or "INVESTIGATION"),
                    severity=str(af.get("severity") or "INFO"),  # type: ignore[arg-type]
                    description=str(af.get("description") or ""),
                    evidence_refs=list(af.get("evidence_refs") or []),
                    graph_version=target_graph_version,
                    assessment_status="INVESTIGATED",
                    explanation=str(af.get("explanation") or ""),
                    recommended_next_action=str(af.get("recommended_next_action") or ""),
                )
            )
        if agent_interpreter is not None:
            interp_res = agent_interpreter(
                metrics_summary=[
                    {
                        "code": m.metric_code,
                        "value": str(m.value_numeric) if m.value_numeric is not None else None,
                        "status": m.calculation_status.value,
                        "limitations": m.limitations,
                    }
                    for m in all_metrics
                ],
                schemes_summary=[
                    {"code": s.scheme_code, "status": s.overall_status.value, "missing": s.missing_conditions}
                    for s in schemes
                ],
                bravest_findings=bravest_findings,
            )
            for inf in interp_res.get("findings") or []:
                findings.append(
                    CaseFinding(
                        finding_id=str(inf.get("finding_id") or _id("cf")),
                        category=str(inf.get("category") or "INTERPRETATION"),
                        severity=str(inf.get("severity") or "INFO"),  # type: ignore[arg-type]
                        description=str(inf.get("description") or ""),
                        evidence_refs=list(inf.get("evidence_refs") or []),
                        graph_version=target_graph_version,
                        assessment_status="INTERPRETED",
                        explanation=str(inf.get("explanation") or ""),
                        recommended_next_action=str(inf.get("recommended_next_action") or ""),
                    )
                )
        if findings_extra_note:
            findings.append(
                CaseFinding(
                    finding_id=_id("cf"),
                    category="SCHEME_CATALOGUE_UNAVAILABLE",
                    severity="WARNING",
                    description="No active government schemes found in PostgreSQL scheme_catalogue.",
                    graph_version=target_graph_version,
                    assessment_status="INCOMPLETE",
                    explanation="Scheme Intelligence Engine requires PostgreSQL scheme_catalogue records and does not substitute hardcoded rules.",
                    recommended_next_action="Run scheme CSV importer (app.services.appraisal.scheme_importer) to populate scheme_catalogue.",
                )
            )
        for c in bravest_conflicts:
            if str(c.get("resolution_status") or "").upper() == "OPEN":
                findings.append(
                    CaseFinding(
                        finding_id=_id("cf"),
                        category="CONTRADICTION",
                        severity="CRITICAL",
                        description=f"Open Bravest conflict ({c.get('conflict_id')}): {c.get('description')}",
                        evidence_refs=[str(c.get("conflict_id"))],
                        graph_version=target_graph_version,
                        assessment_status="CONFLICTING",
                        explanation="Unresolved cross-investigation conflict reported by Bravest.",
                        recommended_next_action="Resolve conflict via Bravest owner clarification before final sanction.",
                    )
                )
        if dataset.post_verification_unverified_node_ids:
            findings.append(
                CaseFinding(
                    finding_id=_id("cf"),
                    category="EVIDENCE_GAP",
                    severity="WARNING",
                    description="Post-verification evidence added after Bravest run remains unverified.",
                    evidence_refs=dataset.post_verification_unverified_node_ids,
                    graph_version=target_graph_version,
                    assessment_status="QUALIFIED",
                    explanation=f"Bravest verified graph '{ver_graph_version}', whereas these records appeared in '{target_graph_version}'.",
                    recommended_next_action="Trigger a new Bravest verification run on the updated graph version.",
                )
            )
        for m in all_metrics:
            if m.limitations:
                findings.append(
                    CaseFinding(
                        finding_id=_id("cf"),
                        category="CALCULATION_LIMITATION",
                        severity="INFO" if m.calculation_status == CalculationStatus.CALCULATED else "WARNING",
                        description=f"{m.metric_name}: {'; '.join(m.limitations)}",
                        calculation_refs=[m.metric_code],
                        graph_version=target_graph_version,
                        assessment_status=m.calculation_status.value,
                        explanation=f"Metric status is {m.calculation_status.value}.",
                    )
                )

        dimensions = evaluate_assessment_dimensions(
            metrics=all_metrics, domain_coverages=domain_coverages, findings=findings
        )

        next_version_num = (prior_version.version_number + 1) if prior_version else 1
        version_id = _id("ver_case")
        ver_rec = CaseAssessmentVersionRecord(
            version_id=version_id,
            case_id=case.case_id,
            business_id=case.business_id,
            version_number=next_version_num,
            assessment_stage=assessment_stage,
            graph_version=target_graph_version,
            verification_id=verification_id,
            supersedes_version_id=prior_version.version_id if prior_version else None,
            consistency_tier=rev_out.consistency_tier,
            business_profile_json=profile.model_dump(mode="json"),
            exploration_manifest_json=manifest,
            assessment_dimensions_json={k: v.model_dump(mode="json") for k, v in dimensions.items()},
            limitations_summary_json=[lim for m in all_metrics for lim in m.limitations],
            is_locked=False,
            calculated_at=datetime.now(timezone.utc),
        )
        self.db.add(ver_rec)
        self.db.flush()

        for m in all_metrics:
            m_id = _id("met")
            self.db.add(
                CaseMetricResultRecord(
                    metric_result_id=m_id,
                    version_id=version_id,
                    business_id=case.business_id,
                    metric_code=m.metric_code,
                    metric_name=m.metric_name,
                    value_numeric=m.value_numeric,
                    value_json=m.value_json,
                    unit=m.unit,
                    assessment_period=m.assessment_period,
                    calculation_status=m.calculation_status.value,
                    formula_applied=m.formula_applied,
                    limitations_json=m.limitations,
                )
            )
            self.db.flush()
            for ref in m.evidence_refs:
                self.db.add(
                    CaseMetricEvidenceRefRecord(
                        ref_id=_id("ref"),
                        metric_result_id=m_id,
                        business_id=case.business_id,
                        neo4j_node_id=ref.neo4j_node_id,
                        neo4j_relationship_id=ref.neo4j_relationship_id,
                        source_document_id=ref.source_document_id,
                        evidence_classification=ref.evidence_classification,
                        uncertainty_status=ref.uncertainty_status,
                        verification_state=ref.verification_state,
                        role_in_metric=ref.role_in_metric,
                    )
                )

        for d in domain_coverages:
            self.db.add(
                CaseDomainCoverageRecord(
                    coverage_id=_id("dom"),
                    version_id=version_id,
                    domain_name=d.domain_name,
                    completeness_status=d.completeness_status,
                    missing_facts_json=d.missing_facts,
                    provenance_breakdown_json=d.provenance_breakdown,
                )
            )

        for p in rev_out.period_coverages:
            self.db.add(
                CaseRevenuePeriodCoverageRecord(
                    period_id=_id("per"),
                    version_id=version_id,
                    year_month=p.year_month,
                    bank_statements_status=p.bank_statements_status,
                    upi_pos_status=p.upi_pos_status,
                    invoices_orders_status=p.invoices_orders_status,
                    cash_sales_status=p.cash_sales_status,
                    applicable_channels_json=p.applicable_channels,
                    month_classification=p.month_classification,
                    observed_revenue=p.observed_revenue,
                )
            )

        for a in all_assumptions:
            self.db.add(
                CaseCalculationAssumptionRecord(
                    assumption_id=_id("asm"),
                    version_id=version_id,
                    metric_code=a.metric_code,
                    assumption_key=a.assumption_key,
                    assumption_value=a.assumption_value,
                    rationale=a.rationale,
                    is_limitation=a.is_limitation,
                )
            )

        for s in stress_results:
            self.db.add(
                CaseStressScenarioRecord(
                    scenario_id=_id("str"),
                    version_id=version_id,
                    scenario_name=s.scenario_name,
                    parameters_json=s.parameters,
                    results_json=s.results,
                    status=s.status.value,
                )
            )

        for f in findings:
            self.db.add(
                CaseAssessmentFindingRecord(
                    finding_id=f.finding_id,
                    version_id=version_id,
                    category=f.category,
                    severity=f.severity,
                    description=f.description,
                    evidence_refs_json=f.evidence_refs,
                    calculation_refs_json=f.calculation_refs,
                    graph_version=f.graph_version,
                    assumptions_json=f.assumptions,
                    assessment_status=f.assessment_status,
                    explanation=f.explanation,
                    limitations_json=f.limitations,
                    recommended_next_action=f.recommended_next_action,
                )
            )

        for sc in schemes:
            self.db.add(
                CaseSchemeEvaluationRecord(
                    evaluation_id=_id("sch"),
                    version_id=version_id,
                    scheme_code=sc.scheme_code,
                    scheme_name=sc.scheme_name,
                    jurisdiction=sc.jurisdiction,
                    rule_version=sc.rule_version,
                    source_reference=sc.source_reference,
                    last_verified_date=sc.last_verified_date,
                    applicant_eligibility_status=sc.applicant_eligibility_status.value,
                    facility_eligibility_status=sc.facility_eligibility_status.value,
                    benefit_eligibility_status=sc.benefit_eligibility_status.value,
                    overall_status=sc.overall_status.value,
                    matched_conditions_json=sc.matched_conditions,
                    unmet_conditions_json=sc.unmet_conditions,
                    missing_conditions_json=sc.missing_conditions,
                    required_documents_json=sc.required_documents,
                    explanation=sc.explanation,
                )
            )

        sections, comp_summary, md_text = build_case_dossier(
            case_id=case.case_id,
            business_id=case.business_id,
            version_number=next_version_num,
            assessment_stage=assessment_stage,
            graph_version=target_graph_version,
            verification_id=verification_id,
            verification_graph_version=ver_graph_version,
            profile=profile,
            metrics=all_metrics,
            dimensions=dimensions,
            domain_coverages=domain_coverages,
            period_coverages=rev_out.period_coverages,
            stress_scenarios=stress_results,
            findings=findings,
            schemes=schemes,
            bravest_findings=bravest_findings,
            post_verification_unverified_node_ids=dataset.post_verification_unverified_node_ids,
            prior_metrics=prior_metrics_map,
        )
        self.db.add(
            CaseDossierVersionRecord(
                dossier_id=_id("cdos"),
                case_id=case.case_id,
                version_id=version_id,
                business_id=case.business_id,
                assessment_stage=assessment_stage,
                graph_version=target_graph_version,
                sections_json=sections,
                comparison_summary_json=comp_summary,
                rendered_markdown=md_text,
            )
        )

        if assessment_stage == "UPDATED" and prior_version and verification_id:
            re_id = _id("reassess")
            self.db.add(
                CaseBravestReassessmentRecord(
                    reassessment_id=re_id,
                    case_id=case.case_id,
                    prior_version_id=prior_version.version_id,
                    updated_version_id=version_id,
                    verification_id=verification_id,
                    post_verification_unverified_node_ids_json=dataset.post_verification_unverified_node_ids,
                )
            )
            self.db.flush()
            for m in all_metrics:
                prev = prior_metrics_map.get(m.metric_code) if prior_metrics_map else None
                changed = prev is None or prev.value_numeric != m.value_numeric or prev.calculation_status != m.calculation_status
                self.db.add(
                    CaseBravestReassessmentItemRecord(
                        item_id=_id("ri"),
                        reassessment_id=re_id,
                        affected_metric_code=m.metric_code,
                        recomputed=changed,
                        delta_json={
                            "prior_value": str(prev.value_numeric) if prev and prev.value_numeric is not None else None,
                            "updated_value": str(m.value_numeric) if m.value_numeric is not None else None,
                        },
                    )
                )

        # Lock version & update case pointer
        ver_rec.is_locked = True
        case.latest_version_id = version_id
        case.status = "UPDATED_COMPLETED" if assessment_stage == "UPDATED" else "INITIAL_COMPLETED"
        self.db.commit()
        return ver_rec

    def assert_version_mutable(self, version: CaseAssessmentVersionRecord) -> None:
        """Application-level immutability guard complementing PostgreSQL trigger."""
        if version.is_locked:
            raise CaseVersionImmutableError(
                f"CaseAssessmentVersion '{version.version_id}' is locked and immutable."
            )
