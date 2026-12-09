"""Selective thread invalidation and qualified-progress evaluation for Bravest."""

from decimal import Decimal
from typing import Any
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db.models import (
    CaseAssessmentRecord,
    ClarificationRequestRecord,
    IntakePackageRecord,
    InvestigationFindingRecord,
    InvestigationTaskRecord,
    VerificationPackageRecord,
)
from app.services.appraisal.materiality import MaterialityPolicyEvaluator, _to_decimal

_RECORD_TYPE_TO_THREADS: dict[str, set[str]] = {
    "invoice": {"REVENUE", "EXPENSES"},
    "sales_invoice": {"REVENUE"},
    "purchase_invoice": {"EXPENSES"},
    "expense": {"EXPENSES"},
    "receipt": {"REVENUE", "TRANSACTIONS"},
    "bank_transaction": {"TRANSACTIONS"},
    "transaction": {"TRANSACTIONS"},
    "order": {"ORDERS"},
    "customer": {"COUNTERPARTIES"},
    "supplier": {"COUNTERPARTIES"},
    "counterparty": {"COUNTERPARTIES"},
    "asset": {"EXPENSES"},
    "machinery": {"EXPENSES"},
}


def _threads_from_record_dict(rec: dict[str, Any]) -> set[str]:
    direction = str(rec.get("direction") or "").strip().upper()
    rec_type = str(rec.get("record_type") or rec.get("entity_type") or rec.get("node_type") or "").strip().lower()
    category = str(rec.get("category") or rec.get("document_category") or "").strip().lower()
    out: set[str] = set()

    is_inflow = direction in {"INFLOW", "CREDIT"}
    is_outflow = direction in {"OUTFLOW", "DEBIT"}

    if is_inflow:
        out.add("REVENUE")
    elif is_outflow:
        out.add("EXPENSES")

    if rec_type in _RECORD_TYPE_TO_THREADS:
        mapped = set(_RECORD_TYPE_TO_THREADS[rec_type])
        if is_inflow and rec_type == "invoice":
            mapped = {"REVENUE"}
        elif is_outflow and rec_type == "invoice":
            mapped = {"EXPENSES"}
        out.update(mapped)

    if category in {"bank_statement", "upi_statement"}:
        out.add("TRANSACTIONS")
    elif category in {"machinery_photo", "business_licence"}:
        out.add("EXPENSES")
    return out


def _collect_entity_domain_map(
    *,
    db: Session,
    workflow_id: str,
    graph_version: str | None,
    extra_hints: dict[str, set[str]] | None = None,
) -> dict[str, set[str]]:
    domain_map: dict[str, set[str]] = {
        k: set(v) for k, v in (extra_hints or {}).items()
    }

    pkg_row = db.scalar(
        select(IntakePackageRecord)
        .where(IntakePackageRecord.workflow_id == workflow_id)
        .order_by(desc(IntakePackageRecord.id))
    )
    if pkg_row is not None and isinstance(pkg_row.payload_json, dict):
        payload = pkg_row.payload_json
        for rec in payload.get("financial_records") or []:
            if not isinstance(rec, dict):
                continue
            threads = _threads_from_record_dict(rec)
            if not threads:
                continue
            for key in ("record_id", "document_id"):
                val = rec.get(key)
                if val:
                    domain_map.setdefault(str(val), set()).update(threads)
            cp = rec.get("counterparty_name")
            if cp:
                domain_map.setdefault(str(cp), set()).add("COUNTERPARTIES")
        for ent in payload.get("entities") or []:
            if not isinstance(ent, dict):
                continue
            threads = _threads_from_record_dict(ent)
            eid = ent.get("entity_id")
            if eid and threads:
                domain_map.setdefault(str(eid), set()).update(threads)

    vp_stmt = select(VerificationPackageRecord).where(VerificationPackageRecord.workflow_id == workflow_id)
    if graph_version:
        vp_stmt = vp_stmt.where(VerificationPackageRecord.graph_version == graph_version)
    vp_row = db.scalar(vp_stmt.order_by(desc(VerificationPackageRecord.id)))
    if vp_row is not None and isinstance(vp_row.package_json, dict):
        vp = vp_row.package_json
        for bucket in ("nodes", "financial_records", "entities"):
            for item in vp.get(bucket) or []:
                if not isinstance(item, dict):
                    continue
                threads = _threads_from_record_dict(item)
                if not threads:
                    continue
                for key in ("node_id", "record_id", "entity_id", "document_id"):
                    val = item.get(key)
                    if val:
                        domain_map.setdefault(str(val), set()).update(threads)

    return domain_map


