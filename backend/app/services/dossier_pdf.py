from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

FOREST = colors.HexColor("#1B4332")
SLATE = colors.HexColor("#1E293B")
MUTED = colors.HexColor("#64748B")
BORDER = colors.HexColor("#CBD5E1")
BG_LIGHT = colors.HexColor("#F8FAFC")
AMBER_BG = colors.HexColor("#FEF3C7")
AMBER_TXT = colors.HexColor("#92400E")


def _fmt_inr(val: Optional[float]) -> str:
    if val is None:
        return "—"
    neg = val < 0
    num = f"{abs(val):,.0f}"
    return f"-INR {num}" if neg else f"INR {num}"


def _generate_dynamic_charts(
    out_dir: Path,
    bi: dict[str, Any],
) -> list[tuple[str, Path]]:
    """Generate PNG charts ONLY for datasets with adequate non-empty data."""
    out_dir.mkdir(parents=True, exist_ok=True)
    generated: list[tuple[str, Path]] = []
    charts_data = bi.get("charts") or {}

    # 1. Monthly Revenue vs Expenses
    monthly = charts_data.get("monthly_comparison") or []
    if len(monthly) >= 1:
        p = out_dir / "monthly_rev_exp.png"
        months = [m["month"] for m in monthly]
        revs = [m["revenue_inr"] for m in monthly]
        exps = [m["expense_inr"] for m in monthly]
        fig, ax = plt.subplots(figsize=(6.4, 2.8))
        x = range(len(months))
        w = 0.35
        ax.bar([i - w / 2 for i in x], revs, width=w, label="Revenue", color="#1B4332")
        ax.bar([i + w / 2 for i in x], exps, width=w, label="Recorded Expenses", color="#64748B")
        ax.set_xticks(list(x))
        ax.set_xticklabels(months, fontsize=8)
        ax.set_ylabel("INR", fontsize=8)
        ax.set_title("Monthly Revenue vs Recorded Expenses", fontsize=10, fontweight="bold")
        ax.legend(fontsize=8)
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        plt.tight_layout()
        plt.savefig(p, dpi=150)
        plt.close(fig)
        generated.append(("Monthly Revenue vs Recorded Expenses", p))

    # 2. Profit Trend (>= 2 months)
    profit_pts = charts_data.get("profit_trend") or []
    if len(profit_pts) >= 2:
        p = out_dir / "profit_trend.png"
        fig, ax = plt.subplots(figsize=(6.4, 2.6))
        ax.plot(
            [pt["period"] for pt in profit_pts],
            [pt["profit_inr"] for pt in profit_pts],
            marker="o",
            color="#1B4332",
            linewidth=2,
        )
        ax.axhline(0, color="#94A3B8", linewidth=0.8)
        ax.set_ylabel("INR", fontsize=8)
        ax.set_title("Estimated Monthly Profit Trend", fontsize=10, fontweight="bold")
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        plt.tight_layout()
        plt.savefig(p, dpi=150)
        plt.close(fig)
        generated.append(("Estimated Monthly Profit Trend", p))

    # 3. Expense Distribution
    exp_cats = charts_data.get("expense_by_category") or []
    if len(exp_cats) >= 1:
        p = out_dir / "expense_dist.png"
        top = exp_cats[:6]
        fig, ax = plt.subplots(figsize=(6.4, 2.6))
        ax.barh(
            [c["category"][:28] for c in reversed(top)],
            [c["amount_inr"] for c in reversed(top)],
            color="#475569",
        )
        ax.set_xlabel("INR", fontsize=8)
        ax.set_title("Recorded Expense Distribution", fontsize=10, fontweight="bold")
        ax.grid(axis="x", linestyle="--", alpha=0.35)
        plt.tight_layout()
        plt.savefig(p, dpi=150)
        plt.close(fig)
        generated.append(("Recorded Expense Distribution", p))

    # 4. Receivables Ageing
    ageing = (bi.get("receivables_intelligence") or {}).get("ageing_buckets") or {}
    if sum(float(v or 0) for v in ageing.values()) > 0:
        p = out_dir / "receivables_ageing.png"
        labels = ["0-30d", "31-60d", "61-90d", "90+d"]
        vals = [
            float(ageing.get("0_30", 0)),
            float(ageing.get("31_60", 0)),
            float(ageing.get("61_90", 0)),
            float(ageing.get("90_plus", 0)),
        ]
        fig, ax = plt.subplots(figsize=(6.4, 2.5))
        ax.bar(labels, vals, color="#B45309")
        ax.set_ylabel("INR", fontsize=8)
        ax.set_title("Outstanding Receivables Ageing", fontsize=10, fontweight="bold")
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        plt.tight_layout()
        plt.savefig(p, dpi=150)
        plt.close(fig)
        generated.append(("Outstanding Receivables Ageing", p))

    # 5. Evidence Tier Distribution (T1 / T3 / T4)
    tier_dist = charts_data.get("evidence_tier_distribution") or []
    if sum(int(t.get("count", 0)) for t in tier_dist) > 0:
        p = out_dir / "evidence_tiers.png"
        labels_map = {
            "T1_source_attested": "T1 Source-Attested",
            "T3_owner_documentary": "T3 Owner-Documentary",
            "T4_self_declared": "T4 Self-Declared",
        }
        fig, ax = plt.subplots(figsize=(6.4, 2.4))
        ax.bar(
            [labels_map.get(t["tier"], t["tier"]) for t in tier_dist],
            [int(t.get("count", 0)) for t in tier_dist],
            color=["#1B4332", "#1D4ED8", "#B45309"],
        )
        ax.set_ylabel("Records", fontsize=8)
        ax.set_title("Evidence Provenance Distribution (T1 / T3 / T4)", fontsize=10, fontweight="bold")
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        plt.tight_layout()
        plt.savefig(p, dpi=150)
        plt.close(fig)
        generated.append(("Evidence Provenance Distribution (T1 / T3 / T4)", p))

    return generated


