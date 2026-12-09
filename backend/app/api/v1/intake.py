"""FastAPI v1 endpoints for Nidhara Intake Agent (sole user-facing interaction gateway)."""

import base64
from email.parser import BytesParser
from email.policy import default as email_default_policy
import json
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.intake.runtime import IntakeAgentRuntime
from app.core.auth import RequestIdentity, authorize_business_access, get_request_identity, require_internal_or_admin
from app.core.config import get_settings
from app.core.exceptions import (
    BusinessScopeViolationError,
    DocumentExtractionError,
    DocumentStorageError,
    IntakeAgentError,
    OrchestratorHandoffError,
    VoiceProviderError,
)
from app.db.models import (
    IntakeConversationTurnRecord,
    IntakeDocumentRecord,
    IntakeSessionRecord,
)
from app.db.session import SessionLocal, get_db
from app.graph.client import Neo4jClient
from app.llm.usage_tracker import LLMUsageTracker
from app.orchestrator.intake_orchestrator import IntakeOrchestratorBridge
from app.services.intake.clarification_handler import IntakeClarificationHandler
from app.services.intake.document_service import IntakeDocumentService
from app.services.intake.event_handler import IntakeEventHandler
from app.services.intake.notification_service import IntakeNotificationService
from app.services.intake.profile_service import ProgressiveProfileService

router = APIRouter(prefix="/intake", tags=["intake"])


def _get_neo4j_client(request: Request) -> Neo4jClient | None:
    return getattr(request.app.state, "neo4j_client", None)


class StartIntakeSessionRequest(BaseModel):
    business_id: str = Field(..., min_length=1)
    preferred_language: str = Field(default="ta-IN")
    workflow_id: str | None = None


class IntakeTurnRequest(BaseModel):
    text: str | None = None
    audio_base64: str | None = None
    audio_mime_type: str = Field(default="audio/wav")
    language_hint: str | None = None
    return_audio: bool = False


class DocumentUploadRequest(BaseModel):
    filename: str = Field(..., min_length=1)
    mime_type: str = Field(..., min_length=1)
    content_base64: str = Field(..., min_length=1)
    document_category: str = Field(default="OTHER")
    upload_source: str = Field(default="INDEPENDENT_LIBRARY")
    guidance_request_id: str | None = None
    enqueue_job: bool = True


class CorrectFactRequest(BaseModel):
    new_value: Any
    reason: str = Field(default="Owner correction")
    affected_record_ids: list[str] = Field(default_factory=list)


class ClarificationResponseRequest(BaseModel):
    owner_response: str = Field(..., min_length=1)
    language_code: str = Field(default="ta-IN")
    transcript_text: str | None = None
    attachment_refs: list[str] = Field(default_factory=list)
    source_refs: list[str] = Field(default_factory=list)
    input_modality: str = Field(default="TEXT")


class SubmitIntakeSessionRequest(BaseModel):
    trigger_evidence_agent: bool = True


class NotificationPreferenceRequest(BaseModel):
    opted_in: bool
    preferred_channel: str = Field(default="IN_APP_VOICE")
    preferred_language: str = Field(default="ta-IN")


def _load_authorized_session(
    db: Session, session_id: str, identity: RequestIdentity
) -> IntakeSessionRecord:
    sess = db.scalar(
        select(IntakeSessionRecord).where(IntakeSessionRecord.session_id == session_id)
    )
    if sess is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Intake session '{session_id}' not found.",
        )
    authorize_business_access(sess.business_id, identity)
    return sess


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
def create_intake_session(
    payload: StartIntakeSessionRequest,
    db: Session = Depends(get_db),
    neo4j_client: Neo4jClient | None = Depends(_get_neo4j_client),
    identity: RequestIdentity = Depends(get_request_identity),
) -> dict[str, Any]:
    authorize_business_access(payload.business_id, identity)
    runtime = IntakeAgentRuntime(db, neo4j_client=neo4j_client)
    sess = runtime.start_session(
        business_id=payload.business_id,
        owner_subject_id=identity.subject_id,
        preferred_language=payload.preferred_language,
        workflow_id=payload.workflow_id,
    )
    return {
        "session_id": sess.session_id,
        "workflow_id": sess.workflow_id,
        "business_id": sess.business_id,
        "status": sess.status,
        "preferred_language": sess.preferred_language,
        "completeness": sess.completeness_json,
        "created_at": sess.created_at.isoformat(),
    }


