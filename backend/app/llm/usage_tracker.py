"""Shared LLM token usage tracker persisted to PostgreSQL."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import LLMUsageRecord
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
    ) -> LLMUsageRecord:
        record = LLMUsageRecord(
            workflow_id=workflow_id,
            business_id=business_id,
            agent_name=agent_name,
            provider=provider,
            model=model,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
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
            func.coalesce(func.sum(LLMUsageRecord.total_tokens), 0),
        ).where(LLMUsageRecord.workflow_id == workflow_id)
        if agent_name is not None:
            stmt = stmt.where(LLMUsageRecord.agent_name == agent_name)
        row = self.db.execute(stmt).one()
        return {
            "prompt_tokens": int(row[0]),
            "completion_tokens": int(row[1]),
            "total_tokens": int(row[2]),
        }

    def get_workflow_breakdown(self, workflow_id: str) -> dict[str, dict[str, int]]:
        ev = self.get_workflow_totals(workflow_id, agent_name="evidence_agent")
        ver = self.get_workflow_totals(workflow_id, agent_name="verification_agent")
        return {
            "evidence_agent": ev,
            "verification_agent": ver,
            "overall": {
                "prompt_tokens": ev["prompt_tokens"] + ver["prompt_tokens"],
                "completion_tokens": ev["completion_tokens"] + ver["completion_tokens"],
                "total_tokens": ev["total_tokens"] + ver["total_tokens"],
            },
        }