def render_dossier_pdf(
    *,
    pdf_path: Path,
    charts_dir: Path,
    dossier_payload: dict[str, Any],
    bi: dict[str, Any],
    version: int,
) -> tuple[Path, int, int]:
    """
    Adaptive ReportLab PDF renderer.
    Omits empty sections/fields, renders tables & dynamic charts, validates PDF via pypdf.
    Returns (pdf_path, file_size_bytes, page_count).
    """
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("NH1", parent=styles["Heading1"], fontSize=16, textColor=FOREST, spaceAfter=4)
    h2 = ParagraphStyle("NH2", parent=styles["Heading2"], fontSize=12, textColor=FOREST, spaceBefore=12, spaceAfter=6)
    body = ParagraphStyle("NBody", parent=styles["BodyText"], fontSize=9.5, leading=13, textColor=SLATE)
    small = ParagraphStyle("NSmall", parent=styles["BodyText"], fontSize=8, leading=11, textColor=MUTED)

    identity = dossier_payload.get("identity") or {}
    biz_name = identity.get("name") or "MSME Business"
    gen_date = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    def _header_footer(canvas_obj, doc_obj):
        canvas_obj.saveState()
        canvas_obj.setFont("Helvetica-Bold", 8)
        canvas_obj.setFillColor(FOREST)
        canvas_obj.drawString(18 * mm, A4[1] - 12 * mm, f"NIDHARA LENDER DOSSIER  |  {biz_name}  |  v{version}")
        canvas_obj.setFont("Helvetica", 7.5)
        canvas_obj.setFillColor(MUTED)
        canvas_obj.drawString(18 * mm, 10 * mm, f"Generated: {gen_date}  |  AI-Assisted Assessment (Not a Bank Sanction)")
        canvas_obj.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc_obj.page}")
        canvas_obj.restoreState()

    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=16 * mm,
        title=f"Nidhara Credit Readiness Dossier - {biz_name}",
    )

    story: list[Any] = [
        Paragraph("Nidhara MSME Credit Readiness Dossier", h1),
        Paragraph(f"Prepared for: <b>{biz_name}</b> &nbsp;|&nbsp; Version: v{version} &nbsp;|&nbsp; Date: {gen_date}", small),
        Spacer(1, 6),
        HRFlowable(width="100%", thickness=1, color=FOREST),
        Spacer(1, 8),
    ]

    # ── Section A: Business Overview ─────────────────────────────────────────
    overview_rows: list[list[str]] = []
    field_labels = [
        ("name", "Business Name"),
        ("owner_name", "Owner Name"),
        ("sector", "Sector / Activity"),
        ("address", "Location / Address"),
        ("constitution", "Constitution"),
        ("category", "Social Category"),
        ("date_of_establishment", "Date of Establishment"),
        ("pan_number", "PAN Number"),
        ("udyam_number", "Udyam Number"),
        ("annual_turnover_inr", "Declared Turnover"),
    ]
    for key, label in field_labels:
        val = identity.get(key)
        if val is not None and str(val).strip() != "":
            disp = _fmt_inr(float(val)) if key == "annual_turnover_inr" else str(val)
            overview_rows.append([label, disp])

    if overview_rows:
        story.append(Paragraph("Section A — Business Overview", h2))
        tbl = Table(overview_rows, colWidths=[55 * mm, 115 * mm])
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), BG_LIGHT),
            ("TEXTCOLOR", (0, 0), (-1, -1), SLATE),
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("PADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(tbl)
        story.append(Spacer(1, 8))

    # ── Section B: Financial Profile & Provenance ────────────────────────────
    has_fin = bool(bi.get("has_any_data"))
    totals = bi.get("totals") or {}
    prov = bi.get("provenance_breakdown") or {}
    tier_counts = prov.get("tier_counts") or {}
    if has_fin:
        story.append(Paragraph("Section B — Financial Profile & Evidence Provenance", h2))
        profit_label = "Verified Profit" if totals.get("profit_status") == "verified" else "Estimated Profit (Unverified)"
        profit_val = totals.get("verified_profit_inr") if totals.get("profit_status") == "verified" else totals.get("estimated_profit_inr")
        fin_rows = [
            ["Metric", "Amount (INR)", "Provenance / Notes"],
            ["Total Recorded Revenue", _fmt_inr(totals.get("revenue_inr")), f"T1+T3: {_fmt_inr(prov.get('verified_or_documented_revenue_inr'))} | T4: {_fmt_inr(prov.get('self_declared_revenue_inr'))}"],
            ["Recorded Expenses", _fmt_inr(totals.get("recorded_expenses_inr")), f"{bi.get('supporting_transactions_count', 0)} supporting entries"],
            [profit_label, _fmt_inr(profit_val), f"Status: {totals.get('profit_status', 'estimated')}"],
            ["Cash Inflows / Outflows", f"{_fmt_inr(totals.get('cash_inflows_inr'))} / {_fmt_inr(totals.get('cash_outflows_inr'))}", f"Net Movement: {_fmt_inr(totals.get('net_cash_movement_inr'))}"],
        ]
        if (totals.get("receivables_owed_inr") or 0) > 0:
            fin_rows.append([
                "Outstanding Receivables",
                _fmt_inr(totals.get("receivables_owed_inr")),
                f"Overdue: {_fmt_inr(totals.get('overdue_receivables_inr'))}",
            ])
        fin_tbl = Table(fin_rows, colWidths=[48 * mm, 42 * mm, 80 * mm])
        fin_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), FOREST),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("PADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(fin_tbl)
        story.append(Spacer(1, 6))
        story.append(Paragraph(
            f"Evidence Tier Counts: <b>T1 (Source-attested):</b> {tier_counts.get('T1_source_attested', 0)} &nbsp;|&nbsp; "
            f"<b>T3 (Owner-documentary):</b> {tier_counts.get('T3_owner_documentary', 0)} &nbsp;|&nbsp; "
            f"<b>T4 (Self-declared):</b> {tier_counts.get('T4_self_declared', 0)}",
            small,
        ))
        story.append(Spacer(1, 8))

    # ── Section C: Dynamic Financial Visualizations ──────────────────────────
    chart_imgs = _generate_dynamic_charts(charts_dir, bi) if has_fin else []
    if chart_imgs:
        story.append(Paragraph("Section C — Financial Visualizations", h2))
        for title, img_path in chart_imgs:
            story.append(Image(str(img_path), width=165 * mm, height=68 * mm, kind="proportional"))
            story.append(Spacer(1, 4))

    # ── Section D: Loan Request & Purpose ────────────────────────────────────
    the_ask = dossier_payload.get("the_ask") or {}
    ask_rows: list[list[str]] = []
    if the_ask.get("amount") is not None:
        ask_rows.append(["Requested Loan Amount", _fmt_inr(float(the_ask["amount"]))])
    if the_ask.get("purpose"):
        ask_rows.append(["Purpose Classification", str(the_ask["purpose"])])
    if the_ask.get("scheme_targeted"):
        ask_rows.append(["Targeted Scheme", str(the_ask["scheme_targeted"])])
    if ask_rows:
        story.append(Paragraph("Section D — Loan Request & Purpose", h2))
        ask_tbl = Table(ask_rows, colWidths=[55 * mm, 115 * mm])
        ask_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), BG_LIGHT),
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("PADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(ask_tbl)
        story.append(Spacer(1, 8))

    # ── Section E: Loan Scheme Eligibility ───────────────────────────────────
    scheme_fit = dossier_payload.get("scheme_fit") or []
    if scheme_fit:
        story.append(Paragraph("Section E — Loan Scheme Eligibility Assessment", h2))
        elig_rows = [["Scheme", "Outcome", "Criteria Met", "Missing / Notes"]]
        for s in scheme_fit:
            outcome = "Eligible based on available information" if s.get("eligible") else (
                "Potentially eligible" if (s.get("rules_met", 0) > 0) else "Not eligible / Insufficient information"
            )
            missing = [c["label"] for c in (s.get("checklist") or []) if not c.get("met")]
            elig_rows.append([
                Paragraph(str(s.get("scheme_name") or s.get("scheme_code")), small),
                Paragraph(outcome, small),
                f"{s.get('rules_met', 0)} / {s.get('rules_total', 0)}",
                Paragraph(", ".join(missing[:3]) if missing else "All evaluated criteria satisfied", small),
            ])
        elig_tbl = Table(elig_rows, colWidths=[45 * mm, 42 * mm, 22 * mm, 61 * mm])
        elig_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), FOREST),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("PADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(elig_tbl)
        story.append(Spacer(1, 8))

    # ── Section F: AI-Generated LSP Assessment & Insights ────────────────────
    narrative = dossier_payload.get("lsp_narrative") or {}
    story.append(Paragraph("Section F — AI-Generated LSP Assessment & Insights", h2))
    story.append(Paragraph(
        "<i>Note: This section is an AI-generated Lending Service Provider (LSP) readiness assessment, not a lender's credit sanction decision.</i>",
        small,
    ))
    story.append(Spacer(1, 4))
    if narrative.get("summary"):
        story.append(Paragraph(f"<b>Assessment Summary:</b> {narrative['summary']}", body))
        story.append(Spacer(1, 4))
    if the_ask.get("prudence_decision"):
        story.append(Paragraph(f"<b>Prudence Decision:</b> {the_ask['prudence_decision']}", body))
        story.append(Spacer(1, 4))
    if narrative.get("strengths"):
        story.append(Paragraph("<b>Observed Strengths:</b> " + "; ".join(narrative["strengths"]), body))
        story.append(Spacer(1, 4))
    if narrative.get("gaps"):
        story.append(Paragraph("<b>Identified Gaps & Risks:</b> " + "; ".join(narrative["gaps"]), body))
        story.append(Spacer(1, 4))
    if narrative.get("recommendation_context"):
        story.append(Paragraph(f"<b>Recommended Next Steps:</b> {narrative['recommendation_context']}", body))
        story.append(Spacer(1, 8))

    # ── Section G: Data Limitations & Source Provenance ──────────────────────
    warnings = list(bi.get("missing_data_warnings") or [])
    conflicts = list(bi.get("conflicting_records") or [])
    if warnings or conflicts or not has_fin:
        story.append(Paragraph("Section G — Data Limitations & Provenance Notes", h2))
        if not has_fin and not warnings:
            warnings.append("No financial transaction evidence is currently recorded for this business.")
        for w in warnings:
            story.append(Paragraph(f"• {w}", small))
        for c in conflicts:
            story.append(Paragraph(f"• Conflicting records: {c.get('reason')} (amounts: {c.get('amounts')})", small))
        story.append(Spacer(1, 6))

    story.append(HRFlowable(width="100%", thickness=0.6, color=BORDER))
    story.append(Spacer(1, 4))
    story.append(Paragraph(dossier_payload.get("disclaimer") or "", small))

    doc.build(story, onFirstPage=_header_footer, onLaterPages=_header_footer)

    # Validate generated PDF has >= 1 page and selectable text
    reader = PdfReader(str(pdf_path))
    page_count = len(reader.pages)
    if page_count < 1:
        raise ValueError("Generated PDF has 0 pages.")
    extracted_text = "\n".join((p.extract_text() or "") for p in reader.pages).strip()
    if not extracted_text:
        raise ValueError("Generated PDF contains no selectable text.")

    file_size = pdf_path.stat().st_size
    return pdf_path, file_size, page_count
