"""Intake LLM Semantic Document Interpreter: RawDocumentUnderstanding -> Standard Intake Facts & Records."""

from datetime import datetime, timezone
from html.parser import HTMLParser
import json
import re
from typing import Any
import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import DocumentExtractionError, LLMProviderError
from app.core.logging import get_logger
from app.db.models import IntakeDocumentRecord, IntakeSessionRecord
from app.llm.base import LLMProviderAdapter, TokenUsage, ToolDefinition
from app.llm.gemini_adapter import GeminiProviderAdapter
from app.llm.usage_tracker import LLMUsageTracker
from app.services.intake.profile_service import PROFILE_DOMAINS, ProgressiveProfileService

logger = get_logger(__name__)

_CATEGORY_ALIASES: dict[str, str] = {
    "bank_statement": "BANK_STATEMENT",
    "bank": "BANK_STATEMENT",
    "passbook": "BANK_STATEMENT",
    "statement": "BANK_STATEMENT",
    "invoice": "INVOICE",
    "tax_invoice": "INVOICE",
    "gst_invoice": "INVOICE",
    "sales_invoice": "INVOICE",
    "ledger": "LEDGER",
    "handwritten_ledger": "LEDGER",
    "katcha_ledger": "LEDGER",
    "daybook": "LEDGER",
    "receipt": "RECEIPT",
    "payment_receipt": "RECEIPT",
    "purchase_record": "PURCHASE_RECORD",
    "purchase_bill": "PURCHASE_RECORD",
    "bill": "PURCHASE_RECORD",
    "asset_photo": "ASSET_PHOTO",
    "machinery_photo": "ASSET_PHOTO",
    "shop_photo": "ASSET_PHOTO",
    "identity": "IDENTITY",
    "kyc": "IDENTITY",
    "kyc_document": "IDENTITY",
    "aadhaar": "IDENTITY",
    "pan": "IDENTITY",
    "registration": "BUSINESS_LICENCE",
    "registration_certificate": "BUSINESS_LICENCE",
    "licence": "BUSINESS_LICENCE",
    "license": "BUSINESS_LICENCE",
    "udyam": "BUSINESS_LICENCE",
    "gst_certificate": "BUSINESS_LICENCE",
}


def _normalize_detected_category(detected_kind: str, existing_category: str) -> str:
    key = detected_kind.strip().lower().replace("-", "_").replace(" ", "_")
    if key in _CATEGORY_ALIASES:
        return _CATEGORY_ALIASES[key]
    for alias, canonical in _CATEGORY_ALIASES.items():
        if alias in key:
            return canonical
    if key in {"other", "unknown", ""} and existing_category and existing_category.upper() not in {"AUTO", "OTHER"}:
        return existing_category.upper()
    if existing_category and existing_category.upper() == "AUTO":
        return "OTHER"
    return (existing_category or "OTHER").upper()


class _HtmlTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._in_table = False
        self._in_row = False
        self._in_cell = False
        self._cur_table: list[list[str]] = []
        self._cur_row: list[str] = []
        self._cur_cell: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table":
            self._in_table = True
            self._cur_table = []
        elif tag == "tr" and self._in_table:
            self._in_row = True
            self._cur_row = []
        elif tag in {"th", "td"} and self._in_row:
            self._in_cell = True
            self._cur_cell = []
        elif tag == "br" and self._in_cell:
            self._cur_cell.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"th", "td"} and self._in_cell:
            self._in_cell = False
            self._cur_row.append(" ".join("".join(self._cur_cell).split()))
        elif tag == "tr" and self._in_row:
            self._in_row = False
            if self._cur_row:
                self._cur_table.append(self._cur_row)
        elif tag == "table" and self._in_table:
            self._in_table = False
            if self._cur_table:
                self.tables.append(self._cur_table)

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._cur_cell.append(data)


def _parse_money(text: str) -> float | None:
    cleaned = re.sub(r"[^\d.]", "", (text or "").replace(",", ""))
    if not cleaned:
        return None
    try:
        val = float(cleaned)
        return val if val > 0 else None
    except ValueError:
        return None


def _parse_iso_date(text: str) -> str | None:
    s = (text or "").strip()
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _extract_counterparty_from_narration(narration: str) -> str | None:
    parts = [p.strip() for p in (narration or "").split("/") if p.strip()]
    if len(parts) >= 2 and parts[0].upper() in {"UPI", "NEFT", "IMPS", "RTGS"}:
        cand = parts[1]
        if cand and "ATM" not in cand.upper():
            return cand
    return None


