"""Shared LLM token usage tracker persisted to PostgreSQL."""

from typing import Any
import uuid
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import ExternalAIUsageRecord, LLMUsageRecord
from app.llm.base import TokenUsage


class LLMUsageTracker:
    """Persists and aggregates LLM token usage per workflow and business."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def record_usage(
        self,
        *,
        workflow_id: str,
        business_id: str,
        provider: str,
        model: str,
        usage: TokenUsage,
        agent_name: str = "unknown",
        execution_id: str | None = None,
        component: str | None = None,
        request_id: str | None = None,
        status: str = "SUCCESS",
    ) -> LLMUsageRecord:
        record = LLMUsageRecord(
            workflow_id=workflow_id,
            business_id=business_id,
            agent_name=agent_name,
            execution_id=execution_id,
            component=component,
            request_id=request_id,
            status=status,
            provider=provider,
            model=model,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            cached_tokens=usage.cached_tokens,
            total_tokens=usage.total_tokens,
        )
        self.db.add(record)
        self.db.flush()
        return record

    def get_workflow_totals(
        self, workflow_id: str, *, agent_name: str | None = None
    ) -> dict[str, int]:
        stmt = select(
            func.coalesce(func.sum(LLMUsageRecord.prompt_tokens), 0),
            func.coalesce(func.sum(LLMUsageRecord.completion_tokens), 0),
            func.coalesce(func.sum(LLMUsageRecord.cached_tokens), 0),
            func.coalesce(func.sum(LLMUsageRecord.total_tokens), 0),
        ).where(LLMUsageRecord.workflow_id == workflow_id)
        if agent_name is not None:
            stmt = stmt.where(LLMUsageRecord.agent_name == agent_name)
        row = self.db.execute(stmt).one()
        return {
            "prompt_tokens": int(row[0]),
            "completion_tokens": int(row[1]),
            "cached_tokens": int(row[2]),
            "total_tokens": int(row[3]),
        }

    def get_workflow_breakdown(self, workflow_id: str) -> dict[str, dict[str, int]]:
        intake = self.get_workflow_totals(workflow_id, agent_name="intake_agent")
        ev = self.get_workflow_totals(workflow_id, agent_name="evidence_agent")
        ver = self.get_workflow_totals(workflow_id, agent_name="verification_agent")
        case = self.get_workflow_totals(workflow_id, agent_name="case_agent")
        return {
            "intake_agent": intake,
            "evidence_agent": ev,
            "verification_agent": ver,
            "case_agent": case,
            "overall": {
                "prompt_tokens": intake["prompt_tokens"] + ev["prompt_tokens"] + ver["prompt_tokens"] + case["prompt_tokens"],
                "completion_tokens": intake["completion_tokens"] + ev["completion_tokens"] + ver["completion_tokens"] + case["completion_tokens"],
                "cached_tokens": intake["cached_tokens"] + ev["cached_tokens"] + ver["cached_tokens"] + case["cached_tokens"],
                "total_tokens": intake["total_tokens"] + ev["total_tokens"] + ver["total_tokens"] + case["total_tokens"],
            },
        }

    def record_external_usage(
        self,
        *,
        workflow_id: str,
        business_id: str,
        service_type: str,
        model: str,
        provider: str = "sarvam",
        agent_name: str = "intake_agent",
        session_id: str | None = None,
        request_count: int = 1,
        audio_duration_seconds: float | None = None,
        character_count: int | None = None,
        page_count: int | None = None,
        operation_type: str | None = None,
        status: str = "SUCCESS",
        error_message: str | None = None,
    ) -> ExternalAIUsageRecord:
        """Persist measurable consumption for non-LLM AI services (Sarvam STT, TTS, Document AI)."""
        rec = ExternalAIUsageRecord(
            usage_id=f"euse_{uuid.uuid4().hex[:12]}",
            workflow_id=workflow_id,
            business_id=business_id,
            session_id=session_id,
            agent_name=agent_name,
            provider=provider,
            service_type=service_type,
            model=model,
            request_count=request_count,
            audio_duration_seconds=audio_duration_seconds,
            character_count=character_count,
            page_count=page_count,
            operation_type=operation_type,
            status=status,
            error_message=error_message,
        )
        self.db.add(rec)
        self.db.flush()
        return rec

    def get_ai_usage_report(self, *, business_id: str | None = None) -> dict[str, Any]:
        """Aggregate measurable Gemini & Sarvam consumption by agent, provider, and date."""
        llm_stmt = select(LLMUsageRecord)
        ext_stmt = select(ExternalAIUsageRecord)
        if business_id:
            llm_stmt = llm_stmt.where(LLMUsageRecord.business_id == business_id)
            ext_stmt = ext_stmt.where(ExternalAIUsageRecord.business_id == business_id)

        by_agent: dict[str, dict[str, Any]] = {}
        by_provider: dict[str, dict[str, Any]] = {}
        by_date: dict[str, dict[str, Any]] = {}

        def _ensure(bucket: dict[str, dict[str, Any]], key: str) -> dict[str, Any]:
            if key not in bucket:
                bucket[key] = {
                    "llm_requests": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "cached_tokens": 0,
                    "total_tokens": 0,
                    "stt_requests": 0,
                    "stt_audio_seconds": 0.0,
                    "tts_requests": 0,
                    "tts_characters": 0,
                    "vision_requests": 0,
                    "vision_pages": 0,
                }
            return bucket[key]

        for r in self.db.scalars(llm_stmt).all():
            date_key = r.created_at.date().isoformat() if r.created_at else "unknown"
            for b in (_ensure(by_agent, r.agent_name), _ensure(by_provider, r.provider), _ensure(by_date, date_key)):
                b["llm_requests"] += 1
                b["prompt_tokens"] += int(r.prompt_tokens or 0)
                b["completion_tokens"] += int(r.completion_tokens or 0)
                b["cached_tokens"] += int(r.cached_tokens or 0)
                b["total_tokens"] += int(r.total_tokens or 0)

        for r in self.db.scalars(ext_stmt).all():
            date_key = r.created_at.date().isoformat() if r.created_at else "unknown"
            for b in (_ensure(by_agent, r.agent_name), _ensure(by_provider, r.provider), _ensure(by_date, date_key)):
                if r.service_type == "STT":
                    b["stt_requests"] += int(r.request_count or 0)
                    b["stt_audio_seconds"] += float(r.audio_duration_seconds or 0.0)
                elif r.service_type == "TTS":
                    b["tts_requests"] += int(r.request_count or 0)
                    b["tts_characters"] += int(r.character_count or 0)
                elif r.service_type in {"VISION_PARSE", "VISION_EXTRACT"}:
                    b["vision_requests"] += int(r.request_count or 0)
                    b["vision_pages"] += int(r.page_count or 0)

        return {"by_agent": by_agent, "by_provider": by_provider, "by_date": by_date}
