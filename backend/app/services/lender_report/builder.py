"""Lender-facing MSME Financial Assessment Report builder from persisted Case Agent assessments."""

from typing import Any
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.exceptions import CaseAssessmentError
from app.db.models import (
    CaseAssessmentRecord,
    CaseAssessmentVersionRecord,
    CaseDossierVersionRecord,
    CaseMetricResultRecord,
    CaseRevenuePeriodCoverageRecord,
    CaseSchemeEvaluationRecord,
    IntakePackageRecord,
)
from app.schemas.lender_report import (
    LenderChartBar,
    LenderChartDataset,
    LenderFinancialMetricRow,
    LenderKeyValueRow,
    LenderReportModel,
    LenderSchemeOpportunity,
)
from app.services.lender_report.charts import fmt_inr
from app.services.lender_report.i18n import LanguagePack, get_language_pack
from app.services.lender_report.narrative_generator import (
    LenderNarrativeContext,
    generate_lender_narratives_with_meta,
)


def _basis_label(provenance: str | None, pack: LanguagePack) -> str:
    p = str(provenance or "").upper()
    if p == "OWNER_DECLARED":
        return pack.t("basis_owner")
    if p == "THIRD_PARTY_SUPPORTED":
        return pack.t("basis_third_party")
    if p == "OBSERVED":
        return pack.t("basis_observed")
    return pack.t("basis_unknown")


def _fmt_prop_name(val: Any) -> str:
    if isinstance(val, list) and val:
        first = val[0]
        if isinstance(first, dict):
            name = str(first.get("name") or "").strip()
            return "" if name in {"", "Business Owner", "Applicant"} else name
        s = str(first).strip()
        return "" if s in {"", "Business Owner", "Applicant"} else s
    if isinstance(val, dict):
        name = str(val.get("name") or "").strip()
        return "" if name in {"", "Business Owner", "Applicant"} else name
    if isinstance(val, str) and val.strip():
        s = val.strip()
        return "" if s in {"Business Owner", "Applicant"} else s
    return ""


def _decl_fact_val(decl_attrs: dict[str, Any], *keys: str) -> Any:
    for k in keys:
        v = decl_attrs.get(k)
        if isinstance(v, dict):
            val = v.get("value")
            if val not in (None, "", []):
                return val
        elif v not in (None, "", []):
            return v
    return None


def _parse_num_or_range(val: Any) -> tuple[float | None, str | None]:
    """Return (numeric_value, display_str) handling single numbers and 'X to Y' ranges."""
    if val is None or val == "":
        return None, None
    if isinstance(val, (int, float)):
        v = float(val)
        return v, fmt_inr(v)
    import re
    cleaned = str(val).replace(",", "").strip()
    nums = re.findall(r"\d+(?:\.\d+)?", cleaned)
    if not nums:
        return None, None
    if len(nums) >= 2 and any(sep in cleaned.lower() for sep in ("to", "-", "–")):
        lo, hi = float(nums[0]), float(nums[1])
        return (lo + hi) / 2.0, f"{fmt_inr(lo)} – {fmt_inr(hi)}"
    v = float(nums[0])
    return v, fmt_inr(v)


def _fmt_metric_val(m: CaseMetricResultRecord | None, pack: LanguagePack, decimals: int = 0) -> str:
    if m is None or m.value_numeric is None:
        return pack.t("not_calculable")
    return fmt_inr(float(m.value_numeric), decimals=decimals)


