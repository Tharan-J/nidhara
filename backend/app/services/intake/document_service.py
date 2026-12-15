"""Provider-independent document OCR/extraction and Sarvam Document AI adapter (sarvam-vision-v1)."""

from abc import ABC, abstractmethod
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import time
from typing import Any
import uuid
import zipfile
import httpx
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConfigurationError, DocumentExtractionError
from app.core.logging import get_logger
from app.db.models import IntakeDocumentJobRecord, IntakeDocumentRecord, IntakeSessionRecord
from app.llm.usage_tracker import LLMUsageTracker
from app.services.intake.invoice_extractor import (
    PageExtraction,
    group_pages_into_invoices,
    split_pdf_into_pages,
)
from app.services.intake.storage import DocumentStorageBackend, LocalDocumentStorage

logger = get_logger(__name__)

DOCUMENT_CATEGORIES = {
    "INVOICE",
    "HANDWRITTEN_BILL",
    "BANK_STATEMENT",
    "IDENTITY",
    "BUSINESS_LICENCE",
    "MACHINERY_PHOTO",
    "OTHER",
}

_STRUCTURED_EXTRACT_CATEGORIES = {
    "INVOICE",
    "HANDWRITTEN_BILL",
    "BANK_STATEMENT",
    "IDENTITY",
    "BUSINESS_LICENCE",
}

_CATEGORY_SCHEMAS: dict[str, dict[str, Any]] = {
    "INVOICE": {
        "type": "object",
        "properties": {
            "invoice_number": {"type": "string"},
            "invoice_date": {"type": "string"},
            "seller_name": {"type": "string"},
            "seller_gstin": {"type": "string"},
            "buyer_name": {"type": "string"},
            "counterparty_name": {"type": "string"},
            "gstin": {"type": "string"},
            "subtotal": {"type": "number"},
            "taxable_value": {"type": "number"},
            "cgst_amount": {"type": "number"},
            "sgst_amount": {"type": "number"},
            "igst_amount": {"type": "number"},
            "total_tax": {"type": "number"},
            "tax_amount": {"type": "number"},
            "total_amount": {"type": "number"},
            "net_payable": {"type": "number"},
            "amount_in_words": {"type": "string"},
            "line_items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "description": {"type": "string"},
                        "quantity": {"type": "number"},
                        "unit_price": {"type": "number"},
                        "taxable_value": {"type": "number"},
                        "cgst_amount": {"type": "number"},
                        "sgst_amount": {"type": "number"},
                        "igst_amount": {"type": "number"},
                        "tax_amount": {"type": "number"},
                        "amount": {"type": "number"},
                    },
                },
            },
            "transactions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "description": {"type": "string"},
                        "amount": {"type": "number"},
                        "quantity": {"type": "number"},
                    },
                },
            },
        },
    },
    "BANK_STATEMENT": {
        "type": "object",
        "properties": {
            "account_holder": {"type": "string"},
            "bank_name": {"type": "string"},
            "statement_period": {"type": "string"},
            "closing_balance": {"type": "number"},
            "transactions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "date": {"type": "string"},
                        "description": {"type": "string"},
                        "direction": {"type": "string"},
                        "amount": {"type": "number"},
                        "reference_id": {"type": "string"},
                        "balance": {"type": "number"},
                    },
                },
            },
        },
    },
    "IDENTITY": {
        "type": "object",
        "properties": {
            "id_type": {"type": "string"},
            "id_number": {"type": "string"},
            "full_name": {"type": "string"},
            "address": {"type": "string"},
            "date_of_birth": {"type": "string"},
        },
    },
    "BUSINESS_LICENCE": {
        "type": "object",
        "properties": {
            "licence_type": {"type": "string"},
            "registration_number": {"type": "string"},
            "business_name": {"type": "string"},
            "issue_date": {"type": "string"},
        },
    },
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DocumentExtractionResult(BaseModel):
    """Normalized OCR and structured extraction result."""

    detected_category: str = "OTHER"
    raw_text: str = ""
    extracted_fields: dict[str, Any] = Field(default_factory=dict)
    field_confidences: dict[str, float] = Field(default_factory=dict)
    pages: dict[str, str] = Field(default_factory=dict)
    page_count: int = 1
    sarvam_job_id: str | None = None
    sarvam_job_status: str = "completed"
    operation_type: str = "PARSE"
    raw_understanding: dict[str, Any] | None = None
    model: str
    version: str = "1.0"
    provider: str = "sarvam_vision"