@router.get("/sessions/{session_id}")
def get_intake_session(
    session_id: str,
    include_history: bool = Query(default=True),
    db: Session = Depends(get_db),
    identity: RequestIdentity = Depends(get_request_identity),
) -> dict[str, Any]:
    sess = _load_authorized_session(db, session_id, identity)
    profile_svc = ProgressiveProfileService(db)
    facts = profile_svc.get_current_facts(session_id=session_id, business_id=sess.business_id)
    completeness = profile_svc.get_completeness_summary(
        session_id=session_id, business_id=sess.business_id
    )
    turns: list[dict[str, Any]] = []
    if include_history:
        turn_rows = db.scalars(
            select(IntakeConversationTurnRecord)
            .where(IntakeConversationTurnRecord.session_id == session_id)
            .order_by(IntakeConversationTurnRecord.turn_index)
        ).all()
        turns = [
            {
                "turn_id": t.turn_id,
                "turn_index": t.turn_index,
                "speaker": t.speaker,
                "input_modality": t.input_modality,
                "text": t.original_text,
                "language_code": t.language_code,
                "created_at": t.created_at.isoformat(),
            }
            for t in turn_rows
        ]
    return {
        "session_id": sess.session_id,
        "workflow_id": sess.workflow_id,
        "business_id": sess.business_id,
        "status": sess.status,
        "preferred_language": sess.preferred_language,
        "completeness": completeness,
        "profile_facts": [
            {
                "fact_id": f.fact_id,
                "domain": f.domain,
                "field_path": f.field_path,
                "value": f.value_json,
                "availability_status": f.availability_status,
                "source_type": f.source_type,
                "owner_confirmation_status": f.owner_confirmation_status,
                "independent_verification_status": f.independent_verification_status,
            }
            for f in facts
        ],
        "turns": turns,
    }


@router.post("/sessions/{session_id}/turns")
def post_intake_turn(
    session_id: str,
    payload: IntakeTurnRequest,
    db: Session = Depends(get_db),
    neo4j_client: Neo4jClient | None = Depends(_get_neo4j_client),
    identity: RequestIdentity = Depends(get_request_identity),
) -> dict[str, Any]:
    sess = _load_authorized_session(db, session_id, identity)
    audio_bytes: bytes | None = None
    if payload.audio_base64:
        try:
            audio_bytes = base64.b64decode(payload.audio_base64)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid base64 audio payload: {exc}",
            ) from exc

    runtime = IntakeAgentRuntime(db, neo4j_client=neo4j_client)
    try:
        return runtime.process_turn(
            session_id=session_id,
            business_id=sess.business_id,
            responder_identity=identity.subject_id,
            text=payload.text,
            audio_bytes=audio_bytes,
            audio_mime_type=payload.audio_mime_type,
            language_hint=payload.language_hint,
            return_audio=payload.return_audio,
        )
    except (IntakeAgentError, VoiceProviderError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


async def _read_bounded_body(request: Request, max_bytes: int) -> bytes:
    """Stream request body in chunks while enforcing a hard memory/size cap."""
    buf = bytearray()
    async for chunk in request.stream():
        buf.extend(chunk)
        if len(buf) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"Upload exceeds maximum allowed size of {max_bytes} bytes.",
            )
    return bytes(buf)


