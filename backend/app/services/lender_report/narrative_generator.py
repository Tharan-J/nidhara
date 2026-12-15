"""Language-aware, business-agnostic narrative generator for Nidhara Lender Assessment Reports."""

from __future__ import annotations

from dataclasses import dataclass
import json
import random
import re
import time
from typing import Any, Callable
from pydantic import BaseModel, Field, ValidationError

from app.core.config import get_settings
from app.core.logging import get_logger
from app.llm.gemini_adapter import classify_gemini_error
from app.schemas.lender_report import (
    FieldLocalizationOutput,
    LenderNarrativeOutput,
    LocalizedPair,
)
from app.services.lender_report.charts import fmt_inr
from app.services.lender_report.i18n import FINANCIAL_GLOSSARY, LanguagePack, get_language_pack
from app.services.lender_report.i18n.glossary import (
    FORBIDDEN_TERM_SUBSTITUTIONS,
    PROTECTED_OFFICIAL_TERMS,
    REGISTRATION_CONTEXT_CUES,
)

logger = get_logger(__name__)

_FORBIDDEN_INTERNAL_TOKENS = (
    "bravest",
    "unverified_post_bravest",
    "not_assessable",
    "insufficient_evidence",
    "potentially_eligible",
    "find_",
    "ver_case_",
    "cexec_",
    "cdos_",
)


class NarrativeGenerationError(RuntimeError):
    """Raised when structured narrative generation fails validation or safety checks."""


class LenderNarrativeContext(BaseModel):
    """Persisted, deterministic Case Agent context passed to the narrative generator."""

    applicant_name: str
    business_name: str
    business_category: str
    location: str
    products_services: str
    registrations: str
    bookkeeping_method: str
    operating_months: int
    period_span: str
    requested_amount_display: str
    requested_tenure_months: int
    proposed_interest_rate_pct: float
    loan_purpose: str

    suppliers_count: int = 0
    supplier_names: list[str] = Field(default_factory=list)
    sales_invoices_count: int = 0
    customer_names_count: int = 0
    orders_count: int = 0
    orders_total_display: str = ""
    fulfilled_orders_display: str = ""
    in_progress_orders_display: str = ""
    fulfilled_orders_pct: float = 0.0

    related_parties: list[str] = Field(default_factory=list)
    household_monthly_display: str = ""
    opening_inventory_display: str = ""
    closing_inventory_display: str = ""

    # Deterministic financial metrics (read-only)
    accrual_revenue_display: str
    excluded_purchase_bills_display: str
    cash_inflows_display: str
    avg_monthly_inflow_display: str
    observed_months_count: int
    highest_month_label: str = ""
    highest_month_display: str = ""
    lowest_month_label: str = ""
    lowest_month_display: str = ""
    unattributed_credits_display: str
    cogs_display: str
    gross_profit_display: str
    gross_profit_numeric: float | None = None
    gross_margin_pct: str = "N/A"
    cash_outflows_display: str
    cash_cogs_display: str
    cash_opex_display: str
    existing_monthly_debt_display: str
    existing_debt_instruments: list[str] = Field(default_factory=list)
    related_party_borrowings: list[str] = Field(default_factory=list)
    proposed_emi_display: str
    total_indicative_obligations_display: str
    ocs_status: str = ""
    oacads_status: str = ""
    dscr_status: str = ""
    missing_records: list[str] = Field(default_factory=list)
    scheme_summaries: list[str] = Field(default_factory=list)


def build_narrative_system_prompt(language_code: str, language_name: str) -> str:
    """Build the reusable, business-agnostic, language-aware system prompt."""
    glossary_terms = {
        concept: terms.get(language_code, terms.get("en", concept))
        for concept, terms in FINANCIAL_GLOSSARY.items()
    }
    glossary_json = json.dumps(glossary_terms, ensure_ascii=False)
    return f"""You are a senior MSME Credit Appraisal Analyst preparing an official MSME Applicant & Business Financial Assessment Report for a lending institution.

TARGET REPORT LANGUAGE:
- Language Code: {language_code}
- Language Name: {language_name}
- Standard Financial Terminology Reference: {glossary_json}

MANDATORY INSTRUCTIONS:
1. Write the ENTIRE narrative strictly in {language_name} ({language_code}). Do not leave English sentences or headings in regional-language reports.
2. Use natural, formal, professional banking and MSME credit-appraisal language suitable for bank officers and MSME applicants.
3. Understand the applicant's ACTUAL business category (`business_category`) and `products_services` from the provided JSON context before describing the enterprise.
4. Describe ONLY the products, services, operations, customers, suppliers, orders, and debt instruments present in the supplied assessment context.
5. NEVER assume the applicant operates a tailoring, textile, garment, retail, manufacturing, or any other specific business unless explicitly stated in the supplied context.
6. Present positive, documented business strengths and verified operating continuity first, followed by balanced financial observations.
7. Explain financial limitations, partial channel coverage, and unattributed bank credits neutrally and honestly without accusatory or fraud-oriented framing.
8. NEVER invent applicant details, establishment dates, revenue, customers, suppliers, assets, liabilities, or scheme eligibility.
9. NEVER convert missing or unavailable data into zero. State clearly when records were not available or not established.
10. Preserve the exact distinction between owner-reported information and documented/third-party-supported records.
11. FINANCIAL INTEGRITY CONSTRAINT: NEVER calculate, recalculate, or alter Revenue, COGS, Gross Profit, Gross Margin, Operating Cash Surplus, OACADS, EMI, DSCR, Outstanding Liabilities, or Scheme Eligibility results. Explain ONLY the exact numbers provided in the context.
12. NEVER expose internal verification agent names ("Bravest"), finding IDs (`find_...`), internal version/execution/dossier IDs (`ver_case_...`, `cexec_...`, `cdos_...`), internal graph versions, or raw status codes (`NOT_ASSESSABLE`, `UNVERIFIED_POST_BRAVEST`, `INSUFFICIENT_EVIDENCE`, `POTENTIALLY_ELIGIBLE`).
13. Avoid unnecessary English phrases when generating regional-language (`ta`, `ml`, `hi`, `kn`, `te`) narratives.
14. PROTECTED OFFICIAL TERMS — NEVER translate, paraphrase, or transliterate these official names/acronyms into unrelated ordinary-language words (for example, NEVER replace "Udyam" with Tamil "உத்வேகம்" or Hindi "उद्यमशीलता"): {", ".join(PROTECTED_OFFICIAL_TERMS)}. Keep each protected term in its official form (regional-language explanatory words may surround it), and preserve all personal names, business names, supplier/lender names, registration numbers, order IDs, and exact INR amounts verbatim.
15. Also populate `localized_loan_purpose`, `localized_business_activity`, `localized_products_services`, `localized_bookkeeping_method`, `localized_related_party_roles`, and `localized_debt_types` in {language_name} ({language_code}), translating generic descriptive text while preserving proper nouns and identifiers verbatim.

Return ONLY valid JSON matching the required `LenderNarrativeOutput` schema."""


def _all_narrative_fields(output: LenderNarrativeOutput) -> list[str]:
    return [
        *output.executive_summary_points,
        output.applicant_profile_note,
        output.business_profile_note,
        output.operations_narrative,
        output.revenue_narrative,
        output.profitability_narrative,
        output.cashflow_narrative,
        output.assets_liabilities_scheme_narrative,
        output.overall_business_summary,
        output.overall_financial_position,
        output.recommended_additional_info,
        output.orders_chart_interpretation,
        output.monthly_sales_chart_interpretation,
        output.revenue_comp_chart_interpretation,
        output.profitability_chart_interpretation,
        output.obligations_chart_interpretation,
        output.localized_loan_purpose,
        output.localized_business_activity,
        output.localized_products_services,
        output.localized_bookkeeping_method,
        *(p.translated for p in output.localized_related_party_roles),
        *(p.translated for p in output.localized_debt_types),
    ]


def _all_narrative_text(output: LenderNarrativeOutput) -> str:
    return " ".join(_all_narrative_fields(output))


def _assert_no_internal_leakage(output: LenderNarrativeOutput) -> None:
    """Reject any narrative containing internal system/Bravest tokens."""
    combined = _all_narrative_text(output).lower()
    for tok in _FORBIDDEN_INTERNAL_TOKENS:
        if tok in combined:
            raise NarrativeGenerationError(f"Generated narrative leaked forbidden internal token '{tok}'.")


def _assert_protected_terms_preserved(
    context: LenderNarrativeContext,
    output: LenderNarrativeOutput,
) -> None:
    """Reject erroneous LLM substitutions/transliterations of protected official terms in official context."""
    ctx_blob = " ".join([context.registrations, *context.scheme_summaries]).lower()
    for protected_term, bad_subs in FORBIDDEN_TERM_SUBSTITUTIONS.items():
        if protected_term.lower() not in ctx_blob:
            continue
        for field_text in _all_narrative_fields(output):
            for sentence in re.split(r"[.!?\n]+", field_text):
                for bad in bad_subs:
                    for match in re.finditer(re.escape(bad), sentence):
                        win_start = max(0, match.start() - 60)
                        win_end = min(len(sentence), match.end() + 60)
                        window = sentence[win_start:win_end].lower()
                        if any(cue in window for cue in REGISTRATION_CONTEXT_CUES):
                            raise NarrativeGenerationError(
                                f"Protected official term '{protected_term}' was erroneously substituted with '{bad}' in registration context."
                            )


