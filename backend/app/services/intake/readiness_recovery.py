"""Deterministic readiness recovery and structured readiness context for Intake Agent."""

import re
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import BusinessProfileFactRecord, IntakeConversationTurnRecord
from app.services.intake.package_builder import (
    IntakePackageBuilder,
    ReadinessEvaluation,
    _flatten_fact_text,
    _is_meaningful_activity,
    _is_meaningful_location,
)
from app.services.intake.profile_service import ProgressiveProfileService

REQUIREMENT_DESCRIPTIONS: dict[str, str] = {
    "owner_and_business_identity": "Owner's full name and business trade/legal name.",
    "business_activity_and_location": "Clear description of business activity/products/services and business city/town/location.",
    "revenue_information": "Estimated business revenue/sales (or an inflow document).",
    "expense_information": "Estimated operating expenses such as rent, wages, materials, or utilities (or an outflow document).",
    "supporting_business_evidence": "At least one uploaded document or owner-declared supporting evidence.",
}

_UNCERTAIN_MARKERS = (
    "maybe",
    "perhaps",
    "might",
    "not sure",
    "unsure",
    "roughly",
    "approx",
    "approximately",
    "around",
    "guess",
    "don't know",
    "do not know",
    "unclear",
    "தெரியாது",
    "சுமார்",
    "இருக்கலாம்",
)

_LOCATION_STOPWORDS = frozenset(
    {
        "the",
        "my",
        "our",
        "this",
        "that",
        "a",
        "an",
        "good",
        "cash",
        "bank",
        "month",
        "months",
        "day",
        "days",
        "year",
        "years",
        "total",
        "rupees",
        "rs",
        "inr",
        "business",
        "work",
        "works",
        "shop",
        "unit",
        "factory",
        "tamil",
        "english",
        "india",
    }
)

_EN_LOCATION_PATTERNS = (
    re.compile(
        r"\b(?:located|based|situated|operating|operate|shop|unit|business|factory|farm|store)\s+(?:is\s+)?(?:in|at)\s+([A-Za-z][A-Za-z\s]{1,35}?)(?=[.,;!?\n]|$|\s+(?:and|with|for|since|selling|making|doing)\b)",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:city|town|district|location|place)\s*(?:is|:|-)\s*([A-Za-z][A-Za-z\s]{1,35}?)(?=[.,;!?\n]|$|\s+(?:and|with|for)\b)",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:in|from)\s+([A-Z][a-z]{2,30}(?:\s+[A-Z][a-z]{2,20})?)(?=[.,;!?\n]|$|\s+(?:and|with|for|since)\b)"
    ),
)

_TA_LOCATION_PATTERN = re.compile(r"([\u0B80-\u0BFF]{3,30}?)(?:யில்|ில்|ல| நகரில்)\b")

_REVENUE_PATTERN = re.compile(
    r"\b(?:revenue|sales|turnover|income|earn|earning)\b[^.\n]{0,40}?(?:rs\.?|₹|inr)?\s*(\d[\d,]{2,10})",
    re.IGNORECASE,
)
_EXPENSE_PATTERN = re.compile(
    r"\b(?:expense|expenses|rent|wages|salary|salaries|feed|raw\s+material|cost|costs|spend|spending)\b[^.\n]{0,40}?(?:rs\.?|₹|inr)?\s*(\d[\d,]{2,10})",
    re.IGNORECASE,
)


def _contains_uncertainty(text: str) -> bool:
    low = (text or "").lower()
    return any(marker in low for marker in _UNCERTAIN_MARKERS)


def _extract_clear_location(text: str) -> str | None:
    if not text or _contains_uncertainty(text):
        return None
    for pat in _EN_LOCATION_PATTERNS:
        match = pat.search(text)
        if match:
            candidate = " ".join(match.group(1).strip().split())
            tokens = [t.lower() for t in candidate.split()]
            if (
                candidate
                and not any(t in _LOCATION_STOPWORDS for t in tokens)
                and _is_meaningful_location(candidate)
            ):
                return candidate
    ta_match = _TA_LOCATION_PATTERN.search(text)
    if ta_match:
        candidate = ta_match.group(1).strip()
        if _is_meaningful_location(candidate):
            return candidate
    return None


def _extract_clear_amount(text: str, pattern: re.Pattern[str]) -> float | None:
    if not text or _contains_uncertainty(text):
        return None
    match = pattern.search(text)
    if not match:
        return None
    raw_num = match.group(1).replace(",", "")
    try:
        val = float(raw_num)
    except ValueError:
        return None
    return val if val > 0 else None


