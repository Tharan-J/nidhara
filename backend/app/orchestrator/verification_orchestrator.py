"""Orchestrator integration service for Nidhara Verification Agent verification workflows."""

from datetime import datetime, timezone
import hashlib
import re
import uuid
from typing import Any
from sqlalchemy import or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import BusinessScopeViolationError, OrchestratorHandoffError
from app.core.logging import get_logger
from app.db.models import (
    AgentMessageRecord,
    ClarificationRequestRecord,
    EvidenceRunRecord,
    IntakePackageRecord,
    OwnerResponseRecord,
    VerificationRunRecord,
)
from app.schemas.verification import ClarificationStatus
from app.services.verification_audit import VerificationAuditService

logger = get_logger(__name__)


def get_pending_clarification_ids(
    db: Session, *, verification_id: str, workflow_id: str
) -> list[str]:
    """Return ordered PENDING verification-agent clarification IDs for this run."""
    rows = db.scalars(
        select(ClarificationRequestRecord.clarification_id)
        .where(
            ClarificationRequestRecord.workflow_id == workflow_id,
            ClarificationRequestRecord.requested_by_agent == "verification_agent",
            ClarificationRequestRecord.status == ClarificationStatus.PENDING.value,
            or_(
                ClarificationRequestRecord.verification_id == verification_id,
                ClarificationRequestRecord.verification_id.is_(None),
            ),
        )
        .order_by(ClarificationRequestRecord.id)
    ).all()
    return list(rows)


_CLAIM_REL_TYPES = {"SETTLES", "CONTRADICTED_BY"}
_QUESTION_STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "these", "those",
    "please", "clarify", "confirm", "provide", "explain", "regarding", "between",
    "whether", "what", "why", "how", "can", "you", "any", "are", "was", "were",
    "does", "did", "has", "have", "been", "being", "about", "into", "against",
    "your", "our", "business", "records", "record", "transaction", "transactions",
    "amount", "date", "inr", "item",
}


def _norm_claim_variants(value: str) -> set[str]:
    v = (value or "").strip().upper()
    if not v:
        return set()
    out = {v, v.replace("-NODE-", "-")}
    if v.startswith("NODE-"):
        out.add(v[5:])
    return out


def _normalize_question(question: str) -> str:
    return " ".join(question.strip().lower().split())


def _extract_issue_tokens(question: str) -> tuple[set[str], set[str]]:
    """Return (meaningful_tokens, numeric_tokens) from a clarification question."""
    cleaned = re.sub(r"(?<=\d),(?=\d)", "", question.lower())
    raw_tokens = re.findall(r"[a-z0-9]+", cleaned)
    meaningful = {
        t for t in raw_tokens
        if (len(t) >= 3 and t not in _QUESTION_STOPWORDS) or (t.isdigit() and len(t) >= 2)
    }
    numeric = {t for t in raw_tokens if t.isdigit() and len(t) >= 2}
    return meaningful, numeric


def _questions_address_same_issue(q1: str, q2: str) -> bool:
    """Return True when two clarification questions ask about the same underlying issue."""
    nq1 = _normalize_question(q1)
    nq2 = _normalize_question(q2)
    if not nq1 or not nq2:
        return False
    if nq1 == nq2:
        return True
    tok1, num1 = _extract_issue_tokens(q1)
    tok2, num2 = _extract_issue_tokens(q2)
    shared = tok1 & tok2
    shared_nums = num1 & num2
    if len(shared_nums) >= 2:
        return True
    if len(shared) >= 2:
        union_size = len(tok1 | tok2)
        if union_size > 0 and (len(shared) / union_size) >= 0.15:
            return True
        if len(shared) >= 3:
            return True
    return False


def _node_identifying_variants(node: dict[str, Any]) -> set[str]:
    """Extract claim-identifying aliases from a graph node without traversing counterparties/documents."""
    props = node.get("properties") if isinstance(node.get("properties"), dict) else {}
    variants: set[str] = set()
    for key in ("node_id", "record_id", "invoice_number", "order_reference", "reference_number"):
        val = node.get(key) or props.get(key)
        if val:
            variants |= _norm_claim_variants(str(val))
    return variants