def _parse_bank_statement_html_tables(
    raw_text: str, *, document_id: str
) -> dict[str, Any] | None:
    if "<table" not in (raw_text or "").lower():
        return None
    parser = _HtmlTableParser()
    parser.feed(raw_text)
    if not parser.tables:
        return None

    meta: dict[str, Any] = {}
    records: list[dict[str, Any]] = []
    seen_cps: dict[str, dict[str, Any]] = {}

    for tbl in parser.tables:
        if len(tbl) < 2:
            continue
        headers = [h.strip().lower() for h in tbl[0]]
        if any("statement period" in h for h in headers) and len(tbl) >= 2:
            row = tbl[1]
            for idx, h in enumerate(headers):
                if idx < len(row):
                    if "period" in h:
                        meta["statement_period"] = row[idx]
                    elif "opening" in h:
                        meta["opening_balance"] = _parse_money(row[idx])
                    elif "closing" in h:
                        meta["closing_balance"] = _parse_money(row[idx])
            continue

        date_idx = next((i for i, h in enumerate(headers) if "date" in h), None)
        desc_idx = next((i for i, h in enumerate(headers) if any(k in h for k in ("narration", "description", "particular"))), None)
        ref_idx = next((i for i, h in enumerate(headers) if "ref" in h), None)
        mode_idx = next((i for i, h in enumerate(headers) if "mode" in h), None)
        wdr_idx = next((i for i, h in enumerate(headers) if any(k in h for k in ("withdrawal", "debit", "dr"))), None)
        dep_idx = next((i for i, h in enumerate(headers) if any(k in h for k in ("deposit", "credit", "cr"))), None)

        if date_idx is None or (wdr_idx is None and dep_idx is None):
            continue

        for row in tbl[1:]:
            if len(row) <= date_idx:
                continue
            iso_dt = _parse_iso_date(row[date_idx])
            if not iso_dt:
                continue
            wdr_amt = _parse_money(row[wdr_idx]) if wdr_idx is not None and wdr_idx < len(row) else None
            dep_amt = _parse_money(row[dep_idx]) if dep_idx is not None and dep_idx < len(row) else None
            if wdr_amt and not dep_amt:
                direction, amount = "debit", wdr_amt
            elif dep_amt and not wdr_amt:
                direction, amount = "credit", dep_amt
            else:
                continue

            desc = row[desc_idx] if desc_idx is not None and desc_idx < len(row) else ""
            ref_no = row[ref_idx] if ref_idx is not None and ref_idx < len(row) else None
            mode = row[mode_idx] if mode_idx is not None and mode_idx < len(row) else None
            cp_name = _extract_counterparty_from_narration(desc)
            if cp_name and cp_name not in seen_cps:
                seen_cps[cp_name] = {
                    "entity_type": "Counterparty",
                    "name": cp_name,
                    "role": "counterparty",
                }

            rec_idx = len(records)
            records.append(
                {
                    "record_id": f"rec_{document_id}_{rec_idx}",
                    "document_id": document_id,
                    "record_type": "transaction",
                    "direction": direction,
                    "amount": amount,
                    "currency": "INR",
                    "transaction_date": iso_dt,
                    "counterparty_name": cp_name,
                    "reference_number": ref_no or None,
                    "payment_method": mode or None,
                    "description": desc,
                    "original_text": " | ".join(row),
                    "source_page_number": 1,
                    "extraction_confidence": 0.98,
                }
            )

    if not records:
        return None
    return {
        "meta": meta,
        "records": records,
        "entities": list(seen_cps.values()),
    }