def select_affected_thread_ids(
    *,
    db: Session,
    verification_id: str,
    workflow_id: str,
    graph_version: str | None,
    changed_ids: set[str],
    requesting_thread_ids: set[str] | None = None,
    thread_tasks: list[InvestigationTaskRecord] | None = None,
    entity_domain_hints: dict[str, set[str]] | None = None,
) -> list[str]:
    """Identify only verification threads affected by changed entities, with conservative fallback."""
    tasks = (
        list(thread_tasks)
        if thread_tasks is not None
        else list(
            db.scalars(
                select(InvestigationTaskRecord)
                .where(InvestigationTaskRecord.verification_id == verification_id)
                .order_by(InvestigationTaskRecord.id)
            ).all()
        )
    )
    if not tasks:
        return []

    req_threads = {str(t).strip() for t in (requesting_thread_ids or set()) if str(t).strip()}
    clean_changed = {str(x).strip() for x in changed_ids if str(x).strip()}
    if not clean_changed and not req_threads:
        return [t.thread_id for t in tasks]

    findings = list(
        db.scalars(
            select(InvestigationFindingRecord).where(
                InvestigationFindingRecord.verification_id == verification_id
            )
        ).all()
    )
    finding_threads_by_ref: dict[str, set[str]] = {}
    for f in findings:
        refs = [
            r.strip()
            for r in (f.supporting_evidence_refs_csv + "," + f.claim_references_csv).split(",")
            if r.strip()
        ]
        for ref in refs:
            finding_threads_by_ref.setdefault(ref, set()).add(f.thread_id)

    domain_map = _collect_entity_domain_map(
        db=db,
        workflow_id=workflow_id,
        graph_version=graph_version,
        extra_hints=entity_domain_hints,
    )

    known_targets_all = {
        x.strip()
        for t in tasks
        for x in (t.target_entities_csv or "").split(",")
        if x.strip()
    }
    unmapped_changed: set[str] = set()
    mapped_thread_types: set[str] = set()
    finding_hit_threads: set[str] = set()

    for cid in clean_changed:
        matched_any = cid in known_targets_all
        if cid in finding_threads_by_ref:
            finding_hit_threads.update(finding_threads_by_ref[cid])
            matched_any = True
        if cid in domain_map and domain_map[cid]:
            mapped_thread_types.update(domain_map[cid])
            matched_any = True
        if not matched_any:
            unmapped_changed.add(cid)

    # Conservative fallback: if any changed entity has no traceable target, finding, or domain mapping,
    # do not risk retaining stale conclusions across unknown domains.
    if unmapped_changed:
        return [t.thread_id for t in tasks]

    affected: list[str] = []
    for t in tasks:
        targets = {x.strip() for x in (t.target_entities_csv or "").split(",") if x.strip()}
        if (
            t.thread_id in req_threads
            or bool(targets & clean_changed)
            or t.thread_id in finding_hit_threads
            or t.thread_type in mapped_thread_types
        ):
            affected.append(t.thread_id)

    if not affected:
        return [t.thread_id for t in tasks]
    return affected


def can_release_qualified_snapshot(
    *,
    db: Session,
    verification_id: str,
    workflow_id: str,
    business_id: str,
    graph_version: str | None,
    graph_reader: Any | None = None,
) -> bool:
    """Return True iff independent conclusions exist and all pending clarifications are demonstrably non-material."""
    tasks = list(
        db.scalars(
            select(InvestigationTaskRecord).where(
                InvestigationTaskRecord.verification_id == verification_id
            )
        ).all()
    )
    if any(t.status == "AWAITING_EVIDENCE_REWORK" for t in tasks):
        return False
    has_completed_thread = any(t.status in {"COMPLETED", "COMPLETED_QUALIFIED"} for t in tasks)
    if not has_completed_thread:
        return False

    pending_clars = list(
        db.scalars(
            select(ClarificationRequestRecord).where(
                ClarificationRequestRecord.workflow_id == workflow_id,
                ClarificationRequestRecord.business_id == business_id,
                ClarificationRequestRecord.status == "PENDING",
            )
        ).all()
    )
    if not pending_clars:
        return True

    mat = MaterialityPolicyEvaluator(db, graph_reader=graph_reader).evaluate_workflow(
        workflow_id=workflow_id,
        business_id=business_id,
        graph_version=graph_version,
    )
    if not mat.can_release_final_case or mat.blocking_clarification_ids:
        return False

    # Require explicit LOW materiality OR a positive financial baseline proving < 10% impact.
    case = db.scalar(
        select(CaseAssessmentRecord).where(
            CaseAssessmentRecord.workflow_id == workflow_id,
            CaseAssessmentRecord.business_id == business_id,
        )
    )
    ref_amt = _to_decimal(case.requested_amount) if case is not None else Decimal("0")
    for clar in pending_clars:
        if (clar.priority or "").strip().upper() in {"HIGH", "CRITICAL"}:
            return False
        if (clar.materiality or "").strip().upper() == "LOW":
            continue
        if ref_amt <= Decimal("0"):
            return False
    return True
