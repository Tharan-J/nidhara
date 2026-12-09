"""Progressive Business Profile service with provenance, conflict detection, and correction history."""

import hashlib
import json
from typing import Any
import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import BusinessScopeViolationError, IntakeAgentError
from app.db.models import BusinessProfileFactRecord, IntakeSessionRecord

PROFILE_DOMAINS: tuple[str, ...] = (
    "owner_identity",
    "business_identity",
    "business_location",
    "business_operations",
    "products_services",
    "revenue",
    "expenses",
    "assets_liabilities",
    "existing_loans",
    "employees_workforce",
    "business_history",
    "credit_requirements",
    "documents_evidence",
)

AVAILABILITY_STATUSES = {
    "KNOWN",
    "UNKNOWN",
    "NOT_APPLICABLE",
    "NOT_YET_COLLECTED",
    "CONFLICTING_INFORMATION",
}


class ProgressiveProfileService:
    """Manages progressive, append-only BusinessProfileFactRecords with strict provenance."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def upsert_fact(
        self,
        *,
        session_id: str,
        business_id: str,
        domain: str,
        field_path: str,
        value: Any,
        source_type: str = "OWNER_DECLARED",
        source_ref_id: str = "",
        extraction_method: str = "CONVERSATION_LLM",
        extraction_confidence: float | None = None,
        availability_status: str = "KNOWN",
        owner_confirmation_status: str = "UNCONFIRMED",
    ) -> BusinessProfileFactRecord:
        """Record a fact, detecting conflicts and preserving prior values in append-only history."""
        if domain not in PROFILE_DOMAINS:
            raise IntakeAgentError(f"Unsupported profile domain '{domain}'.")
        if availability_status not in AVAILABILITY_STATUSES:
            raise IntakeAgentError(f"Unsupported availability_status '{availability_status}'.")
        if source_type not in {"OWNER_DECLARED", "USER_UPLOADED_DOCUMENT"}:
            raise IntakeAgentError(f"Unsupported source_type '{source_type}'.")

        existing = self.db.scalar(
            select(BusinessProfileFactRecord).where(
                BusinessProfileFactRecord.session_id == session_id,
                BusinessProfileFactRecord.field_path == field_path,
                BusinessProfileFactRecord.is_current.is_(True),
            )
        )

        conflict_note: str | None = None
        effective_availability = availability_status
        supersedes_id: str | None = None

        if existing is not None:
            if existing.business_id != business_id:
                raise BusinessScopeViolationError("Cross-business profile fact mutation forbidden.")
            supersedes_id = existing.fact_id
            # Detect conflict when a different source_type supplies a different value for a KNOWN fact
            if (
                existing.availability_status == "KNOWN"
                and availability_status == "KNOWN"
                and existing.value_json != value
                and existing.source_type != source_type
            ):
                effective_availability = "CONFLICTING_INFORMATION"
                conflict_note = (
                    f"Value '{value}' ({source_type}) conflicts with prior value "
                    f"'{existing.value_json}' ({existing.source_type})."
                )
            existing.is_current = False

        fact = BusinessProfileFactRecord(
            fact_id=f"fact_{uuid.uuid4().hex[:12]}",
            session_id=session_id,
            business_id=business_id,
            domain=domain,
            field_path=field_path,
            value_json=value,
            availability_status=effective_availability,
            source_type=source_type,
            source_ref_id=source_ref_id,
            extraction_method=extraction_method,
            extraction_confidence=extraction_confidence,
            owner_confirmation_status=owner_confirmation_status,
            independent_verification_status="UNVERIFIED",
            is_current=True,
            supersedes_fact_id=supersedes_id,
            conflict_note=conflict_note,
        )
        self.db.add(fact)
        self.db.flush()
        return fact

    def correct_fact(
        self,
        *,
        session_id: str,
        business_id: str,
        fact_id: str,
        new_value: Any,
        source_ref_id: str = "",
        reason: str = "Owner correction",
        corrected_by_subject_id: str = "owner",
        affected_record_ids: list[str] | None = None,
    ) -> BusinessProfileFactRecord:
        """Explicitly correct a previously recorded fact while preserving full history & provenance."""
        old = self.db.scalar(
            select(BusinessProfileFactRecord).where(BusinessProfileFactRecord.fact_id == fact_id)
        )
        if old is None or old.session_id != session_id:
            raise IntakeAgentError(f"Fact '{fact_id}' not found in session '{session_id}'.")
        if old.business_id != business_id:
            raise BusinessScopeViolationError("Cross-business fact correction forbidden.")

        current_rows = self.db.scalars(
            select(BusinessProfileFactRecord).where(
                BusinessProfileFactRecord.session_id == session_id,
                BusinessProfileFactRecord.field_path == old.field_path,
                BusinessProfileFactRecord.is_current.is_(True),
            )
        ).all()
        for row in current_rows:
            row.is_current = False

        corrected = BusinessProfileFactRecord(
            fact_id=f"fact_{uuid.uuid4().hex[:12]}",
            session_id=session_id,
            business_id=business_id,
            domain=old.domain,
            field_path=old.field_path,
            value_json=new_value,
            availability_status="KNOWN",
            source_type="OWNER_DECLARED",
            source_ref_id=source_ref_id or old.source_ref_id,
            extraction_method="OWNER_CORRECTION",
            extraction_confidence=1.0,
            owner_confirmation_status="CONFIRMED",
            independent_verification_status="UNVERIFIED",
            is_current=True,
            supersedes_fact_id=old.fact_id,
            corrected_by_subject_id=corrected_by_subject_id,
            correction_reason=reason,
            affected_record_ids_json=list(affected_record_ids or []),
            conflict_note=reason,
        )
        self.db.add(corrected)
        self.db.flush()
        return corrected

    def compute_profile_version_hash(self, *, session_id: str, business_id: str) -> str:
        """Deterministic SHA-256 hash of current profile facts for version-aware invalidation."""
        facts = self.get_current_facts(session_id=session_id, business_id=business_id)
        payload = [
            {"fact_id": f.fact_id, "field_path": f.field_path, "value": f.value_json}
            for f in facts
        ]
        raw = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()[:16]

    def get_current_facts(self, *, session_id: str, business_id: str) -> list[BusinessProfileFactRecord]:
        return list(
            self.db.scalars(
                select(BusinessProfileFactRecord)
                .where(
                    BusinessProfileFactRecord.session_id == session_id,
                    BusinessProfileFactRecord.business_id == business_id,
                    BusinessProfileFactRecord.is_current.is_(True),
                )
                .order_by(BusinessProfileFactRecord.id)
            ).all()
        )

    def get_fact_history(
        self, *, session_id: str, business_id: str, field_path: str
    ) -> list[BusinessProfileFactRecord]:
        return list(
            self.db.scalars(
                select(BusinessProfileFactRecord)
                .where(
                    BusinessProfileFactRecord.session_id == session_id,
                    BusinessProfileFactRecord.business_id == business_id,
                    BusinessProfileFactRecord.field_path == field_path,
                )
                .order_by(BusinessProfileFactRecord.id)
            ).all()
        )

    def get_completeness_summary(self, *, session_id: str, business_id: str) -> dict[str, Any]:
        """Compute domain-level completeness without penalizing missing docs as negative evidence."""
        facts = self.get_current_facts(session_id=session_id, business_id=business_id)
        by_domain: dict[str, list[dict[str, Any]]] = {d: [] for d in PROFILE_DOMAINS}
        conflicts: list[dict[str, Any]] = []
        for f in facts:
            entry = {
                "fact_id": f.fact_id,
                "field_path": f.field_path,
                "value": f.value_json,
                "availability_status": f.availability_status,
                "source_type": f.source_type,
                "extraction_confidence": float(f.extraction_confidence) if f.extraction_confidence is not None else None,
                "owner_confirmation_status": f.owner_confirmation_status,
                "independent_verification_status": f.independent_verification_status,
            }
            by_domain.setdefault(f.domain, []).append(entry)
            if f.availability_status == "CONFLICTING_INFORMATION":
                conflicts.append({**entry, "conflict_note": f.conflict_note})

        populated_domains = [d for d, items in by_domain.items() if items]
        missing_domains = [d for d in PROFILE_DOMAINS if not by_domain.get(d)]
        completeness_pct = round((len(populated_domains) / len(PROFILE_DOMAINS)) * 100, 1)

        sess = self.db.scalar(
            select(IntakeSessionRecord).where(IntakeSessionRecord.session_id == session_id)
        )
        summary = {
            "populated_domains": populated_domains,
            "missing_domains": missing_domains,
            "conflicts": conflicts,
            "completeness_pct": completeness_pct,
            "total_facts": len(facts),
        }
        if sess is not None:
            sess.completeness_json = summary
            self.db.flush()
        return summary
