import base64
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.orchestrator import run_langgraph_workflow
from app.core.config import settings
from app.core.llm import call_llm
from app.db.models import Business, CollectionSession, EvidenceGraph, UploadedDocument
from app.services.graph_store import load_graph_view
from app.services.ingestion import normalize_amount, normalize_counterparty, normalize_date

logger = logging.getLogger(__name__)

DOCUMENT_CATEGORIES = (
    "bank_statement",
    "sales_invoice",
    "purchase_invoice",
    "receipt",
    "handwritten_ledger",
    "other_supporting",
)

SUPPORTED_MIME_BY_EXT: dict[str, str] = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}

SUPPORTED_MIME_TYPES: set[str] = set(SUPPORTED_MIME_BY_EXT.values())


class UnsupportedFileFormatError(ValueError):
    """Raised when an uploaded file format is not supported for extraction."""


class CorruptedOrEmptyFileError(ValueError):
    """Raised when an uploaded file is empty or fails basic format integrity checks."""


def validate_file_bytes(file_bytes: bytes, mime_type: str, filename: Optional[str]) -> None:
    if not file_bytes:
        raise CorruptedOrEmptyFileError(f"Uploaded file '{filename or 'upload'}' is empty.")
    if mime_type == "application/pdf" and not file_bytes.lstrip().startswith(b"%PDF"):
        raise CorruptedOrEmptyFileError(f"File '{filename or 'upload.pdf'}' is not a valid PDF.")
    if mime_type == "image/png" and not file_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        raise CorruptedOrEmptyFileError(f"File '{filename or 'upload.png'}' is not a valid PNG image.")
    if mime_type == "image/jpeg" and not file_bytes.startswith(b"\xff\xd8\xff"):
        raise CorruptedOrEmptyFileError(f"File '{filename or 'upload.jpg'}' is not a valid JPEG image.")


class ExtractedTransactionItem(BaseModel):
    category: Literal["revenue", "expense", "receivable", "payable", "asset", "photo"] = "revenue"
    amount: Optional[str] = None
    date: Optional[str] = None
    counterparty_name: Optional[str] = None
    direction: Optional[Literal["in", "out"]] = None
    description: str = ""


class ExtractedProfileHints(BaseModel):
    owner_name: Optional[str] = None
    business_name: Optional[str] = None
    address: Optional[str] = None
    pan_number: Optional[str] = None
    sector: Optional[str] = None


class DocumentClassificationAndExtraction(BaseModel):
    document_category: Literal[
        "bank_statement",
        "sales_invoice",
        "purchase_invoice",
        "receipt",
        "handwritten_ledger",
        "other_supporting",
    ]
    confidence: Literal["high", "medium", "low"] = "medium"
    summary: str = ""
    extracted_profile_hints: ExtractedProfileHints = Field(default_factory=ExtractedProfileHints)
    transactions: list[ExtractedTransactionItem] = Field(default_factory=list)


def validate_supported_file(filename: Optional[str], content_type: Optional[str]) -> str:
    """Validate file extension and MIME type; return canonical MIME type or raise UnsupportedFileFormatError."""
    ext = Path(filename or "").suffix.lower()
    mime = (content_type or "").split(";")[0].strip().lower()

    if ext in SUPPORTED_MIME_BY_EXT:
        canonical_mime = SUPPORTED_MIME_BY_EXT[ext]
        if mime and mime not in SUPPORTED_MIME_TYPES and mime != "application/octet-stream":
            raise UnsupportedFileFormatError(
                f"Unsupported MIME type '{mime}' for file '{filename}'. Supported: PDF, JPG/JPEG, PNG."
            )
        return canonical_mime

    if mime in SUPPORTED_MIME_TYPES:
        return mime

    raise UnsupportedFileFormatError(
        f"Unsupported file format '{ext or mime or 'unknown'}'. Supported formats: PDF, JPG/JPEG, PNG."
    )


def serialize_business(biz: Business) -> dict[str, Any]:
    uid_str = str(biz.user_id)
    return {
        "user_id": uid_str,
        "business_id": uid_str,
        "name": biz.name,
        "owner_name": biz.owner_name,
        "owner_gender": biz.owner_gender,
        "preferred_language": biz.preferred_language or "en",
        "phone": biz.phone,
        "address": biz.address,
        "category": biz.category,
        "constitution": biz.constitution,
        "date_of_establishment": biz.date_of_establishment.isoformat() if biz.date_of_establishment else None,
        "pan_number": biz.pan_number,
        "udyam_number": biz.udyam_number,
        "annual_turnover_inr": float(biz.annual_turnover_inr) if biz.annual_turnover_inr is not None else None,
        "sector": biz.sector,
        "created_at": biz.created_at.isoformat() if biz.created_at else None,
        "updated_at": biz.updated_at.isoformat() if biz.updated_at else None,
    }


