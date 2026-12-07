"""Database-driven Rules-Based Scheme Intelligence Engine (no hardcoded schemes)."""

from decimal import Decimal
from typing import Any

from app.db.models import SchemeCatalogueRecord
from app.schemas.appraisal import (
    BusinessUnderstandingProfile,
    SchemeEvaluationResult,
    SchemeStatus,
)
from app.services.appraisal.scheme_repository import SchemeRepository


def _evaluate_rule(
    rule: dict[str, Any],
    *,
    profile: BusinessUnderstandingProfile,
    requested_amount: Decimal,
) -> tuple[str, str]:
    """Evaluate a single structured rule -> ('MATCHED' | 'FAILED' | 'MISSING', description)."""
    field = str(rule.get("field") or "")
    op = str(rule.get("operator") or "")
    val = rule.get("value")

    b_type = str(profile.business_type.value or "").lower()
    loc = str(profile.location.value or "").lower()

    if field in {"loan_amount_inr", "credit_support", "project_cost_max_inr", "project_cost_inr"}:
        if op == "LTE" and isinstance(val, (int, float)):
            if requested_amount <= Decimal(str(val)):
                return "MATCHED", f"Requested amount INR {requested_amount} <= INR {val}"
            return "FAILED", f"Requested amount INR {requested_amount} exceeds ceiling INR {val}"
        if op == "MAX" and isinstance(val, (int, float)):
            if requested_amount <= Decimal(str(val)):
                return "MATCHED", f"Requested amount INR {requested_amount} within max INR {val}"
            return "FAILED", f"Requested amount INR {requested_amount} exceeds max INR {val}"
        if op == "RANGE" and isinstance(val, dict):
            lo = Decimal(str(val.get("min", 0)))
            hi = Decimal(str(val.get("max", 0)))
            if lo <= requested_amount <= hi:
                return "MATCHED", f"Requested amount INR {requested_amount} within INR {lo}–{hi}"
            return "FAILED", f"Requested amount INR {requested_amount} outside INR {lo}–{hi}"
        if op == "RANGE_BY_CATEGORY" and isinstance(val, dict):
            max_cap = max(Decimal(str(v.get("max", 0))) for v in val.values() if isinstance(v, dict))
            if requested_amount <= max_cap:
                return "MATCHED", f"Requested amount INR {requested_amount} within category ceiling INR {max_cap}"
            return "FAILED", f"Requested amount INR {requested_amount} exceeds highest category ceiling INR {max_cap}"
        if op == "BY_SECTOR" and isinstance(val, dict):
            if "manufactur" in b_type and "manufacturing" in val:
                cap = Decimal(str(val["manufacturing"]))
                return ("MATCHED" if requested_amount <= cap else "FAILED"), f"Manufacturing ceiling INR {cap}"
            if "business_service" in val:
                cap = Decimal(str(val["business_service"]))
                return ("MATCHED" if requested_amount <= cap else "FAILED"), f"Business/service ceiling INR {cap}"
        return "MISSING", f"Facility limit evaluation requires sector/category confirmation ({field})"

    if field in {"tamil_nadu_domicile", "residency_years_tamil_nadu"}:
        if not loc:
            return "MISSING", "Business/applicant Tamil Nadu domicile or residency duration"
        if "tamil nadu" in loc or "chennai" in loc or "coimbatore" in loc or "madurai" in loc:
            if field == "residency_years_tamil_nadu":
                return "MISSING", "Tamil Nadu location observed; 3+ years residency duration requires verification"
            return "MATCHED", "Tamil Nadu location observed"
        return "FAILED", f"Location '{profile.location.value}' is outside Tamil Nadu"

    if field in {"activity", "sector", "occupation"}:
        if not b_type:
            return "MISSING", f"Business activity / sector / occupation ({field})"
        if isinstance(val, list):
            val_l = [str(v).lower() for v in val]
            if any(v in b_type or b_type in v for v in val_l) or ("non_farm_micro_enterprise" in val_l and "agri" not in b_type):
                return "MATCHED", f"Business activity '{profile.business_type.value}' aligns with {val}"
            if "service" in val_l and any(k in b_type for k in ("tailor", "service", "salon", "repair")):
                return "MATCHED", f"Service activity '{profile.business_type.value}' aligns with {val}"
            if "business" in val_l and any(k in b_type for k in ("retail", "trade", "shop", "tailor")):
                return "MATCHED", f"Business activity '{profile.business_type.value}' aligns with {val}"
            return "FAILED", f"Business activity '{profile.business_type.value}' outside eligible sectors {val}"
        if "tailor" in str(val).lower() and "tailor" in b_type:
            return "MATCHED", "Notified traditional trade (tailor) matches business profile"
        return "MISSING", f"Verify occupation/sector match against: {val}"

    if field == "education" and op == "NONE_REQUIRED":
        return "MATCHED", "No minimum educational qualification required"

    if field == "application_actor":
        return "MATCHED", f"Lender-side application rule ({val})"

    return "MISSING", f"Applicant attribute '{field}' ({op}) not yet established in profile"