def _extract_retry_after_seconds(exc: Exception) -> float | None:
    """Extract Retry-After header seconds if exposed on an exception or response."""
    for obj in (exc, getattr(exc, "response", None)):
        if obj is None:
            continue
        headers = getattr(obj, "headers", None)
        if isinstance(headers, dict):
            for k, v in headers.items():
                if str(k).lower() == "retry-after":
                    try:
                        return max(0.0, float(v))
                    except (TypeError, ValueError):
                        pass
    m = re.search(r"retry[-_\s]after[:\s]+(\d+(?:\.\d+)?)", str(exc), re.IGNORECASE)
    if m:
        return max(0.0, float(m.group(1)))
    return None


def _invoke_gemini_narrative(
    system_prompt: str,
    context_json: str,
    *,
    client: Any | None = None,
    sleeper: Callable[[float], None] = time.sleep,
    max_attempts: int = 3,
    base_delay_s: float = 1.5,
    max_delay_s: float = 12.0,
    response_schema: type[BaseModel] = LenderNarrativeOutput,
    user_prompt_prefix: str = "Generate the structured lender report narratives for this persisted MSME assessment:",
) -> dict[str, Any]:
    """Invoke Gemini structured JSON generation with bounded retry on transient errors."""
    from google import genai
    from google.genai import types

    settings = get_settings()
    general_key = settings.gemini_api_key_general or settings.gemini_api_key
    if client is None and (not general_key or general_key == "your-gemini-api-key"):
        raise NarrativeGenerationError("GEMINI_API_KEY_GENERAL / GEMINI_API_KEY is not configured.")

    if client is None:
        http_opts = types.HttpOptions(
            timeout=int(settings.gemini_request_timeout_seconds * 1000),
            retry_options=types.HttpRetryOptions(attempts=1),
        )
        client = genai.Client(api_key=general_key, http_options=http_opts)

    attempts = max(1, min(max_attempts, 3))
    last_exc: Exception | None = None

    for attempt in range(1, attempts + 1):
        try:
            response = client.models.generate_content(
                model=settings.gemini_model,
                contents=f"{user_prompt_prefix}\n\n{context_json}",
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=0.1,
                    max_output_tokens=min(settings.gemini_max_output_tokens, 4096),
                    response_mime_type="application/json",
                    response_schema=response_schema,
                ),
            )
            text = (response.text or "").strip()
            if not text:
                raise NarrativeGenerationError("Gemini returned an empty narrative response.")
            parsed = json.loads(text)
            logger.info(
                "Lender narrative Gemini request succeeded",
                extra={"attempt": attempt, "max_attempts": attempts, "outcome": "success"},
            )
            return parsed
        except (NarrativeGenerationError, json.JSONDecodeError, ValidationError) as exc:
            logger.warning(
                "Lender narrative Gemini request failed with non-retryable response/schema error",
                extra={"attempt": attempt, "max_attempts": attempts, "error_category": type(exc).__name__, "outcome": "permanent_error"},
            )
            raise
        except Exception as exc:
            last_exc = exc
            cls = classify_gemini_error(exc)
            retry_after = _extract_retry_after_seconds(exc) or cls.google_retry_delay_s
            logger.warning(
                "Lender narrative Gemini request error",
                extra={
                    "attempt": attempt,
                    "max_attempts": attempts,
                    "error_category": cls.error_category,
                    "status_code": cls.status_code,
                    "retryable": cls.retryable,
                    "outcome": "retrying" if (cls.retryable and attempt < attempts) else "failed",
                },
            )
            if not cls.retryable or attempt >= attempts:
                raise
            if retry_after is not None:
                delay = min(max_delay_s, max(0.0, retry_after))
            else:
                delay = min(max_delay_s, base_delay_s * (2 ** (attempt - 1)) + random.uniform(0.0, 0.5))
            if delay > 0:
                sleeper(delay)

    assert last_exc is not None
    raise last_exc


def _join_list(items: list[str]) -> str:
    return ", ".join(items)


_MISSING_RECORD_LABELS: dict[str, dict[str, str]] = {
    "en": {
        "cash_upi": "itemized daily cash-sales and UPI/POS receipt records",
        "debt_schedule": "loan repayment schedules or bank-debited EMI statements",
        "tax_maint": "tax and equipment maintenance expense records",
        "unlinked_credits": "customer-level attribution for unlinked bank credits",
    },
    "ta": {
        "cash_upi": "தினசரி ரொக்க மற்றும் UPI/POS விற்பனைப் பதிவுகள்",
        "debt_schedule": "கடன் தவணை அட்டவணை அல்லது வங்கி EMI அறிக்கைகள்",
        "tax_maint": "வரி மற்றும் உபகரண பராமரிப்பு செலவு பதிவுகள்",
        "unlinked_credits": "ரசீது இணைப்பில்லாத வங்கி வரவுகளுக்கான வாடிக்கையாளர் விவரங்கள்",
    },
    "ml": {
        "cash_upi": "പ്രതിദിന ക്യാഷ്, UPI/POS വിൽപ്പന രേഖകൾ",
        "debt_schedule": "വായ്പാ തിരിച്ചടവ് പട്ടിക അല്ലെങ്കിൽ ബാങ്ക് EMI സ്റ്റേറ്റ്‌മെന്റുകൾ",
        "tax_maint": "നികുതി, ഉപകരണ അറ്റകുറ്റപ്പണി ചെലവ് രേഖകൾ",
        "unlinked_credits": "ബിൽ ബന്ധമില്ലാത്ത ബാങ്ക് വരവുകളുടെ ഉപഭോക്തൃ വിവരങ്ങൾ",
    },
    "hi": {
        "cash_upi": "दैनिक नकद एवं UPI/POS बिक्री अभिलेख",
        "debt_schedule": "ऋण चुकौती अनुसूची या बैंक EMI विवरण",
        "tax_maint": "कर एवं उपकरण रखरखाव व्यय अभिलेख",
        "unlinked_credits": "बिना चालान वाली बैंक जमा का ग्राहक-स्तर विवरण",
    },
    "kn": {
        "cash_upi": "ದೈನಂದಿನ ನಗದು ಮತ್ತು UPI/POS ಮಾರಾಟ ದಾಖಲೆಗಳು",
        "debt_schedule": "ಸಾಲ ಮರುಪಾವತಿ ವೇಳಾಪಟ್ಟಿ ಅಥವಾ ಬ್ಯಾಂಕ್ EMI ಹೇಳಿಕೆಗಳು",
        "tax_maint": "ತೆರಿಗೆ ಮತ್ತು ಉಪಕರಣ ನಿರ್ವಹಣಾ ವೆಚ್ಚದ ದಾಖಲೆಗಳು",
        "unlinked_credits": "ಇನ್‌ವಾಯ್ಸ್ ಸಂಪರ್ಕವಿಲ್ಲದ ಬ್ಯಾಂಕ್ ಕ್ರೆಡಿಟ್‌ಗಳ ಗ್ರಾಹಕ ವಿವರಗಳು",
    },
    "te": {
        "cash_upi": "రోజువారీ నగదు మరియు UPI/POS అమ్మకపు రికార్డులు",
        "debt_schedule": "రుణ తిరిగి చెల్లింపు షెడ్యూల్ లేదా బ్యాಂక్ EMI స్టేట్‌మెంట్లు",
        "tax_maint": "పన్ను మరియు పరికరాల నిర్వహణ ఖర్చుల రికార్డులు",
        "unlinked_credits": "ఇన్‌వాయిస్ అనుసంధానం లేని బ్యాంక్ క్రెడిట్‌ల కస్టమర్ వివరాలు",
    },
}


def _localize_missing_records(codes: list[str], lang: str) -> str:
    if lang not in _MISSING_RECORD_LABELS:
        raise NarrativeGenerationError(f"Fallback missing-record labels are not supported for language '{lang}'.")
    labels = _MISSING_RECORD_LABELS[lang]
    resolved = [labels.get(c, c) for c in codes]
    if not resolved:
        resolved = [labels["cash_upi"], labels["debt_schedule"], labels["tax_maint"]]
    return "; ".join(resolved)


