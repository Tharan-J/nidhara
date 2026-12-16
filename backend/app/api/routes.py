import base64
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from langgraph.types import Command
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.agents.graph import build_orchestrator_graph
from app.agents.intake import handle_conversational_turn
from app.agents.lsp import run_lsp_sequence
from app.agents.orchestrator import run_langgraph_workflow
from app.agents.receivables_monitor import scan_and_flag_receivables
from app.core.config import settings
from app.core.llm import call_llm
from app.core.observability import record_workflow_end, record_workflow_start
from app.core.sarvam import sarvam_client
from app.db.models import (
    AgentTrace,
    Business,
    Clarification,
    CollectionSession,
    ConversationSession,
    ConversationTurn,
    Dossier,
    LLMCallLog,
    Receivable,
    Scheme,
)
from app.db.session import get_db
from app.services.business_intelligence import (
    InvalidBIQueryError,
    compute_business_intelligence,
)
from app.services.collection import (
    CorruptedOrEmptyFileError,
    UnsupportedFileFormatError,
    complete_collection_and_process,
    get_or_create_collection_session,
    process_uploaded_document,
    recompute_checklist,
    serialize_business,
    serialize_collection,
    serialize_document,
)
from app.services.dossier import assemble_dossier, serialize_dossier_metadata
from app.services.graph_store import load_graph_view

router = APIRouter()


# ── Request / Response Models ─────────────────────────────────────────────────

class BusinessCreate(BaseModel):
    user_id: Optional[str] = None
    name: str
    owner_name: Optional[str] = None
    owner_gender: Optional[str] = None
    preferred_language: Optional[str] = "en"
    phone: Optional[str] = None
    address: Optional[str] = None
    category: Optional[str] = "General"
    constitution: Optional[str] = "Proprietorship"
    date_of_establishment: Optional[date] = None
    pan_number: Optional[str] = None
    udyam_number: Optional[str] = None
    annual_turnover_inr: Optional[float] = None
    sector: str


class BusinessUpdate(BaseModel):
    name: Optional[str] = None
    owner_name: Optional[str] = None
    owner_gender: Optional[str] = None
    preferred_language: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    category: Optional[str] = None
    constitution: Optional[str] = None
    date_of_establishment: Optional[date] = None
    pan_number: Optional[str] = None
    udyam_number: Optional[str] = None
    annual_turnover_inr: Optional[float] = None
    sector: Optional[str] = None


class TextIngestRequest(BaseModel):
    user_id: str
    text: str
    source_type: str = "manual_text"  # or "bank_integration"
    session_id: Optional[str] = None
    stated_purpose: Optional[str] = None
    requested_amount: Optional[float] = None


class ClarificationAnswerRequest(BaseModel):
    owner_response: str
    corrected_amount: Optional[float] = None
    supporting_photo_provided: bool = False


class LSPQueryRequest(BaseModel):
    user_id: str
    stated_purpose: str
    requested_amount: Optional[float] = None
    session_id: Optional[str] = None


class ConversationMessageRequest(BaseModel):
    user_id: str
    text: str
    conversation_id: Optional[str] = None
    language_code: str = "en"
    idempotency_key: Optional[str] = None
    want_tts: bool = False


# ── Helpers ───────────────────────────────────────────────────────────────────