def _expand_claim_equivalence(
    graph_reader: Any | None,
    business_id: str,
    graph_version: str,
    record_ids: list[str],
) -> set[str]:
    """Expand record/invoice/transaction IDs across 1-hop SETTLES and CONTRADICTED_BY graph links."""
    equiv: set[str] = set()
    for rid in record_ids:
        equiv |= _norm_claim_variants(str(rid))
    if graph_reader is None or not equiv:
        return equiv

    matched_node_ids: set[str] = set()
    if hasattr(graph_reader, "search_nodes"):
        try:
            nodes = graph_reader.search_nodes(
                business_id=business_id,
                graph_version=graph_version,
                limit=50,
            )
        except Exception:
            nodes = []
        for node in nodes or []:
            if not isinstance(node, dict):
                continue
            if str(node.get("node_type") or "") in {"Business", "Counterparty", "Person", "Document", "GraphVersion"}:
                continue
            n_vars = _node_identifying_variants(node)
            if n_vars & equiv:
                equiv |= n_vars
                if node.get("node_id"):
                    matched_node_ids.add(str(node["node_id"]))

    if hasattr(graph_reader, "get_node_details"):
        probe_ids = list(matched_node_ids) + [
            str(r).strip() for r in record_ids if r and str(r).strip()
        ]
        visited: set[str] = set()
        linked_node_ids: list[str] = []
        for pid in probe_ids:
            if pid in visited:
                continue
            visited.add(pid)
            try:
                details = graph_reader.get_node_details(
                    business_id=business_id,
                    graph_version=graph_version,
                    node_id=pid,
                )
            except Exception:
                details = None
            if not isinstance(details, dict):
                continue
            node = details.get("node") if isinstance(details.get("node"), dict) else details
            if str(node.get("node_type") or "") in {"Business", "Counterparty", "Person", "Document", "GraphVersion"}:
                continue
            equiv |= _node_identifying_variants(node)
            for rel in details.get("relationships") or []:
                if not isinstance(rel, dict):
                    continue
                if str(rel.get("relationship_type") or "").strip().upper() not in _CLAIM_REL_TYPES:
                    continue
                for k in ("target_node_id", "source_node_id", "other_node_id"):
                    other = rel.get(k)
                    if other and str(other) not in visited:
                        equiv |= _norm_claim_variants(str(other))
                        linked_node_ids.append(str(other))
        for lid in linked_node_ids:
            if lid in visited:
                continue
            visited.add(lid)
            try:
                details = graph_reader.get_node_details(
                    business_id=business_id,
                    graph_version=graph_version,
                    node_id=lid,
                )
            except Exception:
                details = None
            if isinstance(details, dict):
                node = details.get("node") if isinstance(details.get("node"), dict) else details
                if str(node.get("node_type") or "") not in {"Business", "Counterparty", "Person", "Document", "GraphVersion"}:
                    equiv |= _node_identifying_variants(node)

    return equiv


def _advisory_lock_key(verification_id: str, canonical_claim: str) -> int:
    """Return a deterministic signed 64-bit PostgreSQL advisory lock key for a canonical claim."""
    digest = hashlib.sha256(f"clar_claim:{verification_id}:{canonical_claim}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big", signed=True)


def _acquire_claim_advisory_locks(
    db: Session, *, verification_id: str, canonical_claims: set[str]
) -> None:
    """Acquire PostgreSQL transaction-scoped advisory locks in deterministic sorted order."""
    if not canonical_claims:
        return
    bind = db.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return
    keys = sorted({_advisory_lock_key(verification_id, c) for c in canonical_claims})
    for k in keys:
        db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": k})