def _consolidate_invoice_records(
    records: list[dict[str, Any]],
    *,
    document_id: str,
    extracted_fields: dict[str, Any],
) -> list[dict[str, Any]]:
    """Consolidate flat invoice line-item + total records into a single parent invoice with child line_items.

    Never silently alters an explicit invoice total when child line items disagree.
    """
    invoice_recs = [r for r in records if str(r.get("record_type") or "").lower() == "invoice"]
    non_invoice_recs = [r for r in records if str(r.get("record_type") or "").lower() != "invoice"]
    if len(invoice_recs) <= 1:
        return records

    total_keywords = ("total invoice", "grand total", "net payable", "invoice total", "total amount")
    explicit_totals = [
        r for r in invoice_recs
        if any(kw in str(r.get("description") or "").lower() for kw in total_keywords)
    ]
    child_candidates = [r for r in invoice_recs if r not in explicit_totals]

    explicit_total_val: float | None = None
    if explicit_totals:
        explicit_total_val = float(explicit_totals[0]["amount"])
        parent_base = dict(explicit_totals[0])
    elif extracted_fields.get("total_amount") is not None:
        try:
            explicit_total_val = float(extracted_fields["total_amount"])
        except (TypeError, ValueError):
            explicit_total_val = None
        parent_base = dict(invoice_recs[0])
    else:
        # Check if the largest item equals the sum of the remaining items
        sorted_recs = sorted(invoice_recs, key=lambda x: float(x.get("amount") or 0), reverse=True)
        largest = float(sorted_recs[0].get("amount") or 0)
        rest_sum = sum(float(x.get("amount") or 0) for x in sorted_recs[1:])
        if len(sorted_recs) > 1 and abs(largest - rest_sum) < 0.01:
            explicit_total_val = largest
            parent_base = dict(sorted_recs[0])
            child_candidates = sorted_recs[1:]
        else:
            parent_base = dict(invoice_recs[0])
            child_candidates = invoice_recs

    line_items = [
        {
            "line_item_id": c.get("record_id") or f"li_{document_id}_{idx}",
            "description": c.get("description") or c.get("original_text") or f"Line item {idx + 1}",
            "amount": float(c.get("amount") or 0),
            "source_page_number": c.get("source_page_number", 1),
            "original_text": c.get("original_text"),
        }
        for idx, c in enumerate(child_candidates)
    ]
    line_items_sum = round(sum(li["amount"] for li in line_items), 2)
    final_total = explicit_total_val if explicit_total_val is not None else line_items_sum

    mismatch_note = None
    if explicit_total_val is not None and line_items and abs(explicit_total_val - line_items_sum) >= 0.01:
        mismatch_note = (
            f"Invoice total ({explicit_total_val:.2f}) does not match sum of child line items ({line_items_sum:.2f})."
        )

    parent_invoice = {
        **parent_base,
        "record_id": parent_base.get("record_id") or f"inv_{document_id}_0",
        "document_id": document_id,
        "record_type": "invoice",
        "amount": final_total,
        "description": (
            f"Invoice to/from {parent_base.get('counterparty_name') or 'Counterparty'} "
            f"({len(line_items)} line items)"
        ),
        "line_items": line_items,
        "line_items_sum": line_items_sum,
        "unresolved_ambiguity": mismatch_note or parent_base.get("unresolved_ambiguity"),
    }
    return [parent_invoice, *non_invoice_recs]

_INTERPRETER_SYSTEM_PROMPT = """You are Nidhara's Intake Document Interpreter.
You receive a RawDocumentUnderstanding JSON (from Sarvam Vision OCR/Parse) for an Indian MSME upload.
It may be a printed GST invoice, handwritten Tamil/English sales or expense ledger, bank statement, purchase bill, machinery/shop photo, licence, or unknown document.

RULES:
1. NEVER invent missing dates, amounts, supplier names, or payment directions.
2. Preserve native-language (e.g. Tamil) text in `original_text` and `description`.
3. Map every readable financial entry into `financial_records` with `source_page_number`, `source_segment_ref`, `original_text`, and `extraction_confidence`.
4. If handwriting is illegible or an amount/date/direction is ambiguous, put it in `unresolved_items` instead of guessing an amount.
5. Extract counterparty names into `entities` and business/asset/inventory/liability facts into `profile_facts`.
6. Independently classify `detected_kind` from the document content (do not blindly trust `category_hint`, especially when `category_hint` is `AUTO` or `OTHER` during bulk uploads).
7. Call `record_interpreted_document` exactly once with your structured interpretation."""