def serialize_document(doc: UploadedDocument) -> dict[str, Any]:
    return {
        "document_id": str(doc.document_id),
        "user_id": str(doc.user_id),
        "collection_id": str(doc.collection_id) if doc.collection_id else None,
        "original_filename": doc.original_filename,
        "mime_type": doc.mime_type,
        "file_size_bytes": doc.file_size_bytes,
        "media_url": doc.media_url,
        "document_category": doc.document_category,
        "classification_confidence": doc.classification_confidence,
        "processing_status": doc.processing_status,
        "extracted_data": doc.extracted_data_json,
        "evidence_node_ids": doc.evidence_node_ids_json or [],
        "error_message": doc.error_message,
        "created_at": doc.created_at.isoformat() if doc.created_at else None,
    }


def apply_profile_hints_to_business(
    db: Session, biz: Business, hints: ExtractedProfileHints
) -> list[str]:
    """Populate only blank Business fields from document/voice hints without overwriting user-entered values."""
    updated_fields: list[str] = []
    if hints.owner_name and not biz.owner_name:
        biz.owner_name = hints.owner_name.strip()
        updated_fields.append("owner_name")
    if hints.business_name and (not biz.name or biz.name == "MSME Business"):
        biz.name = hints.business_name.strip()
        updated_fields.append("name")
    if hints.address and not biz.address:
        biz.address = hints.address.strip()
        updated_fields.append("address")
    if hints.pan_number and not biz.pan_number:
        biz.pan_number = hints.pan_number.strip().upper()
        updated_fields.append("pan_number")
    if hints.sector and (not biz.sector or biz.sector == "general"):
        biz.sector = hints.sector.strip().lower()
        updated_fields.append("sector")
    if updated_fields:
        biz.updated_at = datetime.now(timezone.utc)
        db.add(biz)
        db.commit()
        db.refresh(biz)
    return updated_fields