def _build_data_driven_fallback(ctx: LenderNarrativeContext, pack: LanguagePack) -> LenderNarrativeOutput:
    """Build a business-agnostic, data-driven multilingual fallback strictly from ctx."""
    lang = pack.code
    supps = f" ({_join_list(ctx.supplier_names)})" if ctx.supplier_names else ""
    orders_phrase_en = (
        f" Customer orders totaling {ctx.orders_total_display} are also recorded ({ctx.fulfilled_orders_display} fulfilled; {ctx.in_progress_orders_display} in progress)."
        if ctx.orders_count > 0
        else ""
    )
    inv_phrase_en = (
        f" Owner-reported inventory is {ctx.opening_inventory_display} opening and {ctx.closing_inventory_display} closing."
        if ctx.opening_inventory_display
        else ""
    )
    rp_phrase_en = (
        f" Related-party borrowing ({_join_list(ctx.related_party_borrowings)}) is also reported separately without a fixed monthly installment."
        if ctx.related_party_borrowings
        else ""
    )
    debt_desc_en = _join_list(ctx.existing_debt_instruments) if ctx.existing_debt_instruments else "reported debt facilities"
    missing_loc = _localize_missing_records(ctx.missing_records, lang)
    is_neg_margin = ctx.gross_profit_numeric is not None and ctx.gross_profit_numeric < 0

    if lang == "en":
        def _is_avail(val: str) -> bool:
            v = (val or "").strip().lower()
            return bool(v) and v not in {"not calculable", "not available", "not established", "n/a", "unknown"}

        biz_label = ctx.business_name or "The enterprise"
        loc_phrase = f" in {ctx.location}" if _is_avail(ctx.location) else ""
        cat_phrase = f", a {ctx.business_category} enterprise" if _is_avail(ctx.business_category) else ""
        exec_pts: list[str] = []
        if ctx.applicant_name and ctx.business_name:
            exec_pts.append(f"Applicant & Business: {ctx.applicant_name} operates {ctx.business_name}{cat_phrase}{loc_phrase}.")
        elif ctx.business_name:
            exec_pts.append(f"Business Overview: {ctx.business_name}{cat_phrase}{loc_phrase}.")
        if ctx.operating_months > 0:
            exec_pts.append(f"Operating Continuity: The enterprise shows {ctx.operating_months} months of observed activity ({ctx.period_span}).")
        if ctx.sales_invoices_count > 0 and _is_avail(ctx.accrual_revenue_display):
            exec_pts.append(f"Documented Sales: {ctx.sales_invoices_count} sales invoices totaling {ctx.accrual_revenue_display} are documented.{orders_phrase_en}")
        if _is_avail(ctx.cash_inflows_display):
            exec_pts.append(f"Bank-Derived Cash Inflows: Observed operating cash inflows total {ctx.cash_inflows_display}.")
        if _is_avail(ctx.gross_profit_display):
            margin_part = f" ({ctx.gross_margin_pct}% margin)" if _is_avail(ctx.gross_margin_pct) else ""
            exec_pts.append(f"Gross Position: Accrual gross profit is {ctx.gross_profit_display}{margin_part}.")
        if _is_avail(ctx.existing_monthly_debt_display):
            exec_pts.append(f"Existing Obligations: Monthly debt service is {ctx.existing_monthly_debt_display}/month ({debt_desc_en}).{rp_phrase_en}")
        if _is_avail(ctx.requested_amount_display) and ctx.requested_amount_display != "₹0":
            exec_pts.append(f"Proposed Financing: Requested facility of {ctx.requested_amount_display} over {ctx.requested_tenure_months} months (indicative EMI: {ctx.proposed_emi_display}/month).")
        while len(exec_pts) < 3:
            exec_pts.append("Assessment Summary: Findings below reflect only verified and owner-declared records currently available.")

        app_note = (
            f"{ctx.applicant_name} is the proprietor of {biz_label}{loc_phrase}."
            if ctx.applicant_name
            else "Applicant details reflect information currently established in the record."
        )
        biz_note = (
            f"{biz_label} operates{loc_phrase}"
            + (f" in {ctx.business_category}" if _is_avail(ctx.business_category) else "")
            + (f" ({ctx.products_services})" if _is_avail(ctx.products_services) else "")
            + "."
        )
        ops_note = (
            f"{biz_label} shows {ctx.operating_months} observed months ({ctx.period_span})."
            if ctx.operating_months > 0
            else "Operational details below reflect currently available records."
        )
        cf_note = (
            f"Bank-linked operating inflows total {ctx.cash_inflows_display}."
            if _is_avail(ctx.cash_inflows_display)
            else "Cash-flow indicators below reflect currently available records."
        )
        overall_sum = (
            f"{biz_label} is an enterprise{loc_phrase}"
            + (f" with {ctx.operating_months} months of observed continuity" if ctx.operating_months > 0 else "")
            + "."
        )
        fin_parts: list[str] = []
        if _is_avail(ctx.cash_inflows_display):
            fin_parts.append(f"{ctx.cash_inflows_display} in bank-linked inflows")
        if _is_avail(ctx.gross_profit_display):
            fin_parts.append(f"{ctx.gross_profit_display} in accrual gross position")
        if _is_avail(ctx.existing_monthly_debt_display):
            fin_parts.append(f"{ctx.existing_monthly_debt_display}/month in reported debt service")
        overall_fin = (
            f"Available records establish {', '.join(fin_parts)}."
            if fin_parts
            else "Financial indicators are presented where supporting records are available."
        )
        return LenderNarrativeOutput(
            executive_summary_points=exec_pts[:10],
            applicant_profile_note=app_note,
            business_profile_note=biz_note,
            operations_narrative=ops_note,
            revenue_narrative="Recorded revenue distinguishes bank-derived inflows, invoice-backed sales, and owner-declared estimates.",
            profitability_narrative="Profitability figures reflect available documented revenue, purchases, and owner-declared expenses.",
            cashflow_narrative=cf_note,
            assets_liabilities_scheme_narrative="Reported assets, liabilities, and applicable schemes are summarized below.",
            overall_business_summary=overall_sum,
            overall_financial_position=overall_fin,
            recommended_additional_info="Pending assessment items are summarized at the end of this report.",
            orders_chart_interpretation=f"Fulfilled orders account for {ctx.fulfilled_orders_pct}% of documented order value; in-progress orders are excluded from completed sales revenue." if ctx.orders_count > 0 else "",
            monthly_sales_chart_interpretation=f"Observed monthly receipts averaged {ctx.avg_monthly_inflow_display}/month across {ctx.observed_months_count} months, peaking in {ctx.highest_month_label} ({ctx.highest_month_display}) with a low in {ctx.lowest_month_label} ({ctx.lowest_month_display})." if ctx.observed_months_count > 0 else "",
            revenue_comp_chart_interpretation="Revenue components are separated by provenance to prevent double-counting.",
            profitability_chart_interpretation=pack.t("ch_prof_interp") if is_neg_margin else pack.t("ch_prof_interp_pos"),
            obligations_chart_interpretation=f"Combined indicative monthly debt obligations total {ctx.total_indicative_obligations_display}/month." if _is_avail(ctx.total_indicative_obligations_display) else "",
        )

    # Regional-language data-driven fallback using localized templates without business-specific assumptions
    if lang not in _REGIONAL_FALLBACK_TEMPLATES:
        raise NarrativeGenerationError(f"Fallback narrative template is not supported for language '{lang}'.")
    templates = _REGIONAL_FALLBACK_TEMPLATES[lang]
    ord_txt = (
        templates["ord_part"].format(
            orders_total=ctx.orders_total_display,
            fulfilled=ctx.fulfilled_orders_display,
            in_prog=ctx.in_progress_orders_display,
        )
        if ctx.orders_count > 0
        else ""
    )
    inv_txt = (
        templates["inv_part"].format(open_inv=ctx.opening_inventory_display, close_inv=ctx.closing_inventory_display)
        if ctx.opening_inventory_display
        else ""
    )
    rp_txt = templates["rp_part"].format(rp=_join_list(ctx.related_party_borrowings)) if ctx.related_party_borrowings else ""
    exec_pts = [
        templates["e1"].format(applicant=ctx.applicant_name, business=ctx.business_name, btype=ctx.business_category, location=ctx.location),
        templates["e2"].format(months=ctx.operating_months, span=ctx.period_span, products=ctx.products_services),
        templates["e3"].format(inv_count=ctx.sales_invoices_count, acc_rev=ctx.accrual_revenue_display, ord_part=ord_txt),
        templates["e4"].format(supp_count=ctx.suppliers_count, supps=supps, inv_part=inv_txt),
        templates["e5"].format(
            cash_in=ctx.cash_inflows_display,
            uncl=ctx.unattributed_credits_display,
            acc_rev=ctx.accrual_revenue_display,
            cogs=ctx.cogs_display,
            gp=ctx.gross_profit_display,
            margin=ctx.gross_margin_pct,
        ),
        templates["e6"].format(debt=ctx.existing_monthly_debt_display, rp_part=rp_txt),
        templates["e7"].format(
            req_amt=ctx.requested_amount_display,
            tenure=ctx.requested_tenure_months,
            emi=ctx.proposed_emi_display,
            total_debt=ctx.total_indicative_obligations_display,
        ),
        templates["e8"].format(missing=missing_loc),
    ]
    rp_pairs, debt_pairs = _fallback_localized_pairs(ctx, lang)
    return LenderNarrativeOutput(
        executive_summary_points=exec_pts,
        applicant_profile_note=templates["app_note"].format(applicant=ctx.applicant_name, business=ctx.business_name, location=ctx.location),
        business_profile_note=templates["biz_note"].format(business=ctx.business_name, btype=ctx.business_category, products=ctx.products_services, location=ctx.location, months=ctx.operating_months),
        operations_narrative=templates["ops"].format(business=ctx.business_name, months=ctx.operating_months, span=ctx.period_span, supp_count=ctx.suppliers_count, supps=supps, products=ctx.products_services),
        revenue_narrative=pack.t("rev_narrative"),
        profitability_narrative=templates["prof_note"],
        cashflow_narrative=templates["cf_note"].format(cash_in=ctx.cash_inflows_display, emi=ctx.proposed_emi_display, debt=ctx.existing_monthly_debt_display),
        assets_liabilities_scheme_narrative=templates["als_note"],
        overall_business_summary=templates["ov_biz"].format(business=ctx.business_name, btype=ctx.business_category, location=ctx.location, months=ctx.operating_months, supp_count=ctx.suppliers_count, acc_rev=ctx.accrual_revenue_display),
        overall_financial_position=templates["ov_fin"].format(cash_in=ctx.cash_inflows_display, gp=ctx.gross_profit_display, uncl=ctx.unattributed_credits_display, debt=ctx.existing_monthly_debt_display),
        recommended_additional_info=templates["ov_rec"].format(missing=missing_loc),
        orders_chart_interpretation=pack.t("ch_orders_interp", pct=ctx.fulfilled_orders_pct) if ctx.orders_count > 0 else "",
        monthly_sales_chart_interpretation=pack.t(
            "ch_sales_interp",
            avg=ctx.avg_monthly_inflow_display,
            count=ctx.observed_months_count,
            max_m=ctx.highest_month_label,
            max_v=ctx.highest_month_display,
            min_m=ctx.lowest_month_label,
            min_v=ctx.lowest_month_display,
        ) if ctx.observed_months_count > 0 else "",
        revenue_comp_chart_interpretation=pack.t("ch_revcomp_interp"),
        profitability_chart_interpretation=pack.t("ch_prof_interp") if is_neg_margin else pack.t("ch_prof_interp_pos"),
        obligations_chart_interpretation=pack.t("ch_ob_interp", total=ctx.total_indicative_obligations_display),
        localized_related_party_roles=rp_pairs,
        localized_debt_types=debt_pairs,
    )