class DocumentExtractionProvider(ABC):
    """Provider-independent document OCR and structured extraction interface."""

    @abstractmethod
    def extract(
        self,
        *,
        content: bytes,
        mime_type: str,
        filename: str,
        category_hint: str = "OTHER",
        language_hint: str = "ta-IN",
        existing_job_id: str | None = None,
    ) -> DocumentExtractionResult:
        """Extract raw text, pages, and structured fields from a document."""


_SARVAM_SUPPORTED_EXTENSIONS_BY_MIME: dict[str, set[str]] = {
    "application/pdf": {".pdf"},
    "image/jpeg": {".jpg", ".jpeg"},
    "image/png": {".png"},
    "image/tiff": {".tiff", ".tif"},
    "application/zip": {".zip"},
}


def _validate_sarvam_doc_input(
    *, filename: str, mime_type: str, content: bytes, max_bytes: int
) -> None:
    if not content:
        raise DocumentExtractionError("Cannot extract empty document.")
    if len(content) > max_bytes:
        raise DocumentExtractionError(
            f"Document size {len(content)} exceeds limit of {max_bytes} bytes."
        )
    if mime_type not in _SARVAM_SUPPORTED_EXTENSIONS_BY_MIME:
        raise DocumentExtractionError(
            f"Unsupported document MIME type '{mime_type}' for Sarvam Document AI. "
            f"Supported: {sorted(_SARVAM_SUPPORTED_EXTENSIONS_BY_MIME)}"
        )
    ext = Path(filename or "").suffix.lower()
    if ext not in _SARVAM_SUPPORTED_EXTENSIONS_BY_MIME[mime_type]:
        raise DocumentExtractionError(
            f"File extension '{ext}' does not match MIME type '{mime_type}'."
        )
    if mime_type == "application/zip":
        try:
            with zipfile.ZipFile(io.BytesIO(content), "r") as zf:
                names = [n for n in zf.namelist() if not n.endswith("/")]
        except zipfile.BadZipFile as exc:
            raise DocumentExtractionError(f"Invalid ZIP archive: {exc}") from exc
        if not names:
            raise DocumentExtractionError("ZIP archive contains no document pages.")
        for name in names:
            if "/" in name or "\\" in name:
                raise DocumentExtractionError(
                    f"ZIP archive must contain flat JPG/PNG pages without subdirectories (found '{name}')."
                )
            if Path(name).suffix.lower() not in {".jpg", ".jpeg", ".png"}:
                raise DocumentExtractionError(
                    f"ZIP archive contains unsupported page format '{name}'. Only flat JPG/PNG allowed."
                )


