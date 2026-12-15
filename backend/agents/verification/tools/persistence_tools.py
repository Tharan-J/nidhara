"""Tools 17-24: Structured Investigation Persistence & Dossier Tools for Verification Agent."""

import json
from typing import Any, Literal
from pydantic import BaseModel, Field
from sqlalchemy import select

from agents.verification.tools.registry import (
    VerificationToolContext,
    VerificationToolRegistry,
    VerificationToolSpec,
)
from agents.evidence.tools.registry import ToolPermission
from app.core.exceptions import BusinessScopeViolationError, ToolExecutionError
from app.db.models import (
    ClarificationRequestRecord,
    InvestigationFindingRecord,
    InvestigationTaskRecord,
)
from app.schemas.verification import (
    ConflictResolutionStatus,
    ConflictType,
    EvidenceStrength,
    FindingStatus,
    IntegrityAssessment,
    InvestigationAction,
)
from app.services.dossier import DossierGeneratorService


def _assert_business(ctx: VerificationToolContext, business_id: str) -> None:
    if business_id != ctx.business_id:
        raise BusinessScopeViolationError(
            f"Requested business_id '{business_id}' does not match active business '{ctx.business_id}'."
        )


class CreateInvestigationTaskInput(BaseModel):
    business_id: str
    graph_version: str
    investigation_thread: str = Field(..., min_length=1)
    target_entities: list[str] = Field(default_factory=list)
    objective: str = Field(..., min_length=1)
    reason: str = Field(..., min_length=1)
    priority: str = Field(default="MEDIUM")
    dependencies: list[str] = Field(default_factory=list)


class UpdateInvestigationStatusInput(BaseModel):
    business_id: str
    task_id: str = Field(..., min_length=1)
    status: str = Field(..., min_length=1)
    outcome_summary: str = ""


class RecordInvestigationFindingInput(BaseModel):
    business_id: str
    graph_version: str
    investigation_task_id: str = Field(..., min_length=1)
    claim_references: list[str] = Field(
        default_factory=list,
        description="Business claim, order, or invoice identifiers evaluated by this finding.",
    )
    supporting_evidence_references: list[str] = Field(
        ...,
        min_length=1,
        description=(
            "Required non-empty list of valid evidence graph node_id or relationship_id "
            "references that directly support this finding."
        ),
    )
    evidence_strength: EvidenceStrength
    validity_assessment: str = Field(..., min_length=1)
    consistency_assessment: str = Field(..., min_length=1)
    integrity_assessment: IntegrityAssessment = IntegrityAssessment.NONE
    finding_status: FindingStatus
    reasoning_summary: str = Field(..., min_length=1)
    limitations: str = ""
    reclassified_category: Literal[
        "CAPEX",
        "OPERATING_REVENUE",
        "OPERATING_EXPENSE",
        "OWNER_TRANSFER",
        "LOAN",
        "REFUND",
        "EXCLUDED",
        "UNCLASSIFIED",
    ] | None = None
    target_entity_classification: Literal[
        "CUSTOMER", "SUPPLIER", "OWNER", "LENDER", "ASSET", "EXPENSE", "REVENUE"
    ] | None = None
    counterparty_status: Literal[
        "CONFIRMED_CUSTOMER", "CONFIRMED_SUPPLIER", "UNRESOLVED", "DISPUTED"
    ] | None = None
    target_counterparty_names: list[str] = Field(default_factory=list)
    verification_status: Literal["VERIFIED", "QUALIFIED", "UNVERIFIED", "CONTRADICTED"] | None = None


class RecordInvestigationDecisionInput(BaseModel):
    business_id: str
    graph_version: str
    decision_type: InvestigationAction
    rationale: str = Field(..., min_length=1)
    evidence_references: list[str] = Field(default_factory=list)
    alternatives_considered: str = ""
    resulting_action: str = Field(..., min_length=1)
    task_id: str | None = None
    finding_id: str | None = None


class CreateCrossInvestigationConflictInput(BaseModel):
    business_id: str
    graph_version: str
    conflict_type: ConflictType
    thread_a_id: str = Field(..., min_length=1)
    thread_b_id: str = Field(..., min_length=1)
    finding_a_id: str = Field(..., min_length=1)
    finding_b_id: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)


class UpdateConflictResolutionInput(BaseModel):
    business_id: str
    conflict_id: str = Field(..., min_length=1)
    resolution_status: ConflictResolutionStatus
    resolution_notes: str = Field(..., min_length=1)
    resolved_by: str = Field(default="verification_agent_coordinator")