def build_lender_report_model(
    db: Session,
    *,
    case_id: str,
    version_id: str | None = None,
    language: str = "en",
    llm_caller: Any = None,
    allow_narrative_fallback: bool = True,
) -> LenderReportModel:
    """Build a LenderReportModel from persisted Case Agent assessment tables without recalculating metrics."""
    pack = get_language_pack(language)

    case = db.scalar(select(CaseAssessmentRecord).where(CaseAssessmentRecord.case_id == case_id))
    if case is None:
        raise CaseAssessmentError(f"Case '{case_id}' not found.")

    target_vid = version_id or case.latest_version_id
    if not target_vid:
        raise CaseAssessmentError(f"Case '{case_id}' has no completed assessment version.")

    ver = db.scalar(
        select(CaseAssessmentVersionRecord).where(
            CaseAssessmentVersionRecord.case_id == case_id,
            CaseAssessmentVersionRecord.version_id == target_vid,
        )
    )
    if ver is None:
        raise CaseAssessmentError(f"Assessment version '{target_vid}' not found for case '{case_id}'.")

    dossier = db.scalar(
        select(CaseDossierVersionRecord).where(
            CaseDossierVersionRecord.case_id == case_id,
            CaseDossierVersionRecord.version_id == ver.version_id,
        )
    )
    metrics_list = list(
        db.scalars(
            select(CaseMetricResultRecord)
            .where(CaseMetricResultRecord.version_id == ver.version_id)
            .order_by(CaseMetricResultRecord.id)
        ).all()
    )
    mmap = {m.metric_code: m for m in metrics_list}

    periods = list(
        db.scalars(
            select(CaseRevenuePeriodCoverageRecord)
            .where(CaseRevenuePeriodCoverageRecord.version_id == ver.version_id)
            .order_by(CaseRevenuePeriodCoverageRecord.year_month)
        ).all()
    )
    schemes = list(
        db.scalars(
            select(CaseSchemeEvaluationRecord)
            .where(CaseSchemeEvaluationRecord.version_id == ver.version_id)
            .order_by(CaseSchemeEvaluationRecord.id)
        ).all()
    )
    intake_rec = db.scalar(
        select(IntakePackageRecord)
        .where(IntakePackageRecord.workflow_id == case.workflow_id)
        .order_by(desc(IntakePackageRecord.id))
    )
    intake_json: dict[str, Any] = intake_rec.payload_json if intake_rec and isinstance(intake_rec.payload_json, dict) else {}

    bp = ver.business_profile_json or {}
    prop_attr = bp.get("proprietor_details") or {}
    decl_attrs = ((intake_json.get("business_profile") or {}).get("declared_attributes") or {})

    applicant_name = _fmt_prop_name(prop_attr.get("value"))
    if not applicant_name:
        applicant_name = _fmt_prop_name(_decl_fact_val(decl_attrs, "owner_identity.full_name"))

    raw_bname = str((bp.get("business_name") or {}).get("value") or "").strip()
    if not raw_bname or raw_bname in {case.business_id, f"Business-{case.business_id}"}:
        raw_bname = str(_decl_fact_val(decl_attrs, "business_identity.trade_name", "business_identity.legal_name") or "").strip()
    bname = "" if raw_bname in {case.business_id, f"Business-{case.business_id}"} else raw_bname

    raw_btype = str((bp.get("business_type") or {}).get("value") or "").strip()
    btype = raw_btype.replace("_", " ").title() if raw_btype else ""

    raw_loc = str((bp.get("location") or {}).get("value") or "").strip()
    if not raw_loc:
        raw_loc = str(_decl_fact_val(decl_attrs, "business_location.city", "business_location.address") or "").strip()
    loc = raw_loc

    regs = (bp.get("registrations") or {}).get("value") or {}
    reg_str = ", ".join(f"{k.replace('_', ' ').title()}: {v}" for k, v in regs.items()) if isinstance(regs, dict) and regs else ""
    hh_val = ((bp.get("household_requirements_summary") or {}).get("value") or {}).get("essential_monthly_inr")
    products_val = str(
        (bp.get("products_services") or {}).get("value")
        or _decl_fact_val(decl_attrs, "products_services.primary_offerings", "products_services.items_sold")
        or ""
    ).strip()
    cust_val = (bp.get("customers_summary") or {}).get("value") or {}
    supp_val = (bp.get("suppliers_summary") or {}).get("value") or {}
    liab_bp = (bp.get("liabilities_summary") or {}).get("value") or {}
    related_parties = liab_bp.get("related_parties") or []
    inv_bp = (bp.get("inventory_assets_summary") or {}).get("value") or {}
    years_in_op = _decl_fact_val(decl_attrs, "business_history.years_in_operation")
    decl_monthly_rev, decl_monthly_rev_str = _parse_num_or_range(
        _decl_fact_val(decl_attrs, "revenue.estimated_monthly_revenue", "revenue.monthly_revenue")
    )
    decl_monthly_exp, decl_monthly_exp_str = _parse_num_or_range(
        _decl_fact_val(decl_attrs, "expenses.estimated_monthly_expenses", "expenses.monthly_expenses")
    )

    # Extract order and supplier summaries from persisted intake package (descriptive only)
    fin_recs = intake_json.get("financial_records") or []
    entities = intake_json.get("entities") or []
    supplier_names = [str(e.get("name")) for e in entities if "supplier" in str(e.get("role") or "").lower() and e.get("name")]
    orders = [r for r in fin_recs if r.get("record_type") == "order"]
    decl_attrs = ((intake_json.get("business_profile") or {}).get("declared_attributes") or {})
    bookkeeping = (decl_attrs.get("applicant_declarations") or {}).get("bookkeeping_method")

    cont_m = mmap.get("BUSINESS_CONTINUITY")
    cont_months = int(cont_m.value_numeric) if (cont_m and cont_m.value_numeric is not None) else len(periods)
    span_txt = (
        f"{pack.format_month(periods[0].year_month)} – {pack.format_month(periods[-1].year_month)}"
        if periods
        else f"{cont_months} {pack.t('months_word')}"
    )

    cash_m = mmap.get("CASH_OPERATING_INFLOWS")
    acc_m = mmap.get("ACCRUAL_OPERATING_REVENUE")
    uncl_m = mmap.get("UNCLASSIFIED_CREDITS")
    cogs_m = mmap.get("ACCRUAL_COGS")
    gp_m = mmap.get("GROSS_PROFIT")
    ocs_m = mmap.get("OPERATING_CASH_SURPLUS")
    oacads_m = mmap.get("OACADS")
    debt_m = mmap.get("EXISTING_MONTHLY_DEBT_SERVICE")
    emi_m = mmap.get("PROPOSED_EMI")

    cash_det = (cash_m.value_json or {}) if cash_m else {}
    acc_det = (acc_m.value_json or {}) if acc_m else {}
    cogs_det = (cogs_m.value_json or {}) if cogs_m else {}
    gp_det = (gp_m.value_json or {}) if gp_m else {}
    ocs_det = (ocs_m.value_json or {}) if ocs_m else {}
    oacads_det = (oacads_m.value_json or {}) if oacads_m else {}
    debt_det = (debt_m.value_json or {}) if debt_m else {}

    req_amt = float(case.requested_amount)
    emi_val = float(emi_m.value_numeric) if (emi_m and emi_m.value_numeric is not None) else 0.0
    existing_debt_val = float(debt_m.value_numeric) if (debt_m and debt_m.value_numeric is not None) else 0.0
    total_ind_debt = emi_val + existing_debt_val

    loan_req_rows: list[LenderKeyValueRow] = []
    if req_amt > 0:
        loan_req_rows.append(
            LenderKeyValueRow(
                label=pack.t("lbl_req_facility"),
                value=pack.t(
                    "val_req_facility",
                    amount=fmt_inr(req_amt),
                    months=case.requested_tenure_months,
                    rate=case.proposed_interest_rate_pct,
                ),
            )
        )
    if case.loan_purpose and case.loan_purpose.strip():
        loan_req_rows.append(LenderKeyValueRow(label=pack.t("lbl_purpose"), value=case.loan_purpose.strip()))
    if reg_str:
        loan_req_rows.append(LenderKeyValueRow(label=pack.t("lbl_biz_reg"), value=reg_str))
    if cont_months > 0 or periods:
        loan_req_rows.append(LenderKeyValueRow(label=pack.t("lbl_period"), value=pack.t("val_period", span=span_txt, months=cont_months)))

    # Orders summary (generic status check)
    orders_total = sum(float(o.get("amount") or 0) for o in orders)
    pending_orders_val = float(cash_det.get("pending_orders_not_counted_as_revenue") or 0)
    in_progress_orders = [
        o for o in orders
        if any(
            tok in str((o.get("raw_fields") or {}).get("status") or "").lower()
            for tok in ("in progress", "in_progress", "pending", "open")
        )
        or "in progress" in str(o.get("description") or "").lower()
        or "pending" in str(o.get("description") or "").lower()
    ]
    fulfilled_orders = [o for o in orders if o not in in_progress_orders]
    fulfilled_total = sum(float(o.get("amount") or 0) for o in fulfilled_orders)
    in_prog_total = sum(float(o.get("amount") or 0) for o in in_progress_orders)

    # Section 1: Applicant Profile (only include fields with actual usable values)
    applicant_rows: list[LenderKeyValueRow] = []
    if applicant_name:
        applicant_rows.append(
            LenderKeyValueRow(
                label=pack.t("lbl_full_name"),
                value=applicant_name,
                basis_or_note=_basis_label(prop_attr.get("provenance") or "OWNER_DECLARED", pack),
            )
        )
    if loc:
        applicant_rows.append(
            LenderKeyValueRow(
                label=pack.t("lbl_loc"),
                value=loc,
                basis_or_note=_basis_label((bp.get("location") or {}).get("provenance") or "OWNER_DECLARED", pack),
            )
        )
    if related_parties:
        rp_desc = "; ".join(
            f"{r.get('name')} ({str(r.get('role') or 'related party').replace('_', ' ')})"
            for r in related_parties
        )
        applicant_rows.append(
            LenderKeyValueRow(label=pack.t("lbl_rp_context"), value=rp_desc, basis_or_note=pack.t("note_rp_context"))
        )
    if hh_val:
        applicant_rows.append(
            LenderKeyValueRow(
                label=pack.t("lbl_hh_req"),
                value=f"{fmt_inr(float(hh_val))} {pack.t('per_month')}",
                basis_or_note=pack.t("basis_owner"),
            )
        )

    # Section 2: Business Profile (only include fields with actual usable values)
    business_rows: list[LenderKeyValueRow] = []
    if bname:
        business_rows.append(
            LenderKeyValueRow(
                label=pack.t("lbl_biz_name"),
                value=bname,
                basis_or_note=_basis_label((bp.get("business_name") or {}).get("provenance") or "OWNER_DECLARED", pack),
            )
        )
    if btype:
        business_rows.append(LenderKeyValueRow(label=pack.t("lbl_biz_act"), value=btype, basis_or_note=pack.t("basis_owner")))
    if loc:
        business_rows.append(LenderKeyValueRow(label=pack.t("lbl_biz_loc"), value=loc, basis_or_note=pack.t("basis_owner")))
    if cont_months > 0:
        business_rows.append(
            LenderKeyValueRow(
                label=pack.t("lbl_est_hist"),
                value=f"{cont_months} {pack.t('months_word')} of banking activity reviewed",
                basis_or_note=span_txt,
            )
        )
    elif years_in_op:
        business_rows.append(LenderKeyValueRow(label=pack.t("lbl_est_hist"), value=str(years_in_op), basis_or_note=pack.t("basis_owner")))
    if reg_str:
        business_rows.append(LenderKeyValueRow(label=pack.t("lbl_regs"), value=reg_str, basis_or_note=pack.t("note_regs")))
    if products_val:
        business_rows.append(LenderKeyValueRow(label=pack.t("lbl_products"), value=products_val, basis_or_note=pack.t("basis_owner")))
    if bookkeeping:
        business_rows.append(LenderKeyValueRow(label=pack.t("lbl_bookkeeping"), value=str(bookkeeping), basis_or_note=pack.t("basis_owner")))

    # Section 3: Business Operations (only include rows with observed/declared data)
    supp_colon = f": {', '.join(supplier_names)}" if supplier_names else ""
    ops_rows: list[LenderKeyValueRow] = []
    if cont_months > 0:
        ops_rows.append(LenderKeyValueRow(label=pack.t("lbl_op_cont"), value=pack.t("val_op_cont", months=cont_months, span=span_txt)))
    inv_cnt = int(cust_val.get("sales_invoices_count") or 0)
    if inv_cnt > 0:
        ops_rows.append(
            LenderKeyValueRow(
                label=pack.t("lbl_cust_rel"),
                value=pack.t(
                    "val_cust_rel",
                    inv_count=inv_cnt,
                    cp_count=cust_val.get("unattributed_invoice_counterparty_names_count", 0),
                ),
            )
        )
    supp_cnt = int(supp_val.get("observed_suppliers") or len(supplier_names))
    if supp_cnt > 0:
        ops_rows.append(
            LenderKeyValueRow(
                label=pack.t("lbl_supp_rel"),
                value=pack.t("val_supp_rel", supp_count=supp_cnt, supp_names=supp_colon),
            )
        )
    if orders:
        ops_rows.append(
            LenderKeyValueRow(
                label=pack.t("lbl_orders_ful"),
                value=pack.t(
                    "val_orders_ful",
                    count=len(orders),
                    total=fmt_inr(orders_total),
                    fulfilled=fmt_inr(fulfilled_total),
                    in_prog=fmt_inr(in_prog_total),
                ),
            )
        )

    orders_chart = None
    if orders:
        obars = [
            LenderChartBar(
                label=f"{o.get('record_id')} ({pack.t('ord_in_progress') if o in in_progress_orders else pack.t('ord_fulfilled')})",
                value=float(o.get("amount") or 0),
                color="#2B6CB0" if o in in_progress_orders else "#1B4332",
            )
            for o in orders
        ]
        orders_chart = LenderChartDataset(
            chart_id="orders_pipeline",
            chart_type="bar",
            title=pack.t("ch_orders_title"),
            subtitle=pack.t("ch_orders_sub", fulfilled=fmt_inr(fulfilled_total), in_prog=fmt_inr(in_prog_total)),
            reporting_period=span_txt,
            bars=obars,
            interpretation=pack.t("ch_orders_interp", pct=round((fulfilled_total / orders_total) * 100, 1) if orders_total else 0),
        )

    # Section 4: Revenue Assessment
    monthly_vals = [float(p.observed_revenue) for p in periods]
    monthly_labels = [pack.format_month(p.year_month) for p in periods]
    avg_monthly = (sum(monthly_vals) / len(monthly_vals)) if monthly_vals else 0.0
    max_idx = monthly_vals.index(max(monthly_vals)) if monthly_vals else 0
    min_idx = monthly_vals.index(min(monthly_vals)) if monthly_vals else 0

    monthly_sales_chart = None
    if periods and any(v > 0 for v in monthly_vals):
        monthly_sales_chart = LenderChartDataset(
            chart_id="monthly_recorded_sales",
            chart_type="line",
            title=pack.t("ch_sales_title", span=span_txt),
            subtitle=pack.t("ch_sales_sub"),
            reporting_period=span_txt,
            labels=monthly_labels,
            values=monthly_vals,
            interpretation=pack.t(
                "ch_sales_interp",
                avg=fmt_inr(avg_monthly, 2),
                count=len(periods),
                max_m=monthly_labels[max_idx],
                max_v=fmt_inr(monthly_vals[max_idx]),
                min_m=monthly_labels[min_idx],
                min_v=fmt_inr(monthly_vals[min_idx]),
            ),
        )

    # Section 4: Revenue Assessment (only include available/calculable rows)
    rev_comp_bars: list[LenderChartBar] = []
    if acc_m and acc_m.value_numeric is not None:
        rev_comp_bars.append(LenderChartBar(label=pack.t("bar_inv_sales"), value=float(acc_m.value_numeric), color="#1B4332"))
    if cash_m and cash_m.value_numeric is not None:
        rev_comp_bars.append(LenderChartBar(label=pack.t("bar_cash_in"), value=float(cash_m.value_numeric), color="#2D6A4F"))
    if uncl_m and uncl_m.value_numeric is not None and float(uncl_m.value_numeric) > 0:
        rev_comp_bars.append(LenderChartBar(label=pack.t("bar_other_cr"), value=float(uncl_m.value_numeric), color="#4A5568"))
    if in_prog_total > 0 or pending_orders_val > 0:
        rev_comp_bars.append(LenderChartBar(label=pack.t("bar_in_prog"), value=in_prog_total or pending_orders_val, color="#2B6CB0"))

    revenue_comp_chart = (
        LenderChartDataset(
            chart_id="revenue_composition",
            chart_type="bar",
            title=pack.t("ch_revcomp_title", span=span_txt),
            subtitle=pack.t("ch_revcomp_sub"),
            reporting_period=span_txt,
            bars=rev_comp_bars,
            interpretation=pack.t("ch_revcomp_interp"),
        )
        if rev_comp_bars
        else None
    )

    revenue_rows: list[LenderFinancialMetricRow] = []
    if acc_m and acc_m.value_numeric is not None:
        revenue_rows.append(
            LenderFinancialMetricRow(
                name=pack.t("row_acc_rev"),
                amount_display=_fmt_metric_val(acc_m, pack),
                basis_and_notes=pack.t("note_acc_rev", excluded=fmt_inr(float(acc_det.get("excluded_purchase_bills_total") or 0))),
            )
        )
    if cash_m and cash_m.value_numeric is not None:
        revenue_rows.append(
            LenderFinancialMetricRow(
                name=pack.t("row_cash_in"),
                amount_display=_fmt_metric_val(cash_m, pack),
                basis_and_notes=pack.t("note_cash_in", count=len(periods), avg=fmt_inr(avg_monthly, 2)),
            )
        )
    if decl_monthly_rev is not None and decl_monthly_rev > 0 and decl_monthly_rev_str:
        revenue_rows.append(
            LenderFinancialMetricRow(
                name="Estimated Monthly Revenue (Owner-Declared)",
                amount_display=f"{decl_monthly_rev_str} {pack.t('per_month')}",
                basis_and_notes=pack.t("basis_owner"),
            )
        )
    if uncl_m and uncl_m.value_numeric is not None and float(uncl_m.value_numeric) > 0:
        revenue_rows.append(
            LenderFinancialMetricRow(
                name=pack.t("row_uncl_cr"),
                amount_display=_fmt_metric_val(uncl_m, pack),
                basis_and_notes=pack.t("note_uncl_cr"),
            )
        )
    if (in_prog_total or pending_orders_val) > 0:
        revenue_rows.append(
            LenderFinancialMetricRow(
                name=pack.t("row_pend_ord"),
                amount_display=fmt_inr(in_prog_total or pending_orders_val),
                basis_and_notes=pack.t("note_pend_ord"),
            )
        )

    # Section 5: Expense and Profitability (only include available/calculable rows)
    profitability_rows: list[LenderFinancialMetricRow] = []
    if acc_m and acc_m.value_numeric is not None:
        profitability_rows.append(
            LenderFinancialMetricRow(name=pack.t("row_acc_rev"), amount_display=_fmt_metric_val(acc_m, pack), basis_and_notes=pack.t("note_acc_rev_sum"))
        )
    if cogs_det.get("opening_inventory") is not None:
        profitability_rows.append(
            LenderFinancialMetricRow(name=pack.t("row_open_inv"), amount_display=fmt_inr(float(cogs_det["opening_inventory"])), basis_and_notes=pack.t("basis_owner"))
        )
    if cogs_det.get("purchases") is not None:
        profitability_rows.append(
            LenderFinancialMetricRow(name=pack.t("row_pur"), amount_display=fmt_inr(float(cogs_det["purchases"])), basis_and_notes=pack.t("note_pur_sum"))
        )
    if cogs_det.get("closing_inventory") is not None:
        profitability_rows.append(
            LenderFinancialMetricRow(name=pack.t("row_close_inv"), amount_display=fmt_inr(float(cogs_det["closing_inventory"])), basis_and_notes=pack.t("basis_owner"))
        )
    if cogs_m and cogs_m.value_numeric is not None:
        profitability_rows.append(
            LenderFinancialMetricRow(name=pack.t("row_cogs"), amount_display=_fmt_metric_val(cogs_m, pack), basis_and_notes=pack.t("note_cogs_formula"))
        )
    if gp_m and gp_m.value_numeric is not None:
        margin_txt = f" ({gp_det['gross_margin_pct']}%)" if gp_det.get("gross_margin_pct") is not None else ""
        profitability_rows.append(
            LenderFinancialMetricRow(
                name=pack.t("row_gp"),
                amount_display=f"{_fmt_metric_val(gp_m, pack)}{margin_txt}",
                basis_and_notes=pack.t("note_gp_formula"),
            )
        )
    cash_out_total = float(ocs_det.get("cash_cogs") or 0) + float(ocs_det.get("cash_general_opex") or 0)
    if cash_out_total > 0:
        profitability_rows.append(
            LenderFinancialMetricRow(
                name=pack.t("row_cash_out"),
                amount_display=fmt_inr(cash_out_total),
                basis_and_notes=pack.t(
                    "note_cash_out",
                    cogs=fmt_inr(float(ocs_det.get("cash_cogs") or 0)),
                    opex=fmt_inr(float(ocs_det.get("cash_general_opex") or 0)),
                ),
            )
        )
    if decl_monthly_exp is not None and decl_monthly_exp > 0 and decl_monthly_exp_str:
        profitability_rows.append(
            LenderFinancialMetricRow(
                name="Estimated Monthly Operating Expenses (Owner-Declared)",
                amount_display=f"{decl_monthly_exp_str} {pack.t('per_month')}",
                basis_and_notes=pack.t("basis_owner"),
            )
        )
    has_prof_data = (acc_m is not None and acc_m.value_numeric is not None) or (cogs_m is not None and cogs_m.value_numeric is not None)
    profitability_chart = (
        LenderChartDataset(
            chart_id="profitability_summary",
            chart_type="bar",
            title=pack.t("ch_prof_title", span=span_txt),
            subtitle=pack.t("ch_prof_sub"),
            reporting_period=span_txt,
            bars=[
                LenderChartBar(label=pack.t("bar_acc_sales"), value=float(acc_m.value_numeric or 0) if acc_m else 0.0, color="#1B4332"),
                LenderChartBar(label=pack.t("bar_acc_cogs"), value=float(cogs_m.value_numeric or 0) if cogs_m else 0.0, color="#2B6CB0"),
                LenderChartBar(label=pack.t("bar_gp"), value=float(gp_m.value_numeric or 0) if gp_m else 0.0, color="#9B2C2C" if (gp_m and (gp_m.value_numeric or 0) < 0) else "#1B4332"),
            ],
            interpretation=pack.t("ch_prof_interp"),
        )
        if has_prof_data
        else None
    )

    # Section 6: Cash Flow & Repayment Capacity (only include available/calculable rows)
    cashflow_rows: list[LenderFinancialMetricRow] = []
    if cash_m and cash_m.value_numeric is not None:
        cashflow_rows.append(
            LenderFinancialMetricRow(name=pack.t("row_cash_in"), amount_display=_fmt_metric_val(cash_m, pack), basis_and_notes=pack.t("note_cash_in", count=len(periods), avg=fmt_inr(avg_monthly, 2)))
        )
    if ocs_m and ocs_m.value_numeric is not None:
        cashflow_rows.append(
            LenderFinancialMetricRow(name=pack.t("row_ocs"), amount_display=_fmt_metric_val(ocs_m, pack), basis_and_notes=pack.t("note_ocs"))
        )
    if oacads_det.get("essential_household_monthly"):
        cashflow_rows.append(
            LenderFinancialMetricRow(
                name=pack.t("lbl_hh_req"),
                amount_display=f"{fmt_inr(float(oacads_det['essential_household_monthly']))} {pack.t('per_month')}",
                basis_and_notes=pack.t("basis_owner"),
            )
        )
    if oacads_m and oacads_m.value_numeric is not None:
        cashflow_rows.append(
            LenderFinancialMetricRow(name=pack.t("row_oacads"), amount_display=_fmt_metric_val(oacads_m, pack), basis_and_notes=pack.t("note_oacads"))
        )
    if debt_m and debt_m.value_numeric is not None:
        cashflow_rows.append(
            LenderFinancialMetricRow(name=pack.t("row_ex_debt"), amount_display=f"{_fmt_metric_val(debt_m, pack)} {pack.t('per_month')}", basis_and_notes=pack.t("note_ex_debt"))
        )
    if req_amt > 0 and emi_val > 0:
        cashflow_rows.append(
            LenderFinancialMetricRow(name=pack.t("row_prop_emi"), amount_display=f"{fmt_inr(emi_val, 2)} {pack.t('per_month')}", basis_and_notes=pack.t("note_prop_emi", amt=fmt_inr(req_amt), tenure=case.requested_tenure_months, rate=case.proposed_interest_rate_pct))
        )
    dscr_m = mmap.get("CASH_DSCR")
    if dscr_m and dscr_m.value_numeric is not None:
        cashflow_rows.append(
            LenderFinancialMetricRow(name=pack.t("row_dscr"), amount_display=_fmt_metric_val(dscr_m, pack, decimals=2), basis_and_notes=pack.t("note_dscr"))
        )

    obligations_bars: list[LenderChartBar] = []
    if debt_m and debt_m.value_numeric is not None:
        obligations_bars.append(LenderChartBar(label=pack.t("bar_ex_debt"), value=existing_debt_val, color="#4A5568", display_text=fmt_inr(existing_debt_val)))
    if req_amt > 0 and emi_val > 0:
        obligations_bars.append(LenderChartBar(label=pack.t("bar_prop_emi"), value=emi_val, color="#2B6CB0", display_text=fmt_inr(emi_val, 2)))
    if obligations_bars and total_ind_debt > 0:
        obligations_bars.append(LenderChartBar(label=pack.t("bar_tot_ind"), value=total_ind_debt, color="#1E3A5F", display_text=fmt_inr(total_ind_debt, 2)))

    obligations_chart = (
        LenderChartDataset(
            chart_id="obligations_vs_emi",
            chart_type="bar",
            title=pack.t("ch_ob_title"),
            subtitle=pack.t("ch_ob_sub"),
            reporting_period=pack.t("ch_ob_period"),
            decimals=2,
            bars=obligations_bars,
            interpretation=pack.t("ch_ob_interp", total=fmt_inr(total_ind_debt, 2)),
        )
        if obligations_bars
        else None
    )

    # Section 7: Assets & Liabilities (only include actual inventory/obligations; never placeholder rows)
    assets_liab_rows: list[dict[str, str]] = []
    if inv_bp.get("opening_inventory") is not None and inv_bp.get("closing_inventory") is not None:
        assets_liab_rows.append({
            "category": pack.t("cat_assets"),
            "item": pack.t("item_inv"),
            "amount_schedule": pack.t("val_inv", open_inv=fmt_inr(float(inv_bp["opening_inventory"])), close_inv=fmt_inr(float(inv_bp["closing_inventory"]))),
            "basis": pack.t("note_inv"),
        })
    for ob in debt_det.get("declared_monthly_obligations") or []:
        assets_liab_rows.append({
            "category": pack.t("cat_formal_loan"),
            "item": f"{ob.get('lender')} ({ob.get('type')})",
            "amount_schedule": pack.t("val_formal_loan", out=fmt_inr(float(ob.get("outstanding_claimed_inr") or 0)), inst=fmt_inr(float(ob.get("monthly_installment_inr") or 0))),
            "basis": pack.t("note_formal_loan"),
        })
    for unk in debt_det.get("outstanding_liabilities_unknown_schedule") or []:
        assets_liab_rows.append({
            "category": pack.t("cat_rp_loan"),
            "item": f"{unk.get('lender')} ({unk.get('type')})",
            "amount_schedule": pack.t("val_rp_loan", out=fmt_inr(float(unk.get("outstanding_claimed_inr") or 0)), freq=unk.get("frequency") or ""),
            "basis": pack.t("note_rp_loan"),
        })

    # Section 8: Schemes
    scheme_rows = []
    for sc in schemes:
        fit = pack.t("fit_eligible") if sc.overall_status == "ELIGIBLE" else (pack.t("fit_not_eligible") if sc.overall_status == "NOT_ELIGIBLE" else pack.t("fit_more_info"))
        matched = pack.translate_scheme_conditions(sc.matched_conditions_json or [])
        missing = pack.translate_scheme_conditions(sc.missing_conditions_json or [])
        if sc.unmet_conditions_json:
            missing = pack.t("scheme_not_met") + pack.translate_scheme_conditions(sc.unmet_conditions_json) + (f" | {missing}" if missing != pack.t("scheme_confirm_at_sanction") else "")
        scheme_rows.append(
            LenderSchemeOpportunity(
                scheme_name=sc.scheme_name,
                jurisdiction=sc.jurisdiction,
                indicative_fit=fit,
                conditions_met=matched,
                conditions_needing_info=missing,
            )
        )

    # Build language-aware, business-agnostic narratives from persisted context
    missing_recs: list[str] = []
    if any(p.upi_pos_status == "MISSING" or p.cash_sales_status == "MISSING" for p in periods):
        missing_recs.append("cash_upi")
    if debt_det.get("declared_monthly_obligations"):
        missing_recs.append("debt_schedule")
    if oacads_m is None or oacads_m.value_numeric is None:
        missing_recs.append("tax_maint")
    if uncl_m and (uncl_m.value_numeric or 0) > 0:
        missing_recs.append("unlinked_credits")

    narrative_ctx = LenderNarrativeContext(
        applicant_name=applicant_name,
        business_name=bname,
        business_category=btype.lower(),
        location=loc,
        products_services=products_val,
        registrations=reg_str,
        bookkeeping_method=str(bookkeeping or pack.t("val_bookkeeping_default")),
        operating_months=cont_months,
        period_span=span_txt,
        requested_amount_display=fmt_inr(req_amt),
        requested_tenure_months=case.requested_tenure_months,
        proposed_interest_rate_pct=float(case.proposed_interest_rate_pct),
        loan_purpose=case.loan_purpose,
        suppliers_count=int(supp_val.get("observed_suppliers", len(supplier_names))),
        supplier_names=supplier_names,
        sales_invoices_count=int(cust_val.get("sales_invoices_count", 0)),
        customer_names_count=int(cust_val.get("unattributed_invoice_counterparty_names_count", 0)),
        orders_count=len(orders),
        orders_total_display=fmt_inr(orders_total) if orders else "",
        fulfilled_orders_display=fmt_inr(fulfilled_total) if orders else "",
        in_progress_orders_display=fmt_inr(in_prog_total) if orders else "",
        fulfilled_orders_pct=round((fulfilled_total / orders_total) * 100, 1) if orders_total else 0.0,
        related_parties=[f"{r.get('name')} ({str(r.get('role') or 'related party').replace('_', ' ')})" for r in related_parties],
        household_monthly_display=fmt_inr(float(hh_val)) if hh_val else "",
        opening_inventory_display=fmt_inr(float(inv_bp["opening_inventory"])) if inv_bp.get("opening_inventory") is not None else "",
        closing_inventory_display=fmt_inr(float(inv_bp["closing_inventory"])) if inv_bp.get("closing_inventory") is not None else "",
        accrual_revenue_display=_fmt_metric_val(acc_m, pack),
        excluded_purchase_bills_display=fmt_inr(float(acc_det.get("excluded_purchase_bills_total") or 0)),
        cash_inflows_display=_fmt_metric_val(cash_m, pack),
        avg_monthly_inflow_display=fmt_inr(avg_monthly, 2),
        observed_months_count=len(periods),
        highest_month_label=monthly_labels[max_idx] if periods else "",
        highest_month_display=fmt_inr(monthly_vals[max_idx]) if periods else "",
        lowest_month_label=monthly_labels[min_idx] if periods else "",
        lowest_month_display=fmt_inr(monthly_vals[min_idx]) if periods else "",
        unattributed_credits_display=_fmt_metric_val(uncl_m, pack),
        cogs_display=_fmt_metric_val(cogs_m, pack),
        gross_profit_display=_fmt_metric_val(gp_m, pack),
        gross_profit_numeric=float(gp_m.value_numeric) if (gp_m and gp_m.value_numeric is not None) else None,
        gross_margin_pct=str(gp_det.get("gross_margin_pct", "N/A")),
        cash_outflows_display=fmt_inr(float(ocs_det.get("cash_cogs") or 0) + float(ocs_det.get("cash_general_opex") or 0)),
        cash_cogs_display=fmt_inr(float(ocs_det.get("cash_cogs") or 0)),
        cash_opex_display=fmt_inr(float(ocs_det.get("cash_general_opex") or 0)),
        existing_monthly_debt_display=_fmt_metric_val(debt_m, pack),
        existing_debt_instruments=[f"{ob.get('lender')} ({ob.get('type')})" for ob in (debt_det.get("declared_monthly_obligations") or [])],
        related_party_borrowings=[f"{unk.get('lender')} ({unk.get('type')})" for unk in (debt_det.get("outstanding_liabilities_unknown_schedule") or [])],
        proposed_emi_display=fmt_inr(emi_val, 2),
        total_indicative_obligations_display=fmt_inr(total_ind_debt, 2),
        ocs_status=ocs_m.calculation_status if ocs_m else "NOT_AVAILABLE",
        oacads_status=oacads_m.calculation_status if oacads_m else "NOT_AVAILABLE",
        dscr_status=(mmap.get("CASH_DSCR").calculation_status if mmap.get("CASH_DSCR") else "NOT_AVAILABLE"),
        missing_records=missing_recs,
        scheme_summaries=[f"{s.scheme_name} ({s.indicative_fit})" for s in scheme_rows],
    )
    narrative_res = generate_lender_narratives_with_meta(
        narrative_ctx,
        language=pack.code,
        llm_caller=llm_caller,
        allow_fallback=allow_narrative_fallback,
    )
    narratives = narrative_res.output
    untranslated_source_fields: list[str] = []
    def _find_row(rows: list[LenderKeyValueRow], label_key: str) -> LenderKeyValueRow | None:
        target_lbl = pack.t(label_key)
        return next((r for r in rows if r.label == target_lbl), None)

    if pack.code != "en":
        purpose_row = _find_row(loan_req_rows, "lbl_purpose")
        if purpose_row is not None:
            if narratives.localized_loan_purpose.strip():
                purpose_row.value = narratives.localized_loan_purpose.strip()
            else:
                purpose_row.value = pack.t("src_text_marker", text=purpose_row.value)
                untranslated_source_fields.append("loan_purpose")

        act_row = _find_row(business_rows, "lbl_biz_act")
        if act_row is not None:
            if narratives.localized_business_activity.strip():
                act_row.value = narratives.localized_business_activity.strip()
            else:
                act_row.value = pack.t("src_text_marker", text=act_row.value)
                untranslated_source_fields.append("business_activity")

        prod_row = _find_row(business_rows, "lbl_products")
        if prod_row is not None:
            if narratives.localized_products_services.strip():
                prod_row.value = narratives.localized_products_services.strip()
            else:
                prod_row.value = pack.t("src_text_marker", text=prod_row.value)
                untranslated_source_fields.append("products_services")

        bk_row = _find_row(business_rows, "lbl_bookkeeping")
        if bk_row is not None:
            if narratives.localized_bookkeeping_method.strip():
                bk_row.value = narratives.localized_bookkeeping_method.strip()
            elif bookkeeping:
                bk_row.value = pack.t("src_text_marker", text=bk_row.value)
                untranslated_source_fields.append("bookkeeping_method")

        role_map = {
            p.source.strip().lower(): p.translated.strip()
            for p in narratives.localized_related_party_roles
            if p.source.strip() and p.translated.strip()
        }
        rp_row = _find_row(applicant_rows, "lbl_rp_context")
        if related_parties and rp_row is not None:
            formatted_rps: list[str] = []
            for r in related_parties:
                raw_role = str(r.get("role") or "related party").replace("_", " ").strip()
                loc_role = role_map.get(raw_role.lower())
                if loc_role:
                    formatted_rps.append(f"{r.get('name')} ({loc_role})")
                else:
                    formatted_rps.append(f"{r.get('name')} ({pack.t('src_text_marker', text=raw_role)})")
                    untranslated_source_fields.append("related_party_role")
            rp_row.value = "; ".join(formatted_rps)

        debt_map = {
            p.source.strip().lower(): p.translated.strip()
            for p in narratives.localized_debt_types
            if p.source.strip() and p.translated.strip()
        }
        all_obs = [
            *(debt_det.get("declared_monthly_obligations") or []),
            *(debt_det.get("outstanding_liabilities_unknown_schedule") or []),
        ]
        inv_offset = 1 if (inv_bp.get("opening_inventory") is not None and inv_bp.get("closing_inventory") is not None) else 0
        for idx, ob in enumerate(all_obs):
            row_idx = inv_offset + idx
            if row_idx < len(assets_liab_rows):
                raw_type = str(ob.get("type") or "").strip()
                loc_type = debt_map.get(raw_type.lower())
                if loc_type:
                    assets_liab_rows[row_idx]["item"] = f"{ob.get('lender')} ({loc_type})"
                elif raw_type:
                    assets_liab_rows[row_idx]["item"] = f"{ob.get('lender')} ({pack.t('src_text_marker', text=raw_type)})"
                    untranslated_source_fields.append("debt_type")

    if orders_chart and narratives.orders_chart_interpretation:
        orders_chart.interpretation = narratives.orders_chart_interpretation
    if monthly_sales_chart and narratives.monthly_sales_chart_interpretation:
        monthly_sales_chart.interpretation = narratives.monthly_sales_chart_interpretation
    if revenue_comp_chart and narratives.revenue_comp_chart_interpretation:
        revenue_comp_chart.interpretation = narratives.revenue_comp_chart_interpretation
    if narratives.profitability_chart_interpretation and profitability_chart is not None:
        profitability_chart.interpretation = narratives.profitability_chart_interpretation
    if obligations_chart and narratives.obligations_chart_interpretation:
        obligations_chart.interpretation = narratives.obligations_chart_interpretation

    # Build dynamic Information Pending items from genuinely missing relevant data
    pending_items: list[str] = []
    if not applicant_name:
        pending_items.append("applicant identity details")
    if not regs:
        pending_items.append("business registration details")
    if acc_m is None or acc_m.value_numeric is None:
        pending_items.append("invoice-backed accrual revenue records")
    if cash_m is None or cash_m.value_numeric is None:
        pending_items.append("bank-derived cash inflow records")
    if inv_bp.get("opening_inventory") is None and inv_bp.get("closing_inventory") is None:
        pending_items.append("opening and closing inventory figures")
    if oacads_m is None or oacads_m.value_numeric is None:
        pending_items.append("tax and essential maintenance records")
    if debt_m is None or debt_m.value_numeric is None:
        pending_items.append("existing debt service obligations")

    pending_paragraph = (
        f"Certain information relevant to the assessment of the enterprise remains pending, "
        f"including {', '.join(pending_items)}. "
        "These details may be incorporated into the assessment upon receipt and validation "
        "of the corresponding information and supporting documentation."
        if pending_items
        else ""
    )

    return LenderReportModel(
        case_id=case.case_id,
        version_id=ver.version_id,
        version_number=ver.version_number,
        assessment_stage=ver.assessment_stage,
        applicant_name=applicant_name,
        business_name=bname,
        location=loc,
        loan_request_summary=loan_req_rows,
        executive_summary_points=narratives.executive_summary_points,
        applicant_profile_note=narratives.applicant_profile_note,
        applicant_profile_rows=applicant_rows,
        business_profile_note=narratives.business_profile_note,
        business_profile_rows=business_rows,
        operations_narrative=narratives.operations_narrative,
        operations_rows=ops_rows,
        orders_chart=orders_chart,
        revenue_narrative=narratives.revenue_narrative,
        revenue_rows=revenue_rows,
        monthly_sales_chart=monthly_sales_chart,
        revenue_composition_chart=revenue_comp_chart,
        profitability_note=narratives.profitability_narrative or pack.t("prof_note"),
        profitability_rows=profitability_rows,
        profitability_chart=profitability_chart,
        cashflow_narrative=narratives.cashflow_narrative,
        cashflow_rows=cashflow_rows,
        obligations_chart=obligations_chart,
        assets_liabilities_scheme_narrative=narratives.assets_liabilities_scheme_narrative,
        assets_liabilities_rows=assets_liab_rows,
        scheme_intro=pack.t("scheme_intro", btype=btype.lower(), location=loc, amt=fmt_inr(req_amt)) if scheme_rows else "",
        scheme_rows=scheme_rows,
        overall_business_summary=narratives.overall_business_summary,
        overall_financial_position=narratives.overall_financial_position,
        recommended_additional_info="",
        pending_information_items=pending_items,
        pending_information_paragraph=pending_paragraph,
        language=pack.code,
        metadata_internal={
            "graph_version": ver.graph_version,
            "verification_id": ver.verification_id,
            "narrative_generation_method": narrative_res.generation_method,
            "narrative_fallback_used": narrative_res.fallback_used,
            "narrative_fallback_reason": narrative_res.fallback_reason,
            "narrative_model": narrative_res.model_used,
            "untranslated_source_fields": untranslated_source_fields,
            "untranslated_source_fields_count": len(untranslated_source_fields),
            "partially_localized": bool(untranslated_source_fields),
            "localization_status": "partially_localized" if untranslated_source_fields else "fully_localized",
            "localization_recovery_attempted": narrative_res.localization_recovery_attempted,
            "localization_recovered_fields": list(narrative_res.localization_recovered_fields),
        },
    )
