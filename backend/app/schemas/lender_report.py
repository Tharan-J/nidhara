"""Structured DTOs for the lender-facing MSME Applicant & Business Financial Assessment Report."""

from typing import Any
from pydantic import BaseModel, Field


class LenderChartBar(BaseModel):
    label: str
    value: float
    color: str = "#1E3A5F"
    display_text: str | None = None


class LenderChartDataset(BaseModel):
    chart_id: str
    chart_type: str  # "line" | "bar"
    title: str
    subtitle: str
    reporting_period: str
    labels: list[str] = Field(default_factory=list)
    values: list[float] = Field(default_factory=list)
    bars: list[LenderChartBar] = Field(default_factory=list)
    decimals: int = 0
    interpretation: str = ""


class LenderKeyValueRow(BaseModel):
    label: str
    value: str
    basis_or_note: str = ""


class LenderFinancialMetricRow(BaseModel):
    name: str
    amount_display: str
    basis_and_notes: str


class LenderSchemeOpportunity(BaseModel):
    scheme_name: str
    jurisdiction: str
    indicative_fit: str
    conditions_met: str
    conditions_needing_info: str


class LocalizedPair(BaseModel):
    """Exact source-to-localized mapping for a persisted descriptive DB field."""

    source: str
    translated: str


class FieldLocalizationOutput(BaseModel):
    """Bounded recovery schema for translating omitted descriptive DB fields."""

    localized_loan_purpose: str = ""
    localized_business_activity: str = ""
    localized_products_services: str = ""
    localized_bookkeeping_method: str = ""
    localized_related_party_roles: list[LocalizedPair] = Field(default_factory=list)
    localized_debt_types: list[LocalizedPair] = Field(default_factory=list)


class LenderNarrativeOutput(BaseModel):
    """Validated structured narrative output covering all 9 lender-report sections."""

    executive_summary_points: list[str] = Field(min_length=3, max_length=10)
    applicant_profile_note: str = Field(min_length=10)
    business_profile_note: str = Field(min_length=10)
    operations_narrative: str = Field(min_length=10)
    revenue_narrative: str = Field(min_length=10)
    profitability_narrative: str = Field(min_length=10)
    cashflow_narrative: str = Field(min_length=10)
    assets_liabilities_scheme_narrative: str = Field(min_length=10)
    overall_business_summary: str = Field(min_length=10)
    overall_financial_position: str = Field(min_length=10)
    recommended_additional_info: str = Field(min_length=10)

    orders_chart_interpretation: str = ""
    monthly_sales_chart_interpretation: str = ""
    revenue_comp_chart_interpretation: str = ""
    profitability_chart_interpretation: str = ""
    obligations_chart_interpretation: str = ""

    # Localized descriptive DB-derived table values (proper nouns/IDs preserved)
    localized_loan_purpose: str = ""
    localized_business_activity: str = ""
    localized_products_services: str = ""
    localized_bookkeeping_method: str = ""
    localized_related_party_roles: list[LocalizedPair] = Field(default_factory=list)
    localized_debt_types: list[LocalizedPair] = Field(default_factory=list)


class LenderReportModel(BaseModel):
    """Complete, self-contained lender-facing report model derived from a persisted CaseAssessmentVersion."""

    case_id: str
    version_id: str
    version_number: int
    assessment_stage: str
    applicant_name: str
    business_name: str
    location: str
    loan_request_summary: list[LenderKeyValueRow] = Field(default_factory=list)
    executive_summary_points: list[str] = Field(default_factory=list)

    applicant_profile_note: str = ""
    applicant_profile_rows: list[LenderKeyValueRow] = Field(default_factory=list)
    business_profile_note: str = ""
    business_profile_rows: list[LenderKeyValueRow] = Field(default_factory=list)

    operations_narrative: str = ""
    operations_rows: list[LenderKeyValueRow] = Field(default_factory=list)
    orders_chart: LenderChartDataset | None = None

    revenue_narrative: str = ""
    revenue_rows: list[LenderFinancialMetricRow] = Field(default_factory=list)
    monthly_sales_chart: LenderChartDataset | None = None
    revenue_composition_chart: LenderChartDataset | None = None

    profitability_note: str = ""
    profitability_rows: list[LenderFinancialMetricRow] = Field(default_factory=list)
    profitability_chart: LenderChartDataset | None = None

    cashflow_narrative: str = ""
    cashflow_rows: list[LenderFinancialMetricRow] = Field(default_factory=list)
    obligations_chart: LenderChartDataset | None = None

    assets_liabilities_scheme_narrative: str = ""
    assets_liabilities_rows: list[dict[str, str]] = Field(default_factory=list)

    scheme_intro: str = ""
    scheme_rows: list[LenderSchemeOpportunity] = Field(default_factory=list)

    overall_business_summary: str = ""
    overall_financial_position: str = ""
    recommended_additional_info: str = ""
    pending_information_items: list[str] = Field(default_factory=list)
    pending_information_paragraph: str = ""
    language: str = "en"
    metadata_internal: dict[str, Any] = Field(default_factory=dict, exclude=True)