def build_readiness_context(
    readiness: ReadinessEvaluation,
    *,
    recovered_facts: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Serialize deterministic ReadinessEvaluation for IntakeAgentState and CURRENT_CONTEXT."""
    return {
        "ready": readiness.ready,
        "missing_requirements": list(readiness.missing_requirements),
        "satisfied_checks": list(readiness.satisfied_checks),
        "has_supporting_evidence": readiness.has_supporting_evidence,
        "missing_requirement_details": {
            req: REQUIREMENT_DESCRIPTIONS.get(req, req) for req in readiness.missing_requirements
        },
        "recovered_facts": list(recovered_facts or []),
    }


def recover_missing_readiness_facts(
    *,
    db: Session,
    profile_service: ProgressiveProfileService,
    session_id: str,
    business_id: str,
    readiness: ReadinessEvaluation | None = None,
) -> tuple[ReadinessEvaluation, list[dict[str, Any]]]:
    """Recover clear, already-supplied facts from persisted facts or owner turns without inventing data."""
    builder = IntakePackageBuilder(db)
    current_readiness = readiness or builder.evaluate_readiness(
        session_id=session_id, business_id=business_id
    )
    if current_readiness.ready:
        return current_readiness, []

    facts = profile_service.get_current_facts(session_id=session_id, business_id=business_id)
    known_facts = [
        f for f in facts if f.availability_status == "KNOWN" and f.value_json not in (None, "", [])
    ]
    known_paths = {f.field_path: f for f in known_facts}
    known_domains = {f.domain for f in known_facts}
    recovered: list[dict[str, Any]] = []

    def _record_recovery(
        *,
        domain: str,
        field_path: str,
        value: Any,
        source_type: str,
        source_ref_id: str,
        extraction_method: str,
        extraction_confidence: float | None,
        owner_confirmation_status: str,
        recovery_source: str,
    ) -> None:
        fact = profile_service.upsert_fact(
            session_id=session_id,
            business_id=business_id,
            domain=domain,
            field_path=field_path,
            value=value,
            source_type=source_type,
            source_ref_id=source_ref_id,
            extraction_method=extraction_method,
            extraction_confidence=extraction_confidence,
            availability_status="KNOWN",
            owner_confirmation_status=owner_confirmation_status,
        )
        known_paths[field_path] = fact
        known_domains.add(domain)
        recovered.append(
            {
                "fact_id": fact.fact_id,
                "domain": domain,
                "field_path": field_path,
                "value": value,
                "source_ref_id": source_ref_id,
                "recovery_source": recovery_source,
            }
        )

    # Pass 1: Normalize clear KNOWN facts already persisted under non-canonical paths/domains
    missing_set = set(current_readiness.missing_requirements)
    if "owner_and_business_identity" in missing_set:
        if "owner_identity" not in known_domains:
            for f in known_facts:
                suffix = f.field_path.rsplit(".", 1)[-1].lower()
                if suffix in {"owner_name", "applicant_name", "proprietor_name", "contact_name"}:
                    text = _flatten_fact_text(f.value_json)
                    if text:
                        _record_recovery(
                            domain="owner_identity",
                            field_path="owner_identity.full_name",
                            value=text,
                            source_type=f.source_type,
                            source_ref_id=f.source_ref_id,
                            extraction_method="READINESS_FACT_RECOVERY",
                            extraction_confidence=f.extraction_confidence or 0.85,
                            owner_confirmation_status=f.owner_confirmation_status,
                            recovery_source=f"persisted_fact:{f.field_path}",
                        )
                        break
        if "business_identity" not in known_domains:
            for f in known_facts:
                suffix = f.field_path.rsplit(".", 1)[-1].lower()
                if suffix in {"business_name", "shop_name", "enterprise_name", "firm_name"}:
                    text = _flatten_fact_text(f.value_json)
                    if text:
                        _record_recovery(
                            domain="business_identity",
                            field_path="business_identity.trade_name",
                            value=text,
                            source_type=f.source_type,
                            source_ref_id=f.source_ref_id,
                            extraction_method="READINESS_FACT_RECOVERY",
                            extraction_confidence=f.extraction_confidence or 0.85,
                            owner_confirmation_status=f.owner_confirmation_status,
                            recovery_source=f"persisted_fact:{f.field_path}",
                        )
                        break

    if "business_activity_and_location" in missing_set:
        has_location = any(
            f.domain == "business_location" and _is_meaningful_location(f.value_json)
            for f in known_paths.values()
        )
        if not has_location:
            for f in known_facts:
                suffix = f.field_path.rsplit(".", 1)[-1].lower()
                if suffix in {"city", "town", "district", "state", "address", "location", "place"} and _is_meaningful_location(f.value_json):
                    target_path = "business_location.address" if suffix == "address" else "business_location.city"
                    _record_recovery(
                        domain="business_location",
                        field_path=target_path,
                        value=_flatten_fact_text(f.value_json),
                        source_type=f.source_type,
                        source_ref_id=f.source_ref_id,
                        extraction_method="READINESS_FACT_RECOVERY",
                        extraction_confidence=f.extraction_confidence or 0.85,
                        owner_confirmation_status=f.owner_confirmation_status,
                        recovery_source=f"persisted_fact:{f.field_path}",
                    )
                    break

        has_activity = any(
            (
                f.domain in {"business_operations", "products_services"}
                or (
                    p.startswith("business_identity.")
                    and p not in {"business_identity.trade_name", "business_identity.legal_name"}
                )
            )
            and _is_meaningful_activity(f.value_json)
            for p, f in known_paths.items()
        )
        if not has_activity:
            for f in known_facts:
                suffix = f.field_path.rsplit(".", 1)[-1].lower()
                if suffix in {"activity", "business_type", "sector", "industry", "nature_of_business", "description"} and _is_meaningful_activity(f.value_json):
                    _record_recovery(
                        domain="business_operations",
                        field_path="business_operations.activity",
                        value=_flatten_fact_text(f.value_json),
                        source_type=f.source_type,
                        source_ref_id=f.source_ref_id,
                        extraction_method="READINESS_FACT_RECOVERY",
                        extraction_confidence=f.extraction_confidence or 0.85,
                        owner_confirmation_status=f.owner_confirmation_status,
                        recovery_source=f"persisted_fact:{f.field_path}",
                    )
                    break

    # Pass 2: Recover clear, unambiguous owner statements from persisted conversation turns
    owner_turns = list(
        db.scalars(
            select(IntakeConversationTurnRecord)
            .where(
                IntakeConversationTurnRecord.session_id == session_id,
                IntakeConversationTurnRecord.business_id == business_id,
                IntakeConversationTurnRecord.speaker == "OWNER",
            )
            .order_by(IntakeConversationTurnRecord.turn_index.desc())
        ).all()
    )
    if owner_turns:
        if "business_activity_and_location" in missing_set and not any(
            f.domain == "business_location" and _is_meaningful_location(f.value_json)
            for f in known_paths.values()
        ):
            for turn in owner_turns:
                loc = _extract_clear_location(turn.original_text)
                if loc:
                    _record_recovery(
                        domain="business_location",
                        field_path="business_location.city",
                        value=loc,
                        source_type="OWNER_DECLARED",
                        source_ref_id=turn.turn_id,
                        extraction_method="CONVERSATION_RECOVERY",
                        extraction_confidence=0.8,
                        owner_confirmation_status="UNCONFIRMED",
                        recovery_source=f"conversation_turn:{turn.turn_id}",
                    )
                    break

        if "revenue_information" in missing_set and "revenue" not in known_domains:
            for turn in owner_turns:
                rev_amt = _extract_clear_amount(turn.original_text, _REVENUE_PATTERN)
                if rev_amt is not None:
                    _record_recovery(
                        domain="revenue",
                        field_path="revenue.estimated_monthly_revenue",
                        value=rev_amt,
                        source_type="OWNER_DECLARED",
                        source_ref_id=turn.turn_id,
                        extraction_method="CONVERSATION_RECOVERY",
                        extraction_confidence=0.8,
                        owner_confirmation_status="UNCONFIRMED",
                        recovery_source=f"conversation_turn:{turn.turn_id}",
                    )
                    break

        if "expense_information" in missing_set and "expenses" not in known_domains:
            for turn in owner_turns:
                exp_amt = _extract_clear_amount(turn.original_text, _EXPENSE_PATTERN)
                if exp_amt is not None:
                    _record_recovery(
                        domain="expenses",
                        field_path="expenses.estimated_monthly_expenses",
                        value=exp_amt,
                        source_type="OWNER_DECLARED",
                        source_ref_id=turn.turn_id,
                        extraction_method="CONVERSATION_RECOVERY",
                        extraction_confidence=0.8,
                        owner_confirmation_status="UNCONFIRMED",
                        recovery_source=f"conversation_turn:{turn.turn_id}",
                    )
                    break

    updated_readiness = builder.evaluate_readiness(session_id=session_id, business_id=business_id)
    return updated_readiness, recovered