_REGIONAL_FALLBACK_TEMPLATES: dict[str, dict[str, str]] = {
    "ta": {
        "ord_part": " மேலும் {orders_total} மதிப்புள்ள ஆர்டர்கள் பதிவாகி, அதில் {fulfilled} நிறைவேற்றப்பட்டு, {in_prog} செயல்பாட்டில் உள்ளன.",
        "inv_part": " உரிமையாளர் தெரிவித்தபடி ஆரம்ப சரக்கு {open_inv} ஆகவும் இறுதி சரக்கு {close_inv} ஆகவும் உள்ளது.",
        "rp_part": " கூடுதலாக {rp} நிலையான மாதாந்திர தவணை இன்றி தனித்தனியாகப் பதிவாகியுள்ளது.",
        "e1": "1. விண்ணப்பதாரர் மற்றும் வணிக அறிமுகம்: {applicant} அவர்கள் {location} பகுதியில் {business} என்ற {btype} நிறுவனத்தை நடத்தி வருகிறார்.",
        "e2": "2. வணிக செயல்பாடு மற்றும் தொடர்ச்சி: இந்த நிறுவனம் {months} மாதங்களில் ({span}) தொடர்ச்சியான வங்கி மற்றும் வணிக செயல்பாட்டைக் கொண்டுள்ளது; {products} வழங்குகிறது.",
        "e3": "3. ஆவணப்படுத்தப்பட்ட விற்பனை மற்றும் ஆர்டர்கள்: வழங்கப்பட்ட ஆவணங்களில் {acc_rev} மதிப்புள்ள {inv_count} விற்பனை ரசீதுகள் பதிவாகியுள்ளன.{ord_part}",
        "e4": "4. சப்ளையர்கள் மற்றும் வணிக வளங்கள்: இந்த வணிகம் {supp_count} சப்ளையர்களுடன்{supps} தொடர்ந்து வர்த்தகம் செய்கிறது.{inv_part}",
        "e5": "5. நிதி செயல்திறன்: வங்கி வழியான செயல்பாட்டு ரொக்க வரவு {cash_in} ஆகும்; மேலும் {uncl} வங்கி வரவுகளுக்கு ரசீது இணைப்பு இல்லை. விற்பனை ரசீதுகள் ({acc_rev}) மற்றும் விற்பனைப் பொருள் செலவு ({cogs}) அடிப்படையில் மொத்த நிலை {gp} ({margin}% லாப விகிதம்) ஆகும்.",
        "e6": "6. தற்போதுள்ள நிதிப் பொறுப்புகள்: உரிமையாளர் தெரிவித்தபடி மாதக் கடன் தவணை {debt}/மாதம் ஆகும்.{rp_part}",
        "e7": "7. முன்மொழியப்பட்ட கடன் தேவை: {tenure} மாதங்களுக்கு கோரப்பட்ட {req_amt} கடனுக்கான மாதாந்திர தவணை (EMI) {emi}/மாதம் ஆகும் (மொத்த மாதாந்திர பொறுப்பு {total_debt}/மாதம்).",
        "e8": "8. கூடுதல் தகவல் தேவைப்படும் பகுதிகள்: {missing} கிடைத்தால் முழுமையான ரொக்க ஓட்ட மதிப்பீட்டை மேற்கொள்ள முடியும்.",
        "app_note": "{applicant} அவர்கள் {location} பகுதியில் செயல்படும் {business} நிறுவனத்தின் உரிமையாளராகப் பதிவாகியுள்ளார்.",
        "biz_note": "{business} என்பது {location} பகுதியில் {btype} ({products}) செயல்பாட்டில் {months} மாத வங்கித் தொடர்ச்சியுடன் இயங்கும் நிறுவனமாகும்.",
        "ops": "{business} நிறுவனம் {months} மாதங்களில் ({span}) தொடர்ந்து செயல்பட்டு, {supp_count} சப்ளையர்களிடமிருந்து{supps} உள்ளீடுகளைப் பெற்று {products} வழங்குகிறது.",
        "prof_note": "உரிமையாளர் தெரிவித்த சரக்கு மற்றும் ஆவணப்படுத்தப்பட்ட கொள்முதல் பில்களின் அடிப்படையில் மொத்த லாப நிலை கணக்கிடப்பட்டுள்ளது.",
        "cf_note": "வங்கி இணைக்கப்பட்ட செயல்பாட்டு வரவு {cash_in} ஆகும்; தற்போதுள்ள மாதக் கடன் {debt}/மாதம் மற்றும் புதிய EMI {emi}/மாதம் ஆகும்.",
        "als_note": "பதிவு செய்யப்பட்ட சொத்துக்கள், கடன் பொறுப்புகள் மற்றும் அரசு திட்டப் பொருத்தம் கீழே தொகுக்கப்பட்டுள்ளன.",
        "ov_biz": "{business} என்பது {location} பகுதியில் {months} மாதங்கள் தொடர்ச்சியான வங்கி செயல்பாடு, {supp_count} சப்ளையர்கள் மற்றும் {acc_rev} விற்பனை ரசீதுகள் கொண்ட {btype} நிறுவனம் ஆகும்.",
        "ov_fin": "கிடைக்கும் ஆவணங்களில் {cash_in} வங்கி செயல்பாட்டு வரவும், {gp} மொத்த நிலையும், {uncl} ரசீது இணைப்பற்ற வங்கி வரவுகளும், {debt}/மாதம் உரிமையாளர் தெரிவித்த கடன் தவணையும் பதிவாகியுள்ளன. முழுமையான விற்பனை மற்றும் செலவுப் பதிவுகள் கிடைத்த பிறகே DSCR கணக்கிட முடியும்.",
        "ov_rec": "முழுமையான நிதி மதிப்பீட்டிற்கு கடன் வழங்குநர் பின்வருவனவற்றைக் கோரலாம்: {missing}.",
    },
    "ml": {
        "ord_part": " കൂടാതെ {orders_total} മൂല്യമുള്ള ഓർഡറുകളിൽ {fulfilled} പൂർത്തിയാക്കുകയും {in_prog} പുരോഗതിയിലുമാണ്.",
        "inv_part": " ഉടമ അറിയിച്ച പ്രകാരം പ്രാരംഭ സ്റ്റോക്ക് {open_inv} ഉം അവസാന സ്റ്റോക്ക് {close_inv} ഉം ആണ്.",
        "rp_part": " {rp} നിശ്ചിത പ്രതിമാസ തവണയില്ലാതെ പ്രത്യേകം രേഖപ്പെടുത്തിയിട്ടുണ്ട്.",
        "e1": "1. അപേക്ഷകനും ബിസിനസ്സ് പരിചയവും: {applicant} {location} കേന്ദ്രീകരിച്ച് {business} എന്ന {btype} സ്ഥാപനം നടത്തുന്നു.",
        "e2": "2. പ്രവർത്തന തുടർച്ച: സ്ഥാപനം {months} മാസങ്ങളിൽ ({span}) തുടർച്ചയായ ബാങ്കിംഗ്, വ്യാപാര പ്രവർത്തനങ്ങൾ നടത്തിയിട്ടുണ്ട്; {products} നൽകുന്നു.",
        "e3": "3. രേഖപ്പെടുത്തിയ വിൽപ്പനയും ഓർഡറുകളും: നൽകിയ രേഖകളിൽ {acc_rev} മൂല്യമുള്ള {inv_count} വിൽപ്പന ബില്ലുകൾ രേഖപ്പെടുത്തിയിട്ടുണ്ട്.{ord_part}",
        "e4": "4. വിതരണക്കാരും വിഭവങ്ങളും: {supp_count} വിതരണക്കാരുമായി{supps} സ്ഥാപനം സജീവമായി പ്രവർത്തിക്കുന്നു.{inv_part}",
        "e5": "5. സാമ്പത്തിക പ്രകടനം: ബാങ്ക് വഴിയുള്ള പ്രവർത്തന പണവരവ് {cash_in} ആണ്; ബിൽ ബന്ധിപ്പിക്കാത്ത {uncl} ബാങ്ക് വരവുകൾ കൂടിയുണ്ട്. വിൽപ്പന ബില്ലുകൾ ({acc_rev}) പ്രകാരം COGS ({cogs}) കിഴിച്ചാൽ മൊത്ത നില {gp} ({margin}% മാർജിൻ) ആണ്.",
        "e6": "6. നിലവിലുള്ള ബാധ്യതകൾ: ഉടമ അറിയിച്ച പ്രതിമാസ വായ്പാ തവണ {debt}/മാസം ആണ്.{rp_part}",
        "e7": "7. നിർദ്ദേശിത വായ്പാ ആവശ്യം: {tenure} മാസത്തേക്ക് ആവശ്യപ്പെട്ട {req_amt} വായ്പയുടെ പ്രതിമാസ EMI {emi}/മാസം ആണ് (ആകെ പ്രതിമാസ ബാധ്യത {total_debt}/മാസം).",
        "e8": "8. കൂടുതൽ വിവരങ്ങൾ ആവശ്യമായ മേഖലകൾ: {missing} ലഭ്യമായാൽ പൂർണ്ണ പണപ്രവാഹ വിലയിരുത്തൽ സാധ്യമാകും.",
        "app_note": "{applicant} {location} കേന്ദ്രീകരിച്ച് പ്രവർത്തിക്കുന്ന {business} സ്ഥാപനത്തിന്റെ ഉടമയായി രേഖപ്പെടുത്തിയിരിക്കുന്നു.",
        "biz_note": "{business} എന്നത് {location} കേന്ദ്രീകരിച്ച് {months} മാസത്തെ ബാങ്കിംഗ് തുടർച്ചയോടെ {btype} ({products}) മേഖലയിൽ പ്രവർത്തിക്കുന്ന സ്ഥാപനമാണ്.",
        "ops": "{business} {months} മാസങ്ങളിൽ ({span}) തുടർച്ചയായി പ്രവർത്തിക്കുകയും {supp_count} വിതരണക്കാരിൽ നിന്ന്{supps} സാമഗ്രികൾ വാങ്ങി {products} നൽകുകയും ചെയ്യുന്നു.",
        "prof_note": "ഉടമ അറിയിച്ച സ്റ്റോക്കും രേഖപ്പെടുത്തിയ വാങ്ങൽ ബില്ലുകളും അടിസ്ഥാനമാക്കി അക്രൂവൽ ലാഭനില കണക്കാക്കിയിരിക്കുന്നു.",
        "cf_note": "ബാങ്ക് വഴിയുള്ള പ്രവർത്തന വരവ് {cash_in} ആണ്; നിലവിലുള്ള തവണ {debt}/മാസം, നിർദ്ദേശിത EMI {emi}/മാസം എന്നിങ്ങനെയാണ്.",
        "als_note": "രേഖപ്പെടുത്തിയ ആസ്തികൾ, വായ്പാ ബാധ്യതകൾ, സർക്കാർ പദ്ധതി യോഗ്യത എന്നിവ ചുവടെ സംഗ്രഹിച്ചിരിക്കുന്നു.",
        "ov_biz": "{business} എന്നത് {location} കേന്ദ്രീകരിച്ച് {months} മാസം തുടർച്ചയായ ബാങ്കിംഗ് പ്രവർത്തനം, {supp_count} വിതരണക്കാർ, {acc_rev} വിൽപ്പന ബില്ലുകൾ എന്നിവയുള്ള {btype} സ്ഥാപനമാണ്.",
        "ov_fin": "ലഭ്യമായ രേഖകളിൽ {cash_in} ബാങ്ക് പ്രവർത്തന വരവും, {gp} മൊത്ത നിലയും, {uncl} ബിൽ ബന്ധമില്ലാത്ത ബാങ്ക് വരവുകളും, {debt}/മാസം ഉടമ അറിയിച്ച വായ്പാ തവണയും കാണിക്കുന്നു. പൂർണ്ണ വിൽപ്പന, ചെലവ് രേഖകൾ ലഭിക്കുമ്പോൾ മാത്രമേ DSCR കണക്കാക്കാനാകൂ.",
        "ov_rec": "പൂർണ്ണ വിലയിരുത്തലിനായി വായ്പാ സ്ഥാപനത്തിന് ഇവ ആവശ്യപ്പെടാം: {missing}.",
    },
    "hi": {
        "ord_part": " इसके अतिरिक्त {orders_total} के ऑर्डर दर्ज हैं, जिनमें से {fulfilled} पूर्ण हो चुके हैं और {in_prog} प्रगति पर हैं।",
        "inv_part": " स्वामी द्वारा प्रारंभिक माल सूची {open_inv} तथा अंतिम माल सूची {close_inv} बताई गई है।",
        "rp_part": " {rp} बिना निश्चित मासिक किस्त के अलग दर्ज है।",
        "e1": "1. आवेदक एवं व्यवसाय परिचय: {applicant} {location} में {btype} उद्यम {business} का संचालन करते हैं।",
        "e2": "2. व्यवसाय गतिविधि एवं निरंतरता: उद्यम ने {months} माह ({span}) में निरंतर बैंकिंग एवं व्यापारिक गतिविधि प्रदर्शित की है और {products} प्रदान करता है।",
        "e3": "3. दर्ज बिक्री एवं ग्राहक ऑर्डर: प्रस्तुत अभिलेखों में {acc_rev} मूल्य के {inv_count} बिक्री चालान दर्ज हैं।{ord_part}",
        "e4": "4. आपूर्तिकर्ता एवं संसाधन: व्यवसाय {supp_count} आपूर्तिकर्ताओं{supps} के साथ सक्रिय व्यापार करता है।{inv_part}",
        "e5": "5. वित्तीय प्रदर्शन: बैंक से जुड़े परिचालन नकद प्रवाह {cash_in} हैं, जबकि {uncl} की अतिरिक्त बैंक जमा का चालान-स्तर पर मिलान नहीं है। दर्ज बिक्री ({acc_rev}) व बिके माल की लागत ({cogs}) के आधार पर सकल स्थिति {gp} ({margin}% मार्जिन) है।",
        "e6": "6. मौजूदा देनदारियां: स्वामी द्वारा सूचित मासिक ऋण किस्त {debt}/माह है।{rp_part}",
        "e7": "7. प्रस्तावित ऋण आवश्यकता: {tenure} माह के लिए {req_amt} ऋण की प्रस्तावित EMI {emi}/माह है (कुल सांकेतिक मासिक दायित्व {total_debt}/माह)।",
        "e8": "8. अतिरिक्त जानकारी हेतु क्षेत्र: {missing} प्राप्त होने पर पूर्ण नकदी-प्रवाह मूल्यांकन संभव होगा।",
        "app_note": "{applicant} {location} में स्थित {business} के स्वामी के रूप में दर्ज हैं।",
        "biz_note": "{business} {location} में {months} माह की बैंकिंग निरंतरता के साथ {btype} ({products}) व्यवसाय संचालित करता है।",
        "ops": "{business} {months} माह ({span}) से निरंतर संचालित है और {supp_count} आपूर्तिकर्ताओं{supps} से सामग्री खरीदकर {products} प्रदान करता है।",
        "prof_note": "स्वामी-सूचित माल सूची और दर्ज खरीद चालानों के आधार पर उपार्जित लाभप्रदता का आकलन किया गया है।",
        "cf_note": "बैंक-संबद्ध परिचालन प्रवाह {cash_in} है; मौजूदा मासिक किस्त {debt}/माह तथा प्रस्तावित EMI {emi}/माह है।",
        "als_note": "परिसंपत्तियां, मौजूदा ऋण दायित्व और सरकारी योजनाओं की सांकेतिक पात्रता नीचे संकलित है।",
        "ov_biz": "{business} {location} में स्थित एक सक्रिय {btype} उद्यम है, जिसके पास {months} माह की निरंतर बैंकिंग गतिविधि, {supp_count} आपूर्तिकर्ता और {acc_rev} के बिक्री चालान हैं।",
        "ov_fin": "उपलब्ध अभिलेख {cash_in} के बैंक-संबद्ध परिचालन प्रवाह, {gp} की सकल स्थिति, {uncl} की बिना चालान वाली जमा और {debt}/माह की स्वामी-सूचित ऋण सेवा दर्शाते हैं। पूर्ण बिक्री एवं व्यय विवरण मिलने पर ही DSCR की गणना संभव है।",
        "ov_rec": "पूर्ण मूल्यांकन हेतु ऋणदाता निम्न जानकारी मांग सकता है: {missing}।",
    },
    "kn": {
        "ord_part": " ಒಟ್ಟು {orders_total} ಮೊತ್ತದ ಗ್ರಾಹಕರ ಆರ್ಡರ್‌ಗಳು ಸಹ ದಾಖಲಾಗಿದ್ದು, ಅವುಗಳಲ್ಲಿ {fulfilled} ಪೂರ್ಣಗೊಂಡಿವೆ ಮತ್ತು {in_prog} ಪ್ರಗತಿಯಲ್ಲಿವೆ.",
        "inv_part": " ಮಾಲೀಕರು ವರದಿ ಮಾಡಿದ ದಾಸ್ತಾನು ಆರಂಭದಲ್ಲಿ {open_inv} ಮತ್ತು ಅಂತ್ಯದಲ್ಲಿ {close_inv} ಆಗಿದೆ.",
        "rp_part": " {rp} ನಿಗದಿತ ಮಾಸಿಕ ಕಂತು ಇಲ್ಲದೆ ಪ್ರತ್ಯೇಕವಾಗಿ ವರದಿ ಮಾಡಲಾಗಿದೆ.",
        "e1": "1. ಅರ್ಜಿದಾರರು ಮತ್ತು ವ್ಯವಹಾರದ ಪರಿಚಯ: {applicant} ಅವರು {location} ನಲ್ಲಿ {btype} ಉದ್ಯಮವಾದ {business} ಅನ್ನು ನಡೆಸುತ್ತಿದ್ದಾರೆ.",
        "e2": "2. ವ್ಯವಹಾರ ಚಟುವಟಿಕೆ ಮತ್ತು ನಿರಂತರತೆ: ಉದ್ಯಮವು {months} ತಿಂಗಳುಗಳಲ್ಲಿ ({span}) ನಿರಂತರ ಬ್ಯಾಂಕಿಂಗ್ ಮತ್ತು ವ್ಯಾಪಾರ ಚಟುವಟಿಕೆಯನ್ನು ತೋರಿಸಿದೆ ಮತ್ತು {products} ಅನ್ನು ಒದಗಿಸುತ್ತದೆ.",
        "e3": "3. ದಾಖಲಿತ ಮಾರಾಟ ಮತ್ತು ಗ್ರಾಹಕರ ಆರ್ಡರ್‌ಗಳು: ಒದಗಿಸಿದ ದಾಖಲೆಗಳಲ್ಲಿ ಒಟ್ಟು {acc_rev} ಮೊತ್ತದ {inv_count} ಮಾರಾಟ ಇನ್‌ವಾಯ್ಸ್‌ಗಳು ದಾಖಲಾಗಿವೆ.{ord_part}",
        "e4": "4. ಪೂರೈಕೆದಾರರು ಮತ್ತು ವ್ಯವಹಾರ ಸಂಪನ್ಮೂಲಗಳು: ವ್ಯವಹಾರವು {supp_count} ಪೂರೈಕೆದಾರರೊಂದಿಗೆ{supps} ಸಕ್ರಿಯ ಸಂಬಂಧವನ್ನು ಹೊಂದಿದೆ.{inv_part}",
        "e5": "5. ಹಣಕಾಸು ಕಾರ್ಯಕ್ಷಮತೆ: ಬ್ಯಾಂಕ್-ಸಂಪರ್ಕಿತ ಕಾರ್ಯಾಚರಣೆ ನಗದು ಒಳಹರಿವು {cash_in} ಆಗಿದೆ, ಆದರೆ ಹೆಚ್ಚುವರಿ {uncl} ಬ್ಯಾಂಕ್ ಕ್ರೆಡಿಟ್‌ಗಳಿಗೆ ಇನ್‌ವಾಯ್ಸ್ ವಿವರಣೆ ಇನ್ನೂ ಲಭ್ಯವಿಲ್ಲ. ದಾಖಲಿತ ಮಾರಾಟ ({acc_rev}) ಮತ್ತು COGS ({cogs}) ಆಧಾರದ ಮೇಲೆ ಒಟ್ಟು ಸ್ಥಿತಿ {gp} ({margin}% ಅಂಚು) ಆಗಿದೆ.",
        "e6": "6. ಪ್ರಸ್ತುತ ಹಣಕಾಸು ಬಾಧ್ಯತೆಗಳು: ಪ್ರಸ್ತುತ ಮಾಸಿಕ ಸಾಲ ಸೇವೆ ತಿಂಗಳಿಗೆ {debt} ಆಗಿದೆ.{rp_part}",
        "e7": "7. ಪ್ರಸ್ತಾವಿತ ಹಣಕಾಸು ಅಗತ್ಯ: {tenure} ತಿಂಗಳ ಅವಧಿಗೆ ವಿನಂತಿಸಿದ {req_amt} ಸಾಲ ಸೌಲಭ್ಯಕ್ಕೆ ಪ್ರಸ್ತಾವಿತ EMI ತಿಂಗಳಿಗೆ {emi} ಆಗಿದೆ (ಒಟ್ಟು ಸೂಚಕ ಮಾಸಿಕ ಬಾಧ್ಯತೆಗಳು ತಿಂಗಳಿಗೆ {total_debt}).",
        "e8": "8. ಹೆಚ್ಚಿನ ಮಾಹಿತಿ ಅಗತ್ಯವಿರುವ ಕ್ಷೇತ್ರಗಳು: {missing} ಲಭ್ಯವಾದರೆ ಸಂಪೂರ್ಣ ನಗದು ಹರಿವು ಮೌಲ್ಯಮಾಪನ ಸಾಧ್ಯವಾಗುತ್ತದೆ.",
        "app_note": "{applicant} ಅವರು {location} ನಲ್ಲಿರುವ {business} ವ್ಯವಹಾರದ ಮಾಲೀಕರಾಗಿ ದಾಖಲಾಗಿದ್ದಾರೆ.",
        "biz_note": "{business} ಎಂಬುದು {location} ನಲ್ಲಿ {months} ತಿಂಗಳ ಬ್ಯಾಂಕಿಂಗ್ ನಿರಂತರತೆಯೊಂದಿಗೆ {btype} ({products}) ಚಟುವಟಿಕೆಯಲ್ಲಿರುವ ಉದ್ಯಮವಾಗಿದೆ.",
        "ops": "{business} ಗಮನಿಸಿದ {months} ತಿಂಗಳುಗಳಲ್ಲಿ ({span}) ನಿರಂತರವಾಗಿ ಕಾರ್ಯನಿರ್ವಹಿಸುತ್ತಿದೆ, {supp_count} ಪೂರೈಕೆದಾರರಿಂದ{supps} ಸಾಮಗ್ರಿಗಳನ್ನು ಖರೀದಿಸಿ {products} ಒದಗಿಸುತ್ತಿದೆ.",
        "prof_note": "ಮಾಲೀಕರು ವರದಿ ಮಾಡಿದ ದಾಸ್ತಾನು ಮತ್ತು ದಾಖಲಿತ ಖರೀದಿ ಬಿಲ್‌ಗಳ ಆಧಾರದ ಮೇಲೆ ಅಕ್ರೂಯಲ್ ಲಾಭದಾಯಕತೆಯನ್ನು ಮೌಲ್ಯಮಾಪನ ಮಾಡಲಾಗಿದೆ.",
        "cf_note": "ಬ್ಯಾಂಕ್-ಸಂಪರ್ಕಿತ ಒಳಹರಿವು {cash_in} ಆಗಿದ್ದು, ಪ್ರಸ್ತುತ ಸಾಲ ಸೇವೆ ತಿಂಗಳಿಗೆ {debt} ಮತ್ತು ಪ್ರಸ್ತಾವಿತ EMI ತಿಂಗಳಿಗೆ {emi} ಆಗಿದೆ.",
        "als_note": "ಆಸ್ತಿಗಳು, ಪ್ರಸ್ತುತ ಸಾಲ ಬಾಧ್ಯತೆಗಳು ಮತ್ತು ಸರ್ಕಾರಿ ಯೋಜನೆಗಳ ಅರ್ಹತೆಯನ್ನು ಕೆಳಗೆ ಸಂಗ್ರಹಿಸಲಾಗಿದೆ.",
        "ov_biz": "{business} ಎಂಬುದು {location} ನಲ್ಲಿರುವ ಸಕ್ರಿಯ {btype} ಉದ್ಯಮವಾಗಿದ್ದು, {months} ತಿಂಗಳ ನಿರಂತರ ಬ್ಯಾಂಕಿಂಗ್ ಚಟುವಟಿಕೆ, {supp_count} ಪೂರೈಕೆದಾರರು ಮತ್ತು {acc_rev} ಮಾರಾಟ ಇನ್‌ವಾಯ್ಸ್‌ಗಳನ್ನು ಹೊಂದಿದೆ.",
        "ov_fin": "ಲಭ್ಯವಿರುವ ದಾಖಲೆಗಳು {cash_in} ಬ್ಯಾಂಕ್ ಒಳಹರಿವು, {gp} ಅಕ್ರೂಯಲ್ ಒಟ್ಟು ಸ್ಥಿತಿ, ವಿವರಣೆ ಇಲ್ಲದ {uncl} ಬ್ಯಾಂಕ್ ಕ್ರೆಡಿಟ್‌ಗಳು ಮತ್ತು ತಿಂಗಳಿಗೆ {debt} ಸಾಲ ಸೇವೆಯನ್ನು ತೋರಿಸುತ್ತವೆ. ಸಂಪೂರ್ಣ ಮಾರಾಟ ಮತ್ತು ವೆಚ್ಚ ದಾಖಲೆಗಳು ಲಭ್ಯವಾಗುವವರೆಗೆ DSCR ಲೆಕ್ಕಾಚಾರ ಸಾಧ್ಯವಿಲ್ಲ.",
        "ov_rec": "ಸಂಪೂರ್ಣ ಮೌಲ್ಯಮಾಪನಕ್ಕೆ ಸಾಲದಾತರು ಇವುಗಳನ್ನು ಕೋರಬಹುದು: {missing}.",
    },
    "te": {
        "ord_part": " మొత్తం {orders_total} విలువగల కస్టమర్ ఆర్డర్లు కూడా నమోదయ్యాయి; వీటిలో {fulfilled} పూర్తయ్యాయి మరియు {in_prog} ప్రగతిలో ఉన్నాయి.",
        "inv_part": " యజమాని నివేదించిన నిల్వ ప్రారంభంలో {open_inv} మరియు ముగింపులో {close_inv} గా ఉంది.",
        "rp_part": " {rp} స్థిర నెలవారీ వాయిదా లేకుండా విడిగా నివేదించబడింది.",
        "e1": "1. దరఖాస్తుదారు మరియు వ్యాపార పరిచయం: {applicant} గారు {location} లో {btype} సంస్థ అయిన {business} ను నిర్వహిస్తున్నారు.",
        "e2": "2. వ్యాపార కార్యకలాపాలు మరియు నిరంతరత: ఈ సంస్థ {months} నెలల్లో ({span}) నిరంతర బ్యాంకింగ్ మరియు వాణిజ్య కార్యకలాపాలను చూపింది మరియు {products} ను అందిస్తోంది.",
        "e3": "3. నమోదైన అమ్మకాలు మరియు కస్టమర్ ఆర్డర్లు: సమర్పించిన రికార్డులలో మొత్తం {acc_rev} విలువగల {inv_count} అమ్మకపు ఇన్‌వాయిస్‌లు నమోదయ్యాయి.{ord_part}",
        "e4": "4. సరఫరాదారులు మరియు వ్యాపార వనరులు: వ్యాపారం {supp_count} మంది సరఫరాదారులతో{supps} క్రియాశీల సంబంధాలను కలిగి ఉంది.{inv_part}",
        "e5": "5. ఆర్థిక పనితీరు: బ్యాంక్-అనుసంధానిత కార్యాచరణ నగదు ఇన్‌ఫ్లోలు {cash_in}, అయితే అదనపు {uncl} బ్యాంక్ క్రెడిట్‌లకు ఇన్‌వాయిస్ స్థాయి వివరణ ఇంకా లేదు. నమోదైన అమ్మకాలు ({acc_rev}) మరియు COGS ({cogs}) ఆధారంగా స్థూల స్థితి {gp} ({margin}% మార్జిన్) గా ఉంది.",
        "e6": "6. ప్రస్తుత ఆర్థిక బాధ్యతలు: ప్రస్తుత నెలవారీ రుణ చెల్లింపు నెలకు {debt}.{rp_part}",
        "e7": "7. ప్రతిపాదిత ఆర్థిక అవసరం: {tenure} నెలల కాలానికి అభ్యర్థించిన {req_amt} రుణ సదుపాయానికి ప్రతిపాదిత EMI నెలకు {emi} (మొత్తం సూచిక నెలవారీ బాధ్యతలు నెలకు {total_debt}).",
        "e8": "8. మరింత సమాచారం అవసరమైన అంశాలు: {missing} అందుబాటులో ఉంటే పూర్తి నగదు ప్రవాహ మదింపు సాధ్యమవుతుంది.",
        "app_note": "{applicant} గారు {location} లో ఉన్న {business} యజమానిగా నమోదయ్యారు.",
        "biz_note": "{business} అనేది {location} లో {months} నెలల బ్యాంకింగ్ నిరంతరతతో {btype} ({products}) కార్యకలాపాలు నిర్వహించే సంస్థ.",
        "ops": "{business} గమనించిన {months} నెలల్లో ({span}) నిరంతరంగా పనిచేస్తోంది, {supp_count} సరఫరాదారుల నుండి{supps} సామగ్రిని కొనుగోలు చేసి {products} అందిస్తోంది.",
        "prof_note": "యజమాని నివేదించిన నిల్వ మరియు నమోదైన కొనుగోలు బిల్లుల ఆధారంగా అక్రూయల్ లాభదాయకత మదింపు చేయబడింది.",
        "cf_note": "బ్యాంక్-అనుసంధానిత ఇన్‌ఫ్లోలు {cash_in} కాగా, ప్రస్తుత రుణ చెల్లింపు నెలకు {debt} మరియు ప్రతిపాదిత EMI నెలకు {emi} గా ఉంది.",
        "als_note": "ఆస్తులు, ప్రస్తుత రుణ బాధ్యతలు మరియు ప్రభుత్వ పథకాల అర్హత క్రింద సంకలనం చేయబడ్డాయి.",
        "ov_biz": "{business} అనేది {location} లోని క్రియాశీల {btype} సంస్థ; ఇది {months} నెలల నిరంతర బ్యాంకింగ్ కార్యకలాపాలు, {supp_count} సరఫరాదారులు మరియు {acc_rev} విలువగల అమ్మకపు ఇన్‌వాయిస్‌లను కలిగి ఉంది.",
        "ov_fin": "అందుబాటులో ఉన్న రికార్డులు {cash_in} బ్యాంక్ ఇన్‌ఫ్లోలు, {gp} అక్రూయల్ స్థూల స్థితి, వివరణ లేని {uncl} బ్యాంక్ క్రెడిట్‌లు మరియు నెలకు {debt} రుణ చెల్లింపును చూపుతాయి. పూర్తి అమ్మకాలు మరియు వ్యయ రికార్డులు అందుబాటులోకి వచ్చే వరకు DSCR లెక్కించలేము.",
        "ov_rec": "పూర్తి మదింపు కోసం రుణదాత వీటిని కోరవచ్చు: {missing}.",
    },
}


