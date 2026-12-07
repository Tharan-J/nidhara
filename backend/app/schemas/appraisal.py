"""Pydantic contracts for Case Agent Business Understanding, Appraisal, Schemes, Dossier, and API."""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Literal
from pydantic import BaseModel, Field


class AttributeProvenance(str, Enum):
    OBSERVED = "OBSERVED"
    OWNER_DECLARED = "OWNER_DECLARED"
    THIRD_PARTY_SUPPORTED = "THIRD_PARTY_SUPPORTED"
    VERIFIED = "VERIFIED"
    CALCULATED = "CALCULATED"
    UNKNOWN = "UNKNOWN"
    CONFLICTING = "CONFLICTING"


class ProfileAttribute(BaseModel):
    value: Any = None
    provenance: AttributeProvenance = AttributeProvenance.UNKNOWN
    source_refs: list[str] = Field(default_factory=list)
    notes: str = ""


class BusinessUnderstandingProfile(BaseModel):
    business_id: str
    graph_version: str
    # Business identity
    business_name: ProfileAttribute = Field(default_factory=ProfileAttribute)
    business_type: ProfileAttribute = Field(default_factory=ProfileAttribute)
    proprietor_details: ProfileAttribute = Field(default_factory=ProfileAttribute)
    location: ProfileAttribute = Field(default_factory=ProfileAttribute)
    commencement_date: ProfileAttribute = Field(default_factory=ProfileAttribute)
    registrations: ProfileAttribute = Field(default_factory=ProfileAttribute)
    # Business operations
    products_services: ProfileAttribute = Field(default_factory=ProfileAttribute)
    operating_process: ProfileAttribute = Field(default_factory=ProfileAttribute)
    operating_capacity: ProfileAttribute = Field(default_factory=ProfileAttribute)
    customers_summary: ProfileAttribute = Field(default_factory=ProfileAttribute)
    suppliers_summary: ProfileAttribute = Field(default_factory=ProfileAttribute)
    sales_channels: ProfileAttribute = Field(default_factory=ProfileAttribute)
    seasonal_patterns: ProfileAttribute = Field(default_factory=ProfileAttribute)
    # Financial operations
    revenue_sources: ProfileAttribute = Field(default_factory=ProfileAttribute)
    payment_modes_summary: ProfileAttribute = Field(default_factory=ProfileAttribute)
    purchases_expenses_summary: ProfileAttribute = Field(default_factory=ProfileAttribute)
    inventory_assets_summary: ProfileAttribute = Field(default_factory=ProfileAttribute)
    liabilities_summary: ProfileAttribute = Field(default_factory=ProfileAttribute)
    household_requirements_summary: ProfileAttribute = Field(default_factory=ProfileAttribute)
    # Business stability
    operating_continuity: ProfileAttribute = Field(default_factory=ProfileAttribute)
    customer_dependency: ProfileAttribute = Field(default_factory=ProfileAttribute)
    supplier_dependency: ProfileAttribute = Field(default_factory=ProfileAttribute)
    revenue_consistency_summary: ProfileAttribute = Field(default_factory=ProfileAttribute)
    available_records_summary: ProfileAttribute = Field(default_factory=ProfileAttribute)


class ExpenseCategory(str, Enum):
    DIRECT_COGS = "DIRECT_COGS"
    GENERAL_OPERATING_EXPENSE = "GENERAL_OPERATING_EXPENSE"
    ESSENTIAL_MAINTENANCE = "ESSENTIAL_MAINTENANCE"
    TAX_OUTFLOW = "TAX_OUTFLOW"
    ESSENTIAL_HOUSEHOLD_REQUIREMENT = "ESSENTIAL_HOUSEHOLD_REQUIREMENT"
    ACTUAL_OWNER_WITHDRAWAL = "ACTUAL_OWNER_WITHDRAWAL"
    DEBT_SERVICE_OBLIGATION = "DEBT_SERVICE_OBLIGATION"
    CHIT_SAVINGS_UNOBLIGATED = "CHIT_SAVINGS_UNOBLIGATED"
    EXPANSION_CAPEX = "EXPANSION_CAPEX"
    UNCLASSIFIED_OUTFLOW = "UNCLASSIFIED_OUTFLOW"


class CalculationStatus(str, Enum):
    CALCULATED = "CALCULATED"
    PARTIALLY_CALCULATED = "PARTIALLY_CALCULATED"
    NOT_ASSESSABLE = "NOT_ASSESSABLE"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    ERROR = "ERROR"


class MetricEvidenceRef(BaseModel):
    neo4j_node_id: str | None = None
    neo4j_relationship_id: str | None = None
    source_document_id: str | None = None
    evidence_classification: str = "REQUIRES_REVIEW"
    uncertainty_status: str = "SUPPORTED"
    verification_state: str = "UNVERIFIED"
    role_in_metric: str = "INCLUDED"


class MetricResult(BaseModel):
    metric_code: str
    metric_name: str
    value_numeric: Decimal | None = None
    value_json: dict[str, Any] = Field(default_factory=dict)
    unit: str
    assessment_period: str = ""
    calculation_status: CalculationStatus
    formula_applied: str = ""
    limitations: list[str] = Field(default_factory=list)
    evidence_refs: list[MetricEvidenceRef] = Field(default_factory=list)


