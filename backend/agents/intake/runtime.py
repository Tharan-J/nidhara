"""Intake Agent Runtime — orchestrates conversational sessions, voice/text turns, and handoffs."""

import threading
from typing import Any, Callable
import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.intake.graph_flow import build_intake_agent_graph
from agents.intake.state import IntakeAgentState
from agents.intake.tools import IntakeToolContext, build_intake_tool_registry
from app.core.config import get_settings
from app.core.exceptions import BusinessScopeViolationError, IntakeAgentError
from app.core.logging import get_logger
from app.db.models import (
    IntakeConversationTurnRecord,
    IntakeDocumentRecord,
    IntakeSessionRecord,
)
from app.graph.client import Neo4jClient
from app.llm.base import LLMProviderAdapter
from app.llm.gemini_adapter import GeminiProviderAdapter
from app.llm.usage_tracker import LLMUsageTracker
from app.orchestrator.intake_orchestrator import IntakeOrchestratorBridge
from app.services.intake.clarification_handler import IntakeClarificationHandler
from app.services.intake.event_handler import IntakeEventHandler
from app.services.intake.package_builder import IntakePackageBuilder
from app.services.intake.profile_service import ProgressiveProfileService
from app.services.intake.readiness_recovery import (
    build_readiness_context,
    recover_missing_readiness_facts,
)
from app.services.intake.voice_service import VoiceService

logger = get_logger(__name__)


def _trim_messages_at_user_boundary(messages: list[dict[str, Any]], limit: int = 24) -> list[dict[str, Any]]:
    """Slice recent messages without cutting inside a model/tool-call exchange."""
    if len(messages) <= limit:
        start = 0
    else:
        start = len(messages) - limit
    while start < len(messages) and messages[start].get("role") != "user":
        start += 1
    return messages[start:]


