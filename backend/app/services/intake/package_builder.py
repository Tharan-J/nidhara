"""Assembles a validated app.schemas.intake.IntakePackage from progressive Intake state."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import IntakeValidationError
from app.db.models import (
    BusinessProfileFactRecord,
    ClarificationRequestRecord,
    IntakeDocumentRecord,
    IntakeSessionRecord,
)
from app.schemas.evidence import SourceOriginType, SourceReference
from app.schemas.intake import (
    BusinessProfile,
    ExtractedDocument,
    ExtractedFinancialRecord,
    IntakeEntity,
    IntakePackage,
    OwnerClarification,
    PackageMetadata,
    UnresolvedIntakeItem,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _to_decimal(val: Any) -> Decimal:
    try:
        d = Decimal(str(val))
        return d if d >= Decimal("0") else Decimal("0")
    except (InvalidOperation, ValueError, TypeError):
        return Decimal("0")


def _normalize_direction(raw_val: Any) -> str:
    """Normalize bank/invoice/ledger direction tokens into credit | debit | unknown."""
    s = str(raw_val or "").strip().lower()
    if s in {"credit", "deposit", "cr", "inflow", "receipt", "sale", "sales", "income", "received"}:
        return "credit"
    if s in {"debit", "withdrawal", "dr", "outflow", "payment", "expense", "purchase", "paid"}:
        return "debit"
    return "unknown"


def _parse_flexible_datetime(raw_val: Any) -> datetime | None:
    """Parse ISO-8601 or common Indian document date strings into a datetime."""
    if not raw_val:
        return None
    s = str(raw_val).strip()
    if not s:
        return None
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        pass
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d %b %Y", "%d %B %Y", "%d-%b-%Y", "%d-%B-%Y"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


@dataclass(frozen=True)
class ReadinessEvaluation:
    """Deterministic 5-rule minimum readiness check for Stage A2."""

    ready: bool
    missing_requirements: list[str] = field(default_factory=list)
    has_supporting_evidence: bool = False
    satisfied_checks: list[str] = field(default_factory=list)


_PLACEHOLDER_VALUES = frozenset(
    {
        "none",
        "n/a",
        "na",
        "nil",
        "null",
        "unknown",
        "tbd",
        "other",
        "misc",
        "product",
        "products",
        "service",
        "services",
        "item",
        "items",
        "goods",
        "test",
    }
)


def _flatten_fact_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (list, tuple)):
        return ", ".join(part for part in (_flatten_fact_text(v) for v in value) if part)
    if isinstance(value, dict):
        return ", ".join(part for part in (_flatten_fact_text(v) for v in value.values()) if part)
    return str(value).strip()


def _is_meaningful_activity(value: Any) -> bool:
    text = _flatten_fact_text(value)
    if not text or text.lower() in _PLACEHOLDER_VALUES:
        return False
    alpha_count = sum(1 for ch in text if ch.isalpha())
    return alpha_count >= 4


def _is_meaningful_location(value: Any) -> bool:
    text = _flatten_fact_text(value)
    if not text or text.lower() in {"none", "n/a", "na", "nil", "null", "unknown", "tbd"}:
        return False
    alpha_count = sum(1 for ch in text if ch.isalpha())
    return alpha_count >= 2


def _resolve_location_from_facts(fact_map: dict[str, BusinessProfileFactRecord]) -> str | None:
    preferred_paths = (
        "business_location.address",
        "business_location.city",
        "business_location.city_town",
        "business_location.town",
        "business_location.district",
        "business_location.state",
    )
    for path in preferred_paths:
        rec = fact_map.get(path)
        if rec and rec.availability_status == "KNOWN" and _is_meaningful_location(rec.value_json):
            return _flatten_fact_text(rec.value_json)
    for path, rec in fact_map.items():
        if (
            rec.domain == "business_location"
            and rec.availability_status == "KNOWN"
            and _is_meaningful_location(rec.value_json)
        ):
            return _flatten_fact_text(rec.value_json)
    return None


def _resolve_industry_from_facts(fact_map: dict[str, BusinessProfileFactRecord]) -> str | None:
    preferred_paths = (
        "business_operations.industry",
        "business_operations.activity",
        "products_services.primary_offerings",
    )
    for path in preferred_paths:
        rec = fact_map.get(path)
        if rec and rec.availability_status == "KNOWN" and _is_meaningful_activity(rec.value_json):
            return _flatten_fact_text(rec.value_json)
    for rec in fact_map.values():
        if (
            rec.domain in {"business_operations", "products_services"}
            and rec.availability_status == "KNOWN"
            and _is_meaningful_activity(rec.value_json)
        ):
            return _flatten_fact_text(rec.value_json)
    return None


class IntakePackageBuilder:
    """Builds and validates an IntakePackage compatible with EvidenceAgentRuntime.start()."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def evaluate_readiness(self, *, session_id: str, business_id: str) -> ReadinessEvaluation:
        """Evaluate the deterministic 5-rule minimum readiness policy without fabricating fields."""
        facts = list(
            self.db.scalars(
                select(BusinessProfileFactRecord).where(
                    BusinessProfileFactRecord.session_id == session_id,
                    BusinessProfileFactRecord.business_id == business_id,
                    BusinessProfileFactRecord.is_current.is_(True),
                )
            ).all()
        )
        known_paths = {
            f.field_path: f
            for f in facts
            if f.availability_status == "KNOWN" and f.value_json not in (None, "", [])
        }
        known_domains = {f.domain for f in known_paths.values()}

        docs = list(
            self.db.scalars(
                select(IntakeDocumentRecord).where(
                    IntakeDocumentRecord.session_id == session_id,
                    IntakeDocumentRecord.business_id == business_id,
                    IntakeDocumentRecord.ocr_status == "COMPLETED",
                )
            ).all()
        )
        has_inflow_doc = False
        has_outflow_doc = False
        for d in docs:
            fields = d.extracted_fields_json or {}
            for rec in fields.get("financial_records") or []:
                if isinstance(rec, dict):
                    direction = str(rec.get("direction") or "").upper()
                    if direction == "INFLOW":
                        has_inflow_doc = True
                    elif direction == "OUTFLOW":
                        has_outflow_doc = True

        missing: list[str] = []
        satisfied: list[str] = []

        has_owner = "owner_identity.full_name" in known_paths or "owner_identity" in known_domains
        has_biz_name = (
            "business_identity.trade_name" in known_paths
            or "business_identity.legal_name" in known_paths
            or "business_identity" in known_domains
        )
        if has_owner and has_biz_name:
            satisfied.append("owner_and_business_identity")
        else:
            missing.append("owner_and_business_identity")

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
        has_location = any(
            f.domain == "business_location" and _is_meaningful_location(f.value_json)
            for f in known_paths.values()
        )
        if has_activity and has_location:
            satisfied.append("business_activity_and_location")
        else:
            missing.append("business_activity_and_location")

        if "revenue" in known_domains or has_inflow_doc:
            satisfied.append("revenue_information")
        else:
            missing.append("revenue_information")

        if "expenses" in known_domains or has_outflow_doc:
            satisfied.append("expense_information")
        else:
            missing.append("expense_information")

        has_evidence_doc = len(docs) > 0 or "documents_evidence" in known_domains
        if has_evidence_doc:
            satisfied.append("supporting_evidence")

        return ReadinessEvaluation(
            ready=len(missing) == 0,
            missing_requirements=missing,
            has_supporting_evidence=has_evidence_doc,
            satisfied_checks=satisfied,
        )

    def build(self, *, session_id: str, business_id: str) -> IntakePackage:
        sess = self.db.scalar(
            select(IntakeSessionRecord).where(
                IntakeSessionRecord.session_id == session_id,
                IntakeSessionRecord.business_id == business_id,
            )
        )
        if sess is None:
            raise IntakeValidationError(f"Intake session '{session_id}' not found for business '{business_id}'.")

        facts = list(
            self.db.scalars(
                select(BusinessProfileFactRecord).where(
                    BusinessProfileFactRecord.session_id == session_id,
                    BusinessProfileFactRecord.business_id == business_id,
                    BusinessProfileFactRecord.is_current.is_(True),
                )
            ).all()
        )
        fact_map: dict[str, BusinessProfileFactRecord] = {f.field_path: f for f in facts}

        trade_name = str(
            (fact_map.get("business_identity.trade_name").value_json if fact_map.get("business_identity.trade_name") else None)
            or (fact_map.get("business_identity.legal_name").value_json if fact_map.get("business_identity.legal_name") else None)
            or f"Business-{business_id}"
        )
        owner_name = str(
            (fact_map.get("owner_identity.full_name").value_json if fact_map.get("owner_identity.full_name") else None)
            or "Business Owner"
        )

        profile_refs: list[SourceReference] = []
        declared_attrs: dict[str, Any] = {}
        reg_numbers: dict[str, str] = {}
        unresolved_items: list[UnresolvedIntakeItem] = []

        for f in facts:
            origin = (
                SourceOriginType.USER_UPLOADED_DOCUMENT
                if f.source_type == "USER_UPLOADED_DOCUMENT"
                else SourceOriginType.OWNER_DECLARED
            )
            profile_refs.append(
                SourceReference(
                    source_id=f.fact_id,
                    field_path=f.field_path,
                    source_origin=origin,
                    is_authenticated=False,
                )
            )
            if f.field_path.startswith("business_identity.registration."):
                reg_key = f.field_path.split(".")[-1]
                if f.value_json:
                    reg_numbers[reg_key] = str(f.value_json)
            else:
                declared_attrs[f.field_path] = {
                    "value": f.value_json,
                    "availability_status": f.availability_status,
                    "source_type": f.source_type,
                    "owner_confirmation_status": f.owner_confirmation_status,
                    "independent_verification_status": f.independent_verification_status,
                }
                # Expose exact keys expected by Case Agent's evidence_mapper.py
                leaf = f.field_path.split(".")[-1]
                if leaf in {
                    "opening_inventory",
                    "closing_inventory",
                    "essential_household_cash_requirement",
                    "existing_liabilities",
                }:
                    declared_attrs[leaf] = f.value_json
            if f.availability_status == "CONFLICTING_INFORMATION":
                unresolved_items.append(
                    UnresolvedIntakeItem(
                        item_id=f"unres_{f.fact_id}",
                        description=f.conflict_note or f"Conflicting information for {f.field_path}",
                        reason="CONFLICTING_INFORMATION",
                    )
                )

        business_profile = BusinessProfile(
            business_id=business_id,
            legal_name=(
                str(fact_map["business_identity.legal_name"].value_json)
                if "business_identity.legal_name" in fact_map and fact_map["business_identity.legal_name"].value_json
                else None
            ),
            trade_name=trade_name,
            owner_name=owner_name,
            business_type=(
                str(fact_map["business_identity.business_type"].value_json)
                if "business_identity.business_type" in fact_map and fact_map["business_identity.business_type"].value_json
                else None
            ),
            industry=_resolve_industry_from_facts(fact_map),
            location=_resolve_location_from_facts(fact_map),
            registration_numbers=reg_numbers,
            declared_attributes=declared_attrs,
            source_references=profile_refs,
        )

        docs = list(
            self.db.scalars(
                select(IntakeDocumentRecord).where(
                    IntakeDocumentRecord.session_id == session_id,
                    IntakeDocumentRecord.business_id == business_id,
                )
            ).all()
        )
        extracted_docs: list[ExtractedDocument] = []
        financial_records: list[ExtractedFinancialRecord] = []

        for d in docs:
            extracted_docs.append(
                ExtractedDocument(
                    document_id=d.document_id,
                    document_type=d.document_category,
                    source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                    is_authenticated=False,
                    authentication_provider=None,
                    extracted_fields=d.extracted_fields_json or {},
                    extraction_metadata={
                        "ocr_status": d.ocr_status,
                        "extraction_model": d.extraction_model,
                        "extraction_version": d.extraction_version,
                        "field_confidences": d.field_confidences_json or {},
                        "independent_verification_status": "UNVERIFIED",
                    },
                    original_source_ref=d.storage_uri,
                    pages=d.pages_json or {},
                    raw_understanding_summary={
                        "interpretation_status": d.interpretation_status,
                        "detected_kind": (d.extracted_fields_json or {}).get("interpreted_kind"),
                    },
                    document_segments=list((d.raw_understanding_json or {}).get("document_segments") or []),
                )
            )
            doc_fields = d.extracted_fields_json or {}
            # 1. Interpreted records from IntakeDocumentInterpreterService (handles ledgers, orders, receipts, etc.)
            for idx, rec in enumerate(list(doc_fields.get("interpreted_records") or [])):
                if not isinstance(rec, dict):
                    continue
                rec_id = str(rec.get("record_id") or f"rec_{d.document_id}_interp_{idx}")
                raw_type = str(rec.get("record_type") or "transaction").lower()
                rec_type = raw_type if raw_type in {"transaction", "invoice", "order", "receipt"} else "transaction"
                raw_dir = rec.get("direction")
                direction = _normalize_direction(raw_dir)
                tx_dt = _parse_flexible_datetime(rec.get("transaction_date") or rec.get("date"))
                financial_records.append(
                    ExtractedFinancialRecord(
                        record_id=rec_id,
                        record_type=rec_type,  # type: ignore[arg-type]
                        direction=direction,  # type: ignore[arg-type]
                        amount=_to_decimal(rec.get("amount")),
                        currency=str(rec.get("currency") or "INR")[:3].upper(),
                        transaction_date=tx_dt,
                        counterparty_name=rec.get("counterparty_name"),
                        reference_number=rec.get("reference_number"),
                        invoice_number=rec.get("invoice_number"),
                        order_reference=rec.get("order_reference"),
                        description=rec.get("description") or rec.get("original_text"),
                        document_id=d.document_id,
                        source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                        is_authenticated=False,
                        original_text=rec.get("original_text"),
                        extraction_confidence=rec.get("extraction_confidence"),
                        source_page_number=rec.get("source_page_number"),
                        source_segment_ref=rec.get("source_segment_ref"),
                        unresolved_ambiguity=rec.get("unresolved_ambiguity"),
                        source_references=[
                            SourceReference(
                                source_id=d.document_id,
                                document_id=d.document_id,
                                page_or_section=f"page_{rec.get('source_page_number', 1)}",
                                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                                is_authenticated=False,
                            )
                        ],
                        raw_fields=rec,
                    )
                )

            # 2. Multi-invoice or raw extracted records (only if not already emitted by interpreter)
            has_interpreted = bool(doc_fields.get("interpreted_records"))
            is_invoice_cat = str(d.document_category or "").upper() in {
                "INVOICE",
                "HANDWRITTEN_BILL",
                "PURCHASE_RECORD",
            }
            invoices_list = doc_fields.get("invoices")
            emitted_invoice_for_doc = False
            if is_invoice_cat and isinstance(invoices_list, list) and invoices_list and not has_interpreted:
                biz_names = {
                    n.strip().lower()
                    for n in (business_profile.trade_name, business_profile.legal_name)
                    if n and n.strip()
                }
                for idx, inv in enumerate(invoices_list):
                    if not isinstance(inv, dict):
                        continue
                    amt = _to_decimal(inv.get("total_amount"))
                    if amt is None or amt <= Decimal("0"):
                        continue
                    seller = str(inv.get("seller_name") or "").strip()
                    buyer = str(inv.get("buyer_name") or "").strip()
                    inv_dir = _normalize_direction(inv.get("direction"))
                    if inv_dir not in {"credit", "debit"}:
                        if str(d.document_category or "").upper() == "PURCHASE_RECORD":
                            inv_dir = "debit"
                        elif buyer and any(b in buyer.lower() or buyer.lower() in b for b in biz_names):
                            inv_dir = "debit"
                        elif seller and any(b in seller.lower() or seller.lower() in b for b in biz_names):
                            inv_dir = "credit"
                        else:
                            inv_dir = "unknown"
                    inv_dt = _parse_flexible_datetime(inv.get("invoice_date") or inv.get("date"))
                    rec_id = str(inv.get("invoice_id") or f"rec_{d.document_id}_inv_{idx}")
                    emitted_invoice_for_doc = True
                    financial_records.append(
                        ExtractedFinancialRecord(
                            record_id=rec_id,
                            record_type="invoice",
                            direction=inv_dir,  # type: ignore[arg-type]
                            amount=amt,
                            currency="INR",
                            transaction_date=inv_dt,
                            counterparty_name=seller or buyer or None,
                            invoice_number=inv.get("invoice_number"),
                            description=f"Invoice {inv.get('invoice_number') or idx + 1} (pages {inv.get('page_numbers')})",
                            document_id=d.document_id,
                            source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                            is_authenticated=False,
                            source_references=[
                                SourceReference(
                                    source_id=d.document_id,
                                    document_id=d.document_id,
                                    page_or_section=",".join(str(p) for p in (inv.get("page_numbers") or [1])),
                                    source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                                    is_authenticated=False,
                                )
                            ],
                            raw_fields=inv,
                        )
                    )
            if not has_interpreted and not emitted_invoice_for_doc:
                for idx, tx in enumerate(list(doc_fields.get("transactions") or [])):
                    if not isinstance(tx, dict):
                        continue
                    rec_id = str(tx.get("record_id") or f"rec_{d.document_id}_{idx}")
                    raw_type = str(tx.get("record_type") or "transaction").lower()
                    rec_type = raw_type if raw_type in {"transaction", "invoice", "order", "receipt"} else "transaction"
                    direction = _normalize_direction(tx.get("direction"))
                    tx_dt = _parse_flexible_datetime(tx.get("transaction_date") or tx.get("date"))
                    financial_records.append(
                        ExtractedFinancialRecord(
                            record_id=rec_id,
                            record_type=rec_type,  # type: ignore[arg-type]
                            direction=direction,  # type: ignore[arg-type]
                            amount=_to_decimal(tx.get("amount")),
                            currency=str(tx.get("currency") or "INR")[:3].upper(),
                            transaction_date=tx_dt,
                            counterparty_name=tx.get("counterparty_name"),
                            reference_number=tx.get("reference_number") or tx.get("reference_id"),
                            invoice_number=tx.get("invoice_number"),
                            description=tx.get("description"),
                            document_id=d.document_id,
                            source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                            is_authenticated=False,
                            source_references=[
                                SourceReference(
                                    source_id=d.document_id,
                                    document_id=d.document_id,
                                    source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                                    is_authenticated=False,
                                )
                            ],
                            raw_fields=tx,
                        )
                    )

        entities = [
            IntakeEntity(
                entity_id=f"ent_owner_{business_id}",
                entity_type="Person",
                name=owner_name,
                role="OWNER",
                source_origin=SourceOriginType.OWNER_DECLARED,
            )
        ]
        seen_ent_ids = {entities[0].entity_id}
        for d in docs:
            doc_fields = d.extracted_fields_json or {}
            for idx, ent in enumerate(list(doc_fields.get("interpreted_entities") or [])):
                if not isinstance(ent, dict) or not ent.get("name"):
                    continue
                eid = str(ent.get("entity_id") or f"ent_{d.document_id}_{idx}")
                if eid in seen_ent_ids:
                    continue
                seen_ent_ids.add(eid)
                etype = ent.get("entity_type") if ent.get("entity_type") in {"Person", "Counterparty", "Business"} else "Counterparty"
                entities.append(
                    IntakeEntity(
                        entity_id=eid,
                        entity_type=etype,  # type: ignore[arg-type]
                        name=str(ent["name"]),
                        aliases=list(ent.get("aliases") or []),
                        phone=ent.get("phone"),
                        tax_id=ent.get("tax_id"),
                        role=ent.get("role"),
                        source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                        source_references=[
                            SourceReference(
                                source_id=d.document_id,
                                document_id=d.document_id,
                                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                                is_authenticated=False,
                            )
                        ],
                    )
                )
            for idx, u in enumerate(list(doc_fields.get("unresolved_items") or [])):
                if isinstance(u, dict) and u.get("description"):
                    unresolved_items.append(
                        UnresolvedIntakeItem(
                            item_id=str(u.get("item_id") or f"unres_{d.document_id}_{idx}"),
                            description=str(u["description"]),
                            reason=u.get("reason") or "INTERPRETATION_AMBIGUOUS",
                        )
                    )

        clar_rows = list(
            self.db.scalars(
                select(ClarificationRequestRecord).where(
                    ClarificationRequestRecord.workflow_id == sess.workflow_id,
                    ClarificationRequestRecord.business_id == business_id,
                )
            ).all()
        )
        clarifications = [
            OwnerClarification(
                clarification_id=c.clarification_id,
                question=c.question_for_business_owner,
                owner_response=c.owner_response,
                responded_at=c.responded_at,
                affected_record_ids=list(c.affected_record_ids_json or []),
                provenance=dict(c.provenance_json or {}),
            )
            for c in clar_rows
            if c.owner_response
        ]

        pkg_id = f"pkg_{uuid.uuid4().hex[:12]}"
        return IntakePackage(
            metadata=PackageMetadata(
                workflow_id=sess.workflow_id,
                package_id=pkg_id,
                business_id=business_id,
                schema_version="1.0.0",
                created_at=_utcnow(),
                intake_agent_version="1.0.0",
            ),
            business_profile=business_profile,
            extracted_documents=extracted_docs,
            financial_records=financial_records,
            entities=entities,
            clarifications=clarifications,
            unresolved_items=unresolved_items,
        )