_GENERIC_ROLE_LABELS: dict[str, dict[str, str]] = {
    "ta": {"brother lender": "சகோதரர் (கடன் வழங்கியவர்)", "sister lender": "சகோதரி (கடன் வழங்கியவர்)", "spouse": "வாழ்க்கைத் துணைவர்", "related party": "தொடர்புடைய குடும்ப நபர்"},
    "ml": {"brother lender": "സഹോദരൻ (വായ്പ നൽകിയയാൾ)", "sister lender": "സഹോദരി (വായ്പ നൽകിയയാൾ)", "spouse": "പങ്കാളി", "related party": "ബന്ധപ്പെട്ട കുടുംബാംഗം"},
    "hi": {"brother lender": "भाई (ऋणदाता)", "sister lender": "बहन (ऋणदाता)", "spouse": "जीवनसाथी", "related party": "संबंधित पारिवारिक सदस्य"},
    "kn": {"brother lender": "ಸಹೋದರ (ಸಾಲದಾತರು)", "sister lender": "ಸಹೋದರಿ (ಸಾಲದಾತರು)", "spouse": "ಸಂಗಾತಿ", "related party": "ಸಂಬಂಧಿತ ಕುಟುಂಬ ಸದಸ್ಯರು"},
    "te": {"brother lender": "సోదరుడు (రుణదాత)", "sister lender": "సోదరి (రుణదాత)", "spouse": "జీవిత భాగస్వామి", "related party": "సంబంధిత కుటుంబ సభ్యుడు"},
}