_RECORD_TOOL = ToolDefinition(
    name="record_interpreted_document",
    description="Persist semantic interpretation of a RawDocumentUnderstanding.",
    parameters={
        "type": "object",
        "properties": {
            "detected_kind": {"type": "string"},
            "profile_facts": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "domain": {"type": "string"},
                        "field_path": {"type": "string"},
                        "value": {},
                        "confidence": {"type": "number"},
                        "original_text": {"type": "string"},
                        "page_number": {"type": "integer"},
                    },
                    "required": ["domain", "field_path", "value"],
                },
            },
            "financial_records": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "record_type": {"type": "string", "enum": ["transaction", "invoice", "order", "receipt"]},
                        "direction": {"type": "string", "enum": ["credit", "debit", "unknown"]},
                        "amount": {"type": "number"},
                        "currency": {"type": "string"},
                        "transaction_date": {"type": "string"},
                        "counterparty_name": {"type": "string"},
                        "invoice_number": {"type": "string"},
                        "order_reference": {"type": "string"},
                        "reference_number": {"type": "string"},
                        "description": {"type": "string"},
                        "original_text": {"type": "string"},
                        "source_page_number": {"type": "integer"},
                        "source_segment_ref": {"type": "string"},
                        "extraction_confidence": {"type": "number"},
                        "unresolved_ambiguity": {"type": "string"},
                        "expense_category": {"type": "string"},
                        "revenue_classification": {"type": "string"},
                    },
                    "required": ["record_type", "amount"],
                },
            },
            "entities": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "entity_type": {"type": "string", "enum": ["Person", "Counterparty", "Business"]},
                        "name": {"type": "string"},
                        "aliases": {"type": "array", "items": {"type": "string"}},
                        "role": {"type": "string"},
                        "phone": {"type": "string"},
                        "tax_id": {"type": "string"},
                    },
                    "required": ["entity_type", "name"],
                },
            },
            "unresolved_items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "description": {"type": "string"},
                        "reason": {"type": "string"},
                        "source_page_number": {"type": "integer"},
                        "original_text": {"type": "string"},
                    },
                    "required": ["description"],
                },
            },
        },
        "required": ["detected_kind"],
    },
)


