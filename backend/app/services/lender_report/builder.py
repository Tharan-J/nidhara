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
            return str(first.get("name") or "Applicant")
        return str(first)
    if isinstance(val, dict):
        return str(val.get("name") or "Applicant")
    if isinstance(val, str) and val.strip():
        return val.strip()
    return "Applicant"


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
    applicant_name = _fmt_prop_name(prop_attr.get("value"))
    bname = str((bp.get("business_name") or {}).get("value") or case.business_id)
    btype = str((bp.get("business_type") or {}).get("value") or "MSME Enterprise").replace("_", " ").title()
    loc = str((bp.get("location") or {}).get("value") or pack.t("not_available"))
    regs = (bp.get("registrations") or {}).get("value") or {}
    reg_str = ", ".join(f"{k.replace('_', ' ').title()}: {v}" for k, v in regs.items()) if isinstance(regs, dict) and regs else pack.t("not_established")
    hh_val = ((bp.get("household_requirements_summary") or {}).get("value") or {}).get("essential_monthly_inr")
    products_val = str((bp.get("products_services") or {}).get("value") or btype)
    cust_val = (bp.get("customers_summary") or {}).get("value") or {}
    supp_val = (bp.get("suppliers_summary") or {}).get("value") or {}
    liab_bp = (bp.get("liabilities_summary") or {}).get("value") or {}
    related_parties = liab_bp.get("related_parties") or []
    inv_bp = (bp.get("inventory_assets_summary") or {}).get("value") or {}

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

    loan_req_rows = [
        LenderKeyValueRow(
            label=pack.t("lbl_req_facility"),
            value=pack.t(
                "val_req_facility",
                amount=fmt_inr(req_amt),
                months=case.requested_tenure_months,
                rate=case.proposed_interest_rate_pct,
            ),
        ),
        LenderKeyValueRow(label=pack.t("lbl_purpose"), value=case.loan_purpose),
        LenderKeyValueRow(label=pack.t("lbl_biz_reg"), value=pack.t("val_biz_reg", regs=reg_str)),
        LenderKeyValueRow(label=pack.t("lbl_period"), value=pack.t("val_period", span=span_txt, months=cont_months)),
    ]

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

    # Section 1: Applicant Profile
    rp_desc = (
        "; ".join(f"{r.get('name')} ({str(r.get('role') or 'related party').replace('_', ' ')})" for r in related_parties)
        if related_parties
        else pack.t("val_none_reported")
    )
    applicant_rows = [
        LenderKeyValueRow(label=pack.t("lbl_full_name"), value=applicant_name, basis_or_note=_basis_label(prop_attr.get("provenance"), pack)),
        LenderKeyValueRow(label=pack.t("lbl_dob"), value=pack.t("not_established"), basis_or_note=pack.t("note_dob")),
        LenderKeyValueRow(label=pack.t("lbl_loc"), value=loc, basis_or_note=_basis_label((bp.get("location") or {}).get("provenance"), pack)),
        LenderKeyValueRow(label=pack.t("lbl_ownership"), value=pack.t("val_ownership"), basis_or_note=pack.t("note_ownership")),
        LenderKeyValueRow(label=pack.t("lbl_rp_context"), value=rp_desc, basis_or_note=pack.t("note_rp_context")),
        LenderKeyValueRow(
            label=pack.t("lbl_hh_req"),
            value=f"{fmt_inr(float(hh_val))} {pack.t('per_month')}" if hh_val else pack.t("not_established"),
            basis_or_note=pack.t("basis_owner") if hh_val else "",
        ),
    ]

    # Section 2: Business Profile
    business_rows = [
        LenderKeyValueRow(label=pack.t("lbl_biz_name"), value=bname, basis_or_note=pack.t("basis_observed")),
        LenderKeyValueRow(label=pack.t("lbl_biz_act"), value=btype, basis_or_note=pack.t("basis_owner")),
        LenderKeyValueRow(label=pack.t("lbl_biz_loc"), value=loc, basis_or_note=pack.t("basis_owner")),
        LenderKeyValueRow(label=pack.t("lbl_est_hist"), value=pack.t("val_est_hist", months=cont_months), basis_or_note=span_txt),
        LenderKeyValueRow(label=pack.t("lbl_regs"), value=reg_str, basis_or_note=pack.t("note_regs")),
        LenderKeyValueRow(label=pack.t("lbl_products"), value=products_val, basis_or_note=pack.t("basis_owner")),
        LenderKeyValueRow(label=pack.t("lbl_bookkeeping"), value=str(bookkeeping or pack.t("val_bookkeeping_default")), basis_or_note=pack.t("basis_owner")),
    ]

    # Section 3: Business Operations
    supp_colon = f": {', '.join(supplier_names)}" if supplier_names else ""
    ops_rows = [
        LenderKeyValueRow(label=pack.t("lbl_op_cont"), value=pack.t("val_op_cont", months=cont_months, span=span_txt)),
        LenderKeyValueRow(
            label=pack.t("lbl_cust_rel"),
            value=pack.t(
                "val_cust_rel",
                inv_count=cust_val.get("sales_invoices_count", 0),
                cp_count=cust_val.get("unattributed_invoice_counterparty_names_count", 0),
            ),
        ),
        LenderKeyValueRow(
            label=pack.t("lbl_supp_rel"),
            value=pack.t(
                "val_supp_rel",
                supp_count=supp_val.get("observed_suppliers", len(supplier_names)),
                supp_names=supp_colon,
            ),
        ),
        LenderKeyValueRow(
            label=pack.t("lbl_orders_ful"),
            value=(
                pack.t(
                    "val_orders_ful",
                    count=len(orders),
                    total=fmt_inr(orders_total),
                    fulfilled=fmt_inr(fulfilled_total),
                    in_prog=fmt_inr(in_prog_total),
                )
                if orders
                else pack.t("val_no_orders")
            ),
        ),
    ]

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
    if periods:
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

    rev_comp_bars = [
        LenderChartBar(
            label=pack.t("bar_inv_sales"),
            value=float(acc_m.value_numeric or 0) if (acc_m and acc_m.value_numeric is not None) else 0.0,
            color="#1B4332",
            display_text=None if (acc_m and acc_m.value_numeric is not None) else pack.t("data_na_short"),
        ),
        LenderChartBar(
            label=pack.t("bar_cash_in"),
            value=float(cash_m.value_numeric or 0) if (cash_m and cash_m.value_numeric is not None) else 0.0,
            color="#2D6A4F",
            display_text=None if (cash_m and cash_m.value_numeric is not None) else pack.t("data_na_short"),
        ),
        LenderChartBar(label=pack.t("bar_upi_cash"), value=0.0, color="#A0AEC0", display_text=pack.t("data_na_short")),
        LenderChartBar(
            label=pack.t("bar_other_cr"),
            value=float(uncl_m.value_numeric or 0) if (uncl_m and uncl_m.value_numeric is not None) else 0.0,
            color="#4A5568",
            display_text=None if (uncl_m and uncl_m.value_numeric is not None) else pack.t("data_na_short"),
        ),
    ]
    if in_prog_total > 0 or pending_orders_val > 0:
        rev_comp_bars.append(LenderChartBar(label=pack.t("bar_in_prog"), value=in_prog_total or pending_orders_val, color="#2B6CB0"))

    revenue_comp_chart = LenderChartDataset(
        chart_id="revenue_composition",
        chart_type="bar",
        title=pack.t("ch_revcomp_title", span=span_txt),
        subtitle=pack.t("ch_revcomp_sub"),
        reporting_period=span_txt,
        bars=rev_comp_bars,
        interpretation=pack.t("ch_revcomp_interp"),
    )

    revenue_rows = [
        LenderFinancialMetricRow(
            name=pack.t("row_acc_rev"),
            amount_display=_fmt_metric_val(acc_m, pack),
            basis_and_notes=pack.t("note_acc_rev", excluded=fmt_inr(float(acc_det.get("excluded_purchase_bills_total") or 0))),
        ),
        LenderFinancialMetricRow(
            name=pack.t("row_cash_in"),
            amount_display=_fmt_metric_val(cash_m, pack),
            basis_and_notes=pack.t("note_cash_in", count=len(periods), avg=fmt_inr(avg_monthly, 2)),
        ),
        LenderFinancialMetricRow(
            name=pack.t("row_upi_cash"),
            amount_display=pack.t("data_not_available"),
            basis_and_notes=pack.t("note_upi_cash"),
        ),
        LenderFinancialMetricRow(
            name=pack.t("row_uncl_cr"),
            amount_display=_fmt_metric_val(uncl_m, pack),
            basis_and_notes=pack.t("note_uncl_cr"),
        ),
        LenderFinancialMetricRow(
            name=pack.t("row_pend_ord"),
            amount_display=fmt_inr(in_prog_total or pending_orders_val),
            basis_and_notes=pack.t("note_pend_ord"),
        ),
    ]

    # Section 5: Expense and Profitability
    profitability_rows = [
        LenderFinancialMetricRow(name=pack.t("row_acc_rev"), amount_display=_fmt_metric_val(acc_m, pack), basis_and_notes=pack.t("note_acc_rev_sum")),
        LenderFinancialMetricRow(name=pack.t("row_open_inv"), amount_display=fmt_inr(float(cogs_det["opening_inventory"])) if cogs_det.get("opening_inventory") is not None else pack.t("not_available"), basis_and_notes=pack.t("basis_owner")),
        LenderFinancialMetricRow(name=pack.t("row_pur"), amount_display=fmt_inr(float(cogs_det["purchases"])) if cogs_det.get("purchases") is not None else pack.t("not_available"), basis_and_notes=pack.t("note_pur_sum")),
        LenderFinancialMetricRow(name=pack.t("row_close_inv"), amount_display=fmt_inr(float(cogs_det["closing_inventory"])) if cogs_det.get("closing_inventory") is not None else pack.t("not_available"), basis_and_notes=pack.t("basis_owner")),
        LenderFinancialMetricRow(name=pack.t("row_cogs"), amount_display=_fmt_metric_val(cogs_m, pack), basis_and_notes=pack.t("note_cogs_formula")),
        LenderFinancialMetricRow(
            name=pack.t("row_gp"),
            amount_display=(
                f"{_fmt_metric_val(gp_m, pack)} ({gp_det.get('gross_margin_pct', 'N/A')}%)"
                if (gp_m and gp_m.value_numeric is not None)
                else _fmt_metric_val(gp_m, pack)
            ),
            basis_and_notes=pack.t("note_gp_formula"),
        ),
        LenderFinancialMetricRow(
            name=pack.t("row_cash_out"),
            amount_display=fmt_inr(float(ocs_det.get("cash_cogs") or 0) + float(ocs_det.get("cash_general_opex") or 0)),
            basis_and_notes=pack.t(
                "note_cash_out",
                cogs=fmt_inr(float(ocs_det.get("cash_cogs") or 0)),
                opex=fmt_inr(float(ocs_det.get("cash_general_opex") or 0)),
            ),
        ),
    ]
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

    # Section 6: Cash Flow & Repayment Capacity
    cashflow_rows = [
        LenderFinancialMetricRow(name=pack.t("row_cash_in"), amount_display=_fmt_metric_val(cash_m, pack), basis_and_notes=pack.t("note_cash_in", count=len(periods), avg=fmt_inr(avg_monthly, 2))),
        LenderFinancialMetricRow(name=pack.t("row_ocs"), amount_display=_fmt_metric_val(ocs_m, pack), basis_and_notes=pack.t("note_ocs")),
        LenderFinancialMetricRow(
            name=pack.t("lbl_hh_req"),
            amount_display=f"{fmt_inr(float(oacads_det['essential_household_monthly']))} {pack.t('per_month')}" if oacads_det.get("essential_household_monthly") else pack.t("not_available"),
            basis_and_notes=pack.t("basis_owner"),
        ),
        LenderFinancialMetricRow(name=pack.t("row_tax_maint"), amount_display=pack.t("val_not_est"), basis_and_notes=pack.t("note_tax_maint")),
        LenderFinancialMetricRow(name=pack.t("row_oacads"), amount_display=_fmt_metric_val(oacads_m, pack), basis_and_notes=pack.t("note_oacads")),
        LenderFinancialMetricRow(name=pack.t("row_ex_debt"), amount_display=f"{_fmt_metric_val(debt_m, pack)} {pack.t('per_month')}" if (debt_m and debt_m.value_numeric is not None) else pack.t("not_calculable"), basis_and_notes=pack.t("note_ex_debt")),
        LenderFinancialMetricRow(name=pack.t("row_prop_emi"), amount_display=f"{fmt_inr(emi_val, 2)} {pack.t('per_month')}", basis_and_notes=pack.t("note_prop_emi", amt=fmt_inr(req_amt), tenure=case.requested_tenure_months, rate=case.proposed_interest_rate_pct)),
        LenderFinancialMetricRow(name=pack.t("row_dscr"), amount_display=_fmt_metric_val(mmap.get("CASH_DSCR"), pack), basis_and_notes=pack.t("note_dscr")),
    ]
    obligations_chart = LenderChartDataset(
        chart_id="obligations_vs_emi",
        chart_type="bar",
        title=pack.t("ch_ob_title"),
        subtitle=pack.t("ch_ob_sub"),
        reporting_period=pack.t("ch_ob_period"),
        decimals=2,
        bars=[
            LenderChartBar(
                label=pack.t("bar_ex_debt"),
                value=existing_debt_val,
                color="#4A5568",
                display_text=fmt_inr(existing_debt_val) if (debt_m and debt_m.value_numeric is not None) else pack.t("data_na_short"),
            ),
            LenderChartBar(label=pack.t("bar_prop_emi"), value=emi_val, color="#2B6CB0", display_text=fmt_inr(emi_val, 2)),
            LenderChartBar(label=pack.t("bar_tot_ind"), value=total_ind_debt, color="#1E3A5F", display_text=fmt_inr(total_ind_debt, 2)),
        ],
        interpretation=pack.t("ch_ob_interp", total=fmt_inr(total_ind_debt, 2)),
    )

    # Section 7: Assets & Liabilities
    assets_liab_rows: list[dict[str, str]] = [
        {
            "category": pack.t("cat_assets"),
            "item": pack.t("item_inv"),
            "amount_schedule": pack.t("val_inv", open_inv=fmt_inr(float(inv_bp["opening_inventory"])), close_inv=fmt_inr(float(inv_bp["closing_inventory"]))) if inv_bp.get("opening_inventory") is not None else pack.t("val_not_est"),
            "basis": pack.t("note_inv"),
        },
        {
            "category": pack.t("cat_assets"),
            "item": pack.t("item_equip"),
            "amount_schedule": pack.t("not_established"),
            "basis": pack.t("note_equip"),
        },
    ]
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
            "amount_schedule": pack.t("val_rp_loan", out=fmt_inr(float(unk.get("outstanding_claimed_inr") or 0)), freq=unk.get("frequency") or pack.t("val_not_est")),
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
    if pack.code != "en":
        if narratives.localized_loan_purpose.strip():
            loan_req_rows[1].value = narratives.localized_loan_purpose.strip()
        else:
            loan_req_rows[1].value = pack.t("src_text_marker", text=loan_req_rows[1].value)
            untranslated_source_fields.append("loan_purpose")

        if narratives.localized_business_activity.strip():
            business_rows[1].value = narratives.localized_business_activity.strip()
        else:
            business_rows[1].value = pack.t("src_text_marker", text=business_rows[1].value)
            untranslated_source_fields.append("business_activity")

        if narratives.localized_products_services.strip():
            business_rows[5].value = narratives.localized_products_services.strip()
        else:
            business_rows[5].value = pack.t("src_text_marker", text=business_rows[5].value)
            untranslated_source_fields.append("products_services")

        if narratives.localized_bookkeeping_method.strip():
            business_rows[6].value = narratives.localized_bookkeeping_method.strip()
        elif bookkeeping:
            business_rows[6].value = pack.t("src_text_marker", text=business_rows[6].value)
            untranslated_source_fields.append("bookkeeping_method")

        role_map = {
            p.source.strip().lower(): p.translated.strip()
            for p in narratives.localized_related_party_roles
            if p.source.strip() and p.translated.strip()
        }
        if related_parties:
            formatted_rps: list[str] = []
            for r in related_parties:
                raw_role = str(r.get("role") or "related party").replace("_", " ").strip()
                loc_role = role_map.get(raw_role.lower())
                if loc_role:
                    formatted_rps.append(f"{r.get('name')} ({loc_role})")
                else:
                    formatted_rps.append(f"{r.get('name')} ({pack.t('src_text_marker', text=raw_role)})")
                    untranslated_source_fields.append("related_party_role")
            applicant_rows[4].value = "; ".join(formatted_rps)

        debt_map = {
            p.source.strip().lower(): p.translated.strip()
            for p in narratives.localized_debt_types
            if p.source.strip() and p.translated.strip()
        }
        all_obs = [
            *(debt_det.get("declared_monthly_obligations") or []),
            *(debt_det.get("outstanding_liabilities_unknown_schedule") or []),
        ]
        # Asset rows are first 2 entries in assets_liab_rows
        for idx, ob in enumerate(all_obs):
            row_idx = 2 + idx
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
    if narratives.revenue_comp_chart_interpretation:
        revenue_comp_chart.interpretation = narratives.revenue_comp_chart_interpretation
    if narratives.profitability_chart_interpretation and profitability_chart is not None:
        profitability_chart.interpretation = narratives.profitability_chart_interpretation
    if narratives.obligations_chart_interpretation:
        obligations_chart.interpretation = narratives.obligations_chart_interpretation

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
        scheme_intro=pack.t("scheme_intro", btype=btype.lower(), location=loc, amt=fmt_inr(req_amt)),
        scheme_rows=scheme_rows,
        overall_business_summary=narratives.overall_business_summary,
        overall_financial_position=narratives.overall_financial_position,
        recommended_additional_info=narratives.recommended_additional_info,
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