_GENERIC_DEBT_TYPE_LABELS: dict[str, dict[str, str]] = {
    "ta": {"group loan": "குழுக் கடன்", "personal borrowing": "தனிப்பட்ட கடன்", "cooperative term loan": "கூட்டுறவு தவணைக் கடன்", "nbfc equipment loan": "NBFC உபகரணக் கடன்", "term loan": "தவணைக் கடன்", "bank loan": "வங்கிக் கடன்"},
    "ml": {"group loan": "ഗ്രൂപ്പ് വായ്പ", "personal borrowing": "വ്യക്തിഗത വായ്പ", "cooperative term loan": "സഹകരണ ടേം ലോൺ", "nbfc equipment loan": "NBFC ഉപകരണ വായ്പ", "term loan": "ടേം ലോൺ", "bank loan": "ബാങ്ക് വായ്പ"},
    "hi": {"group loan": "समूह ऋण", "personal borrowing": "व्यक्तिगत उधार", "cooperative term loan": "सहकारी सावधि ऋण", "nbfc equipment loan": "NBFC उपकरण ऋण", "term loan": "सावधि ऋण", "bank loan": "बैंक ऋण"},
    "kn": {"group loan": "ಗುಂಪು ಸಾಲ", "personal borrowing": "ವೈಯಕ್ತಿಕ ಸಾಲ", "cooperative term loan": "ಸಹಕಾರಿ ಅವಧಿ ಸಾಲ", "nbfc equipment loan": "NBFC ಉಪಕರಣ ಸಾಲ", "term loan": "ಅವಧಿ ಸಾಲ", "bank loan": "ಬ್ಯಾಂಕ್ ಸಾಲ"},
    "te": {"group loan": "గ్రూప్ రుణం", "personal borrowing": "వ్యక్తిగత రుణం", "cooperative term loan": "సహకార టర్మ్ లోన్", "nbfc equipment loan": "NBFC పరికరాల రుణం", "term loan": "టర్మ్ లోన్", "bank loan": "బ్యాంక్ రుణం"},
}