def _parse_multipart_upload(content_type: str, raw_body: bytes) -> tuple[str, str, bytes, str, str, str | None, bool]:
    """Parse multipart/form-data without requiring python-multipart at runtime."""
    header_bytes = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8")
    msg = BytesParser(policy=email_default_policy).parsebytes(header_bytes + raw_body)
    if not msg.is_multipart():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Malformed multipart payload.")

    filename = ""
    mime_type = ""
    file_bytes = b""
    document_category = "OTHER"
    upload_source = "INDEPENDENT_LIBRARY"
    guidance_request_id: str | None = None
    enqueue_job = True

    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if name == "file":
            filename = part.get_filename() or ""
            mime_type = part.get_content_type() or "application/octet-stream"
            payload = part.get_payload(decode=True)
            file_bytes = payload if isinstance(payload, (bytes, bytearray)) else b""
        elif name == "document_category":
            document_category = part.get_content().strip() or "OTHER"
        elif name == "upload_source":
            upload_source = part.get_content().strip() or "INDEPENDENT_LIBRARY"
        elif name == "guidance_request_id":
            val = part.get_content().strip()
            guidance_request_id = val or None
        elif name == "enqueue_job":
            enqueue_job = part.get_content().strip().lower() not in {"false", "0", "no"}

    if not filename or not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Multipart form must include a non-empty 'file' part with a filename.",
        )
    return filename, mime_type, file_bytes, document_category, upload_source, guidance_request_id, enqueue_job


@router.post("/sessions/{session_id}/documents", status_code=status.HTTP_202_ACCEPTED)
async def upload_intake_document(
    session_id: str,
    request: Request,
    db: Session = Depends(get_db),
    identity: RequestIdentity = Depends(get_request_identity),
) -> dict[str, Any]:
    sess = _load_authorized_session(db, session_id, identity)
    settings = get_settings()
    content_type = request.headers.get("content-type", "")

    if content_type.lower().startswith("multipart/form-data"):
        raw_body = await _read_bounded_body(request, settings.intake_max_upload_bytes + 65536)
        (
            filename,
            mime_type,
            raw_bytes,
            document_category,
            upload_source,
            guidance_request_id,
            enqueue_job,
        ) = _parse_multipart_upload(content_type, raw_body)
    else:
        raw_json = await _read_bounded_body(request, settings.intake_max_upload_bytes * 2)
        try:
            payload = DocumentUploadRequest.model_validate(json.loads(raw_json))
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Invalid document upload JSON payload: {exc}",
            ) from exc
        try:
            raw_bytes = base64.b64decode(payload.content_base64)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid base64 document content: {exc}",
            ) from exc
        filename = payload.filename
        mime_type = payload.mime_type
        document_category = payload.document_category
        upload_source = payload.upload_source
        guidance_request_id = payload.guidance_request_id
        enqueue_job = payload.enqueue_job

    doc_svc = IntakeDocumentService(db)
    try:
        doc, job = doc_svc.register_upload(
            session_id=session_id,
            business_id=sess.business_id,
            filename=filename,
            mime_type=mime_type,
            content=raw_bytes,
            document_category=document_category,
            upload_source=upload_source,
            guidance_request_id=guidance_request_id,
            enqueue_job=enqueue_job,
        )
        db.commit()
        return {
            "document_id": doc.document_id,
            "job_id": job.job_id if job else None,
            "ocr_status": doc.ocr_status,
            "document_category": doc.document_category,
        }
    except (DocumentStorageError, DocumentExtractionError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/sessions/{session_id}/documents/{document_id}")
def get_intake_document(
    session_id: str,
    document_id: str,
    db: Session = Depends(get_db),
    identity: RequestIdentity = Depends(get_request_identity),
) -> dict[str, Any]:
    sess = _load_authorized_session(db, session_id, identity)
    doc = db.scalar(
        select(IntakeDocumentRecord).where(
            IntakeDocumentRecord.document_id == document_id,
            IntakeDocumentRecord.session_id == session_id,
            IntakeDocumentRecord.business_id == sess.business_id,
        )
    )
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found in session '{session_id}'.",
        )
    return {
        "document_id": doc.document_id,
        "document_category": doc.document_category,
        "upload_source": doc.upload_source,
        "ocr_status": doc.ocr_status,
        "extracted_fields": doc.extracted_fields_json,
        "field_confidences": doc.field_confidences_json,
        "pages": doc.pages_json,
        "extraction_model": doc.extraction_model,
        "extraction_error": doc.extraction_error,
        "independent_verification_status": "UNVERIFIED",
    }


