"""Reusable WeasyPrint A4 HTML+CSS+SVG PDF renderer for Nidhara Lender Assessment Reports."""

import html
from app.schemas.lender_report import LenderReportModel
from app.services.lender_report.charts import render_chart_html
from app.services.lender_report.i18n import get_language_pack


def _e(val: object) -> str:
    return html.escape(str(val), quote=False) if val is not None else "—"


def _css_str(val: str) -> str:
    return val.replace("\\", "\\\\").replace('"', '\\"')


def render_lender_report_html(report: LenderReportModel) -> str:
    """Render a LenderReportModel into a print-ready A4 HTML document with inline SVG charts."""
    pack = get_language_pack(report.language)
    font_css = pack.font_family

    loan_rows_html = "".join(
        f"<tr><td class='lbl'>{_e(r.label)}</td><td>{_e(r.value)}</td></tr>"
        for r in report.loan_request_summary
    )
    exec_html = "".join(f"<p class='exec-p'>{_e(pt)}</p>" for pt in report.executive_summary_points)

    def _kv_table(headers: list[str], rows: list[tuple[str, str, str]]) -> str:
        ths = "".join(f"<th>{_e(h)}</th>" for h in headers)
        trs = "".join(
            f"<tr><td>{_e(a)}</td><td>{_e(b)}</td><td>{_e(c)}</td></tr>"
            for a, b, c in rows
        )
        return f"<table><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table>"

    sec1_tbl = _kv_table(
        [pack.t("tbl_attribute"), pack.t("tbl_details"), pack.t("tbl_source_basis")],
        [(r.label, r.value, r.basis_or_note) for r in report.applicant_profile_rows],
    )
    sec2_tbl = _kv_table(
        [pack.t("tbl_attribute"), pack.t("tbl_details"), pack.t("tbl_source_basis")],
        [(r.label, r.value, r.basis_or_note) for r in report.business_profile_rows],
    )
    sec3_tbl = (
        f"<table><thead><tr><th>{_e(pack.t('tbl_op_aspect'))}</th><th>{_e(pack.t('tbl_op_position'))}</th></tr></thead><tbody>"
        + "".join(
            f"<tr><td class='lbl'>{_e(r.label)}</td><td>{_e(r.value)}</td></tr>"
            for r in report.operations_rows
        )
        + "</tbody></table>"
    )

    def _chart_block(chart) -> str:
        if chart is None:
            return ""
        return (
            "<div class='chart-block'>"
            f"{render_chart_html(chart, font_family=font_css)}"
            f"<p class='chart-interp'>{_e(chart.interpretation)}</p>"
            "</div>"
        )

    sec4_tbl = _kv_table(
        [pack.t("tbl_rev_cat"), pack.t("tbl_amount"), pack.t("tbl_rev_basis")],
        [(r.name, r.amount_display, r.basis_and_notes) for r in report.revenue_rows],
    )
    sec5_tbl = _kv_table(
        [pack.t("tbl_prof_item"), pack.t("tbl_amount"), pack.t("tbl_prof_basis")],
        [(r.name, r.amount_display, r.basis_and_notes) for r in report.profitability_rows],
    )
    sec6_tbl = _kv_table(
        [pack.t("tbl_cf_ind"), pack.t("tbl_value"), pack.t("tbl_cf_notes")],
        [(r.name, r.amount_display, r.basis_and_notes) for r in report.cashflow_rows],
    )
    sec7_tbl = (
        f"<table><thead><tr><th>{_e(pack.t('tbl_category'))}</th><th>{_e(pack.t('tbl_item'))}</th>"
        f"<th>{_e(pack.t('tbl_amt_sched'))}</th><th>{_e(pack.t('tbl_source_basis'))}</th></tr></thead><tbody>"
        + "".join(
            f"<tr><td>{_e(r['category'])}</td><td>{_e(r['item'])}</td><td>{_e(r['amount_schedule'])}</td><td>{_e(r['basis'])}</td></tr>"
            for r in report.assets_liabilities_rows
        )
        + "</tbody></table>"
    )
    sec8_tbl = (
        f"<table><thead><tr><th>{_e(pack.t('tbl_scheme'))}</th><th>{_e(pack.t('tbl_fit'))}</th>"
        f"<th>{_e(pack.t('tbl_cond_met'))}</th><th>{_e(pack.t('tbl_cond_missing'))}</th></tr></thead><tbody>"
        + "".join(
            f"<tr><td>{_e(s.scheme_name)} ({_e(s.jurisdiction)})</td><td>{_e(s.indicative_fit)}</td><td>{_e(s.conditions_met)}</td><td>{_e(s.conditions_needing_info)}</td></tr>"
            for s in report.scheme_rows
        )
        + "</tbody></table>"
    )

    doc_title = pack.t("doc_title")
    doc_subtitle = pack.t(
        "doc_subtitle",
        applicant=report.applicant_name,
        business=report.business_name,
        location=report.location,
    )
    hdr_running = _css_str(pack.t("hdr_running", business=report.business_name, applicant=report.applicant_name))
    ftr_prefix = _css_str(pack.t("ftr_prefix"))
    ftr_of = _css_str(pack.t("ftr_of"))

    return f"""<!DOCTYPE html>
<html lang="{_e(report.language)}">
<head>
<meta charset="utf-8"/>
<title>{_e(doc_title)} — {_e(report.business_name)}</title>
<style>
  @page {{
    size: A4;
    margin: 16mm 15mm 16mm 15mm;
    @top-left {{
      content: "{hdr_running}";
      font-family: {font_css};
      font-size: 7.5pt;
      color: #718096;
      border-bottom: 0.5pt solid #CBD5E0;
      padding-bottom: 3pt;
    }}
    @bottom-right {{
      content: "{ftr_prefix}" counter(page) "{ftr_of}" counter(pages);
      font-family: {font_css};
      font-size: 7.5pt;
      color: #718096;
      border-top: 0.5pt solid #CBD5E0;
      padding-top: 3pt;
    }}
  }}
  body {{
    font-family: {font_css};
    font-size: 8.6pt;
    line-height: 1.38;
    color: #1A202C;
    margin: 0;
  }}
  h1.title {{
    font-size: 15pt;
    color: #1E3A5F;
    margin: 0 0 2pt 0;
    letter-spacing: 0.2pt;
  }}
  p.subtitle {{
    font-size: 8.5pt;
    color: #4A5568;
    margin: 0 0 8pt 0;
  }}
  h2.sec {{
    font-size: 11pt;
    color: #1E3A5F;
    border-bottom: 1pt solid #CBD5E0;
    padding-bottom: 2pt;
    margin: 11pt 0 6pt 0;
    break-after: avoid;
  }}
  h3.sub {{
    font-size: 10pt;
    color: #1B4332;
    margin: 8pt 0 4pt 0;
    break-after: avoid;
  }}
  p.exec-p {{
    margin: 0 0 4pt 0;
    font-size: 8.4pt;
  }}
  p.body-p {{
    margin: 0 0 6pt 0;
  }}
  p.note-p {{
    font-size: 7.9pt;
    font-style: italic;
    color: #4A5568;
    margin: 0 0 6pt 0;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    margin: 4pt 0 8pt 0;
    font-size: 7.9pt;
  }}
  thead {{
    display: table-header-group;
  }}
  tr {{
    break-inside: avoid;
  }}
  th {{
    background: #1E3A5F;
    color: #FFFFFF;
    text-align: left;
    padding: 4.5pt 5.5pt;
    border: 0.5pt solid #B8C4D0;
    font-weight: 600;
  }}
  td {{
    padding: 4pt 5.5pt;
    border: 0.5pt solid #D0D7DE;
    vertical-align: top;
  }}
  tbody tr:nth-child(even) {{
    background: #F6F8FA;
  }}
  td.lbl {{
    font-weight: 600;
    width: 28%;
  }}
  .chart-block {{
    margin: 5pt 0 8pt 0;
    break-inside: avoid;
  }}
  .chart-card {{
    background: #FAFBFD;
    border: 0.6pt solid #E2E8F0;
    border-radius: 3pt;
    padding: 6pt 7pt 5pt 7pt;
  }}
  .chart-title {{
    font-size: 9.2pt;
    font-weight: 700;
    color: #1E3A5F;
    margin: 0 0 1.5pt 0;
  }}
  .chart-subtitle {{
    font-size: 7.3pt;
    color: #718096;
    margin: 0 0 3pt 0;
  }}
  .chart-xrow {{
    display: flex;
    flex-direction: row;
    align-items: flex-start;
    justify-content: space-between;
    gap: 4pt;
    margin-top: 2pt;
  }}
  .chart-xlbl {{
    flex: 1;
    text-align: center;
    font-size: 7.3pt;
    line-height: 1.25;
    color: #2D3748;
  }}
  .chart-bar-na {{
    font-size: 7.1pt;
    font-weight: 700;
    color: #718096;
    margin-bottom: 1pt;
  }}
  .chart-interp {{
    font-size: 7.9pt;
    font-style: italic;
    color: #4A5568;
    margin: 3pt 0 0 0;
  }}
  .callout {{
    background: #EDF2F7;
    border-left: 2.5pt solid #1B4332;
    padding: 6pt 8pt;
    margin: 6pt 0 0 0;
    font-size: 8.3pt;
    break-inside: avoid;
  }}
</style>
</head>
<body>
  <h1 class="title">{_e(doc_title)}</h1>
  <p class="subtitle">{_e(doc_subtitle)}</p>

  <table><thead><tr><th>{_e(pack.t("tbl_loan_summary"))}</th><th>{_e(pack.t("tbl_details"))}</th></tr></thead><tbody>{loan_rows_html}</tbody></table>

  <h2 class="sec">{_e(pack.t("sec_exec"))}</h2>
  {exec_html}

  <h2 class="sec">{_e(pack.t("sec_1"))}</h2>
  {f'<p class="body-p">{_e(report.applicant_profile_note)}</p>' if report.applicant_profile_note else ''}
  {sec1_tbl}

  <h2 class="sec">{_e(pack.t("sec_2"))}</h2>
  {f'<p class="body-p">{_e(report.business_profile_note)}</p>' if report.business_profile_note else ''}
  {sec2_tbl}

  <h2 class="sec">{_e(pack.t("sec_3"))}</h2>
  <p class="body-p">{_e(report.operations_narrative)}</p>
  {sec3_tbl}
  {_chart_block(report.orders_chart)}

  <h2 class="sec">{_e(pack.t("sec_4"))}</h2>
  <p class="body-p">{_e(report.revenue_narrative)}</p>
  {sec4_tbl}
  {_chart_block(report.monthly_sales_chart)}
  {_chart_block(report.revenue_composition_chart)}

  <h2 class="sec">{_e(pack.t("sec_5"))}</h2>
  <p class="note-p">{_e(report.profitability_note)}</p>
  {sec5_tbl}
  {_chart_block(report.profitability_chart)}

  <h2 class="sec">{_e(pack.t("sec_6"))}</h2>
  {f'<p class="body-p">{_e(report.cashflow_narrative)}</p>' if report.cashflow_narrative else ''}
  {sec6_tbl}
  {_chart_block(report.obligations_chart)}

  <h2 class="sec">{_e(pack.t("sec_7"))}</h2>
  {f'<p class="body-p">{_e(report.assets_liabilities_scheme_narrative)}</p>' if report.assets_liabilities_scheme_narrative else ''}
  {sec7_tbl}

  <h2 class="sec">{_e(pack.t("sec_8"))}</h2>
  <p class="body-p">{_e(report.scheme_intro)}</p>
  {sec8_tbl}

  <h2 class="sec">{_e(pack.t("sec_9"))}</h2>
  <p class="body-p">{_e(report.overall_business_summary)}</p>
  <p class="body-p">{_e(report.overall_financial_position)}</p>
  <div class="callout">{_e(report.recommended_additional_info)}</div>
</body>
</html>"""


def render_lender_report_pdf(report: LenderReportModel) -> bytes:
    """Render a LenderReportModel to A4 PDF bytes using WeasyPrint."""
    from weasyprint import HTML

    html_str = render_lender_report_html(report)
    return HTML(string=html_str).write_pdf()