class SarvamVisionExtractionAdapter(DocumentExtractionProvider):
    """Asynchronous Sarvam Document AI adapter (/doc-ai/v1/job/parse and /doc-ai/v1/job/extract)."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        poll_interval_seconds: float | None = None,
        max_poll_attempts: int | None = None,
        timeout_seconds: float | None = None,
        max_retries: int | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        settings = get_settings()
        self._api_key = api_key if api_key is not None else settings.sarvam_api_key
        self._base_url = (base_url or settings.sarvam_base_url).rstrip("/")
        self._model = model or settings.sarvam_vision_model
        self._poll_interval = (
            poll_interval_seconds
            if poll_interval_seconds is not None
            else settings.sarvam_doc_ai_poll_interval_seconds
        )
        self._max_poll_attempts = (
            max_poll_attempts
            if max_poll_attempts is not None
            else settings.sarvam_doc_ai_max_poll_attempts
        )
        self._timeout = timeout_seconds if timeout_seconds is not None else settings.sarvam_timeout_seconds
        self._max_retries = max_retries if max_retries is not None else settings.sarvam_max_retries
        self._max_bytes = settings.intake_max_upload_bytes
        self._client = http_client

    def _require_key(self) -> str:
        if not self._api_key or self._api_key == "your-sarvam-api-key":
            raise ConfigurationError("SARVAM_API_KEY is not configured for Sarvam Document AI.")
        return self._api_key

    def _request_with_retry(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        headers = kwargs.pop("headers", {})
        headers["api-subscription-key"] = self._require_key()
        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                if self._client is not None:
                    resp = self._client.request(method, url, headers=headers, timeout=self._timeout, **kwargs)
                else:
                    with httpx.Client(timeout=self._timeout) as client:
                        resp = client.request(method, url, headers=headers, **kwargs)
                if resp.status_code in {429, 500, 502, 503, 504} and attempt < self._max_retries:
                    time.sleep(min(2.0 ** attempt, 8.0))
                    continue
                if resp.status_code >= 400:
                    retryable = resp.status_code in {408, 429, 500, 502, 503, 504}
                    raise DocumentExtractionError(
                        f"Sarvam Document AI error HTTP {resp.status_code}: {resp.text[:300]}",
                        retryable=retryable,
                        status_code=resp.status_code,
                    )
                return resp
            except httpx.RequestError as exc:
                last_exc = exc
                if attempt < self._max_retries:
                    time.sleep(min(2.0 ** attempt, 8.0))
                    continue
                raise DocumentExtractionError(f"Sarvam Document AI network error: {exc}") from exc
        raise DocumentExtractionError(f"Sarvam Document AI request failed: {last_exc}")

    def _extract_single_unit(
        self,
        *,
        content: bytes,
        mime_type: str,
        filename: str,
        category_hint: str,
        language_hint: str,
        existing_job_id: str | None = None,
    ) -> DocumentExtractionResult:
        use_extract = category_hint.upper() in _STRUCTURED_EXTRACT_CATEGORIES
        op_type = "EXTRACT" if use_extract else "PARSE"
        job_id = existing_job_id

        # 1. Submit job only if no existing job_id (prevents duplicate job submissions)
        if not job_id:
            endpoint = "/doc-ai/v1/job/extract" if use_extract else "/doc-ai/v1/job/parse"
            files = {"file": (filename, content, mime_type)}
            data: dict[str, Any] = {"language": language_hint}
            if use_extract:
                schema = _CATEGORY_SCHEMAS.get(category_hint.upper(), _CATEGORY_SCHEMAS["INVOICE"])
                data["schema"] = json.dumps(schema)
            else:
                data["output_format"] = "json"
            submit_resp = self._request_with_retry("POST", f"{self._base_url}{endpoint}", files=files, data=data)
            submit_data = submit_resp.json()
            job_id = str(submit_data.get("job_id") or "")
            if not job_id:
                raise DocumentExtractionError("Sarvam Document AI did not return a job_id.")

        # 2. Poll job status
        terminal_status = "pending"
        for _ in range(self._max_poll_attempts):
            st_resp = self._request_with_retry("GET", f"{self._base_url}/doc-ai/v1/job/{job_id}/status")
            st_data = st_resp.json()
            terminal_status = str(st_data.get("status") or st_data.get("job_state") or "").lower()
            if terminal_status in {"completed", "partially_completed"}:
                break
            if terminal_status in {"failed", "rejected"}:
                raise DocumentExtractionError(
                    f"Sarvam Document AI job '{job_id}' ended with status '{terminal_status}'."
                )
            if self._poll_interval > 0:
                time.sleep(self._poll_interval)
        else:
            raise DocumentExtractionError(
                f"Sarvam Document AI job '{job_id}' timed out in status '{terminal_status}'."
            )

        # 3. Fetch results
        res_resp = self._request_with_retry("GET", f"{self._base_url}/doc-ai/v1/job/{job_id}/results")
        payload = res_resp.json()

        raw_pages = payload.get("pages")
        if raw_pages is None and isinstance(payload.get("documents"), list):
            collected_pages: list[Any] = []
            for doc_obj in payload["documents"]:
                if isinstance(doc_obj, dict) and isinstance(doc_obj.get("pages"), list):
                    collected_pages.extend(doc_obj["pages"])
            if collected_pages:
                raw_pages = collected_pages
        pages: dict[str, str] = {}
        if isinstance(raw_pages, dict):
            pages = {str(k): str(v) for k, v in raw_pages.items()}
        elif isinstance(raw_pages, list):
            for idx, page_obj in enumerate(raw_pages, start=1):
                if isinstance(page_obj, dict):
                    blocks = page_obj.get("blocks") or []
                    if isinstance(blocks, list):
                        ordered = sorted(
                            [b for b in blocks if isinstance(b, dict)],
                            key=lambda b: b.get("reading_order", 0),
                        )
                        page_txt = "\n".join(str(b.get("text") or "") for b in ordered if b.get("text"))
                    else:
                        page_txt = str(page_obj.get("text") or "")
                    pnum = page_obj.get("page_num") or idx
                    pages[f"page_{pnum}"] = page_txt
                else:
                    pages[f"page_{idx}"] = str(page_obj)

        if not pages and isinstance(payload.get("blocks"), list):
            ordered = sorted(
                [b for b in payload["blocks"] if isinstance(b, dict)],
                key=lambda b: b.get("reading_order", 0),
            )
            txt = "\n".join(str(b.get("text") or "") for b in ordered if b.get("text"))
            if txt:
                pages = {"page_1": txt}

        raw_text = str(payload.get("raw_text") or payload.get("text") or "")
        if not raw_text and pages:
            raw_text = "\n".join(v for v in pages.values() if v)
        if not raw_text and mime_type == "application/pdf" and content:
            try:
                from pypdf import PdfReader

                reader = PdfReader(io.BytesIO(content))
                pdf_pages_map: dict[str, str] = {}
                for pidx, page in enumerate(reader.pages, start=1):
                    ptxt = (page.extract_text() or "").strip()
                    if ptxt:
                        pdf_pages_map[f"page_{pidx}"] = ptxt
                if pdf_pages_map:
                    pages = pages or pdf_pages_map
                    raw_text = "\n\n".join(pdf_pages_map.values())
            except Exception:
                pass
        if not pages and raw_text:
            pages = {"page_1": raw_text}

        extracted_fields = dict(
            payload.get("result")
            or payload.get("extracted_fields")
            or payload.get("fields")
            or {}
        )
        field_confidences: dict[str, float] = {
            str(k): float(v) for k, v in (payload.get("field_confidences") or {}).items()
        }
        if not field_confidences and isinstance(payload.get("annotations"), dict):
            for k, ann in payload["annotations"].items():
                if isinstance(ann, dict) and ann.get("confidence") is not None:
                    field_confidences[str(k)] = float(ann["confidence"])

        usage_obj = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
        page_count = int(
            usage_obj.get("pages_total")
            or usage_obj.get("pages_processed")
            or max(1, len(pages))
        )

        raw_u = {
            "original_filename": filename,
            "mime_type": mime_type,
            "detected_language": language_hint,
            "processing_provider": "sarvam_vision",
            "processing_model": str(payload.get("model") or self._model),
            "processing_operation": op_type,
            "raw_transcription": raw_text,
            "pages": pages,
            "tables": list(payload.get("tables") or []),
            "visual_regions": list(payload.get("visual_regions") or []),
            "processing_status": terminal_status,
            "raw_response_reference": job_id,
        }

        return DocumentExtractionResult(
            detected_category=str(payload.get("document_category") or category_hint),
            raw_text=raw_text,
            extracted_fields=extracted_fields,
            field_confidences=field_confidences,
            pages=pages,
            page_count=page_count,
            sarvam_job_id=job_id,
            sarvam_job_status=terminal_status,
            operation_type=op_type,
            raw_understanding=raw_u,
            model=str(payload.get("model") or self._model),
            version=str(payload.get("version") or "1.0"),
            provider="sarvam_vision",
        )

    def extract(
        self,
        *,
        content: bytes,
        mime_type: str,
        filename: str,
        category_hint: str = "OTHER",
        language_hint: str = "ta-IN",
        existing_job_id: str | None = None,
    ) -> DocumentExtractionResult:
        _validate_sarvam_doc_input(
            filename=filename,
            mime_type=mime_type,
            content=content,
            max_bytes=self._max_bytes,
        )

        is_invoice_pdf = (
            mime_type == "application/pdf"
            and category_hint.upper() in {"INVOICE", "HANDWRITTEN_BILL"}
            and existing_job_id is None
        )
        if is_invoice_pdf:
            pdf_pages = split_pdf_into_pages(content)
            if len(pdf_pages) > 1:
                page_results: list[PageExtraction] = []
                combined_pages: dict[str, str] = {}
                combined_text_parts: list[str] = []
                job_ids: list[str] = []
                statuses: list[str] = []
                for idx, page_bytes in enumerate(pdf_pages, start=1):
                    p_res = self._extract_single_unit(
                        content=page_bytes,
                        mime_type="application/pdf",
                        filename=f"{Path(filename).stem}_page_{idx}.pdf",
                        category_hint=category_hint,
                        language_hint=language_hint,
                    )
                    if p_res.sarvam_job_id:
                        job_ids.append(p_res.sarvam_job_id)
                    statuses.append(p_res.sarvam_job_status)
                    combined_pages[f"page_{idx}"] = p_res.raw_text
                    if p_res.raw_text:
                        combined_text_parts.append(p_res.raw_text)
                    page_results.append(
                        PageExtraction(
                            page_number=idx,
                            raw_text=p_res.raw_text,
                            fields=p_res.extracted_fields,
                            field_confidences=p_res.field_confidences,
                        )
                    )

                grouped = group_pages_into_invoices(page_results)
                merged_fields: dict[str, Any] = {**grouped}
                if len(grouped["invoices"]) == 1:
                    # Single multi-page invoice: expose top-level fields too
                    inv = grouped["invoices"][0]
                    merged_fields.update(
                        {
                            "invoice_number": inv.get("invoice_number"),
                            "invoice_date": inv.get("invoice_date"),
                            "seller_name": inv.get("seller_name"),
                            "buyer_name": inv.get("buyer_name"),
                            "subtotal": inv.get("subtotal"),
                            "taxable_value": inv.get("taxable_value"),
                            "total_tax": inv.get("total_tax"),
                            "total_amount": inv.get("total_amount"),
                            "line_items": inv.get("line_items"),
                            "validation": inv.get("validation"),
                        }
                    )
                overall_status = (
                    "completed"
                    if all(s == "completed" for s in statuses)
                    else "partially_completed"
                )
                return DocumentExtractionResult(
                    detected_category=category_hint,
                    raw_text="\n\n".join(combined_text_parts),
                    extracted_fields=merged_fields,
                    pages=combined_pages,
                    page_count=len(pdf_pages),
                    sarvam_job_id=",".join(job_ids) if job_ids else None,
                    sarvam_job_status=overall_status,
                    operation_type="EXTRACT",
                    model=self._model,
                    version="1.0",
                    provider="sarvam_vision",
                )

        res = self._extract_single_unit(
            content=content,
            mime_type=mime_type,
            filename=filename,
            category_hint=category_hint,
            language_hint=language_hint,
            existing_job_id=existing_job_id,
        )
        if category_hint.upper() in {"INVOICE", "HANDWRITTEN_BILL"} and res.extracted_fields:
            grouped = group_pages_into_invoices(
                [
                    PageExtraction(
                        page_number=1,
                        raw_text=res.raw_text,
                        fields=res.extracted_fields,
                        field_confidences=res.field_confidences,
                    )
                ]
            )
            res.extracted_fields = {
                **res.extracted_fields,
                **grouped,
                "validation": grouped["invoices"][0]["validation"] if grouped["invoices"] else None,
            }
        return res


class IntakeDocumentService:
    """Manages secure document upload, OCR job enqueueing, and extraction persistence."""

    def __init__(
        self,
        db: Session,
        *,
        storage: DocumentStorageBackend | None = None,
        extractor: DocumentExtractionProvider | None = None,
    ) -> None:
        self.db = db
        self.storage = storage or LocalDocumentStorage()
        self.extractor = extractor

    def register_upload(
        self,
        *,
        session_id: str,
        business_id: str,
        filename: str,
        mime_type: str,
        content: bytes,
        document_category: str = "OTHER",
        upload_source: str = "INDEPENDENT_LIBRARY",
        guidance_request_id: str | None = None,
        enqueue_job: bool = True,
    ) -> tuple[IntakeDocumentRecord, IntakeDocumentJobRecord | None]:
        """Validate, store binary outside Postgres, and optionally enqueue durable OCR job."""
        sess = self.db.scalar(
            select(IntakeSessionRecord).where(IntakeSessionRecord.session_id == session_id)
        )
        if sess is None or sess.business_id != business_id:
            raise DocumentExtractionError(
                f"Intake session '{session_id}' not found for business '{business_id}'."
            )

        category = document_category.upper() if document_category else "OTHER"
        if category not in DOCUMENT_CATEGORIES:
            category = "OTHER"

        doc_id = f"doc_{uuid.uuid4().hex[:12]}"
        storage_uri, sha256_hex = self.storage.save(
            business_id=business_id,
            document_id=doc_id,
            filename=filename,
            mime_type=mime_type,
            content=content,
        )

        try:
            doc = IntakeDocumentRecord(
                document_id=doc_id,
                session_id=session_id,
                business_id=business_id,
                document_category=category,
                upload_source=upload_source,
                guidance_request_id=guidance_request_id,
                original_filename=filename,
                mime_type=mime_type,
                file_size_bytes=len(content),
                sha256_hash=sha256_hex,
                storage_uri=storage_uri,
                ocr_status="PENDING",
            )
            self.db.add(doc)
            self.db.flush()

            job: IntakeDocumentJobRecord | None = None
            if enqueue_job:
                job = IntakeDocumentJobRecord(
                    job_id=f"djob_{uuid.uuid4().hex[:12]}",
                    document_id=doc_id,
                    session_id=session_id,
                    business_id=business_id,
                    status="PENDING",
                )
                self.db.add(job)
                self.db.flush()
        except Exception:
            self.storage.delete(storage_uri)
            raise

        logger.info(
            "intake_document_uploaded",
            document_id=doc_id,
            session_id=session_id,
            business_id=business_id,
            category=category,
            upload_source=upload_source,
        )
        return doc, job

    def process_document_ocr(self, document_id: str, *, language_hint: str = "ta-IN") -> IntakeDocumentRecord:
        """Run OCR extraction on a stored document and persist unverified extracted fields."""
        doc = self.db.scalar(
            select(IntakeDocumentRecord).where(IntakeDocumentRecord.document_id == document_id)
        )
        if doc is None:
            raise DocumentExtractionError(f"Document '{document_id}' not found.")

        sess = self.db.scalar(
            select(IntakeSessionRecord).where(IntakeSessionRecord.session_id == doc.session_id)
        )
        workflow_id = sess.workflow_id if sess else doc.session_id

        extractor = self.extractor or SarvamVisionExtractionAdapter()
        doc.ocr_status = "PROCESSING"
        self.db.flush()

        usage_tracker = LLMUsageTracker(self.db)
        try:
            content = self.storage.read(doc.storage_uri)
            result = extractor.extract(
                content=content,
                mime_type=doc.mime_type,
                filename=doc.original_filename,
                category_hint=doc.document_category,
                language_hint=language_hint,
                existing_job_id=doc.sarvam_job_id,
            )
            doc.document_category = result.detected_category or doc.document_category
            doc.raw_ocr_text = result.raw_text
            doc.raw_understanding_json = result.raw_understanding or {
                "document_id": doc.document_id,
                "original_file_reference": doc.storage_uri,
                "original_filename": doc.original_filename,
                "mime_type": doc.mime_type,
                "raw_transcription": result.raw_text,
                "pages": result.pages,
                "processing_operation": result.operation_type,
                "processing_status": result.sarvam_job_status,
            }
            doc.extracted_fields_json = result.extracted_fields
            doc.field_confidences_json = result.field_confidences
            doc.pages_json = result.pages
            doc.sarvam_job_id = result.sarvam_job_id or doc.sarvam_job_id
            doc.sarvam_job_status = result.sarvam_job_status
            doc.sarvam_operation_type = result.operation_type
            doc.extraction_model = result.model
            doc.extraction_version = result.version
            doc.ocr_status = "PARTIAL" if result.sarvam_job_status == "partially_completed" else "COMPLETED"
            doc.extraction_error = None
            doc.extracted_at = _utcnow()

            usage_tracker.record_external_usage(
                workflow_id=workflow_id,
                business_id=doc.business_id,
                session_id=doc.session_id,
                service_type=f"VISION_{result.operation_type}",
                model=result.model,
                page_count=result.page_count,
                operation_type=result.operation_type,
                status="SUCCESS",
            )
            from app.orchestrator.task_coordinator import TaskCoordinatorService

            TaskCoordinatorService(self.db).enqueue_task(
                business_id=doc.business_id,
                workflow_id=workflow_id,
                originating_agent="intake_ocr_worker",
                receiving_agent="intake_agent",
                task_type="INTAKE_INTERPRET_DOCUMENT",
                correlation_id=doc.document_id,
                idempotency_key=f"interpret:{doc.document_id}",
                related_record_ids=[doc.document_id],
                payload={"document_id": doc.document_id},
            )
            self.db.flush()
            return doc
        except Exception as exc:
            doc.ocr_status = "FAILED"
            doc.extraction_error = str(exc)
            usage_tracker.record_external_usage(
                workflow_id=workflow_id,
                business_id=doc.business_id,
                session_id=doc.session_id,
                service_type="VISION_EXTRACT",
                model=get_settings().sarvam_vision_model,
                page_count=1,
                operation_type="EXTRACT",
                status="FAILED",
                error_message=str(exc),
            )
            self.db.flush()
            raise