def _fallback_localized_pairs(ctx: LenderNarrativeContext, lang: str) -> tuple[list[LocalizedPair], list[LocalizedPair]]:
    role_map = _GENERIC_ROLE_LABELS.get(lang, {})
    debt_map = _GENERIC_DEBT_TYPE_LABELS.get(lang, {})
    rp_pairs: list[LocalizedPair] = []
    for rp in ctx.related_parties:
        if "(" in rp and rp.endswith(")"):
            role_raw = rp.rsplit("(", 1)[1][:-1].strip()
            low = role_raw.lower()
            if low in role_map:
                rp_pairs.append(LocalizedPair(source=role_raw, translated=role_map[low]))
    debt_pairs: list[LocalizedPair] = []
    for d in [*ctx.existing_debt_instruments, *ctx.related_party_borrowings]:
        if "(" in d and d.endswith(")"):
            dtype_raw = d.rsplit("(", 1)[1][:-1].strip()
            low = dtype_raw.lower()
            if low in debt_map:
                debt_pairs.append(LocalizedPair(source=dtype_raw, translated=debt_map[low]))
    return rp_pairs, debt_pairs


@dataclass(frozen=True)
class NarrativeGenerationResult:
    """Structured narrative output paired with internal generation/fallback provenance."""

    output: LenderNarrativeOutput
    generation_method: str  # "llm" | "deterministic_fallback"
    fallback_used: bool
    fallback_reason: str | None = None
    model_used: str | None = None
    localization_recovery_attempted: bool = False
    localization_recovered_fields: tuple[str, ...] = ()