def _invoke_pipeline(
    user_id: str,
    raw_input: dict[str, Any],
    session_id: Optional[str] = None,
) -> dict[str, Any]:
    sid = session_id or str(uuid.uuid4())
    graph = build_orchestrator_graph(with_checkpointer=True)
    config = {"configurable": {"thread_id": sid}}
    initial_state = {
        "session_id": sid,
        "user_id": user_id,
        "raw_input": raw_input,
        "pending_clarifications": [],
        "purpose_classification": None,
        "prudence_decision": None,
        "prudence_details": None,
        "eligibility_result": None,
        "dossier_draft": None,
        "intake_response": None,
        "last_created_node_id": None,
        "agent_trace": [],
    }
    record_workflow_start(
        workflow_id=sid,
        business_id=user_id,
        workflow_type="msme_credit_readiness",
        current_stage="intake",
    )
    try:
        result = graph.invoke(initial_state, config=config)
    except Exception as exc:
        record_workflow_end(
            workflow_id=sid,
            status="FAILED",
            error_message=f"{type(exc).__name__}: {exc}",
        )
        raise

    interrupts = result.get("__interrupt__")
    if interrupts:
        record_workflow_end(
            workflow_id=sid,
            status="AWAITING_REVIEW",
            current_stage="readiness_coach",
            active_agent="readiness_coach",
        )
        payload = interrupts[0].value if hasattr(interrupts[0], "value") else interrupts[0]
        return {
            "session_id": sid,
            "status": "clarification_required",
            "transcript": raw_input.get("transcript"),
            "clarification": payload,
            "last_created_node_id": result.get("last_created_node_id"),
        }
    record_workflow_end(
        workflow_id=sid,
        status="COMPLETED",
        current_stage="lsp",
        active_agent=None,
    )
    return {
        "session_id": sid,
        "status": "completed",
        "transcript": raw_input.get("transcript"),
        "last_created_node_id": result.get("last_created_node_id"),
        "purpose_classification": result.get("purpose_classification"),
        "prudence_decision": result.get("prudence_decision"),
        "eligibility_result": result.get("eligibility_result"),
    }


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/business")
def create_business(payload: BusinessCreate, db: Session = Depends(get_db)):
    try:
        uid = uuid.UUID(payload.user_id) if payload.user_id else uuid.uuid4()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid user_id UUID")
    existing = db.query(Business).filter(Business.user_id == uid).first()
    if existing:
        raise HTTPException(status_code=409, detail="Business already exists for user_id")

    biz = Business(
        user_id=uid,
        name=payload.name,
        owner_name=payload.owner_name,
        owner_gender=payload.owner_gender,
        preferred_language=payload.preferred_language or "en",
        phone=payload.phone,
        address=payload.address,
        category=payload.category,
        constitution=payload.constitution,
        date_of_establishment=payload.date_of_establishment,
        pan_number=payload.pan_number,
        udyam_number=payload.udyam_number,
        annual_turnover_inr=payload.annual_turnover_inr,
        sector=payload.sector,
    )
    db.add(biz)
    db.commit()
    db.refresh(biz)
    get_or_create_collection_session(db, str(biz.user_id))
    return serialize_business(biz)


