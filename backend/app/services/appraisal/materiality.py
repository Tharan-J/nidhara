"""Deterministic Materiality Policy Evaluator for qualified vs blocking final dossiers.

Note: The 10% amount threshold is a provisional, configurable prototype assumption,
not a validated lending policy or regulatory rule.
"""

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import CaseAssessmentRecord, ClarificationRequestRecord
from app.graph.read_only import ReadOnlyEvidenceGraphReader

_UNRESOLVED_STATUSES = frozenset({"PENDING", "PRESENTED", "EXPIRED_OR_CANCELLED"})
_CORE_KEYWORDS = (
    "liability",
    "liabilities",
    "loan",
    "debt",
    "emi",
    "business_identity",
    "owner_identity",
    "continuity",
)


@dataclass(frozen=True)
class MaterialityEvaluationResult:
    """Deterministic outcome of evaluating unresolved clarifications for a workflow."""

    blocking_clarification_ids: list[str] = field(default_factory=list)
    non_material_clarification_ids: list[str] = field(default_factory=list)
    can_release_final_case: bool = True
    recommended_stage: str = "UPDATED"  # UPDATED | FINAL_QUALIFIED
    disclosures: list[str] = field(default_factory=list)


def _to_decimal(val: Any) -> Decimal:
    try:
        return abs(Decimal(str(val)))
    except (InvalidOperation, ValueError, TypeError):
        return Decimal("0")


class MaterialityPolicyEvaluator:
    """Evaluates whether unresolved/expired clarifications block Final Case Assessment."""

    def __init__(
        self,
        db: Session,
        *,
        graph_reader: ReadOnlyEvidenceGraphReader | None = None,
        threshold_pct: float | None = None,
    ) -> None:
        self.db = db
        self.graph_reader = graph_reader
        settings = get_settings()
        self.threshold_pct = (
            float(threshold_pct)
            if threshold_pct is not None
            else float(settings.materiality_amount_threshold_pct)
        )

    def _lookup_affected_amount(
        self, *, business_id: str, graph_version: str | None, record_ids: list[str]
    ) -> Decimal:
        if not self.graph_reader or not graph_version or not record_ids:
            return Decimal("0")
        total = Decimal("0")
        for rid in record_ids:
            try:
                details = self.graph_reader.get_node_details(
                    business_id=business_id, graph_version=graph_version, node_id=str(rid)
                )
            except Exception:
                details = None
            if not isinstance(details, dict):
                continue
            node = details.get("node") if isinstance(details.get("node"), dict) else details
            props = node.get("properties") if isinstance(node.get("properties"), dict) else {}
            amt = node.get("amount") or props.get("amount") or props.get("total_amount")
            total += _to_decimal(amt)
        return total

    def is_clarification_material(
        self,
        clar: ClarificationRequestRecord,
        *,
        reference_amount: Decimal = Decimal("0"),
        graph_version: str | None = None,
    ) -> tuple[bool, str]:
        """Return (is_material, deterministic_reason)."""
        mat = (clar.materiality or "").strip().upper()
        if mat in {"CRITICAL", "HIGH"}:
            return True, f"Clarification materiality is {mat}."

        affected_ids = [str(r) for r in (clar.affected_record_ids_json or []) if r]
        joined = " ".join(affected_ids + [clar.ambiguity_description or "", clar.required_context or ""]).lower()
        if any(tok in joined for tok in _CORE_KEYWORDS):
            return True, "Affects existing liabilities, business identity, or continuity."

        if reference_amount > Decimal("0") and affected_ids:
            affected_amt = self._lookup_affected_amount(
                business_id=clar.business_id,
                graph_version=graph_version or clar.graph_version,
                record_ids=affected_ids,
            )
            limit = (reference_amount * Decimal(str(self.threshold_pct))) / Decimal("100")
            if affected_amt >= limit and affected_amt > Decimal("0"):
                return (
                    True,
                    f"Affected amount {affected_amt} meets/exceeds provisional {self.threshold_pct}% threshold ({limit}).",
                )

        if mat == "LOW":
            return False, "Clarification materiality is LOW and below threshold."
        return False, f"Below provisional {self.threshold_pct}% materiality threshold."

    def evaluate_workflow(
        self,
        *,
        workflow_id: str,
        business_id: str,
        reference_amount: Decimal | None = None,
        graph_version: str | None = None,
    ) -> MaterialityEvaluationResult:
        """Evaluate all unresolved (including EXPIRED_OR_CANCELLED) clarifications for a workflow."""
        unresolved = list(
            self.db.scalars(
                select(ClarificationRequestRecord).where(
                    ClarificationRequestRecord.workflow_id == workflow_id,
                    ClarificationRequestRecord.business_id == business_id,
                    ClarificationRequestRecord.status.in_(list(_UNRESOLVED_STATUSES)),
                )
            ).all()
        )
        if not unresolved:
            return MaterialityEvaluationResult(
                can_release_final_case=True,
                recommended_stage="UPDATED",
            )

        ref_amt = reference_amount if reference_amount is not None else Decimal("0")
        if ref_amt <= Decimal("0"):
            case = self.db.scalar(
                select(CaseAssessmentRecord).where(
                    CaseAssessmentRecord.workflow_id == workflow_id,
                    CaseAssessmentRecord.business_id == business_id,
                )
            )
            if case is not None:
                ref_amt = _to_decimal(case.requested_amount)

        blocking: list[str] = []
        non_material: list[str] = []
        disclosures: list[str] = []
        for c in unresolved:
            is_mat, reason = self.is_clarification_material(
                c, reference_amount=ref_amt, graph_version=graph_version
            )
            if is_mat:
                blocking.append(c.clarification_id)
                disclosures.append(
                    f"[BLOCKING/{c.status}] {c.clarification_id}: {c.question_for_business_owner} ({reason})"
                )
            else:
                non_material.append(c.clarification_id)
                disclosures.append(
                    f"[NON-MATERIAL/{c.status}] {c.clarification_id}: {c.question_for_business_owner} ({reason})"
                )

        if blocking:
            return MaterialityEvaluationResult(
                blocking_clarification_ids=blocking,
                non_material_clarification_ids=non_material,
                can_release_final_case=False,
                recommended_stage="UPDATED",
                disclosures=disclosures,
            )

        return MaterialityEvaluationResult(
            blocking_clarification_ids=[],
            non_material_clarification_ids=non_material,
            can_release_final_case=True,
            recommended_stage="FINAL_QUALIFIED",
            disclosures=disclosures,
        )
