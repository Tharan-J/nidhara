"""Structured finding classification serialization and extraction helpers (Bravest -> Case)."""

import json
from typing import Any

_MARKER = "[STRUCTURED_CLASSIFICATION:"

_VALID_CATEGORIES = frozenset(
    {
        "CAPEX",
        "DIRECT_COGS",
        "ESSENTIAL_MAINTENANCE",
        "TAX_OUTFLOW",
        "OPERATING_REVENUE",
        "OPERATING_EXPENSE",
        "OWNER_TRANSFER",
        "LOAN",
        "REFUND",
        "EXCLUDED",
        "UNCLASSIFIED",
    }
)
_VALID_ENTITY_CLASSES = frozenset(
    {"CUSTOMER", "SUPPLIER", "OWNER", "LENDER", "ASSET", "EXPENSE", "REVENUE"}
)
_VALID_CP_STATUSES = frozenset(
    {"CONFIRMED_CUSTOMER", "CONFIRMED_SUPPLIER", "UNRESOLVED", "DISPUTED"}
)
_VALID_VER_STATUSES = frozenset(
    {"VERIFIED", "QUALIFIED", "UNVERIFIED", "CONTRADICTED"}
)


def normalize_structured_classification(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Validate and compact typed classification fields for persistence."""
    if not raw or not isinstance(raw, dict):
        return {}
    out: dict[str, Any] = {}
    cat = str(raw.get("reclassified_category") or "").strip().upper()
    if cat in _VALID_CATEGORIES:
        out["reclassified_category"] = cat
    ent = str(raw.get("target_entity_classification") or "").strip().upper()
    if ent in _VALID_ENTITY_CLASSES:
        out["target_entity_classification"] = ent
    cp_st = str(raw.get("counterparty_status") or "").strip().upper()
    if cp_st in _VALID_CP_STATUSES:
        out["counterparty_status"] = cp_st
    names = [str(n).strip() for n in (raw.get("target_counterparty_names") or []) if str(n).strip()]
    if names:
        out["target_counterparty_names"] = names
    v_st = str(raw.get("verification_status") or "").strip().upper()
    if v_st in _VALID_VER_STATUSES:
        out["verification_status"] = v_st
    return out


def attach_structured_classification(
    consistency_assessment: str,
    structured: dict[str, Any] | None,
) -> str:
    """Attach compact structured JSON suffix to consistency_assessment when provided."""
    compact = normalize_structured_classification(structured)
    if not compact:
        return consistency_assessment
    encoded = json.dumps(compact, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return f"{consistency_assessment.rstrip()} {_MARKER}{encoded}]"


def extract_structured_classification(finding: Any) -> dict[str, Any]:
    """Extract typed classification fields from a finding dict or InvestigationFindingRecord."""
    if isinstance(finding, dict):
        direct = normalize_structured_classification(finding)
        text = str(finding.get("consistency_assessment") or "")
    else:
        direct = {}
        text = str(getattr(finding, "consistency_assessment", "") or "")

    parsed: dict[str, Any] = {}
    idx = text.find(_MARKER)
    if idx != -1 and text.endswith("]"):
        raw_json = text[idx + len(_MARKER) : -1].strip()
        try:
            loaded = json.loads(raw_json)
            if isinstance(loaded, dict):
                parsed = normalize_structured_classification(loaded)
        except json.JSONDecodeError:
            parsed = {}

    merged = {**parsed, **direct}
    return merged


def finding_record_to_case_dict(finding: Any) -> dict[str, Any]:
    """Serialize an InvestigationFindingRecord with typed structured fields for Case consumption."""
    structured = extract_structured_classification(finding)
    return {
        "finding_id": finding.finding_id,
        "thread_id": getattr(finding, "thread_id", ""),
        "claim_references_csv": finding.claim_references_csv,
        "supporting_evidence_refs_csv": finding.supporting_evidence_refs_csv,
        "finding_status": finding.finding_status,
        "evidence_strength": finding.evidence_strength,
        "reasoning_summary": finding.reasoning_summary,
        "limitations": finding.limitations,
        "graph_version": getattr(finding, "graph_version", ""),
        **structured,
    }