class RecordOwnerInterpretationInput(BaseModel):
    business_id: str
    graph_version: str
    related_claims: list[str] = Field(default_factory=list)
    supporting_transactions: list[str] = Field(default_factory=list)
    supporting_documents: list[str] = Field(default_factory=list)
    ai_interpretation_text: str = Field(..., min_length=1)
    based_on_observed_records: bool = True
    based_on_owner_statements: bool = False
    independent_corroboration_status: str = "NOT_INDEPENDENTLY_CORROBORATED"


class GenerateVerifiedEvidenceDossierInput(BaseModel):
    business_id: str
    graph_version: str


def _create_investigation_task(
    ctx: VerificationToolContext, args: CreateInvestigationTaskInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    norm_key = ctx.audit_service._normalize_thread_key(args.investigation_thread)
    target_thread_id = f"{norm_key.lower()}_thread" if norm_key else ctx.thread_id
    target_thread_type = norm_key or args.investigation_thread
    task = ctx.audit_service.create_task(
        verification_id=ctx.verification_id,
        workflow_id=ctx.workflow_id,
        business_id=ctx.business_id,
        thread_id=target_thread_id,
        thread_type=target_thread_type,
        target_entities=args.target_entities,
        objective=args.objective,
        reason=args.reason,
        priority=args.priority,
        dependencies=args.dependencies,
        graph_version=args.graph_version,
    )
    return {
        "task_id": task.task_id,
        "thread_type": task.thread_type,
        "status": task.status,
        "graph_version": task.graph_version,
    }


def _update_investigation_status(
    ctx: VerificationToolContext, args: UpdateInvestigationStatusInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    task = ctx.audit_service.update_task_status(
        business_id=ctx.business_id,
        task_id=args.task_id,
        status=args.status,
        outcome_summary=args.outcome_summary,
    )
    return {
        "task_id": task.task_id,
        "status": task.status,
        "outcome_summary": task.outcome_summary,
    }


def _norm_claim_variants(value: str) -> set[str]:
    v = (value or "").strip().upper()
    if not v:
        return set()
    return {v, v.replace("-NODE-", "-")}


def _has_independent_corroboration_for_claims(
    ctx: VerificationToolContext,
    cleaned_refs: list[str],
    affected_variants: set[str],
) -> bool:
    """Return True only if a T2/T3 graph node/relationship directly supports the affected claim(s)."""
    if not hasattr(ctx.graph_reader, "get_node_details"):
        return False
    for ref in cleaned_refs:
        try:
            details = ctx.graph_reader.get_node_details(
                business_id=ctx.business_id,
                graph_version=ctx.graph_version,
                node_id=ref,
            )
        except Exception:
            details = None
        if not isinstance(details, dict):
            continue
        node = details.get("node") if isinstance(details.get("node"), dict) else details
        ev_class = str(node.get("evidence_classification") or "").strip().upper()
        if ev_class not in {"T2", "T3"}:
            continue
        node_variants = _norm_claim_variants(str(node.get("node_id") or ref))
        if node.get("record_id"):
            node_variants |= _norm_claim_variants(str(node["record_id"]))
        if node_variants & affected_variants:
            return True
        for rel in details.get("relationships") or []:
            if not isinstance(rel, dict):
                continue
            if str(rel.get("uncertainty_status") or "").strip().upper() != "SUPPORTED":
                continue
            rel_targets = (
                _norm_claim_variants(str(rel.get("target_node_id") or ""))
                | _norm_claim_variants(str(rel.get("source_node_id") or ""))
                | _norm_claim_variants(str(rel.get("other_node_id") or ""))
            )
            if rel_targets & affected_variants:
                return True
    return False


def _enforce_owner_unavailable_finding_guard(
    ctx: VerificationToolContext,
    *,
    claim_references: list[str],
    cleaned_refs: list[str],
    evidence_strength: EvidenceStrength,
    finding_status: FindingStatus,
    limitations: str,
) -> tuple[str, str, str]:
    """Prevent OWNER_UNAVAILABLE response provenance from overwriting unsupported claim strength."""
    if getattr(ctx, "db", None) is None:
        return evidence_strength.value, finding_status.value, limitations
    if evidence_strength != EvidenceStrength.OWNER_STATEMENT:
        return evidence_strength.value, finding_status.value, limitations

    clars = list(
        ctx.db.scalars(
            select(ClarificationRequestRecord)
            .where(ClarificationRequestRecord.verification_id == ctx.verification_id)
            .order_by(ClarificationRequestRecord.id)
        ).all()
    )
    unavailable_variants: set[str] = set()
    resolved_variants: set[str] = set()
    for clar in clars:
        variants: set[str] = set()
        for aid in clar.affected_record_ids_json or []:
            variants |= _norm_claim_variants(str(aid))
        if clar.status == "OWNER_UNAVAILABLE":
            unavailable_variants |= variants
        elif clar.status in {"OWNER_RESPONDED", "DOCUMENT_RECEIVED", "OWNER_CORRECTED"}:
            resolved_variants |= variants

    active_unavailable = unavailable_variants - resolved_variants
    if not active_unavailable:
        return evidence_strength.value, finding_status.value, limitations

    finding_variants: set[str] = set()
    for cid in claim_references + cleaned_refs:
        finding_variants |= _norm_claim_variants(str(cid))

    matched_affected = finding_variants & active_unavailable
    if not matched_affected:
        return evidence_strength.value, finding_status.value, limitations

    if _has_independent_corroboration_for_claims(ctx, cleaned_refs, matched_affected):
        return evidence_strength.value, finding_status.value, limitations

    updated_limitations = limitations.strip()
    if "independent corroboration: none" not in updated_limitations.lower():
        note = "Independent corroboration: NONE (OWNER_UNAVAILABLE)."
        updated_limitations = f"{updated_limitations} {note}".strip() if updated_limitations else note
    enforced_status = (
        FindingStatus.UNRESOLVED.value
        if finding_status in {FindingStatus.QUALIFIED, FindingStatus.VERIFIED, FindingStatus.UNRESOLVED}
        else finding_status.value
    )
    return EvidenceStrength.UNSUPPORTED.value, enforced_status, updated_limitations


def _has_non_bank_independent_doc(
    ctx: VerificationToolContext,
    cleaned_refs: list[str],
) -> bool:
    """Return True if refs include or link to a T2/T3 non-bank corroborating document."""
    if not hasattr(ctx.graph_reader, "get_node_details"):
        return False
    for ref in cleaned_refs:
        try:
            details = ctx.graph_reader.get_node_details(
                business_id=ctx.business_id,
                graph_version=ctx.graph_version,
                node_id=ref,
            )
        except Exception:
            details = None
        if not isinstance(details, dict):
            continue
        node = details.get("node") if isinstance(details.get("node"), dict) else details
        ev_class = str(node.get("evidence_classification") or "").strip().upper()
        node_type = str(node.get("node_type") or "").strip()
        doc_type = str(node.get("document_type") or "").strip().lower()
        if node_type == "Document" and ev_class in {"T2", "T3"} and "bank_statement" not in doc_type:
            return True
    return False


def _enforce_mixed_provenance_finding_guard(
    ctx: VerificationToolContext,
    *,
    claim_references: list[str],
    cleaned_refs: list[str],
    evidence_strength: EvidenceStrength,
    finding_status: FindingStatus,
    integrity_assessment: IntegrityAssessment,
    reasoning_summary: str,
    limitations: str,
) -> tuple[str, str, str, str]:
    """Prevent owner-statement-dependent explanations from being persisted as VERIFIED/INDEPENDENTLY_CONFIRMED."""
    if getattr(ctx, "db", None) is None:
        return evidence_strength.value, finding_status.value, integrity_assessment.value, limitations
    if not (
        finding_status == FindingStatus.VERIFIED
        and evidence_strength in {EvidenceStrength.INDEPENDENTLY_CONFIRMED, EvidenceStrength.THIRD_PARTY_CORROBORATED}
    ):
        return evidence_strength.value, finding_status.value, integrity_assessment.value, limitations

    clars = list(
        ctx.db.scalars(
            select(ClarificationRequestRecord)
            .where(ClarificationRequestRecord.verification_id == ctx.verification_id)
            .order_by(ClarificationRequestRecord.id)
        ).all()
    )
    finding_variants: set[str] = set()
    for cid in claim_references + cleaned_refs:
        finding_variants |= _norm_claim_variants(str(cid))

    has_owner_statement_clar = False
    for clar in clars:
        if clar.status in {"OWNER_RESPONDED", "OWNER_DISPUTED", "OWNER_CORRECTED"}:
            clar_variants: set[str] = set()
            for aid in clar.affected_record_ids_json or []:
                clar_variants |= _norm_claim_variants(str(aid))
            if finding_variants & clar_variants:
                has_owner_statement_clar = True
                break

    combined_text = f"{limitations} {reasoning_summary}".lower()
    mentions_owner_explanation = any(
        phrase in combined_text
        for phrase in (
            "owner statement",
            "owner clarified",
            "owner explanation",
            "owner attestation",
            "owner-asserted",
            "relies on t4",
        )
    )
    if not (has_owner_statement_clar and mentions_owner_explanation):
        return evidence_strength.value, finding_status.value, integrity_assessment.value, limitations

    if _has_non_bank_independent_doc(ctx, cleaned_refs):
        return evidence_strength.value, finding_status.value, integrity_assessment.value, limitations

    updated_limitations = limitations.strip()
    note = "Bank-level cash movement is independently confirmed; commercial/variance explanation relies on T4 OWNER_STATEMENT without independent third-party corroboration."
    if "without independent third-party corroboration" not in updated_limitations.lower():
        updated_limitations = f"{updated_limitations} {note}".strip() if updated_limitations else note

    updated_integrity = (
        IntegrityAssessment.DOCUMENTATION_GAP.value
        if integrity_assessment == IntegrityAssessment.NONE
        else integrity_assessment.value
    )
    return (
        EvidenceStrength.OWNER_STATEMENT.value,
        FindingStatus.QUALIFIED.value,
        updated_integrity,
        updated_limitations,
    )


def _enforce_weak_provenance_verified_guard(
    *,
    claim_references: list[str],
    cleaned_refs: list[str],
    evidence_strength: EvidenceStrength,
    finding_status: FindingStatus,
    integrity_assessment: IntegrityAssessment,
    reasoning_summary: str,
    limitations: str,
) -> tuple[str, str, str, str]:
    """Ensure OWNER_STATEMENT, AGENT_INFERENCE, and UNSUPPORTED never persist as VERIFIED."""
    if finding_status != FindingStatus.VERIFIED:
        return (
            evidence_strength.value,
            finding_status.value,
            integrity_assessment.value,
            limitations,
        )

    weak_strengths = {
        EvidenceStrength.OWNER_STATEMENT,
        EvidenceStrength.AGENT_INFERENCE,
        EvidenceStrength.UNSUPPORTED,
    }
    if evidence_strength not in weak_strengths:
        return (
            evidence_strength.value,
            finding_status.value,
            integrity_assessment.value,
            limitations,
        )

    updated_integrity = (
        IntegrityAssessment.DOCUMENTATION_GAP.value
        if integrity_assessment == IntegrityAssessment.NONE
        else integrity_assessment.value
    )
    updated_limitations = limitations.strip()

    if evidence_strength == EvidenceStrength.OWNER_STATEMENT:
        lower_lim = updated_limitations.lower()
        if "owner statement" not in lower_lim and "t4" not in lower_lim:
            note = (
                "Bank-level cash movement (if present) is independently confirmed; "
                "commercial explanation relies on T4 OWNER_STATEMENT without independent corroboration."
            )
            updated_limitations = f"{updated_limitations} {note}".strip() if updated_limitations else note
        return (
            evidence_strength.value,
            FindingStatus.QUALIFIED.value,
            updated_integrity,
            updated_limitations,
        )

    if evidence_strength == EvidenceStrength.AGENT_INFERENCE:
        has_interpretable_claim = bool(claim_references and reasoning_summary.strip())
        target_status = (
            FindingStatus.QUALIFIED.value
            if has_interpretable_claim
            else FindingStatus.UNRESOLVED.value
        )
        return (
            evidence_strength.value,
            target_status,
            updated_integrity,
            updated_limitations,
        )

    # EvidenceStrength.UNSUPPORTED + VERIFIED -> UNRESOLVED
    return (
        evidence_strength.value,
        FindingStatus.UNRESOLVED.value,
        updated_integrity,
        updated_limitations,
    )


def _extract_node_source_ids(node: dict[str, Any]) -> set[str]:
    """Extract source/document identifiers from a graph node payload."""
    sources: set[str] = set()
    props = node.get("properties") if isinstance(node.get("properties"), dict) else {}
    raw_refs = (
        node.get("source_references")
        or node.get("source_references_json")
        or props.get("source_references_json")
    )
    if isinstance(raw_refs, str):
        try:
            raw_refs = json.loads(raw_refs)
        except Exception:
            raw_refs = []
    if isinstance(raw_refs, list):
        for item in raw_refs:
            if isinstance(item, dict):
                for key in ("source_id", "document_id"):
                    val = str(item.get(key) or "").strip()
                    if val:
                        sources.add(val)
    for src_dict in (node, props):
        for key in ("document_id", "source_id"):
            val = str(src_dict.get(key) or "").strip()
            if val:
                sources.add(val)
    return sources


def _enforce_duplicate_transaction_ambiguity_guard(
    ctx: VerificationToolContext,
    *,
    cleaned_refs: list[str],
    finding_status: str,
    integrity_assessment: str,
    limitations: str,
) -> tuple[str, str, str]:
    """Prevent single-source T2 duplicate-candidate transactions from being labeled manipulation."""
    if integrity_assessment != IntegrityAssessment.POTENTIAL_MANIPULATION_INDICATOR.value:
        return finding_status, integrity_assessment, limitations
    if not hasattr(ctx.graph_reader, "get_node_details"):
        return finding_status, integrity_assessment, limitations

    txn_nodes: list[dict[str, Any]] = []
    for ref in cleaned_refs:
        if ":" in ref:
            continue
        try:
            details = ctx.graph_reader.get_node_details(
                business_id=ctx.business_id,
                graph_version=ctx.graph_version,
                node_id=ref,
            )
        except Exception:
            details = None
        if not isinstance(details, dict):
            continue
        node = details.get("node") if isinstance(details.get("node"), dict) else details
        node_type = str(node.get("node_type") or node.get("node_label") or "").strip()
        if node_type != "Transaction":
            return finding_status, integrity_assessment, limitations
        txn_nodes.append(node)

    if len(txn_nodes) < 2:
        return finding_status, integrity_assessment, limitations

    amounts: set[str] = set()
    ref_nums: set[str] = set()
    all_sources: set[str] = set()
    for node in txn_nodes:
        prov = node.get("provenance") if isinstance(node.get("provenance"), dict) else {}
        props = node.get("properties") if isinstance(node.get("properties"), dict) else {}
        ev_class = str(
            node.get("evidence_classification") or prov.get("evidence_classification") or ""
        ).strip().upper()
        if ev_class != "T2":
            return finding_status, integrity_assessment, limitations
        amt = node.get("amount") if node.get("amount") is not None else props.get("amount")
        ref_num = str(
            node.get("reference_number") or props.get("reference_number") or ""
        ).strip()
        node_sources = _extract_node_source_ids(node)
        if amt is None or not ref_num or not node_sources:
            return finding_status, integrity_assessment, limitations
        amounts.add(str(amt))
        ref_nums.add(ref_num)
        all_sources |= node_sources

    if len(amounts) != 1 or len(ref_nums) != 1 or len(all_sources) != 1:
        return finding_status, integrity_assessment, limitations

    new_status = (
        FindingStatus.UNRESOLVED.value
        if finding_status == FindingStatus.DISPUTED.value
        else finding_status
    )
    updated_limitations = limitations.strip()
    note = (
        "Duplicate-candidate T2 bank entries from a single bank statement without independent "
        "alteration or conflicting source evidence represent unresolved ambiguity rather than a manipulation indicator."
    )
    if "without independent alteration" not in updated_limitations.lower():
        updated_limitations = f"{updated_limitations} {note}".strip() if updated_limitations else note
    return new_status, IntegrityAssessment.UNRESOLVED_AMBIGUITY.value, updated_limitations


_RESOLVED_CLAR_STATUSES = {
    "OWNER_RESPONDED",
    "DOCUMENT_RECEIVED",
    "OWNER_CORRECTED",
    "OWNER_DISPUTED",
    "OWNER_UNAVAILABLE",
    "EXPIRED_OR_CANCELLED",
}


def _supersede_pre_clarification_findings(
    ctx: VerificationToolContext,
    *,
    new_finding: InvestigationFindingRecord,
    claim_references: list[str],
    graph_version: str,
) -> None:
    """Supersede earlier same-thread pre-clarification findings when resumed for the exact claim set."""
    if getattr(ctx, "db", None) is None:
        return
    new_claims = {c.strip().upper() for c in claim_references if c and c.strip()}
    if not new_claims:
        return

    clars = list(
        ctx.db.scalars(
            select(ClarificationRequestRecord)
            .where(ClarificationRequestRecord.verification_id == ctx.verification_id)
            .order_by(ClarificationRequestRecord.id)
        ).all()
    )
    resolved_clar_variants: set[str] = set()
    for clar in clars:
        if clar.status in _RESOLVED_CLAR_STATUSES:
            for aid in clar.affected_record_ids_json or []:
                resolved_clar_variants |= _norm_claim_variants(str(aid))
    if not resolved_clar_variants:
        return

    new_claim_variants: set[str] = set()
    for cid in claim_references:
        new_claim_variants |= _norm_claim_variants(str(cid))
    if not (new_claim_variants & resolved_clar_variants):
        return

    prior_findings = list(
        ctx.db.scalars(
            select(InvestigationFindingRecord)
            .where(
                InvestigationFindingRecord.verification_id == ctx.verification_id,
                InvestigationFindingRecord.thread_id == ctx.thread_id,
                InvestigationFindingRecord.finding_id != new_finding.finding_id,
            )
            .order_by(InvestigationFindingRecord.id)
        ).all()
    )
    for old in prior_findings:
        if old.finding_status in {"SUPERSEDED", FindingStatus.ESCALATED.value}:
            continue
        old_claims = {
            c.strip().upper()
            for c in (old.claim_references_csv or "").split(",")
            if c and c.strip()
        }
        if old_claims != new_claims:
            continue
        ctx.audit_service.update_finding_with_history(
            finding_id=old.finding_id,
            business_id=ctx.business_id,
            new_status="SUPERSEDED",
            change_reason=(
                f"Superseded by post-clarification finding '{new_finding.finding_id}' "
                f"({new_finding.finding_status} / {new_finding.integrity_assessment}) "
                f"for claim set {sorted(new_claims)}."
            ),
            changed_by_agent=f"verification_agent_{ctx.thread_id}",
            graph_version=graph_version,
        )


def _normalize_optional_id(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _ensure_entity_exists(
    ctx: VerificationToolContext,
    *,
    model: type[InvestigationTaskRecord] | type[InvestigationFindingRecord],
    id_column: Any,
    value: str,
    field_name: str,
    hint: str,
) -> None:
    db = getattr(ctx.audit_service, "db", None)
    if db is None:
        return
    exists = db.execute(
        select(model.id).where(id_column == value, model.business_id == ctx.business_id)
    ).first()
    if exists is None:
        raise ToolExecutionError(
            f"Invalid {field_name} '{value}': not found for business '{ctx.business_id}'. {hint}"
        )


def _record_investigation_finding(
    ctx: VerificationToolContext, args: RecordInvestigationFindingInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    _ensure_entity_exists(
        ctx,
        model=InvestigationTaskRecord,
        id_column=InvestigationTaskRecord.task_id,
        value=args.investigation_task_id,
        field_name="investigation_task_id",
        hint="Pass a valid task_id created by create_investigation_task.",
    )
    cleaned_refs = list(
        dict.fromkeys(r.strip() for r in args.supporting_evidence_references if r and r.strip())
    )
    if not cleaned_refs:
        raise ToolExecutionError(
            "supporting_evidence_references must contain at least one valid evidence graph node_id or relationship_id."
        )

    if hasattr(ctx.graph_reader, "verify_reference_ids"):
        valid_refs = ctx.graph_reader.verify_reference_ids(
            business_id=ctx.business_id,
            graph_version=ctx.graph_version,
            reference_ids=cleaned_refs,
        )
    else:
        valid_refs = set()
        for ref_id in cleaned_refs:
            if ref_id in ctx.visited_nodes or ref_id in ctx.visited_relationships:
                valid_refs.add(ref_id)
                continue
            try:
                ctx.graph_reader.get_node_details(
                    business_id=ctx.business_id,
                    graph_version=ctx.graph_version,
                    node_id=ref_id,
                )
                valid_refs.add(ref_id)
            except Exception:
                pass

    invalid_refs = [r for r in cleaned_refs if r not in valid_refs]
    if invalid_refs:
        raise ToolExecutionError(
            f"Invalid supporting_evidence_references not found in evidence graph '{ctx.graph_version}': {invalid_refs}"
        )

    eff_strength, eff_status, eff_limitations = _enforce_owner_unavailable_finding_guard(
        ctx,
        claim_references=args.claim_references,
        cleaned_refs=cleaned_refs,
        evidence_strength=args.evidence_strength,
        finding_status=args.finding_status,
        limitations=args.limitations,
    )
    eff_integrity = args.integrity_assessment.value
    if eff_strength == args.evidence_strength.value and eff_status == args.finding_status.value:
        eff_strength, eff_status, eff_integrity, eff_limitations = _enforce_mixed_provenance_finding_guard(
            ctx,
            claim_references=args.claim_references,
            cleaned_refs=cleaned_refs,
            evidence_strength=args.evidence_strength,
            finding_status=args.finding_status,
            integrity_assessment=args.integrity_assessment,
            reasoning_summary=args.reasoning_summary,
            limitations=eff_limitations,
        )
    eff_strength, eff_status, eff_integrity, eff_limitations = _enforce_weak_provenance_verified_guard(
        claim_references=args.claim_references,
        cleaned_refs=cleaned_refs,
        evidence_strength=EvidenceStrength(eff_strength),
        finding_status=FindingStatus(eff_status),
        integrity_assessment=IntegrityAssessment(eff_integrity),
        reasoning_summary=args.reasoning_summary,
        limitations=eff_limitations,
    )
    eff_status, eff_integrity, eff_limitations = _enforce_duplicate_transaction_ambiguity_guard(
        ctx,
        cleaned_refs=cleaned_refs,
        finding_status=eff_status,
        integrity_assessment=eff_integrity,
        limitations=eff_limitations,
    )

    finding = ctx.audit_service.record_finding(
        verification_id=ctx.verification_id,
        workflow_id=ctx.workflow_id,
        business_id=ctx.business_id,
        task_id=args.investigation_task_id,
        thread_id=ctx.thread_id,
        claim_references=args.claim_references,
        supporting_evidence_refs=cleaned_refs,
        evidence_strength=eff_strength,
        validity_assessment=args.validity_assessment,
        consistency_assessment=args.consistency_assessment,
        integrity_assessment=eff_integrity,
        finding_status=eff_status,
        reasoning_summary=args.reasoning_summary,
        limitations=eff_limitations,
        graph_version=args.graph_version,
        structured_classification={
            "reclassified_category": args.reclassified_category,
            "target_entity_classification": args.target_entity_classification,
            "counterparty_status": args.counterparty_status,
            "target_counterparty_names": args.target_counterparty_names,
            "verification_status": args.verification_status,
        },
    )
    _supersede_pre_clarification_findings(
        ctx,
        new_finding=finding,
        claim_references=args.claim_references,
        graph_version=args.graph_version,
    )
    return {
        "finding_id": finding.finding_id,
        "task_id": finding.task_id,
        "supporting_evidence_refs_csv": finding.supporting_evidence_refs_csv,
        "finding_status": finding.finding_status,
        "evidence_strength": finding.evidence_strength,
        "integrity_assessment": finding.integrity_assessment,
    }


def _record_investigation_decision(
    ctx: VerificationToolContext, args: RecordInvestigationDecisionInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    clean_task_id = _normalize_optional_id(args.task_id)
    clean_finding_id = _normalize_optional_id(args.finding_id)
    if clean_task_id is not None:
        _ensure_entity_exists(
            ctx,
            model=InvestigationTaskRecord,
            id_column=InvestigationTaskRecord.task_id,
            value=clean_task_id,
            field_name="task_id",
            hint="Pass a valid task_id from investigation_tasks or omit task_id.",
        )
    if clean_finding_id is not None:
        _ensure_entity_exists(
            ctx,
            model=InvestigationFindingRecord,
            id_column=InvestigationFindingRecord.finding_id,
            value=clean_finding_id,
            field_name="finding_id",
            hint="Pass a valid finding_id returned by record_investigation_finding (not a task_id), or omit finding_id.",
        )
    dec = ctx.audit_service.record_decision(
        verification_id=ctx.verification_id,
        workflow_id=ctx.workflow_id,
        business_id=ctx.business_id,
        thread_id=ctx.thread_id,
        decision_type=args.decision_type.value,
        rationale=args.rationale,
        evidence_refs=args.evidence_references,
        alternatives_considered=args.alternatives_considered,
        resulting_action=args.resulting_action,
        graph_version=args.graph_version,
        task_id=clean_task_id,
        finding_id=clean_finding_id,
    )
    if args.decision_type == InvestigationAction.ESCALATE_REVIEW:
        ctx.escalated_for_review = True
    ctx.stop_action = args.decision_type.value
    return {
        "decision_id": dec.decision_id,
        "decision_type": dec.decision_type,
        "resulting_action": dec.resulting_action,
    }


def _create_cross_investigation_conflict(
    ctx: VerificationToolContext, args: CreateCrossInvestigationConflictInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    _ensure_entity_exists(
        ctx,
        model=InvestigationFindingRecord,
        id_column=InvestigationFindingRecord.finding_id,
        value=args.finding_a_id,
        field_name="finding_a_id",
        hint="Pass a valid finding_id returned by record_investigation_finding.",
    )
    _ensure_entity_exists(
        ctx,
        model=InvestigationFindingRecord,
        id_column=InvestigationFindingRecord.finding_id,
        value=args.finding_b_id,
        field_name="finding_b_id",
        hint="Pass a valid finding_id returned by record_investigation_finding.",
    )
    conflict = ctx.audit_service.create_conflict(
        verification_id=ctx.verification_id,
        workflow_id=ctx.workflow_id,
        business_id=ctx.business_id,
        conflict_type=args.conflict_type.value,
        thread_a_id=args.thread_a_id,
        thread_b_id=args.thread_b_id,
        finding_a_id=args.finding_a_id,
        finding_b_id=args.finding_b_id,
        description=args.description,
        graph_version=args.graph_version,
    )
    return {
        "conflict_id": conflict.conflict_id,
        "resolution_status": conflict.resolution_status,
    }


def _update_conflict_resolution(
    ctx: VerificationToolContext, args: UpdateConflictResolutionInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    conflict = ctx.audit_service.update_conflict_resolution(
        business_id=ctx.business_id,
        conflict_id=args.conflict_id,
        new_status=args.resolution_status.value,
        resolution_notes=args.resolution_notes,
        resolved_by=args.resolved_by,
    )
    return {
        "conflict_id": conflict.conflict_id,
        "resolution_status": conflict.resolution_status,
    }


def _record_owner_interpretation(
    ctx: VerificationToolContext, args: RecordOwnerInterpretationInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    interp = ctx.audit_service.record_owner_interpretation(
        verification_id=ctx.verification_id,
        workflow_id=ctx.workflow_id,
        business_id=ctx.business_id,
        graph_version=args.graph_version,
        related_claims=args.related_claims,
        supporting_transactions=args.supporting_transactions,
        supporting_documents=args.supporting_documents,
        ai_interpretation_text=args.ai_interpretation_text,
        based_on_observed_records=args.based_on_observed_records,
        based_on_owner_statements=args.based_on_owner_statements,
        independent_corroboration_status=args.independent_corroboration_status,
    )
    return {
        "interpretation_id": interp.interpretation_id,
        "owner_review_status": interp.owner_review_status,
        "independent_corroboration_status": interp.independent_corroboration_status,
    }


def _generate_verified_evidence_dossier(
    ctx: VerificationToolContext, args: GenerateVerifiedEvidenceDossierInput
) -> dict[str, Any]:
    _assert_business(ctx, args.business_id)
    generator = DossierGeneratorService(ctx.db)
    dossier = generator.generate_and_persist(
        verification_id=ctx.verification_id,
        graph_version=args.graph_version,
        intake=ctx.intake,
    )
    return {
        "dossier_id": dossier.dossier_id,
        "dossier_version": dossier.dossier_version,
        "graph_version": dossier.graph_version,
        "disclosure_included": dossier.disclosure_included,
        "generated_at": dossier.generated_at.isoformat(),
    }


def register_persistence_tools(registry: VerificationToolRegistry) -> None:
    """Register Tools 17-24: Structured Investigation Persistence & Dossier Tools."""
    registry.register(
        VerificationToolSpec(
            name="create_investigation_task",
            description="Persist a new investigation task with explicit objective, reason, priority, dependencies, and graph version.",
            permission=ToolPermission.HANDOFF,
            input_model=CreateInvestigationTaskInput,
            handler=_create_investigation_task,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="update_investigation_status",
            description="Persist progress and outcome of an investigation task.",
            permission=ToolPermission.HANDOFF,
            input_model=UpdateInvestigationStatusInput,
            handler=_update_investigation_status,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="record_investigation_finding",
            description=(
                "Record a structured verification finding with required valid supporting_evidence_references "
                "(existing graph node_id/relationship_id values), claim_references, evidence strength, "
                "validity, consistency, integrity assessments, and limitations."
            ),
            permission=ToolPermission.HANDOFF,
            input_model=RecordInvestigationFindingInput,
            handler=_record_investigation_finding,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="record_investigation_decision",
            description="Persist a significant investigation decision (CONTINUE, STOP_QUALIFIED, CHALLENGE_EVIDENCE_AGENT, REQUEST_OWNER_INPUT, ESCALATE_REVIEW).",
            permission=ToolPermission.HANDOFF,
            input_model=RecordInvestigationDecisionInput,
            handler=_record_investigation_decision,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="create_cross_investigation_conflict",
            description="Record an explicit disagreement between two investigation threads while preserving original findings.",
            permission=ToolPermission.HANDOFF,
            input_model=CreateCrossInvestigationConflictInput,
            handler=_create_cross_investigation_conflict,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="update_conflict_resolution",
            description="Record the resolution or unresolved status of an existing cross-investigation conflict.",
            permission=ToolPermission.HANDOFF,
            input_model=UpdateConflictResolutionInput,
            handler=_update_conflict_resolution,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="record_owner_interpretation",
            description="Persist a business-context financial interpretation and its owner review/approval lifecycle.",
            permission=ToolPermission.HANDOFF,
            input_model=RecordOwnerInterpretationInput,
            handler=_record_owner_interpretation,
        )
    )
    registry.register(
        VerificationToolSpec(
            name="generate_verified_evidence_dossier",
            description="Generate the final 8-section versioned Verified Financial Evidence Dossier from persisted records.",
            permission=ToolPermission.HANDOFF,
            input_model=GenerateVerifiedEvidenceDossierInput,
            handler=_generate_verified_evidence_dossier,
        )
    )