@router.get("/business/{user_id}")
def get_business(user_id: str, db: Session = Depends(get_db)):
    try:
        uid = uuid.UUID(user_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid user_id UUID")
    biz = db.query(Business).filter(Business.user_id == uid).first()
    if not biz:
        raise HTTPException(status_code=404, detail="Business not found")
    return serialize_business(biz)


@router.patch("/business/{user_id}")
def update_business(user_id: str, payload: BusinessUpdate, db: Session = Depends(get_db)):
    try:
        uid = uuid.UUID(user_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid user_id UUID")
    biz = db.query(Business).filter(Business.user_id == uid).first()
    if not biz:
        raise HTTPException(status_code=404, detail="Business not found")

    updates = payload.model_dump(exclude_unset=True)
    for field, val in updates.items():
        setattr(biz, field, val)
    biz.updated_at = datetime.now(timezone.utc)
    db.add(biz)
    db.commit()
    db.refresh(biz)

    collection = recompute_checklist(db, get_or_create_collection_session(db, user_id))
    return {
        **serialize_business(biz),
        "collection": serialize_collection(db, collection),
    }


@router.get("/checklist/{user_id}")
@router.get("/collection/{user_id}")
def get_collection_checklist(user_id: str, db: Session = Depends(get_db)):
    try:
        uid = uuid.UUID(user_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid user_id UUID")
    biz = db.query(Business).filter(Business.user_id == uid).first()
    if not biz:
        raise HTTPException(status_code=404, detail="Business not found")
    collection = recompute_checklist(db, get_or_create_collection_session(db, user_id))
    return serialize_collection(db, collection)


@router.patch("/checklist/{user_id}")
def update_collection_checklist(
    user_id: str, payload: BusinessUpdate, db: Session = Depends(get_db)
):
    return update_business(user_id=user_id, payload=payload, db=db)


@router.post("/documents/upload")
async def upload_document(
    user_id: str = Form(...),
    file: UploadFile = File(...),
    caption: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    try:
        uuid.UUID(user_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid user_id UUID")

    file_bytes = await file.read()
    try:
        return process_uploaded_document(
            db,
            user_id=user_id,
            file_bytes=file_bytes,
            filename=file.filename or "upload",
            content_type=file.content_type,
            caption=caption,
        )
    except CorruptedOrEmptyFileError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except UnsupportedFileFormatError as exc:
        raise HTTPException(status_code=415, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/documents/{user_id}")
def list_documents(user_id: str, db: Session = Depends(get_db)):
    try:
        uid = uuid.UUID(user_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid user_id UUID")
    from app.db.models import UploadedDocument

    docs = (
        db.query(UploadedDocument)
        .filter(UploadedDocument.user_id == uid)
        .order_by(UploadedDocument.created_at.desc())
        .all()
    )
    return {"user_id": user_id, "documents": [serialize_document(d) for d in docs]}


@router.post("/collection/{user_id}/complete")
@router.post("/collection/{user_id}/process")
def complete_collection(user_id: str, db: Session = Depends(get_db)):
    try:
        uid = uuid.UUID(user_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid user_id UUID")
    biz = db.query(Business).filter(Business.user_id == uid).first()
    if not biz:
        raise HTTPException(status_code=404, detail="Business not found")
    return complete_collection_and_process(db, user_id=user_id)


@router.post("/conversations/message")
def post_conversation_message(payload: ConversationMessageRequest, db: Session = Depends(get_db)):
    return handle_conversational_turn(
        db,
        user_id=payload.user_id,
        user_text=payload.text,
        conversation_id=payload.conversation_id,
        language_code=payload.language_code,
        source_type="manual_text",
        idempotency_key=payload.idempotency_key,
        want_tts=payload.want_tts,
    )


@router.post("/conversations/{conversation_id}/message")
def post_conversation_message_by_id(
    conversation_id: str,
    payload: ConversationMessageRequest,
    db: Session = Depends(get_db),
):
    return handle_conversational_turn(
        db,
        user_id=payload.user_id,
        user_text=payload.text,
        conversation_id=conversation_id,
        language_code=payload.language_code,
        source_type="manual_text",
        idempotency_key=payload.idempotency_key,
        want_tts=payload.want_tts,
    )


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: str, db: Session = Depends(get_db)):
    try:
        cid = uuid.UUID(conversation_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid conversation_id UUID")
    sess = db.query(ConversationSession).filter(ConversationSession.conversation_id == cid).first()
    if not sess:
        raise HTTPException(status_code=404, detail="Conversation not found")
    turns = (
        db.query(ConversationTurn)
        .filter(ConversationTurn.conversation_id == cid)
        .order_by(ConversationTurn.turn_index.asc())
        .all()
    )
    return {
        "conversation_id": str(sess.conversation_id),
        "user_id": str(sess.user_id),
        "status": sess.status,
        "current_intent": sess.current_intent,
        "collected_context": sess.collected_context_json,
        "missing_fields": sess.missing_fields_json,
        "pending_questions": sess.pending_questions_json,
        "clarification_count": sess.clarification_count,
        "turns": [
            {
                "turn_id": str(t.turn_id),
                "turn_index": t.turn_index,
                "role": t.role,
                "content": t.content,
                "language_code": t.language_code,
                "intent": t.intent,
                "workflow_id": str(t.workflow_id) if t.workflow_id else None,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t in turns
        ],
    }


@router.post("/ingest/voice")
async def ingest_voice(
    user_id: str = Form(...),
    file: UploadFile = File(...),
    language_code: str = Form("unknown"),
    session_id: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    audio_bytes = await file.read()
    stt = sarvam_client.transcribe_audio(
        audio_bytes, filename=file.filename or "voice.wav", language_code=language_code
    )
    if not stt["ok"]:
        return {
            "status": "low_confidence_stt",
            "message": stt["message"],
            "transcript": stt["transcript"],
            "confidence": stt["confidence"],
        }

    res = handle_conversational_turn(
        db,
        user_id=user_id,
        user_text=stt["transcript"],
        conversation_id=session_id,
        language_code=stt["language_code"] or language_code,
        source_type="voice_note",
        want_tts=True,
    )
    res["agent_reply_text"] = res.get("assistant_reply")
    res["agent_reply_audio_base64"] = res.get("tts_audio_b64")
    res["session_id"] = res.get("conversation_id")
    return res


@router.post("/ingest/photo")
async def ingest_photo(
    user_id: str = Form(...),
    file: UploadFile = File(...),
    source_type: str = Form("invoice_photo"),
    caption: Optional[str] = Form(None),
    session_id: Optional[str] = Form(None),
    defer_processing: bool = Form(True),
    db: Session = Depends(get_db),
):
    file_bytes = await file.read()
    if defer_processing:
        try:
            return process_uploaded_document(
                db,
                user_id=user_id,
                file_bytes=file_bytes,
                filename=file.filename or "upload.jpg",
                content_type=file.content_type,
                caption=caption,
            )
        except CorruptedOrEmptyFileError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except UnsupportedFileFormatError as exc:
            raise HTTPException(status_code=415, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    ext = Path(file.filename or "upload.jpg").suffix or ".jpg"
    rel_dir = Path(settings.MEDIA_DIR) / user_id / "uploads"
    rel_dir.mkdir(parents=True, exist_ok=True)
    fname = f"{uuid.uuid4()}{ext}"
    file_path = rel_dir / fname
    file_path.write_bytes(file_bytes)

    media_url = f"/media/{user_id}/uploads/{fname}"
    img_b64 = base64.b64encode(file_bytes).decode("ascii")

    raw_input = {
        "source_type": source_type,
        "image_b64": img_b64,
        "mime_type": file.content_type or "image/jpeg",
        "text": caption or "",
        "media_url": media_url,
    }
    return _invoke_pipeline(user_id=user_id, raw_input=raw_input, session_id=session_id)


@router.post("/ingest/text")
def ingest_text(payload: TextIngestRequest, db: Session = Depends(get_db)):
    res = handle_conversational_turn(
        db,
        user_id=payload.user_id,
        user_text=payload.text,
        conversation_id=payload.session_id,
        source_type=payload.source_type,
    )
    res["agent_reply_text"] = res.get("assistant_reply")
    res["session_id"] = res.get("conversation_id")
    return res


@router.get("/clarifications/pending/{user_id}")
def list_pending_clarifications(user_id: str, db: Session = Depends(get_db)):
    uid = uuid.UUID(user_id)
    rows = (
        db.query(Clarification)
        .filter(Clarification.user_id == uid, Clarification.owner_response.is_(None))
        .order_by(Clarification.timestamp_asked.desc())
        .all()
    )
    return [
        {
            "exchange_id": str(r.exchange_id),
            "session_id": str(r.session_id) if r.session_id else None,
            "raised_by": r.raised_by,
            "question": r.question,
            "related_node_id": r.related_node_id,
            "timestamp_asked": r.timestamp_asked.isoformat() if r.timestamp_asked else None,
        }
        for r in rows
    ]


@router.post("/clarifications/{exchange_id}/answer")
def answer_clarification(
    exchange_id: str,
    payload: ClarificationAnswerRequest,
    db: Session = Depends(get_db),
):
    eid = uuid.UUID(exchange_id)
    row = db.query(Clarification).filter(Clarification.exchange_id == eid).first()
    if not row:
        raise HTTPException(status_code=404, detail="Clarification exchange not found")

    sid = str(row.session_id)
    resume_payload = {
        "exchange_id": exchange_id,
        "related_node_id": row.related_node_id,
        "owner_response": payload.owner_response,
        "corrected_amount": payload.corrected_amount,
        "supporting_photo_provided": payload.supporting_photo_provided,
    }
    wf_out = run_langgraph_workflow(
        workflow_id=sid,
        workflow_type="clarification_resume",
        user_id=str(row.user_id) if row.user_id else "",
        resume_payload=resume_payload,
    )
    res = wf_out.get("result") or {}

    # Sync CollectionSession status if this workflow belongs to a collection
    coll = db.query(CollectionSession).filter(CollectionSession.workflow_id == uuid.UUID(sid)).first()
    if coll:
        if wf_out["status"] == "clarification_required":
            coll.status = "awaiting_clarification"
        else:
            coll.status = "completed"
            coll.completed_at = datetime.now(timezone.utc)
        db.add(coll)
        db.commit()

    db.refresh(row)
    if wf_out["status"] == "clarification_required":
        return {
            "exchange_id": exchange_id,
            "session_id": sid,
            "resolution": row.resolution,
            "status": "clarification_required",
            "clarification": wf_out.get("clarification"),
        }
    return {
        "exchange_id": exchange_id,
        "session_id": sid,
        "resolution": row.resolution,
        "status": "resumed_and_completed",
        "prudence_decision": res.get("prudence_decision"),
    }


def _run_bi_validated(
    user_id: str,
    db: Session,
    *,
    query: Optional[str] = None,
    period: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    tier: Optional[str] = None,
) -> dict[str, Any]:
    try:
        uid = uuid.UUID(user_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid user_id UUID")
    biz = db.query(Business).filter(Business.user_id == uid).first()
    if not biz:
        raise HTTPException(status_code=404, detail="Business not found")
    try:
        return compute_business_intelligence(
            user_id=user_id,
            db=db,
            query=query,
            period=period,
            start_date=start_date,
            end_date=end_date,
            tier=tier,
        )
    except InvalidBIQueryError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/bi/{user_id}")
def business_intelligence_summary(
    user_id: str,
    query: Optional[str] = None,
    period: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    tier: Optional[str] = None,
    db: Session = Depends(get_db),
):
    return _run_bi_validated(
        user_id, db, query=query, period=period, start_date=start_date, end_date=end_date, tier=tier
    )


@router.get("/bi/{user_id}/revenue")
def business_intelligence_revenue(
    user_id: str,
    period: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    tier: Optional[str] = None,
    db: Session = Depends(get_db),
):
    bi = _run_bi_validated(
        user_id, db, period=period, start_date=start_date, end_date=end_date, tier=tier
    )
    return {
        "user_id": user_id,
        "currency": bi["currency"],
        "period": bi["period"],
        "tier_filter": bi["tier_filter"],
        "supporting_transactions_count": bi["supporting_transactions_count"],
        "provenance_breakdown": bi["provenance_breakdown"],
        "missing_data_warnings": bi["missing_data_warnings"],
        "revenue": bi["revenue_intelligence"],
        "chart": bi["charts"]["revenue_over_time"],
    }


@router.get("/bi/{user_id}/expenses")
def business_intelligence_expenses(
    user_id: str,
    period: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    tier: Optional[str] = None,
    db: Session = Depends(get_db),
):
    bi = _run_bi_validated(
        user_id, db, period=period, start_date=start_date, end_date=end_date, tier=tier
    )
    return {
        "user_id": user_id,
        "currency": bi["currency"],
        "period": bi["period"],
        "tier_filter": bi["tier_filter"],
        "supporting_transactions_count": bi["supporting_transactions_count"],
        "provenance_breakdown": bi["provenance_breakdown"],
        "missing_data_warnings": bi["missing_data_warnings"],
        "expenses": bi["expense_intelligence"],
        "charts": {
            "expenses_over_time": bi["charts"]["expenses_over_time"],
            "expense_by_category": bi["charts"]["expense_by_category"],
        },
    }


@router.get("/bi/{user_id}/profit")
def business_intelligence_profit(
    user_id: str,
    period: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    tier: Optional[str] = None,
    db: Session = Depends(get_db),
):
    bi = _run_bi_validated(
        user_id, db, period=period, start_date=start_date, end_date=end_date, tier=tier
    )
    return {
        "user_id": user_id,
        "currency": bi["currency"],
        "period": bi["period"],
        "tier_filter": bi["tier_filter"],
        "provenance_breakdown": bi["provenance_breakdown"],
        "missing_data_warnings": bi["missing_data_warnings"],
        "conflicting_records": bi["conflicting_records"],
        "profit_and_cash_flow": bi["totals"],
        "month_over_month_comparison": bi["month_over_month_comparison"],
        "chart": bi["charts"]["profit_trend"],
    }


@router.get("/bi/{user_id}/receivables")
def business_intelligence_receivables(
    user_id: str,
    db: Session = Depends(get_db),
):
    bi = _run_bi_validated(user_id, db)
    return {
        "user_id": user_id,
        "currency": bi["currency"],
        "receivables": bi["receivables_intelligence"],
        "overdue_customers": bi["overdue_customers"],
        "chart": bi["charts"]["customer_receivables"],
    }


@router.get("/bi/{user_id}/charts")
def business_intelligence_charts(
    user_id: str,
    period: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    tier: Optional[str] = None,
    db: Session = Depends(get_db),
):
    bi = _run_bi_validated(
        user_id, db, period=period, start_date=start_date, end_date=end_date, tier=tier
    )
    return {
        "user_id": user_id,
        "currency": bi["currency"],
        "period": bi["period"],
        "charts": bi["charts"],
    }


@router.get("/insight/weekly/{user_id}")
def weekly_insight(user_id: str, db: Session = Depends(get_db)):
    graph_view = load_graph_view(user_id=user_id, db=db)
    nodes = graph_view.get_nodes()
    cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).date()

    rev = 0.0
    exp = 0.0
    rec = 0.0
    count = 0
    for n in nodes:
        amt = n.get("amount")
        if amt is None:
            continue
        d_str = n.get("date")
        if d_str:
            try:
                if date.fromisoformat(str(d_str)) < cutoff:
                    continue
            except ValueError:
                pass
        count += 1
        cat = n.get("category")
        if cat == "revenue":
            rev += float(amt)
        elif cat == "expense":
            exp += float(amt)
        elif cat == "receivable":
            rec += float(amt)

    summary_text, ok = call_llm(
        agent_name="weekly_insight",
        messages=[
            {
                "role": "system",
                "content": "Give a warm, plain-language 2-sentence weekly financial summary for an Indian MSME owner.",
            },
            {
                "role": "user",
                "content": f"Last 7 days: {count} entries, Revenue=₹{rev:,.0f}, Expenses=₹{exp:,.0f}, Receivables=₹{rec:,.0f}.",
            },
        ],
    )
    if not ok or not summary_text:
        summary_text = (
            f"Over the past 7 days, you recorded {count} entries totaling ₹{rev:,.0f} in revenue, "
            f"₹{exp:,.0f} in expenses, and ₹{rec:,.0f} in receivables."
        )

    return {
        "user_id": user_id,
        "entries_count": count,
        "revenue_inr": rev,
        "expense_inr": exp,
        "receivables_inr": rec,
        "insight": summary_text,
    }


@router.get("/receivables/{user_id}")
def list_receivables(user_id: str, db: Session = Depends(get_db)):
    # Run scan first so freshly ingested overdue receivables appear immediately
    scan_and_flag_receivables(user_id=user_id, db=db)
    uid = uuid.UUID(user_id)
    rows = db.query(Receivable).filter(Receivable.user_id == uid).all()
    return [
        {
            "receivable_id": str(r.receivable_id),
            "node_id": r.node_id,
            "amount": float(r.amount or 0),
            "counterparty": r.counterparty,
            "direction_class": r.direction_class,
            "due_date": r.due_date.isoformat() if r.due_date else None,
            "status": r.status,
            "samadhaan_prefill_json": r.samadhaan_prefill_json,
        }
        for r in rows
    ]


@router.post("/receivables/{receivable_id}/send-reminder")
def send_receivable_reminder(receivable_id: str, db: Session = Depends(get_db)):
    rid = uuid.UUID(receivable_id)
    row = db.query(Receivable).filter(Receivable.receivable_id == rid).first()
    if not row:
        raise HTTPException(status_code=404, detail="Receivable not found")
    row.status = "reminder_sent"
    db.commit()
    return {
        "receivable_id": receivable_id,
        "status": row.status,
        "reminder_draft": (row.samadhaan_prefill_json or {}).get("reminder_draft"),
    }


@router.post("/receivables/{receivable_id}/file-samadhaan")
def file_samadhaan(receivable_id: str, db: Session = Depends(get_db)):
    rid = uuid.UUID(receivable_id)
    row = db.query(Receivable).filter(Receivable.receivable_id == rid).first()
    if not row:
        raise HTTPException(status_code=404, detail="Receivable not found")
    row.status = "samadhaan_filed"
    db.commit()
    return {
        "receivable_id": receivable_id,
        "status": row.status,
        "samadhaan_prefill": row.samadhaan_prefill_json,
    }


@router.post("/lsp/query")
def lsp_query(payload: LSPQueryRequest, db: Session = Depends(get_db)):
    sid = payload.session_id or str(uuid.uuid4())
    wf_out = run_langgraph_workflow(
        workflow_id=sid,
        workflow_type="loan_assessment",
        user_id=payload.user_id,
        raw_input={
            "stated_purpose": payload.stated_purpose,
            "requested_amount": payload.requested_amount,
        },
        explicit_dossier_request=False,
    )
    res = wf_out.get("result") or {}
    return {
        "session_id": sid,
        "workflow_id": sid,
        "purpose_classification": res.get("purpose_classification"),
        "prudence_decision": res.get("prudence_decision"),
        "prudence_details": res.get("prudence_details"),
        "eligibility_results": (res.get("eligibility_result") or {}).get("schemes") if res.get("eligibility_result") else None,
        "dossier_draft": res.get("dossier_draft"),
    }


class DossierGenerateRequest(BaseModel):
    scheme_code: Optional[str] = None
    stated_purpose: str = "working capital or business growth support"
    requested_amount: Optional[float] = None
    session_id: Optional[str] = None
    workflow_id: Optional[str] = None
    force_new_version: bool = False


@router.post("/dossier/{user_id}/generate")
def generate_dossier(
    user_id: str,
    payload: DossierGenerateRequest,
    db: Session = Depends(get_db),
):
    try:
        uid = uuid.UUID(user_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid user_id UUID")
    biz = db.query(Business).filter(Business.user_id == uid).first()
    if not biz:
        raise HTTPException(status_code=404, detail="Business not found")
    dossier = assemble_dossier(
        user_id=user_id,
        scheme_code=payload.scheme_code,
        db=db,
        stated_purpose=payload.stated_purpose,
        requested_amount=payload.requested_amount,
        session_id=payload.session_id,
        workflow_id=payload.workflow_id,
        force_new_version=payload.force_new_version,
    )
    return dossier.model_dump(exclude_none=True)


@router.get("/dossiers/{user_id}")
def list_user_dossiers(user_id: str, db: Session = Depends(get_db)):
    try:
        uid = uuid.UUID(user_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid user_id UUID")
    rows = (
        db.query(Dossier)
        .filter(Dossier.user_id == uid)
        .order_by(Dossier.version.desc(), Dossier.created_at.desc())
        .all()
    )
    return {"user_id": user_id, "dossiers": [serialize_dossier_metadata(r) for r in rows]}


@router.get("/dossiers/{user_id}/{dossier_id}/status")
def get_user_dossier_status(
    user_id: str, dossier_id: str, db: Session = Depends(get_db)
):
    try:
        uid = uuid.UUID(user_id)
        did = uuid.UUID(dossier_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid UUID")
    row = db.query(Dossier).filter(Dossier.dossier_id == did, Dossier.user_id == uid).first()
    if not row:
        raise HTTPException(status_code=404, detail="Dossier not found for user")
    return serialize_dossier_metadata(row, include_payload=True)


@router.get("/dossiers/{user_id}/{dossier_id}/download")
def download_user_dossier_pdf(
    user_id: str, dossier_id: str, db: Session = Depends(get_db)
):
    try:
        uid = uuid.UUID(user_id)
        did = uuid.UUID(dossier_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid UUID")
    row = db.query(Dossier).filter(Dossier.dossier_id == did, Dossier.user_id == uid).first()
    if not row:
        raise HTTPException(status_code=404, detail="Dossier not found for user")
    if not row.pdf_storage_path or not Path(row.pdf_storage_path).exists():
        raise HTTPException(status_code=404, detail="Dossier PDF not available")
    return FileResponse(
        path=row.pdf_storage_path,
        media_type="application/pdf",
        filename=f"nidhara_dossier_v{row.version or 1}.pdf",
    )


@router.get("/dossier/{user_id}/{scheme_code}")
def get_dossier(
    user_id: str,
    scheme_code: str,
    stated_purpose: str = "working capital or business growth",
    requested_amount: Optional[float] = None,
    session_id: Optional[str] = None,
    db: Session = Depends(get_db),
):
    dossier = assemble_dossier(
        user_id=user_id,
        scheme_code=scheme_code,
        db=db,
        stated_purpose=stated_purpose,
        requested_amount=requested_amount,
        session_id=session_id,
    )
    return dossier.model_dump(exclude_none=True)


@router.get("/schemes")
def list_schemes(db: Session = Depends(get_db)):
    rows = db.query(Scheme).all()
    return [
        {
            "scheme_code": s.scheme_code,
            "scheme_name": s.scheme_name,
            "scheme_type": s.scheme_type,
            "credit_facility_max_inr": float(s.credit_facility_max_inr) if s.credit_facility_max_inr else None,
            "subsidy_rate_pct": float(s.subsidy_rate_pct) if s.subsidy_rate_pct else None,
            "collateral_rule": s.collateral_rule,
            "eligibility_rules_json": s.eligibility_rules_json,
        }
        for s in rows
    ]


# ── Admin / Observability Endpoints ───────────────────────────────────────────

@router.get("/admin/sessions/{session_id}/trace")
def admin_session_trace(session_id: str, db: Session = Depends(get_db)):
    sid = uuid.UUID(session_id)
    rows = (
        db.query(AgentTrace)
        .filter(AgentTrace.session_id == sid)
        .order_by(AgentTrace.node_entered_at.asc())
        .all()
    )
    return [
        {
            "event_id": str(r.event_id),
            "agent_name": r.agent_name,
            "node_entered_at": r.node_entered_at.isoformat() if r.node_entered_at else None,
            "node_exited_at": r.node_exited_at.isoformat() if r.node_exited_at else None,
            "input_summary": r.input_summary,
            "output_summary": r.output_summary,
            "decision_taken": r.decision_taken,
            "next_node": r.next_node,
        }
        for r in rows
    ]


@router.get("/admin/sessions/{session_id}/cost")
def admin_session_cost(session_id: str, db: Session = Depends(get_db)):
    sid = uuid.UUID(session_id)
    rows = db.query(LLMCallLog).filter(LLMCallLog.session_id == sid).all()
    total_cost = sum(float(r.cost_usd or 0) for r in rows)
    total_tokens = sum(int(r.total_tokens or 0) for r in rows)
    return {
        "session_id": session_id,
        "call_count": len(rows),
        "total_tokens": total_tokens,
        "total_cost_usd": round(total_cost, 6),
        "calls": [
            {
                "call_id": str(r.call_id),
                "agent_name": r.agent_name,
                "model": r.model,
                "prompt_tokens": r.prompt_tokens,
                "completion_tokens": r.completion_tokens,
                "total_tokens": r.total_tokens,
                "cost_usd": float(r.cost_usd or 0),
                "latency_ms": r.latency_ms,
            }
            for r in rows
        ],
    }


@router.get("/admin/sessions/{session_id}/clarifications")
def admin_session_clarifications(session_id: str, db: Session = Depends(get_db)):
    sid = uuid.UUID(session_id)
    rows = (
        db.query(Clarification)
        .filter(Clarification.session_id == sid)
        .order_by(Clarification.timestamp_asked.asc())
        .all()
    )
    return [
        {
            "exchange_id": str(r.exchange_id),
            "raised_by": r.raised_by,
            "question": r.question,
            "related_node_id": r.related_node_id,
            "owner_response": r.owner_response,
            "resolution": r.resolution,
            "timestamp_asked": r.timestamp_asked.isoformat() if r.timestamp_asked else None,
            "timestamp_answered": r.timestamp_answered.isoformat() if r.timestamp_answered else None,
        }
        for r in rows
    ]


@router.get("/admin/sessions/{session_id}/evidence-graph")
def admin_session_evidence_graph(
    session_id: str, user_id: Optional[str] = None, db: Session = Depends(get_db)
):
    uid_str = user_id
    if not uid_str:
        clar = (
            db.query(Clarification)
            .filter(Clarification.session_id == uuid.UUID(session_id))
            .first()
        )
        if clar and clar.user_id:
            uid_str = str(clar.user_id)
    if not uid_str:
        raise HTTPException(
            status_code=400,
            detail="Provide ?user_id=... query parameter if session has no clarification rows.",
        )
    view = load_graph_view(user_id=uid_str, db=db)
    return {
        "session_id": session_id,
        "user_id": uid_str,
        "tier_breakdown": view.tier_breakdown(),
        "graph": view.to_node_link_data(),
    }


@router.get("/admin/global/cost-summary")
def admin_global_cost_summary(db: Session = Depends(get_db)):
    agg = db.query(
        func.count(LLMCallLog.call_id),
        func.coalesce(func.sum(LLMCallLog.total_tokens), 0),
        func.coalesce(func.sum(LLMCallLog.cost_usd), 0),
        func.coalesce(func.avg(LLMCallLog.latency_ms), 0),
    ).first()
    return {
        "total_llm_calls": int(agg[0] or 0),
        "total_tokens": int(agg[1] or 0),
        "total_cost_usd": round(float(agg[2] or 0), 6),
        "avg_latency_ms": round(float(agg[3] or 0), 1),
    }