def evaluate_schemes(
    *,
    profile: BusinessUnderstandingProfile,
    requested_amount: Decimal,
    loan_purpose: str,
    scheme_repo: SchemeRepository,
) -> list[SchemeEvaluationResult]:
    """Retrieve active schemes from PostgreSQL via SchemeRepository and evaluate eligibility."""
    schemes: list[SchemeCatalogueRecord] = scheme_repo.filter_schemes(
        geography=str(profile.location.value or "") or None
    )
    if not schemes:
        schemes = scheme_repo.list_active_schemes()

    results: list[SchemeEvaluationResult] = []
    for s in schemes:
        matched: list[str] = []
        unmet: list[str] = []
        missing: list[str] = []

        app_failed = False
        app_missing = False
        fac_failed = False
        fac_missing = False

        for rule in s.eligibility_rules_json:
            outcome, desc = _evaluate_rule(rule, profile=profile, requested_amount=requested_amount)
            field = str(rule.get("field") or "")
            is_facility = field in {"loan_amount_inr", "credit_support", "project_cost_max_inr", "project_cost_inr", "credit_facility"}
            if outcome == "MATCHED":
                matched.append(desc)
            elif outcome == "FAILED":
                unmet.append(desc)
                if is_facility:
                    fac_failed = True
                else:
                    app_failed = True
            else:
                missing.append(desc)
                if is_facility:
                    fac_missing = True
                else:
                    app_missing = True

        app_status = (
            SchemeStatus.NOT_ELIGIBLE if app_failed
            else (SchemeStatus.INSUFFICIENT_INFORMATION if app_missing else SchemeStatus.ELIGIBLE)
        )
        fac_status = (
            SchemeStatus.NOT_ELIGIBLE if fac_failed
            else (SchemeStatus.INSUFFICIENT_INFORMATION if fac_missing else SchemeStatus.ELIGIBLE)
        )

        if app_failed or fac_failed:
            overall = SchemeStatus.NOT_ELIGIBLE
        elif app_missing or fac_missing:
            overall = SchemeStatus.POTENTIALLY_ELIGIBLE if matched else SchemeStatus.INSUFFICIENT_INFORMATION
        else:
            overall = SchemeStatus.ELIGIBLE

        benefit_status = overall
        if s.scheme_type == "LENDER_SIDE_CREDIT_GUARANTEE" and overall == SchemeStatus.ELIGIBLE:
            benefit_status = SchemeStatus.POTENTIALLY_ELIGIBLE

        req_docs = list(s.required_documents_json) if s.required_documents_json else [
            "Identity / KYC",
            "Business registration / Udyam",
            "Bank statements / Financial records",
        ]
        if s.review_required:
            missing.append(f"Rule validation note: {s.review_required}")

        results.append(
            SchemeEvaluationResult(
                scheme_code=s.scheme_code,
                scheme_name=s.scheme_name,
                jurisdiction="TAMIL_NADU" if s.government_level == "TAMIL_NADU" else "CENTRAL",
                rule_version=s.rule_version,
                source_reference=s.official_source_url,
                last_verified_date=s.researched_on,
                applicant_eligibility_status=app_status,
                facility_eligibility_status=fac_status,
                benefit_eligibility_status=benefit_status,
                overall_status=overall,
                matched_conditions=matched,
                unmet_conditions=unmet,
                missing_conditions=missing,
                required_documents=req_docs,
                explanation=(
                    f"{s.scheme_name} ({s.catalogue_version}): {overall.value}. "
                    f"Matched {len(matched)}, Failed {len(unmet)}, Missing {len(missing)}. "
                    f"Who applies: {s.who_applies}. Loan sanction remains with the lender."
                ),
            )
        )

    return results
