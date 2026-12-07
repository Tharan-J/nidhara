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
        ev = self.get_workflow_totals(workflow_id, agent_name="evidence_agent")
        ver = self.get_workflow_totals(workflow_id, agent_name="verification_agent")
        case = self.get_workflow_totals(workflow_id, agent_name="case_agent")
        return {
            "evidence_agent": ev,
            "verification_agent": ver,
            "case_agent": case,
            "overall": {
                "prompt_tokens": ev["prompt_tokens"] + ver["prompt_tokens"] + case["prompt_tokens"],
                "completion_tokens": ev["completion_tokens"] + ver["completion_tokens"] + case["completion_tokens"],
                "cached_tokens": ev["cached_tokens"] + ver["cached_tokens"] + case["cached_tokens"],
                "total_tokens": ev["total_tokens"] + ver["total_tokens"] + case["total_tokens"],
            },
        }