@router.patch("/sessions/{session_id}/profile/facts/{fact_id}")
def correct_profile_fact(
    session_id: str,
    fact_id: str,
    payload: CorrectFactRequest,
    db: Session = Depends(get_db),
    identity: RequestIdentity = Depends(get_request_identity),
) -> dict[str, Any]:
    sess = _load_authorized_session(db, session_id, identity)
    svc = ProgressiveProfileService(db)
    try:
        fact = svc.correct_fact(
            session_id=session_id,
            business_id=sess.business_id,
            fact_id=fact_id,
            new_value=payload.new_value,
            reason=payload.reason,
            corrected_by_subject_id=identity.subject_id,
            affected_record_ids=payload.affected_record_ids,
        )
        from app.orchestrator.task_coordinator import TaskCoordinatorService

        profile_hash = svc.compute_profile_version_hash(
            session_id=session_id, business_id=sess.business_id
        )
        TaskCoordinatorService(db).mark_case_assessments_stale(
            business_id=sess.business_id,
            reason=f"Owner corrected '{fact.field_path}' ({fact.fact_id}): {payload.reason}",
            profile_version_hash=profile_hash,
        )
        db.commit()
        return {
            "fact_id": fact.fact_id,
            "field_path": fact.field_path,
            "value": fact.value_json,
            "supersedes_fact_id": fact.supersedes_fact_id,
            "owner_confirmation_status": fact.owner_confirmation_status,
            "independent_verification_status": fact.independent_verification_status,
        }
    except (IntakeAgentError, BusinessScopeViolationError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/sessions/{session_id}/clarifications")
def list_session_clarifications(
    session_id: str,
    db: Session = Depends(get_db),
    identity: RequestIdentity = Depends(get_request_identity),
) -> dict[str, Any]:
    sess = _load_authorized_session(db, session_id, identity)
    handler = IntakeClarificationHandler(db)
    rows = handler.list_pending_for_business(business_id=sess.business_id, workflow_id=sess.workflow_id)
    return {
        "session_id": session_id,
        "clarifications": [
            {
                "clarification_id": c.clarification_id,
                "requesting_agent": c.requested_by_agent,
                "question": c.question_for_business_owner,
                "why_it_matters": c.why_it_matters or c.ambiguity_description,
                "priority": c.priority,
                "status": c.status,
            }
            for c in rows
        ],
    }


@router.post("/sessions/{session_id}/clarifications/{clarification_id}/responses")
def submit_clarification_response(
    session_id: str,
    clarification_id: str,
    payload: ClarificationResponseRequest,
    db: Session = Depends(get_db),
    neo4j_client: Neo4jClient | None = Depends(_get_neo4j_client),
    identity: RequestIdentity = Depends(get_request_identity),
) -> dict[str, Any]:
    sess = _load_authorized_session(db, session_id, identity)
    bridge = IntakeOrchestratorBridge(db, neo4j_client=neo4j_client)
    try:
        return bridge.route_clarification_response(
            clarification_id=clarification_id,
            business_id=sess.business_id,
            session_id=session_id,
            owner_response=payload.owner_response,
            responder_identity=identity.subject_id,
            language_code=payload.language_code,
            transcript_text=payload.transcript_text,
            attachment_refs=payload.attachment_refs,
            source_refs=payload.source_refs,
            input_modality=payload.input_modality,
        )
    except (OrchestratorHandoffError, BusinessScopeViolationError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/sessions/{session_id}/submit")
def submit_intake_session(
    session_id: str,
    payload: SubmitIntakeSessionRequest,
    db: Session = Depends(get_db),
    neo4j_client: Neo4jClient | None = Depends(_get_neo4j_client),
    identity: RequestIdentity = Depends(get_request_identity),
) -> dict[str, Any]:
    sess = _load_authorized_session(db, session_id, identity)
    bridge = IntakeOrchestratorBridge(db, neo4j_client=neo4j_client)
    try:
        return bridge.submit_intake_to_evidence(
            session_id=session_id,
            business_id=sess.business_id,
            trigger_evidence_agent=payload.trigger_evidence_agent,
        )
    except (OrchestratorHandoffError, BusinessScopeViolationError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/sessions/{session_id}/dossier")
def get_intake_dossier(
    session_id: str,
    explain: bool = Query(default=False),
    db: Session = Depends(get_db),
    identity: RequestIdentity = Depends(get_request_identity),
) -> dict[str, Any]:
    sess = _load_authorized_session(db, session_id, identity)
    handler = IntakeEventHandler(db)
    try:
        res = handler.get_dossier_for_owner(
            business_id=sess.business_id, workflow_id=sess.workflow_id, explain=explain
        )
        db.commit()
        return res
    except IntakeAgentError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.put("/businesses/{business_id}/notification-preference")
def update_notification_preference(
    business_id: str,
    payload: NotificationPreferenceRequest,
    db: Session = Depends(get_db),
    identity: RequestIdentity = Depends(get_request_identity),
) -> dict[str, Any]:
    authorize_business_access(business_id, identity)
    svc = IntakeNotificationService(db)
    pref = svc.set_preference(
        business_id=business_id,
        opted_in=payload.opted_in,
        preferred_channel=payload.preferred_channel,
        preferred_language=payload.preferred_language,
    )
    db.commit()
    return {
        "business_id": pref.business_id,
        "opted_in": pref.opted_in,
        "preferred_channel": pref.preferred_channel,
        "preferred_language": pref.preferred_language,
    }


@router.get("/usage")
def get_ai_usage_report(
    business_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    identity: RequestIdentity = Depends(get_request_identity),
) -> dict[str, Any]:
    """Aggregate measurable Gemini & Sarvam consumption by agent, provider, and date."""
    if business_id:
        authorize_business_access(business_id, identity)
    elif not identity.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin role required for cross-business AI usage report.",
        )
    return LLMUsageTracker(db).get_ai_usage_report(business_id=business_id)


@router.get("/admin/tasks")
def list_agent_tasks(
    status_filter: str | None = Query(default=None, alias="status"),
    business_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    identity: RequestIdentity = Depends(get_request_identity),
) -> dict[str, Any]:
    """Admin/internal visibility into durable inter-agent tasks including DEAD_LETTER."""
    require_internal_or_admin(identity, action="intake:admin_tasks")
    from app.orchestrator.task_coordinator import TaskCoordinatorService

    rows = TaskCoordinatorService(db).list_tasks(status=status_filter, business_id=business_id)
    return {
        "tasks": [
            {
                "task_id": t.task_id,
                "business_id": t.business_id,
                "workflow_id": t.workflow_id,
                "originating_agent": t.originating_agent,
                "receiving_agent": t.receiving_agent,
                "task_type": t.task_type,
                "correlation_id": t.correlation_id,
                "status": t.status,
                "attempt_count": t.attempt_count,
                "max_attempts": t.max_attempts,
                "error_message": t.error_message,
                "created_at": t.created_at.isoformat(),
                "updated_at": t.updated_at.isoformat(),
            }
            for t in rows
        ]
    }


@router.websocket("/sessions/{session_id}/voice/stream")
async def stream_intake_voice(
    websocket: WebSocket,
    session_id: str,
    language_code: str | None = Query(default=None),
    subject: str | None = Query(default=None),
    role: str | None = Query(default=None),
    business_ids: str | None = Query(default=None),
) -> None:
    """Real-time full-duplex WebSocket voice stream for the existing Intake Agent."""
    from app.services.intake.voice_streaming import IntakeVoiceStreamSession

    x_sub = websocket.headers.get("x-nidhara-subject") or subject
    x_role = websocket.headers.get("x-nidhara-role") or role
    x_biz = websocket.headers.get("x-nidhara-business-ids") or business_ids
    try:
        identity = get_request_identity(
            x_nidhara_subject=x_sub,
            x_nidhara_business_ids=x_biz,
            x_nidhara_role=x_role,
        )
    except HTTPException:
        await websocket.close(code=1008)
        return

    db = SessionLocal()
    try:
        sess = _load_authorized_session(db, session_id, identity)
        pref_lang = language_code or sess.preferred_language
        business_id = sess.business_id
    except HTTPException:
        await websocket.close(code=1008)
        return
    finally:
        db.close()

    neo4j_client = getattr(websocket.app.state, "neo4j_client", None)
    stream_session = IntakeVoiceStreamSession(
        websocket=websocket,
        session_id=session_id,
        business_id=business_id,
        responder_identity=identity.subject_id,
        preferred_language=pref_lang,
        neo4j_client=neo4j_client,
    )
    await stream_session.run()