class CalculationAssumption(BaseModel):
    metric_code: str | None = None
    assumption_key: str
    assumption_value: str
    rationale: str = ""
    is_limitation: bool = False


class RevenuePeriodCoverage(BaseModel):
    year_month: str
    bank_statements_status: Literal["COVERED", "MISSING"] = "MISSING"
    upi_pos_status: Literal["COVERED", "MISSING"] = "MISSING"
    invoices_orders_status: Literal["COVERED", "MISSING"] = "MISSING"
    cash_sales_status: Literal["COVERED", "MISSING"] = "MISSING"
    applicable_channels: list[str] = Field(default_factory=list)
    month_classification: Literal[
        "FULL_COVERAGE",
        "CONFIRMED_ZERO_REVENUE",
        "PARTIAL_COVERAGE",
        "MISSING_COVERAGE",
    ]
    observed_revenue: Decimal = Decimal("0.00")


class DomainCoverageResult(BaseModel):
    domain_name: str
    completeness_status: Literal["COMPLETE", "PARTIAL", "MISSING"]
    missing_facts: list[str] = Field(default_factory=list)
    provenance_breakdown: dict[str, Any] = Field(default_factory=dict)


class StressScenarioResult(BaseModel):
    scenario_name: str
    parameters: dict[str, Any]
    results: dict[str, Any]
    status: CalculationStatus


class CaseFinding(BaseModel):
    finding_id: str
    category: str
    severity: Literal["INFO", "WARNING", "CRITICAL"]
    description: str
    evidence_refs: list[str] = Field(default_factory=list)
    calculation_refs: list[str] = Field(default_factory=list)
    graph_version: str
    assumptions: list[str] = Field(default_factory=list)
    assessment_status: str
    explanation: str
    limitations: list[str] = Field(default_factory=list)
    recommended_next_action: str = ""


class SchemeStatus(str, Enum):
    ELIGIBLE = "ELIGIBLE"
    POTENTIALLY_ELIGIBLE = "POTENTIALLY_ELIGIBLE"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"
    INSUFFICIENT_INFORMATION = "INSUFFICIENT_INFORMATION"


class SchemeEvaluationResult(BaseModel):
    scheme_code: str
    scheme_name: str
    jurisdiction: Literal["CENTRAL", "TAMIL_NADU"]
    rule_version: str
    source_reference: str
    last_verified_date: str
    applicant_eligibility_status: SchemeStatus
    facility_eligibility_status: SchemeStatus
    benefit_eligibility_status: SchemeStatus
    overall_status: SchemeStatus
    matched_conditions: list[str] = Field(default_factory=list)
    unmet_conditions: list[str] = Field(default_factory=list)
    missing_conditions: list[str] = Field(default_factory=list)
    required_documents: list[str] = Field(default_factory=list)
    explanation: str


class AssessmentDimensionResult(BaseModel):
    dimension: str
    status: str
    established: list[str] = Field(default_factory=list)
    partially_established: list[str] = Field(default_factory=list)
    unknown: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    supporting_evidence: list[str] = Field(default_factory=list)
    summary: str = ""


# API Request / Response Schemas
class StartCaseRequest(BaseModel):
    business_id: str = Field(..., min_length=1)
    workflow_id: str = Field(..., min_length=1)
    graph_version: str = Field(..., min_length=1)
    loan_purpose: str = Field(default="Working capital")
    requested_amount: Decimal = Field(..., gt=Decimal("0"))
    requested_tenure_months: int = Field(..., ge=1, le=360)
    proposed_interest_rate_pct: Decimal = Field(..., ge=Decimal("0"), le=Decimal("100"))
    applicable_channels: list[str] = Field(
        default_factory=lambda: ["bank_statements", "upi_pos", "invoices_orders"]
    )
    async_mode: bool = False
    idempotency_key: str | None = None


class ReassessCaseRequest(BaseModel):
    verification_id: str | None = None
    run_bravest: bool = False
    target_graph_version: str | None = None
    applicable_channels: list[str] | None = None
    async_mode: bool = False
    idempotency_key: str | None = None


class CaseExecutionResult(BaseModel):
    case_id: str
    execution_id: str
    overall_status: str
    business_understanding_status: str
    investigation_status: str
    financial_appraisal_status: str
    scheme_evaluation_status: str
    bravest_verification_status: str
    initial_version_id: str | None = None
    updated_version_id: str | None = None
    initial_dossier_id: str | None = None
    updated_dossier_id: str | None = None
    clarification_ids: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    token_usage: dict[str, Any] = Field(default_factory=dict)


class CaseStatusResponse(BaseModel):
    case_id: str
    business_id: str
    workflow_id: str
    status: str
    latest_version_id: str | None = None
    latest_version_number: int | None = None
    latest_stage: str | None = None
    latest_graph_version: str | None = None
    active_job_id: str | None = None
    active_job_status: str | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class CaseDossierResponse(BaseModel):
    dossier_id: str
    case_id: str
    version_id: str
    business_id: str
    assessment_stage: str
    graph_version: str
    sections: dict[str, Any]
    comparison_summary: dict[str, Any] | None = None
    rendered_markdown: str
    generated_at: datetime