def find_missing_localization_fields(
    context: LenderNarrativeContext,
    output: LenderNarrativeOutput,
    language: str,
) -> list[str]:
    """Identify required free-text localization fields omitted for regional languages."""
    if language == "en":
        return []
    missing: list[str] = []
    if context.loan_purpose.strip() and not output.localized_loan_purpose.strip():
        missing.append("loan_purpose")
    if context.business_category.strip() and not output.localized_business_activity.strip():
        missing.append("business_activity")
    if context.products_services.strip() and not output.localized_products_services.strip():
        missing.append("products_services")

    rp_sources = {
        p.source.strip().lower()
        for p in output.localized_related_party_roles
        if p.source.strip() and p.translated.strip()
    }
    for rp in context.related_parties:
        if "(" in rp and rp.endswith(")"):
            role_raw = rp.rsplit("(", 1)[1][:-1].strip().lower()
            if role_raw and role_raw not in rp_sources:
                missing.append("related_party_roles")
                break

    debt_sources = {
        p.source.strip().lower()
        for p in output.localized_debt_types
        if p.source.strip() and p.translated.strip()
    }
    for d in [*context.existing_debt_instruments, *context.related_party_borrowings]:
        if "(" in d and d.endswith(")"):
            dtype_raw = d.rsplit("(", 1)[1][:-1].strip().lower()
            if dtype_raw and dtype_raw not in debt_sources:
                missing.append("debt_types")
                break
    return missing


def _recover_missing_localization_fields(
    context: LenderNarrativeContext,
    output: LenderNarrativeOutput,
    pack: LanguagePack,
    missing_fields: list[str],
    *,
    llm_caller: Callable[[str, str, str], dict[str, Any] | str] | None = None,
) -> tuple[LenderNarrativeOutput, list[str]]:
    """Attempt one bounded recovery call for omitted regional-language table fields."""
    payload: dict[str, Any] = {}
    if "loan_purpose" in missing_fields:
        payload["loan_purpose"] = context.loan_purpose
    if "business_activity" in missing_fields:
        payload["business_activity"] = context.business_category
    if "products_services" in missing_fields:
        payload["products_services"] = context.products_services
    if "related_party_roles" in missing_fields:
        payload["related_party_roles"] = [
            rp.rsplit("(", 1)[1][:-1].strip()
            for rp in context.related_parties
            if "(" in rp and rp.endswith(")")
        ]
    if "debt_types" in missing_fields:
        payload["debt_types"] = [
            d.rsplit("(", 1)[1][:-1].strip()
            for d in [*context.existing_debt_instruments, *context.related_party_borrowings]
            if "(" in d and d.endswith(")")
        ]

    recovery_prompt = (
        f"You are translating only missing descriptive MSME table fields into {pack.name} ({pack.code}). "
        f"Preserve protected official terms verbatim ({', '.join(PROTECTED_OFFICIAL_TERMS)}). "
        "Do not invent information or alter proper nouns/IDs. Return ONLY JSON matching FieldLocalizationOutput."
    )
    recovery_json = json.dumps(payload, ensure_ascii=False, indent=2)
    try:
        if llm_caller is not None:
            raw = llm_caller(recovery_prompt, recovery_json, pack.code)
        else:
            raw = _invoke_gemini_narrative(
                recovery_prompt,
                recovery_json,
                max_attempts=2,
                response_schema=FieldLocalizationOutput,
                user_prompt_prefix="Translate these omitted descriptive fields:",
            )
        if isinstance(raw, str):
            raw = json.loads(raw)
        rec = FieldLocalizationOutput.model_validate(raw)
    except Exception as exc:
        logger.warning(
            "Bounded localization field recovery failed; preserving original source text",
            extra={"language": pack.code, "missing_fields": missing_fields, "error": str(exc)},
        )
        return output, []

    updates: dict[str, Any] = {}
    recovered: list[str] = []
    if "loan_purpose" in missing_fields and rec.localized_loan_purpose.strip():
        updates["localized_loan_purpose"] = rec.localized_loan_purpose.strip()
        recovered.append("loan_purpose")
    if "business_activity" in missing_fields and rec.localized_business_activity.strip():
        updates["localized_business_activity"] = rec.localized_business_activity.strip()
        recovered.append("business_activity")
    if "products_services" in missing_fields and rec.localized_products_services.strip():
        updates["localized_products_services"] = rec.localized_products_services.strip()
        recovered.append("products_services")
    if "related_party_roles" in missing_fields and rec.localized_related_party_roles:
        existing_rp = {p.source.strip().lower(): p for p in output.localized_related_party_roles}
        for p in rec.localized_related_party_roles:
            if p.source.strip() and p.translated.strip():
                existing_rp[p.source.strip().lower()] = p
        updates["localized_related_party_roles"] = list(existing_rp.values())
        recovered.append("related_party_roles")
    if "debt_types" in missing_fields and rec.localized_debt_types:
        existing_dt = {p.source.strip().lower(): p for p in output.localized_debt_types}
        for p in rec.localized_debt_types:
            if p.source.strip() and p.translated.strip():
                existing_dt[p.source.strip().lower()] = p
        updates["localized_debt_types"] = list(existing_dt.values())
        recovered.append("debt_types")

    if not updates:
        return output, []
    merged = output.model_copy(update=updates)
    try:
        _assert_no_internal_leakage(merged)
        _assert_protected_terms_preserved(context, merged)
    except NarrativeGenerationError as exc:
        logger.warning(
            "Recovered localization fields failed safety/glossary validation; discarding recovery",
            extra={"language": pack.code, "error": str(exc)},
        )
        return output, []
    return merged, recovered


def generate_lender_narratives_with_meta(
    context: LenderNarrativeContext,
    *,
    language: str,
    llm_caller: Callable[[str, str, str], dict[str, Any] | str] | None = None,
    allow_fallback: bool = True,
) -> NarrativeGenerationResult:
    """Generate and validate structured narratives and return generation/fallback metadata."""
    pack = get_language_pack(language)
    system_prompt = build_narrative_system_prompt(pack.code, pack.name)
    context_json = context.model_dump_json(indent=2)
    settings = get_settings()

    raw_result: dict[str, Any] | str | None = None
    try:
        if llm_caller is not None:
            raw_result = llm_caller(system_prompt, context_json, pack.code)
            model_used = "custom_llm_caller"
        else:
            general_key = settings.gemini_api_key_general or settings.gemini_api_key
            if general_key and general_key != "your-gemini-api-key":
                raw_result = _invoke_gemini_narrative(system_prompt, context_json)
                model_used = settings.gemini_model
            elif not allow_fallback:
                raise NarrativeGenerationError("GEMINI_API_KEY is not configured and fallback is disabled.")
            else:
                reason = "GEMINI_API_KEY_NOT_CONFIGURED"
                return NarrativeGenerationResult(
                    output=_build_data_driven_fallback(context, pack),
                    generation_method="deterministic_fallback",
                    fallback_used=True,
                    fallback_reason=reason,
                    model_used=None,
                )

        if isinstance(raw_result, str):
            raw_result = json.loads(raw_result)
        output = LenderNarrativeOutput.model_validate(raw_result)
        _assert_no_internal_leakage(output)
        _assert_protected_terms_preserved(context, output)

        missing_loc = find_missing_localization_fields(context, output, pack.code)
        recovery_attempted = False
        recovered_fields: list[str] = []
        if missing_loc:
            recovery_attempted = True
            output, recovered_fields = _recover_missing_localization_fields(
                context,
                output,
                pack,
                missing_loc,
                llm_caller=llm_caller,
            )

        return NarrativeGenerationResult(
            output=output,
            generation_method="llm",
            fallback_used=False,
            fallback_reason=None,
            model_used=model_used,
            localization_recovery_attempted=recovery_attempted,
            localization_recovered_fields=tuple(recovered_fields),
        )
    except (NarrativeGenerationError, ValidationError, json.JSONDecodeError, Exception) as exc:
        logger.warning(
            "Lender narrative LLM generation failed; handling according to fallback policy",
            extra={"language": pack.code, "allow_fallback": allow_fallback, "error": str(exc)},
        )
        if not allow_fallback:
            if isinstance(exc, NarrativeGenerationError):
                raise
            raise NarrativeGenerationError(f"Structured narrative generation failed: {exc}") from exc
        return NarrativeGenerationResult(
            output=_build_data_driven_fallback(context, pack),
            generation_method="deterministic_fallback",
            fallback_used=True,
            fallback_reason=f"{type(exc).__name__}: {exc}",
            model_used=None,
        )


def generate_lender_narratives(
    context: LenderNarrativeContext,
    *,
    language: str,
    llm_caller: Callable[[str, str, str], dict[str, Any] | str] | None = None,
    allow_fallback: bool = True,
) -> LenderNarrativeOutput:
    """Generate and validate structured, business-agnostic narratives in the requested language."""
    return generate_lender_narratives_with_meta(
        context,
        language=language,
        llm_caller=llm_caller,
        allow_fallback=allow_fallback,
    ).output