def get_or_create_collection_session(db: Session, user_id: str) -> CollectionSession:
    uid = uuid.UUID(str(user_id))
    session = (
        db.query(CollectionSession)
        .filter(CollectionSession.user_id == uid)
        .order_by(CollectionSession.created_at.desc())
        .first()
    )
    if session:
        return session

    session = CollectionSession(
        collection_id=uuid.uuid4(),
        user_id=uid,
        status="collecting",
        checklist_json={},
        missing_fields_json=[],
        completion_pct=0,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return recompute_checklist(db, session)


def recompute_checklist(db: Session, session: CollectionSession) -> CollectionSession:
    biz = db.query(Business).filter(Business.user_id == session.user_id).first()
    docs = (
        db.query(UploadedDocument)
        .filter(UploadedDocument.user_id == session.user_id)
        .order_by(UploadedDocument.created_at.asc())
        .all()
    )
    graph_view = load_graph_view(user_id=str(session.user_id), db=db)

    doc_counts: dict[str, int] = {cat: 0 for cat in DOCUMENT_CATEGORIES}
    extracted_docs = 0
    for d in docs:
        if d.document_category in doc_counts:
            doc_counts[d.document_category] += 1
        if d.processing_status in ("extracted", "committed_to_bteg"):
            extracted_docs += 1

    owner_name_ok = bool(biz and (biz.owner_name or biz.name))
    preferred_lang_ok = bool(biz and biz.preferred_language)
    business_name_ok = bool(biz and biz.name and biz.name != "MSME Business")
    sector_ok = bool(biz and biz.sector and biz.sector != "general")
    constitution_ok = bool(biz and biz.constitution)
    address_ok = bool(biz and biz.address)
    pan_or_udyam_ok = bool(biz and (biz.pan_number or biz.udyam_number))
    has_financial = extracted_docs > 0 or graph_view.node_count() > 0

    missing: list[str] = []
    if not owner_name_ok:
        missing.append("owner_name")
    if not business_name_ok:
        missing.append("business_name")
    if not sector_ok:
        missing.append("sector")
    if not has_financial:
        missing.append("supporting_financial_document")

    required_checks = [owner_name_ok, business_name_ok, sector_ok, has_financial]
    completion_pct = int(round((sum(1 for x in required_checks if x) / len(required_checks)) * 100))

    checklist = {
        "owner_info": {
            "owner_name": owner_name_ok,
            "preferred_language": preferred_lang_ok,
            "owner_gender": bool(biz and biz.owner_gender),
            "phone": bool(biz and biz.phone),
        },
        "business_info": {
            "name": business_name_ok,
            "sector": sector_ok,
            "constitution": constitution_ok,
            "address": address_ok,
        },
        "financial_info": {
            "has_financial_document_or_entry": has_financial,
            "pan_or_udyam": pan_or_udyam_ok,
        },
        "supporting_documents": doc_counts,
        "uploaded_documents_count": len(docs),
        "extracted_documents_count": extracted_docs,
    }

    session.checklist_json = checklist
    session.missing_fields_json = missing
    session.completion_pct = completion_pct
    if session.status in ("collecting", "ready_for_processing"):
        session.status = "ready_for_processing" if not missing else "collecting"
    session.updated_at = datetime.now(timezone.utc)
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def serialize_collection(db: Session, session: CollectionSession) -> dict[str, Any]:
    docs = (
        db.query(UploadedDocument)
        .filter(UploadedDocument.user_id == session.user_id)
        .order_by(UploadedDocument.created_at.desc())
        .all()
    )
    return {
        "collection_id": str(session.collection_id),
        "user_id": str(session.user_id),
        "status": session.status,
        "completion_pct": session.completion_pct,
        "missing_fields": session.missing_fields_json or [],
        "checklist": session.checklist_json or {},
        "workflow_id": str(session.workflow_id) if session.workflow_id else None,
        "processing_error": session.processing_error,
        "documents": [serialize_document(d) for d in docs],
        "created_at": session.created_at.isoformat() if session.created_at else None,
        "updated_at": session.updated_at.isoformat() if session.updated_at else None,
        "completed_at": session.completed_at.isoformat() if session.completed_at else None,
    }


def classify_and_extract_document(
    *,
    file_bytes: bytes,
    filename: str,
    mime_type: str,
    caption: Optional[str] = None,
    session_id: Optional[str] = None,
) -> tuple[Optional[DocumentClassificationAndExtraction], Optional[str]]:
    """Classify document category and extract structured financial data + profile hints via LiteLLM/Gemini."""
    b64 = base64.b64encode(file_bytes).decode("ascii")
    system_prompt = (
        "You are an Indian MSME financial document classifier and extractor.\n"
        "1. Classify the document into ONE of: 'bank_statement', 'sales_invoice', 'purchase_invoice', "
        "'receipt', 'handwritten_ledger', 'other_supporting'.\n"
        "2. Extract any visible owner/business profile hints (owner_name, business_name, address, pan_number, sector).\n"
        "3. Extract all financial transactions visible in the document.\n"
        "Return ONLY valid JSON matching this schema:\n"
        "{\n"
        '  "document_category": "bank_statement"|"sales_invoice"|"purchase_invoice"|"receipt"|"handwritten_ledger"|"other_supporting",\n'
        '  "confidence": "high"|"medium"|"low",\n'
        '  "summary": string,\n'
        '  "extracted_profile_hints": {"owner_name": str|null, "business_name": str|null, "address": str|null, "pan_number": str|null, "sector": str|null},\n'
        '  "transactions": [{"category": "revenue"|"expense"|"receivable"|"payable"|"asset"|"photo", "amount": str|null, "date": str|null, "counterparty_name": str|null, "direction": "in"|"out"|null, "description": str}]\n'
        "}"
    )
    user_content = [
        {
            "type": "text",
            "text": f"Filename: {filename}. Caption/context: {caption or 'None'}. Classify and extract.",
        },
        {
            "type": "image_url",
            "image_url": {"url": f"data:{mime_type};base64,{b64}"},
        },
    ]
    parsed, ok = call_llm(
        agent_name="document_classifier_extractor",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
        session_id=session_id,
        response_model=DocumentClassificationAndExtraction,
    )
    if not ok or parsed is None:
        return None, "LLM document classification/extraction failed or returned invalid schema."
    return parsed, None


def process_uploaded_document(
    db: Session,
    *,
    user_id: str,
    file_bytes: bytes,
    filename: str,
    content_type: Optional[str],
    caption: Optional[str] = None,
) -> dict[str, Any]:
    """
    Phase 1 Deferred Ingestion:
    1. Validate file format (PDF, JPG/JPEG, PNG).
    2. Persist original file on disk & UploadedDocument row.
    3. Classify & extract via LLM.
    4. Auto-populate blank Business fields from hints & update checklist.
    5. Do NOT run the business-processing pipeline (BTEG/Readiness/Receivables/LSP).
    """
    mime_type = validate_supported_file(filename, content_type)
    validate_file_bytes(file_bytes, mime_type, filename)
    uid = uuid.UUID(str(user_id))
    biz = db.query(Business).filter(Business.user_id == uid).first()
    if not biz:
        raise ValueError(f"Business not found for user_id={user_id}")

    collection = get_or_create_collection_session(db, user_id)

    doc_id = uuid.uuid4()
    ext = Path(filename or "upload").suffix.lower() or (
        ".pdf" if mime_type == "application/pdf" else ".png" if mime_type == "image/png" else ".jpg"
    )
    rel_dir = Path(settings.MEDIA_DIR) / str(uid) / "uploads"
    rel_dir.mkdir(parents=True, exist_ok=True)
    file_path = rel_dir / f"{doc_id}{ext}"
    file_path.write_bytes(file_bytes)
    media_url = f"/media/{uid}/uploads/{doc_id}{ext}"

    doc = UploadedDocument(
        document_id=doc_id,
        user_id=uid,
        collection_id=collection.collection_id,
        original_filename=filename or f"{doc_id}{ext}",
        mime_type=mime_type,
        file_size_bytes=len(file_bytes),
        storage_path=str(file_path),
        media_url=media_url,
        processing_status="uploaded",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    extracted, err = classify_and_extract_document(
        file_bytes=file_bytes,
        filename=doc.original_filename,
        mime_type=mime_type,
        caption=caption,
        session_id=str(collection.collection_id),
    )

    auto_updated_profile_fields: list[str] = []
    if extracted is not None:
        upload_ts = datetime.now(timezone.utc)
        extracted_dict = extracted.model_dump(mode="json")
        normalized_txns: list[dict[str, Any]] = []
        for tx in extracted_dict.get("transactions") or []:
            amt_norm, amt_flag = normalize_amount(tx.get("amount"))
            dt_norm, dt_flag = normalize_date(tx.get("date"), upload_ts)
            cp_norm, cp_flag = normalize_counterparty(tx.get("counterparty_name"), user_id, db=db)
            normalized_txns.append(
                {
                    **tx,
                    "normalized_amount": amt_norm,
                    "normalized_date": dt_norm.isoformat() if dt_norm else None,
                    "normalized_counterparty": cp_norm,
                    "normalization_flags": [f for f in (amt_flag, dt_flag, cp_flag) if f],
                    "source_document_id": str(doc.document_id),
                    "media_url": media_url,
                }
            )
        extracted_dict["transactions"] = normalized_txns
        doc.document_category = extracted.document_category
        doc.classification_confidence = extracted.confidence
        doc.extracted_data_json = extracted_dict
        doc.processing_status = "extracted"
        auto_updated_profile_fields = apply_profile_hints_to_business(
            db, biz, extracted.extracted_profile_hints
        )
    else:
        doc.processing_status = "failed"
        doc.error_message = err

    doc.updated_at = datetime.now(timezone.utc)
    db.add(doc)
    db.commit()
    db.refresh(doc)

    collection = recompute_checklist(db, collection)
    return {
        "status": doc.processing_status,
        "deferred_processing": True,
        "document": serialize_document(doc),
        "auto_updated_profile_fields": auto_updated_profile_fields,
        "collection": serialize_collection(db, collection),
    }


def _category_to_source_type(doc_category: Optional[str]) -> str:
    mapping = {
        "bank_statement": "bank_statement",
        "sales_invoice": "sales_invoice",
        "purchase_invoice": "purchase_invoice",
        "receipt": "receipt",
        "handwritten_ledger": "handwritten_ledger",
        "other_supporting": "other_supporting",
    }
    return mapping.get(doc_category or "", "other_supporting")


def complete_collection_and_process(db: Session, *, user_id: str) -> dict[str, Any]:
    """
    Explicit collection-completion gate:
    - Uses row-level lock (SELECT ... FOR UPDATE) to prevent concurrent duplicate workflows.
    - Verifies required checklist conditions are met.
    - Invokes unified LangGraph Orchestrator (Workflow 1: collection_processing).
    """
    uid = uuid.UUID(str(user_id))
    collection = (
        db.query(CollectionSession)
        .filter(CollectionSession.user_id == uid)
        .order_by(CollectionSession.created_at.desc())
        .with_for_update()
        .first()
    )
    if not collection:
        collection = get_or_create_collection_session(db, user_id)

    if collection.status == "processing":
        return {
            "status": "already_processing",
            "collection_id": str(collection.collection_id),
            "workflow_id": str(collection.workflow_id) if collection.workflow_id else None,
            "message": "Collection processing is already in progress.",
        }
    if collection.status == "completed":
        return {
            "status": "already_completed",
            "collection_id": str(collection.collection_id),
            "workflow_id": str(collection.workflow_id) if collection.workflow_id else None,
            "message": "Collection has already been processed.",
        }
    if collection.status == "awaiting_clarification":
        return {
            "status": "awaiting_clarification",
            "collection_id": str(collection.collection_id),
            "workflow_id": str(collection.workflow_id) if collection.workflow_id else None,
            "message": "Collection processing is awaiting owner clarification.",
        }

    collection = recompute_checklist(db, collection)
    if collection.missing_fields_json:
        return {
            "status": "collecting",
            "collection_id": str(collection.collection_id),
            "missing_fields": collection.missing_fields_json,
            "completion_pct": collection.completion_pct,
            "message": "Required collection fields are still missing.",
        }

    workflow_id = str(uuid.uuid4())
    collection.status = "processing"
    collection.workflow_id = uuid.UUID(workflow_id)
    collection.processing_error = None
    db.add(collection)
    db.commit()

    try:
        docs = (
            db.query(UploadedDocument)
            .filter(
                UploadedDocument.user_id == uid,
                UploadedDocument.processing_status == "extracted",
            )
            .order_by(UploadedDocument.created_at.asc())
            .all()
        )
        batch_items: list[dict[str, Any]] = []
        doc_item_counts: list[tuple[UploadedDocument, int]] = []
        for doc in docs:
            extracted = doc.extracted_data_json or {}
            txns = extracted.get("transactions") or []
            if not txns:
                txns = [
                    {
                        "category": "revenue",
                        "description": extracted.get("summary") or doc.original_filename,
                    }
                ]
            source_type = _category_to_source_type(doc.document_category)
            for tx in txns:
                batch_items.append(
                    {
                        "source_type": source_type,
                        "media_url": doc.media_url,
                        "pre_extracted": {
                            **tx,
                            "confidence": doc.classification_confidence or "medium",
                        },
                    }
                )
            doc_item_counts.append((doc, len(txns)))

        wf_out = run_langgraph_workflow(
            workflow_id=workflow_id,
            workflow_type="collection_processing",
            user_id=user_id,
            batch_items=batch_items,
        )
        res = wf_out.get("result") or {}
        created_node_ids = list(res.get("created_node_ids") or [])

        idx = 0
        for doc, cnt in doc_item_counts:
            doc.evidence_node_ids_json = created_node_ids[idx : idx + cnt]
            idx += cnt
            doc.processing_status = "committed_to_bteg"
            doc.updated_at = datetime.now(timezone.utc)
            db.add(doc)
        db.commit()

        is_paused = wf_out["status"] == "clarification_required"
        final_status = "awaiting_clarification" if is_paused else "completed"
        collection.status = final_status
        if final_status == "completed":
            collection.completed_at = datetime.now(timezone.utc)
        collection.updated_at = datetime.now(timezone.utc)
        db.add(collection)
        db.commit()

        return {
            "status": final_status,
            "collection_id": str(collection.collection_id),
            "workflow_id": workflow_id,
            "created_node_ids": created_node_ids,
            "clarification": wf_out.get("clarification"),
            "receivables_flagged": list(res.get("receivables_result") or []),
            "agents_executed": list(res.get("completed_nodes") or []),
        }
    except Exception as exc:
        collection.status = "failed"
        collection.processing_error = f"{type(exc).__name__}: {exc}"[:1000]
        collection.updated_at = datetime.now(timezone.utc)
        db.add(collection)
        db.commit()
        raise