def _compute_clarification_dedup_key(
    *,
    verification_id: str,
    task_id: str | None,
    thread_id: str | None,
    question: str,
    affected_record_ids: list[str],
) -> str:
    normalized_q = _normalize_question(question)
    normalized_ids = ",".join(sorted({r.strip() for r in affected_record_ids if r and r.strip()}))
    raw = f"{verification_id}|{task_id or ''}|{thread_id or ''}|{normalized_q}|{normalized_ids}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class VerificationOrchestratorService:
    """Routes Verification Agent <-> Evidence Agent and Verification Agent <-> Intake Agent handoffs."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit = VerificationAuditService(db)

    def _find_existing_pending_message(
        self,
        *,
        verification_id: str,
        message_type: str,
        target_ids_csv: str,
        question_text: str,
    ) -> AgentMessageRecord | None:
        return self.db.scalar(
            select(AgentMessageRecord).where(
                AgentMessageRecord.verification_id == verification_id,
                AgentMessageRecord.message_type == message_type,
                AgentMessageRecord.target_ids_csv == target_ids_csv,
                AgentMessageRecord.question_text == question_text,
                AgentMessageRecord.status == "PENDING",
            )
        )

    def submit_evidence_question(
        self,
        *,
        verification_id: str,
        workflow_id: str,
        business_id: str,
        graph_version: str,
        target_ids: list[str],
        question_text: str,
        reason_text: str,
        required_evidence_text: str,
        related_finding_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        target_csv = ",".join(target_ids)
        existing = self._find_existing_pending_message(
            verification_id=verification_id,
            message_type="CROSS_EXAMINATION_QUESTION",
            target_ids_csv=target_csv,
            question_text=question_text,
        )
        if existing is not None:
            return {
                "message_id": existing.message_id,
                "status": existing.status,
                "routed_via": "orchestrator_to_evidence_agent",
                "deduplicated": True,
            }

        msg_id = f"msg_{uuid.uuid4().hex[:12]}"
        rec = AgentMessageRecord(
            message_id=msg_id,
            verification_id=verification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            sender_agent="verification_agent",
            recipient_agent="evidence_agent",
            message_type="CROSS_EXAMINATION_QUESTION",
            target_ids_csv=",".join(target_ids),
            question_text=question_text,
            reason_text=reason_text,
            required_evidence_text=required_evidence_text,
            related_finding_ids_csv=",".join(related_finding_ids or []),
            graph_version=graph_version,
            status="PENDING",
        )
        self.db.add(rec)
        run = self.db.scalar(
            select(VerificationRunRecord).where(
                VerificationRunRecord.verification_id == verification_id
            )
        )
        if run:
            run.pending_evidence_message_id = msg_id
        self.db.flush()

        self.audit.record_audit_event(
            verification_id=verification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            event_type="EVIDENCE_QUESTION_SUBMITTED",
            actor_agent="verification_agent",
            target_entity_type="agent_message",
            target_entity_id=msg_id,
            graph_version=graph_version,
            summary=f"Submitted cross-examination question '{msg_id}' to Evidence Agent.",
        )
        return {
            "message_id": msg_id,
            "status": "PENDING",
            "routed_via": "orchestrator_to_evidence_agent",
        }

    def submit_evidence_reassessment(
        self,
        *,
        verification_id: str,
        workflow_id: str,
        business_id: str,
        graph_version: str,
        reassessment_type: str,
        target_ids: list[str],
        question_text: str,
        reason_text: str,
        required_evidence_text: str,
        related_finding_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        msg_type = f"REASSESSMENT:{reassessment_type}"
        target_csv = ",".join(target_ids)
        existing = self._find_existing_pending_message(
            verification_id=verification_id,
            message_type=msg_type,
            target_ids_csv=target_csv,
            question_text=question_text,
        )
        if existing is not None:
            return {
                "message_id": existing.message_id,
                "status": existing.status,
                "reassessment_type": reassessment_type,
                "routed_via": "orchestrator_to_evidence_agent",
                "deduplicated": True,
            }

        msg_id = f"msg_{uuid.uuid4().hex[:12]}"
        rec = AgentMessageRecord(
            message_id=msg_id,
            verification_id=verification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            sender_agent="verification_agent",
            recipient_agent="evidence_agent",
            message_type=f"REASSESSMENT:{reassessment_type}",
            target_ids_csv=",".join(target_ids),
            question_text=question_text,
            reason_text=reason_text,
            required_evidence_text=required_evidence_text,
            related_finding_ids_csv=",".join(related_finding_ids or []),
            graph_version=graph_version,
            status="PENDING",
        )
        self.db.add(rec)
        run = self.db.scalar(
            select(VerificationRunRecord).where(
                VerificationRunRecord.verification_id == verification_id
            )
        )
        if run:
            run.pending_evidence_message_id = msg_id
        self.db.flush()

        self.audit.record_audit_event(
            verification_id=verification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            event_type="EVIDENCE_REASSESSMENT_REQUESTED",
            actor_agent="verification_agent",
            target_entity_type="agent_message",
            target_entity_id=msg_id,
            graph_version=graph_version,
            summary=f"Requested Evidence Agent reassessment ({reassessment_type}) via '{msg_id}'.",
        )
        return {
            "message_id": msg_id,
            "status": "PENDING",
            "reassessment_type": reassessment_type,
            "routed_via": "orchestrator_to_evidence_agent",
        }

    def record_evidence_agent_response(
        self,
        *,
        message_id: str,
        business_id: str,
        response_text: str,
        supporting_evidence_refs: list[str],
        assumptions_text: str,
        limitations_text: str,
        reassessment_outcome: str,
        resulting_graph_version: str | None = None,
    ) -> AgentMessageRecord:
        msg = self.audit.get_agent_message(message_id=message_id, business_id=business_id)
        msg.response_text = response_text
        msg.supporting_evidence_refs_csv = ",".join(supporting_evidence_refs)
        msg.assumptions_text = assumptions_text
        msg.limitations_text = limitations_text
        msg.reassessment_outcome = reassessment_outcome
        msg.resulting_graph_version = resulting_graph_version
        msg.status = "RESPONDED"
        msg.responded_at = datetime.now(timezone.utc)
        self.db.flush()

        self.audit.record_audit_event(
            verification_id=msg.verification_id,
            workflow_id=msg.workflow_id,
            business_id=business_id,
            event_type="EVIDENCE_AGENT_RESPONDED",
            actor_agent="evidence_agent",
            target_entity_type="agent_message",
            target_entity_id=message_id,
            graph_version=resulting_graph_version or msg.graph_version,
            summary=f"Evidence Agent responded to '{message_id}' (outcome={reassessment_outcome}).",
        )
        return msg

    def submit_verification_clarification(
        self,
        *,
        verification_id: str,
        workflow_id: str,
        business_id: str,
        graph_version: str,
        affected_record_ids: list[str],
        question_for_business_owner: str,
        why_it_matters: str,
        alternative_documents: list[str],
        priority: str,
        materiality: str,
        task_id: str | None = None,
        thread_id: str | None = None,
        graph_reader: Any | None = None,
    ) -> dict[str, Any]:
        cleaned_affected = [r.strip() for r in affected_record_ids if r and r.strip()]
        cid_equiv_map: dict[str, set[str]] = {}
        all_canonical_claims: set[str] = set()
        for cid in cleaned_affected:
            cid_vars = _expand_claim_equivalence(graph_reader, business_id, graph_version, [cid])
            cid_equiv_map[cid] = cid_vars
            all_canonical_claims |= cid_vars

        # Serialize concurrent PostgreSQL submissions for overlapping canonical claims before querying.
        _acquire_claim_advisory_locks(
            self.db,
            verification_id=verification_id,
            canonical_claims=all_canonical_claims,
        )

        existing_clars = list(
            self.db.scalars(
                select(ClarificationRequestRecord)
                .where(
                    ClarificationRequestRecord.verification_id == verification_id,
                    ClarificationRequestRecord.requested_by_agent == "verification_agent",
                )
                .order_by(ClarificationRequestRecord.id)
            ).all()
        )
        norm_q = _normalize_question(question_for_business_owner)

        if cleaned_affected and existing_clars:
            remaining_affected: list[str] = []
            matched_pending: ClarificationRequestRecord | None = None
            matched_terminal: ClarificationRequestRecord | None = None
            equiv_cache: dict[str, set[str]] = {}

            for cid in cleaned_affected:
                cid_vars = cid_equiv_map[cid]
                covered_by_pending: ClarificationRequestRecord | None = None
                covered_by_terminal: ClarificationRequestRecord | None = None
                for ex in existing_clars:
                    if ex.clarification_id not in equiv_cache:
                        equiv_cache[ex.clarification_id] = _expand_claim_equivalence(
                            graph_reader,
                            business_id,
                            ex.graph_version or graph_version,
                            list(ex.affected_record_ids_json or []),
                        )
                    ex_vars = equiv_cache[ex.clarification_id]
                    if not (cid_vars & ex_vars):
                        continue

                    ex_q = ex.question_for_business_owner or ""
                    same_issue = _questions_address_same_issue(ex_q, question_for_business_owner)
                    if ex.status == ClarificationStatus.PENDING.value:
                        if same_issue:
                            covered_by_pending = ex
                            break
                    elif ex.graph_version == graph_version:
                        if ex.status in {
                            ClarificationStatus.OWNER_UNAVAILABLE.value,
                            ClarificationStatus.EXPIRED_OR_CANCELLED.value,
                        }:
                            if same_issue or _normalize_question(ex_q) == norm_q:
                                covered_by_terminal = ex
                        elif ex.status in {
                            ClarificationStatus.OWNER_RESPONDED.value,
                            ClarificationStatus.DOCUMENT_RECEIVED.value,
                            ClarificationStatus.OWNER_CORRECTED.value,
                            ClarificationStatus.OWNER_DISPUTED.value,
                        }:
                            unanswered_flat = {
                                variant
                                for claim in (ex.provenance_json or {}).get("unanswered_claims", [])
                                for variant in _norm_claim_variants(str(claim))
                            }
                            if not (cid_vars & unanswered_flat) and same_issue:
                                covered_by_terminal = ex

                if covered_by_pending is not None:
                    matched_pending = matched_pending or covered_by_pending
                elif covered_by_terminal is not None:
                    matched_terminal = covered_by_terminal
                else:
                    remaining_affected.append(cid)

            if not remaining_affected:
                if matched_pending is not None:
                    return {
                        "clarification_id": matched_pending.clarification_id,
                        "status": matched_pending.status,
                        "routed_via": "orchestrator_to_intake_agent",
                        "deduplicated": True,
                    }
                if matched_terminal is not None:
                    return {
                        "clarification_id": matched_terminal.clarification_id,
                        "status": matched_terminal.status,
                        "routed_via": "orchestrator_to_intake_agent",
                        "deduplicated": True,
                        "already_answered": True,
                        "message": (
                            f"Clarification '{matched_terminal.clarification_id}' already exists for these claims "
                            f"with status '{matched_terminal.status}' on graph_version '{graph_version}'. "
                            "Call get_owner_response or proceed without re-asking."
                        ),
                    }
            else:
                affected_record_ids = remaining_affected

        dedup_key = _compute_clarification_dedup_key(
            verification_id=verification_id,
            task_id=task_id,
            thread_id=thread_id,
            question=question_for_business_owner,
            affected_record_ids=affected_record_ids,
        )
        clarification_id = f"clar_{uuid.uuid4().hex[:12]}"
        record = ClarificationRequestRecord(
            clarification_id=clarification_id,
            workflow_id=workflow_id,
            verification_id=verification_id,
            task_id=task_id,
            thread_id=thread_id,
            dedup_key=dedup_key,
            business_id=business_id,
            affected_record_ids_json=affected_record_ids,
            ambiguity_description=why_it_matters,
            possible_interpretations_json=[],
            question_for_business_owner=question_for_business_owner,
            required_context=why_it_matters,
            status=ClarificationStatus.PENDING.value,
            requested_by_agent="verification_agent",
            graph_version=graph_version,
            why_it_matters=why_it_matters,
            priority=priority,
            materiality=materiality,
            alternative_documents_csv=",".join(alternative_documents),
        )
        try:
            with self.db.begin_nested():
                self.db.add(record)
                self.db.flush()
        except IntegrityError:
            existing = self.db.scalar(
                select(ClarificationRequestRecord).where(
                    ClarificationRequestRecord.dedup_key == dedup_key,
                    ClarificationRequestRecord.status == ClarificationStatus.PENDING.value,
                )
            )
            if existing is not None:
                return {
                    "clarification_id": existing.clarification_id,
                    "status": existing.status,
                    "routed_via": "orchestrator_to_intake_agent",
                    "deduplicated": True,
                }
            raise

        run = self.db.scalar(
            select(VerificationRunRecord).where(
                VerificationRunRecord.verification_id == verification_id
            )
        )
        if run:
            if not run.pending_clarification_id:
                run.pending_clarification_id = clarification_id
            run.status = "AWAITING_CLARIFICATION"

        self.db.flush()
        self.audit.record_audit_event(
            verification_id=verification_id,
            workflow_id=workflow_id,
            business_id=business_id,
            event_type="OWNER_CLARIFICATION_REQUESTED",
            actor_agent="verification_agent",
            target_entity_type="clarification_request",
            target_entity_id=clarification_id,
            graph_version=graph_version,
            summary=f"Clarification '{clarification_id}' routed via Orchestrator to Intake Agent.",
        )
        return {
            "clarification_id": clarification_id,
            "status": ClarificationStatus.PENDING.value,
            "routed_via": "orchestrator_to_intake_agent",
        }

    def supply_owner_clarification_response(
        self,
        *,
        clarification_id: str,
        business_id: str,
        owner_response: str,
        responder_identity: str,
        disposition: ClarificationStatus = ClarificationStatus.OWNER_RESPONDED,
        attachment_refs: list[str] | None = None,
        responded_at: datetime | None = None,
        provenance: dict[str, Any] | None = None,
        verification_id: str | None = None,
    ) -> ClarificationRequestRecord:
        record = self.db.scalar(
            select(ClarificationRequestRecord).where(
                ClarificationRequestRecord.clarification_id == clarification_id
            )
        )
        if record is None:
            raise OrchestratorHandoffError(f"Clarification '{clarification_id}' not found.")
        if record.business_id != business_id:
            raise BusinessScopeViolationError("Cross-business clarification response forbidden.")
        if verification_id is not None and record.verification_id is not None and record.verification_id != verification_id:
            raise OrchestratorHandoffError(
                f"Clarification '{clarification_id}' does not belong to verification '{verification_id}'."
            )

        existing_resp = self.db.scalar(
            select(OwnerResponseRecord).where(
                OwnerResponseRecord.clarification_id == clarification_id
            )
        )
        if existing_resp is not None and record.status != ClarificationStatus.PENDING.value:
            return record

        if disposition == ClarificationStatus.PENDING:
            raise OrchestratorHandoffError(
                f"Cannot supply a PENDING disposition as an owner response for '{clarification_id}'."
            )

        ts = responded_at or datetime.now(timezone.utc)
        record.status = disposition.value
        if disposition == ClarificationStatus.EXPIRED_OR_CANCELLED:
            record.owner_response = None
            record.responded_at = None
            record.provenance_json = {
                **(provenance or {}),
                "disposition": disposition.value,
            }
            self.db.flush()
            return record

        record.owner_response = owner_response
        record.responded_at = ts

        answered_claims: list[str] = []
        unanswered_claims: list[str] = []
        affected_list = list(record.affected_record_ids_json or [])
        if len(affected_list) > 1 and owner_response:
            resp_lower = owner_response.lower()
            pkg_row = self.db.scalar(
                select(IntakePackageRecord).where(IntakePackageRecord.workflow_id == record.workflow_id)
            )
            hints_by_id: dict[str, set[str]] = {}
            if pkg_row and isinstance(pkg_row.payload_json, dict):
                for fr in pkg_row.payload_json.get("financial_records") or []:
                    rid = str(fr.get("record_id") or "")
                    if not rid:
                        continue
                    h: set[str] = {rid.lower()}
                    for fk in ("counterparty_name", "reference_number", "invoice_number"):
                        if fr.get(fk):
                            h.add(str(fr[fk]).lower())
                    if fr.get("amount") is not None:
                        amt_str = str(fr["amount"]).split(".")[0]
                        if amt_str and amt_str != "0":
                            h.add(amt_str)
                    hints_by_id[rid] = h
            for aid in affected_list:
                tokens = {aid.lower()} | hints_by_id.get(aid, set())
                if any(tok in resp_lower for tok in tokens if tok):
                    answered_claims.append(aid)
                else:
                    unanswered_claims.append(aid)
            if not answered_claims:
                unanswered_claims = []

        record.provenance_json = {
            **(provenance or {}),
            "responder_identity": responder_identity,
            **({"answered_claims": answered_claims, "unanswered_claims": unanswered_claims} if unanswered_claims else {}),
        }
        self.db.flush()

        self.audit.record_owner_response_structured(
            clarification_id=clarification_id,
            workflow_id=record.workflow_id,
            business_id=business_id,
            original_statement=owner_response,
            normalized_response=owner_response.strip(),
            responder_identity=responder_identity,
            attachment_refs=attachment_refs or [],
            related_claim_ids=record.affected_record_ids_json,
            disposition=disposition.value,
            responded_at=ts,
        )
        return record

    def dispatch_pending_evidence_messages(
        self,
        *,
        verification_id: str,
        neo4j_client: Any,
        llm: Any = None,
    ) -> list[AgentMessageRecord]:
        """Dispatch all PENDING AgentMessageRecords to EvidenceAgentRuntime."""
        from agents.evidence.runtime import EvidenceAgentRuntime

        pending = self.db.scalars(
            select(AgentMessageRecord)
            .where(
                AgentMessageRecord.verification_id == verification_id,
                AgentMessageRecord.status == "PENDING",
            )
            .order_by(AgentMessageRecord.id)
        ).all()

        results: list[AgentMessageRecord] = []
        if not pending:
            return results

        ev_runtime = EvidenceAgentRuntime(db=self.db, neo4j_client=neo4j_client)
        for msg in pending:
            try:
                updated = ev_runtime.handle_cross_examination(
                    message_id=msg.message_id, llm=llm
                )
                results.append(updated)
            except Exception as exc:
                logger.error(
                    "evidence_cross_exam_dispatch_failed",
                    message_id=msg.message_id,
                    error=str(exc),
                )
                msg.status = "FAILED"
                msg.reassessment_outcome = "DISPATCH_FAILED"
                msg.limitations_text = f"Evidence Agent dispatch failed: {exc}"
                msg.responded_at = datetime.now(timezone.utc)
                self.audit.record_audit_event(
                    verification_id=msg.verification_id,
                    workflow_id=msg.workflow_id,
                    business_id=msg.business_id,
                    event_type="EVIDENCE_CROSS_EXAM_FAILED",
                    actor_agent="orchestrator",
                    target_entity_type="agent_message",
                    target_entity_id=msg.message_id,
                    graph_version=msg.graph_version,
                    summary=f"Cross-examination dispatch failed for '{msg.message_id}': {exc}",
                )
                self.db.flush()
                results.append(msg)

        run = self.db.scalar(
            select(VerificationRunRecord).where(
                VerificationRunRecord.verification_id == verification_id
            )
        )
        if run:
            still_pending = self.db.scalar(
                select(AgentMessageRecord).where(
                    AgentMessageRecord.verification_id == verification_id,
                    AgentMessageRecord.status == "PENDING",
                )
            )
            run.pending_evidence_message_id = (
                still_pending.message_id if still_pending else None
            )
            self.db.flush()

        return results
