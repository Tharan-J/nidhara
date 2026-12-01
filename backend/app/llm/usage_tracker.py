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
    ) -> LLMUsageRecord:
        record = LLMUsageRecord(
            workflow_id=workflow_id,
            business_id=business_id,
            provider=provider,
            model=model,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            total_tokens=usage.total_tokens,
        )
        self.db.add(record)
        self.db.flush()
        return record

    def get_workflow_totals(self, workflow_id: str) -> dict[str, int]:
        stmt = select(
            func.coalesce(func.sum(LLMUsageRecord.prompt_tokens), 0),
            func.coalesce(func.sum(LLMUsageRecord.completion_tokens), 0),
            func.coalesce(func.sum(LLMUsageRecord.total_tokens), 0),
        ).where(LLMUsageRecord.workflow_id == workflow_id)
        row = self.db.execute(stmt).one()
        return {
            "prompt_tokens": int(row[0]),
            "completion_tokens": int(row[1]),
            "total_tokens": int(row[2]),
        }
