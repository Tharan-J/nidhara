"""GlobalResourceManager for cross-agent budget, execution, and rework limits."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any
from sqlalchemy.orm import Session

from app.llm.usage_tracker import LLMUsageTracker
from app.schemas.global_workflow import GlobalWorkflowContract


class BudgetExceededError(RuntimeError):
    """Raised when a global workflow exceeds its token, execution, or rework budget."""


@dataclass(frozen=True)
class ResourceLimits:
    max_rework_cycles: int = int(os.environ.get("MAX_REWORK_CYCLES", "2"))
    max_agent_executions: int = int(os.environ.get("MAX_AGENT_EXECUTIONS", "15"))
    max_llm_calls_per_execution: int = int(os.environ.get("MAX_LLM_CALLS_PER_EXECUTION", "10"))
    max_tokens_per_workflow: int = int(os.environ.get("MAX_TOKENS_PER_WORKFLOW", "100000"))
    max_cost_per_workflow_usd: float | None = (
        float(os.environ["MAX_COST_PER_WORKFLOW_USD"])
        if os.environ.get("MAX_COST_PER_WORKFLOW_USD")
        else None
    )
    max_transient_retries: int = int(os.environ.get("MAX_TRANSIENT_RETRIES", "2"))


class GlobalResourceManager:
    """Enforces cross-agent execution limits and aggregates provider-reported usage."""

    def __init__(self, limits: ResourceLimits | None = None) -> None:
        self.limits = limits or ResourceLimits()

    def check_dispatch_budget(
        self,
        workflow: GlobalWorkflowContract,
        *,
        rework_cycles: int = 0,
    ) -> None:
        if workflow.execution_count >= self.limits.max_agent_executions:
            raise BudgetExceededError(
                f"Execution limit reached ({workflow.execution_count}/{self.limits.max_agent_executions})"
            )
        effective_limit = min(workflow.token_budget_limit, self.limits.max_tokens_per_workflow)
        if workflow.tokens_used >= effective_limit:
            raise BudgetExceededError(
                f"Token budget exceeded ({workflow.tokens_used}/{effective_limit})"
            )
        if rework_cycles > self.limits.max_rework_cycles:
            raise BudgetExceededError(
                f"Rework cycle limit reached ({rework_cycles}/{self.limits.max_rework_cycles})"
            )

    def aggregate_workflow_usage(
        self,
        db: Session,
        *,
        global_workflow_id: str,
        local_workflow_ids: list[str],
    ) -> dict[str, Any]:
        tracker = LLMUsageTracker(db)
        by_agent: dict[str, dict[str, Any]] = {}
        total_prompt = 0
        total_completion = 0
        total_tokens = 0
        seen_wf_ids = list(dict.fromkeys([w for w in local_workflow_ids if w]))

        for wf_id in seen_wf_ids:
            for agent_name in ("EVIDENCE_AGENT", "VERIFICATION_AGENT", "CASE_AGENT"):
                totals = tracker.get_workflow_totals(wf_id, agent_name=agent_name)
                if totals.get("total_tokens", 0) > 0:
                    entry = by_agent.setdefault(
                        agent_name,
                        {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
                    )
                    entry["prompt_tokens"] += totals.get("prompt_tokens", 0)
                    entry["completion_tokens"] += totals.get("completion_tokens", 0)
                    entry["total_tokens"] += totals.get("total_tokens", 0)
                    total_prompt += totals.get("prompt_tokens", 0)
                    total_completion += totals.get("completion_tokens", 0)
                    total_tokens += totals.get("total_tokens", 0)

        return {
            "global_workflow_id": global_workflow_id,
            "prompt_tokens": total_prompt,
            "completion_tokens": total_completion,
            "total_tokens": total_tokens,
            "estimated_cost_usd": None,
            "cost_status": "UNKNOWN_PRICING_UNCONFIGURED",
            "by_agent": by_agent,
        }