class IntakeAgentRuntime:
    """Runs and persists conversational Intake Agent sessions."""

    def __init__(
        self,
        db: Session,
        *,
        neo4j_client: Neo4jClient | None = None,
        llm: LLMProviderAdapter | None = None,
        voice_service: VoiceService | None = None,
    ) -> None:
        self.db = db
        self.neo4j_client = neo4j_client
        self.llm = llm
        self.voice_service = voice_service
        self.profile_service = ProgressiveProfileService(db)
        self.clarification_handler = IntakeClarificationHandler(db)
        self.event_handler = IntakeEventHandler(db)
        self.orchestrator_bridge = IntakeOrchestratorBridge(db, neo4j_client=neo4j_client)

    def start_session(
        self,
        *,
        business_id: str,
        owner_subject_id: str = "local-dev",
        preferred_language: str = "ta-IN",
        workflow_id: str | None = None,
    ) -> IntakeSessionRecord:
        """Create a new Intake session scoped to business_id."""
        from app.orchestrator.task_coordinator import TaskCoordinatorService

        sess_id = f"isess_{uuid.uuid4().hex[:12]}"
        wf_id = workflow_id or f"wf_{uuid.uuid4().hex[:12]}"
        TaskCoordinatorService(self.db, neo4j_client=self.neo4j_client).ensure_workflow(
            workflow_id=wf_id, business_id=business_id, supersede_existing=True
        )
        sess = IntakeSessionRecord(
            session_id=sess_id,
            workflow_id=wf_id,
            business_id=business_id,
            owner_subject_id=owner_subject_id,
            preferred_language=preferred_language,
            status="ACTIVE",
            current_domain="owner_identity",
            messages_json=[],
            completeness_json=self.profile_service.get_completeness_summary(
                session_id=sess_id, business_id=business_id
            ),
        )
        self.db.add(sess)
        self.db.commit()
        return sess

    def get_session(self, *, session_id: str, business_id: str) -> IntakeSessionRecord:
        sess = self.db.scalar(
            select(IntakeSessionRecord).where(IntakeSessionRecord.session_id == session_id)
        )
        if sess is None:
            raise IntakeAgentError(f"Intake session '{session_id}' not found.")
        if sess.business_id != business_id:
            raise BusinessScopeViolationError(
                f"Session '{session_id}' does not belong to business '{business_id}'."
            )
        return sess

    def process_turn(
        self,
        *,
        session_id: str,
        business_id: str,
        responder_identity: str = "local-dev",
        text: str | None = None,
        audio_bytes: bytes | None = None,
        audio_mime_type: str = "audio/wav",
        language_hint: str | None = None,
        return_audio: bool = False,
    ) -> dict[str, Any]:
        """Process a voice or text turn, update progressive profile, and return agent reply."""
        sess = self.get_session(session_id=session_id, business_id=business_id)
        lang = language_hint or sess.preferred_language

        input_modality = "TEXT"
        transcript_text: str | None = None
        user_text = (text or "").strip()

        usage_tracker = LLMUsageTracker(self.db)
        if audio_bytes is not None:
            input_modality = "VOICE"
            vs = self.voice_service or VoiceService()
            stt_res = vs.transcribe_owner_audio(
                audio_bytes=audio_bytes, mime_type=audio_mime_type, language_hint=lang
            )
            usage_tracker.record_external_usage(
                workflow_id=sess.workflow_id,
                business_id=business_id,
                session_id=session_id,
                service_type="STT",
                model=stt_res.model,
                provider=stt_res.provider,
                audio_duration_seconds=stt_res.audio_duration_seconds,
                operation_type="BATCH" if stt_res.used_batch_api else "SYNC",
            )
            transcript_text = stt_res.transcript
            user_text = stt_res.transcript
            lang = stt_res.language_code or lang

        if not user_text:
            raise IntakeAgentError("Either non-empty text or audio_bytes is required for a turn.")

        existing_turns = list(
            self.db.scalars(
                select(IntakeConversationTurnRecord).where(
                    IntakeConversationTurnRecord.session_id == session_id
                )
            ).all()
        )
        next_idx = len(existing_turns) + 1
        owner_turn_id = f"turn_{uuid.uuid4().hex[:12]}"
        self.db.add(
            IntakeConversationTurnRecord(
                turn_id=owner_turn_id,
                session_id=session_id,
                business_id=business_id,
                turn_index=next_idx,
                speaker="OWNER",
                input_modality=input_modality,
                original_text=user_text,
                transcript_text=transcript_text,
                language_code=lang,
            )
        )
        self.db.flush()

        # Recover any clear, already-supplied facts before hydrating LangGraph context
        profile_snapshot, completeness, readiness_context, pending_clars, recent_docs = (
            self._prepare_turn_context(
                session_id=session_id,
                business_id=business_id,
                workflow_id=sess.workflow_id,
            )
        )

        messages = [*list(sess.messages_json or []), {"role": "user", "content": user_text}]
        settings = get_settings()
        active_llm = self.llm or GeminiProviderAdapter()
        registry = build_intake_tool_registry()
        ctx = IntakeToolContext(
            session_id=session_id,
            workflow_id=sess.workflow_id,
            business_id=business_id,
            turn_id=owner_turn_id,
            input_modality=input_modality,
            preferred_language=lang,
            responder_identity=responder_identity,
            db=self.db,
            profile_service=self.profile_service,
            clarification_handler=self.clarification_handler,
            event_handler=self.event_handler,
            orchestrator_bridge=self.orchestrator_bridge,
        )
        compiled = build_intake_agent_graph(
            llm=active_llm,
            registry=registry,
            ctx=ctx,
            usage_tracker=usage_tracker,
        )

        init_state: IntakeAgentState = {
            "session_id": session_id,
            "workflow_id": sess.workflow_id,
            "business_id": business_id,
            "preferred_language": lang,
            "turn_id": owner_turn_id,
            "input_modality": input_modality,
            "user_text": user_text,
            "messages": messages[-24:],  # Keep bounded window in LangGraph state
            "profile_snapshot": profile_snapshot,
            "completeness_summary": completeness,
            "readiness_evaluation": readiness_context,
            "pending_clarifications": pending_clars,
            "recent_documents": recent_docs,
            "pending_tool_calls": [],
            "iterations": 0,
            "tool_calls_count": 0,
            "reply_text": "",
            "requested_documents": [],
            "updated_fact_ids": [],
            "status": "ACTIVE",
            "error_message": None,
        }

        final_state = compiled.invoke(
            init_state,
            config={"recursion_limit": settings.intake_agent_max_iterations * 3 + 10},
        )
        reply_text = final_state.get("reply_text") or "Thank you. Could you share a bit more about your business?"

        tts_audio_b64: str | None = None
        if return_audio:
            import base64

            vs = self.voice_service or VoiceService()
            tts_res = vs.synthesize_agent_reply(text=reply_text, language_code=lang)
            usage_tracker.record_external_usage(
                workflow_id=sess.workflow_id,
                business_id=business_id,
                session_id=session_id,
                service_type="TTS",
                model=tts_res.model,
                provider=tts_res.provider,
                request_count=tts_res.chunk_count,
                character_count=tts_res.character_count,
                operation_type="SYNTHESIZE",
            )
            tts_audio_b64 = base64.b64encode(tts_res.audio_bytes).decode("ascii")

        agent_turn_id = f"turn_{uuid.uuid4().hex[:12]}"
        self.db.add(
            IntakeConversationTurnRecord(
                turn_id=agent_turn_id,
                session_id=session_id,
                business_id=business_id,
                turn_index=next_idx + 1,
                speaker="AGENT",
                input_modality="VOICE" if return_audio else "TEXT",
                original_text=reply_text,
                language_code=lang,
            )
        )

        sess.messages_json = _trim_messages_at_user_boundary(final_state["messages"], limit=24)
        sess.iterations += final_state["iterations"]
        sess.tool_calls_count += final_state["tool_calls_count"]
        sess.preferred_language = lang
        updated_completeness = self.profile_service.get_completeness_summary(
            session_id=session_id, business_id=business_id
        )
        readiness_res = self._maybe_auto_enqueue_evidence(
            session_id=session_id, business_id=business_id, workflow_id=sess.workflow_id
        )
        self.db.commit()

        return {
            "turn_id": agent_turn_id,
            "owner_turn_id": owner_turn_id,
            "session_id": session_id,
            "workflow_id": sess.workflow_id,
            "input_modality": input_modality,
            "transcript": transcript_text,
            "agent_reply_text": reply_text,
            "agent_reply_audio_base64": tts_audio_b64,
            "language_code": lang,
            "updated_fact_ids": final_state.get("updated_fact_ids", []),
            "requested_documents": final_state.get("requested_documents", []),
            "completeness": updated_completeness,
            "readiness": readiness_res,
        }

    def _prepare_turn_context(
        self, *, session_id: str, business_id: str, workflow_id: str
    ) -> tuple[
        list[dict[str, Any]],
        dict[str, Any],
        dict[str, Any],
        list[dict[str, Any]],
        list[dict[str, Any]],
    ]:
        readiness, recovered = recover_missing_readiness_facts(
            db=self.db,
            profile_service=self.profile_service,
            session_id=session_id,
            business_id=business_id,
        )
        facts = self.profile_service.get_current_facts(session_id=session_id, business_id=business_id)
        profile_snapshot = [
            {
                "fact_id": f.fact_id,
                "domain": f.domain,
                "field_path": f.field_path,
                "value": f.value_json,
                "availability_status": f.availability_status,
                "source_type": f.source_type,
            }
            for f in facts
        ]
        completeness = self.profile_service.get_completeness_summary(
            session_id=session_id, business_id=business_id
        )
        readiness_context = build_readiness_context(readiness, recovered_facts=recovered)
        pending_clars = [
            {
                "clarification_id": c.clarification_id,
                "requesting_agent": c.requested_by_agent,
                "original_question": c.question_for_business_owner,
                "why_it_matters": c.why_it_matters or c.ambiguity_description,
                "priority": c.priority,
                "status": c.status,
            }
            for c in self.clarification_handler.list_pending_for_business(
                business_id=business_id, workflow_id=workflow_id
            )
        ]
        docs = list(
            self.db.scalars(
                select(IntakeDocumentRecord).where(IntakeDocumentRecord.session_id == session_id)
            ).all()
        )
        recent_docs = [
            {
                "document_id": d.document_id,
                "category": d.document_category,
                "ocr_status": d.ocr_status,
                "extracted_fields": d.extracted_fields_json,
            }
            for d in docs
        ]
        return profile_snapshot, completeness, readiness_context, pending_clars, recent_docs

    def _maybe_auto_enqueue_evidence(
        self, *, session_id: str, business_id: str, workflow_id: str
    ) -> dict[str, Any]:
        settings = get_settings()
        builder = IntakePackageBuilder(self.db)
        readiness = builder.evaluate_readiness(session_id=session_id, business_id=business_id)
        recovered: list[dict[str, Any]] = []
        if not readiness.ready:
            readiness, recovered = recover_missing_readiness_facts(
                db=self.db,
                profile_service=self.profile_service,
                session_id=session_id,
                business_id=business_id,
                readiness=readiness,
            )
        readiness_ctx = build_readiness_context(readiness, recovered_facts=recovered)
        if not settings.auto_handoff_on_readiness or not readiness.ready:
            return readiness_ctx

        from app.db.models import BusinessWorkflowRecord
        from app.orchestrator.task_coordinator import TaskCoordinatorService

        wf = self.db.scalar(
            select(BusinessWorkflowRecord).where(BusinessWorkflowRecord.workflow_id == workflow_id)
        )
        if wf is None or wf.evidence_stage_status != "NOT_STARTED":
            return readiness_ctx
        wf.evidence_stage_status = "PENDING"
        wf.overall_status = "EVIDENCE_PENDING"
        TaskCoordinatorService(self.db, neo4j_client=self.neo4j_client).enqueue_task(
            business_id=business_id,
            workflow_id=workflow_id,
            originating_agent="intake_agent",
            receiving_agent="evidence_agent",
            task_type="EVIDENCE_PROCESS_PACKAGE",
            correlation_id=session_id,
            idempotency_key=f"ev_pkg_init:{workflow_id}",
            payload={"session_id": session_id},
            workflow_stage="EVIDENCE",
        )
        return readiness_ctx

    def process_streaming_text_turn(
        self,
        *,
        session_id: str,
        business_id: str,
        transcript: str,
        language_code: str = "ta-IN",
        responder_identity: str = "local-dev",
        audio_duration_seconds: float | None = None,
        on_text_delta: Callable[[str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        """Process a real-time voice transcript turn through the existing Intake graph with streaming & barge-in."""
        user_text = (transcript or "").strip()
        if not user_text:
            raise IntakeAgentError("Non-empty transcript is required for streaming turn.")

        sess = self.get_session(session_id=session_id, business_id=business_id)
        lang = language_code or sess.preferred_language
        usage_tracker = LLMUsageTracker(self.db)
        if audio_duration_seconds is not None and audio_duration_seconds > 0:
            settings = get_settings()
            usage_tracker.record_external_usage(
                workflow_id=sess.workflow_id,
                business_id=business_id,
                session_id=session_id,
                service_type="STT",
                model=settings.sarvam_stt_model,
                provider="sarvam",
                audio_duration_seconds=audio_duration_seconds,
                operation_type="STREAM",
            )

        existing_turns = list(
            self.db.scalars(
                select(IntakeConversationTurnRecord).where(
                    IntakeConversationTurnRecord.session_id == session_id
                )
            ).all()
        )
        next_idx = len(existing_turns) + 1
        owner_turn_id = f"turn_{uuid.uuid4().hex[:12]}"
        self.db.add(
            IntakeConversationTurnRecord(
                turn_id=owner_turn_id,
                session_id=session_id,
                business_id=business_id,
                turn_index=next_idx,
                speaker="OWNER",
                input_modality="VOICE",
                original_text=user_text,
                transcript_text=user_text,
                language_code=lang,
            )
        )
        self.db.flush()

        profile_snapshot, completeness, readiness_context, pending_clars, recent_docs = (
            self._prepare_turn_context(
                session_id=session_id,
                business_id=business_id,
                workflow_id=sess.workflow_id,
            )
        )

        messages = [*list(sess.messages_json or []), {"role": "user", "content": user_text}]
        settings = get_settings()
        active_llm = self.llm or GeminiProviderAdapter()
        registry = build_intake_tool_registry()
        ctx = IntakeToolContext(
            session_id=session_id,
            workflow_id=sess.workflow_id,
            business_id=business_id,
            turn_id=owner_turn_id,
            input_modality="VOICE",
            preferred_language=lang,
            responder_identity=responder_identity,
            db=self.db,
            profile_service=self.profile_service,
            clarification_handler=self.clarification_handler,
            event_handler=self.event_handler,
            orchestrator_bridge=self.orchestrator_bridge,
        )
        compiled = build_intake_agent_graph(
            llm=active_llm,
            registry=registry,
            ctx=ctx,
            usage_tracker=usage_tracker,
            on_text_delta=on_text_delta,
            cancel_event=cancel_event,
        )
        init_state: IntakeAgentState = {
            "session_id": session_id,
            "workflow_id": sess.workflow_id,
            "business_id": business_id,
            "preferred_language": lang,
            "turn_id": owner_turn_id,
            "input_modality": "VOICE",
            "user_text": user_text,
            "messages": messages[-24:],
            "profile_snapshot": profile_snapshot,
            "completeness_summary": completeness,
            "readiness_evaluation": readiness_context,
            "pending_clarifications": pending_clars,
            "recent_documents": recent_docs,
            "pending_tool_calls": [],
            "iterations": 0,
            "tool_calls_count": 0,
            "reply_text": "",
            "requested_documents": [],
            "updated_fact_ids": [],
            "status": "ACTIVE",
            "error_message": None,
        }
        final_state = compiled.invoke(
            init_state,
            config={"recursion_limit": settings.intake_agent_max_iterations * 3 + 10},
        )
        interrupted = bool(cancel_event and cancel_event.is_set())
        reply_text = final_state.get("reply_text") or (
            "" if interrupted else "Thank you. Could you share a bit more about your business?"
        )

        agent_turn_id = f"turn_{uuid.uuid4().hex[:12]}"
        persisted_reply = f"{reply_text} [interrupted]" if interrupted and reply_text else reply_text
        if persisted_reply:
            self.db.add(
                IntakeConversationTurnRecord(
                    turn_id=agent_turn_id,
                    session_id=session_id,
                    business_id=business_id,
                    turn_index=next_idx + 1,
                    speaker="AGENT",
                    input_modality="VOICE",
                    original_text=persisted_reply,
                    language_code=lang,
                )
            )

        sess.messages_json = _trim_messages_at_user_boundary(final_state["messages"], limit=24)
        sess.iterations += final_state["iterations"]
        sess.tool_calls_count += final_state["tool_calls_count"]
        sess.preferred_language = lang
        updated_completeness = self.profile_service.get_completeness_summary(
            session_id=session_id, business_id=business_id
        )
        readiness_res = self._maybe_auto_enqueue_evidence(
            session_id=session_id, business_id=business_id, workflow_id=sess.workflow_id
        )
        self.db.commit()

        return {
            "turn_id": agent_turn_id,
            "owner_turn_id": owner_turn_id,
            "session_id": session_id,
            "workflow_id": sess.workflow_id,
            "input_modality": "VOICE",
            "transcript": user_text,
            "agent_reply_text": reply_text,
            "interrupted": interrupted,
            "language_code": lang,
            "updated_fact_ids": final_state.get("updated_fact_ids", []),
            "requested_documents": final_state.get("requested_documents", []),
            "completeness": updated_completeness,
            "readiness": readiness_res,
        }