class IntakeDocumentInterpreterService:
    """Interprets RawDocumentUnderstanding using Intake LLM into provenance-preserving records."""

    def __init__(self, db: Session, *, llm: LLMProviderAdapter | None = None) -> None:
        self.db = db
        self.llm = llm
        self.profile_service = ProgressiveProfileService(db)
        self.usage_tracker = LLMUsageTracker(db)

    def interpret_document(self, *, document_id: str) -> IntakeDocumentRecord:
        doc = self.db.scalar(
            select(IntakeDocumentRecord).where(IntakeDocumentRecord.document_id == document_id)
        )
        if doc is None:
            raise DocumentExtractionError(f"Document '{document_id}' not found.")

        sess = self.db.scalar(
            select(IntakeSessionRecord).where(IntakeSessionRecord.session_id == doc.session_id)
        )
        workflow_id = sess.workflow_id if sess else doc.session_id

        raw_u = doc.raw_understanding_json or {
            "document_id": doc.document_id,
            "original_filename": doc.original_filename,
            "mime_type": doc.mime_type,
            "raw_transcription": doc.raw_ocr_text or "",
            "pages": doc.pages_json or {},
            "extracted_fields": doc.extracted_fields_json or {},
        }

        llm = self.llm or GeminiProviderAdapter()
        settings = get_settings()
        try:
            resp = llm.generate_with_tools(
                system_instruction=_INTERPRETER_SYSTEM_PROMPT,
                messages=[
                    {
                        "role": "user",
                        "content": (
                            f"Interpret this uploaded document (document_id={doc.document_id}, "
                            f"category_hint={doc.document_category}):\n"
                            f"{json.dumps(raw_u, ensure_ascii=False, default=str)[:24000]}"
                        ),
                    }
                ],
                tools=[_RECORD_TOOL],
            )
            self.usage_tracker.record_usage(
                workflow_id=workflow_id,
                business_id=doc.business_id,
                provider=resp.provider,
                model=resp.model,
                usage=resp.usage,
                agent_name="intake_agent",
                execution_id=doc.session_id,
                component="document_interpretation",
                request_id=doc.document_id,
            )
        except LLMProviderError as exc:
            self.usage_tracker.record_usage(
                workflow_id=workflow_id,
                business_id=doc.business_id,
                provider="gemini",
                model=settings.gemini_model,
                usage=TokenUsage(),
                agent_name="intake_agent",
                execution_id=doc.session_id,
                component="document_interpretation",
                request_id=doc.document_id,
                status="FAILED",
            )
            doc.interpretation_status = "FAILED"
            doc.extraction_error = str(exc)
            self.db.flush()
            raise

        args: dict[str, Any] = {}
        for tc in resp.tool_calls:
            if tc.name == "record_interpreted_document":
                args = tc.arguments or {}
                break

        # Persist interpreted profile facts with USER_UPLOADED_DOCUMENT provenance
        fact_ids: list[str] = []
        for pf in args.get("profile_facts") or []:
            if not isinstance(pf, dict):
                continue
            domain = str(pf.get("domain") or "business_operations")
            if domain not in PROFILE_DOMAINS:
                domain = "business_operations"
            f = self.profile_service.upsert_fact(
                session_id=doc.session_id,
                business_id=doc.business_id,
                domain=domain,
                field_path=str(pf["field_path"]),
                value=pf.get("value"),
                source_type="USER_UPLOADED_DOCUMENT",
                source_ref_id=f"{doc.document_id}:page_{pf.get('page_number', 1)}",
                extraction_method="INTAKE_LLM_INTERPRETATION",
                extraction_confidence=pf.get("confidence"),
                owner_confirmation_status="UNCONFIRMED",
            )
            fact_ids.append(f.fact_id)

        interpreted_records: list[dict[str, Any]] = []
        for idx, rec in enumerate(args.get("financial_records") or []):
            if not isinstance(rec, dict) or rec.get("amount") is None:
                continue
            interpreted_records.append(
                {
                    **rec,
                    "record_id": rec.get("record_id") or f"rec_{doc.document_id}_{idx}",
                    "document_id": doc.document_id,
                }
            )

        interpreted_entities: list[dict[str, Any]] = []
        for idx, ent in enumerate(args.get("entities") or []):
            if not isinstance(ent, dict) or not ent.get("name"):
                continue
            interpreted_entities.append(
                {
                    **ent,
                    "entity_id": ent.get("entity_id") or f"ent_{doc.document_id}_{idx}",
                }
            )

        unresolved = [
            {
                **u,
                "item_id": u.get("item_id") or f"unres_{doc.document_id}_{idx}",
            }
            for idx, u in enumerate(args.get("unresolved_items") or [])
            if isinstance(u, dict)
        ]

        existing_fields = dict(doc.extracted_fields_json or {})
        detected_kind_raw = str(args.get("detected_kind") or "").strip()

        parsed_bank = _parse_bank_statement_html_tables(doc.raw_ocr_text or "", document_id=doc.document_id)
        if parsed_bank is not None and not interpreted_records:
            detected_kind_raw = "bank_statement"
            interpreted_records = parsed_bank["records"]
            if not interpreted_entities:
                interpreted_entities = [
                    {**e, "entity_id": f"ent_{doc.document_id}_{idx}"}
                    for idx, e in enumerate(parsed_bank["entities"])
                ]
            existing_fields.update(parsed_bank["meta"])

        existing_fields["interpreted_kind"] = detected_kind_raw or doc.document_category
        doc.document_category = _normalize_detected_category(detected_kind_raw, doc.document_category)
        if doc.document_category in {"INVOICE", "PURCHASE_RECORD", "HANDWRITTEN_BILL"} and interpreted_records:
            interpreted_records = _consolidate_invoice_records(
                interpreted_records,
                document_id=doc.document_id,
                extracted_fields=existing_fields,
            )
        existing_fields["interpreted_records"] = interpreted_records
        existing_fields["interpreted_entities"] = interpreted_entities
        existing_fields["unresolved_items"] = unresolved
        existing_fields["interpreted_fact_ids"] = fact_ids
        existing_fields["interpreted_at"] = datetime.now(timezone.utc).isoformat()
        doc.extracted_fields_json = existing_fields

        has_ambiguity = bool(unresolved) or any(r.get("unresolved_ambiguity") for r in interpreted_records)
        doc.interpretation_status = "REQUIRES_REVIEW" if has_ambiguity else "INTERPRETED"
        self.db.flush()

        logger.info(
            "intake_document_interpreted",
            document_id=doc.document_id,
            records=len(interpreted_records),
            entities=len(interpreted_entities),
            unresolved=len(unresolved),
            status=doc.interpretation_status,
        )
        return doc
