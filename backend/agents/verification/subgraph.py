"""Independent LangGraph investigation subgraph for Verification Agent logical threads."""

import time
from typing import Any
from langgraph.graph import END, StateGraph

from agents.verification.prompts.system_prompt import VERIFICATION_AGENT_SYSTEM_PROMPT, SYSTEM_PROMPT_VERSION
from agents.verification.prompts.tool_guide import VERIFICATION_AGENT_TOOL_GUIDE, TOOL_GUIDE_VERSION
from agents.verification.state import InvestigationThreadState
from agents.verification.tools.registry import VerificationToolContext, VerificationToolRegistry
from app.core.config import get_settings
from app.core.exceptions import AgentExecutionLimitError
from app.core.logging import get_logger
from app.llm.base import LLMProviderAdapter
from app.llm.usage_tracker import LLMUsageTracker

logger = get_logger(__name__)


def build_investigation_subgraph(
    *,
    llm: LLMProviderAdapter,
    registry: VerificationToolRegistry,
    ctx: VerificationToolContext,
    usage_tracker: LLMUsageTracker,
    deadline_monotonic: float | None = None,
):
    """Compile an isolated LangGraph subgraph for one logical investigation thread."""
    settings = get_settings()
    deadline = (
        deadline_monotonic
        if deadline_monotonic is not None
        else (time.monotonic() + float(settings.verification_agent_execution_timeout_seconds))
    )
    system_instruction = (
        f"[Nidhara Verification Agent System Prompt v{SYSTEM_PROMPT_VERSION} | Tool Guide v{TOOL_GUIDE_VERSION}]\n\n"
        f"{VERIFICATION_AGENT_SYSTEM_PROMPT}\n\n"
        f"{VERIFICATION_AGENT_TOOL_GUIDE}"
    )
    tool_defs = registry.get_llm_tool_definitions()

    def reason_node(state: InvestigationThreadState) -> dict[str, Any]:
        if time.monotonic() > deadline:
            raise AgentExecutionLimitError(
                f"Bravest investigation thread '{state['thread_id']}' exceeded execution deadline."
            )
        if state["iterations"] >= settings.verification_agent_max_thread_iterations:
            return {
                "pending_tool_calls": [],
                "stop_action": "STOP_QUALIFIED",
                "status": "COMPLETED_QUALIFIED",
            }
        if state["tool_calls_count"] >= settings.verification_agent_max_tool_calls:
            return {
                "pending_tool_calls": [],
                "stop_action": "STOP_QUALIFIED",
                "status": "COMPLETED_QUALIFIED",
            }

        next_iter = state["iterations"] + 1
        response = llm.generate_with_tools(
            system_instruction=system_instruction,
            messages=state["messages"],
            tools=tool_defs,
        )
        usage_tracker.record_usage(
            workflow_id=ctx.workflow_id,
            business_id=ctx.business_id,
            provider=response.provider,
            model=response.model,
            usage=response.usage,
            agent_name="verification_agent",
        )

        tc_dicts = [tc.model_dump() for tc in response.tool_calls]
        assistant_msg: dict[str, Any] = {
            "role": "assistant",
            "content": response.text,
            "tool_calls": tc_dicts,
        }
        return {
            "messages": [*state["messages"], assistant_msg],
            "pending_tool_calls": tc_dicts,
            "iterations": next_iter,
        }

    def execute_tools_node(state: InvestigationThreadState) -> dict[str, Any]:
        tool_results: list[dict[str, Any]] = []
        calls_executed = 0

        for tc in state["pending_tool_calls"]:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AgentExecutionLimitError(
                    f"Bravest investigation thread '{state['thread_id']}' exceeded execution deadline."
                )
            if state["tool_calls_count"] + calls_executed >= settings.verification_agent_max_tool_calls:
                break
            result = registry.execute(
                ctx=ctx,
                tool_name=tc["name"],
                raw_args=tc.get("arguments", {}),
                iteration=state["iterations"],
                timeout_seconds=min(float(settings.verification_agent_tool_timeout_seconds), remaining),
            )
            tool_results.append(
                {
                    "id": tc["id"],
                    "name": tc["name"],
                    "response": result,
                }
            )
            calls_executed += 1

        tool_msg = {"role": "tool", "tool_results": tool_results}
        return {
            "messages": [*state["messages"], tool_msg],
            "pending_tool_calls": [],
            "tool_calls_count": state["tool_calls_count"] + calls_executed,
            "visited_nodes": sorted(ctx.visited_nodes),
            "visited_relationships": sorted(ctx.visited_relationships),
            "retrieved_evidence_refs": sorted(ctx.retrieved_evidence_refs),
            "tool_execution_ids": list(ctx.tool_execution_ids),
            "clarification_requested": ctx.clarification_requested,
            "pending_clarification_id": ctx.pending_clarification_id,
            "evidence_challenge_requested": ctx.evidence_challenge_requested,
            "pending_evidence_message_id": ctx.pending_evidence_message_id,
            "escalated_for_review": ctx.escalated_for_review,
            "stop_action": ctx.stop_action,
        }

    def finalize_thread_node(state: InvestigationThreadState) -> dict[str, Any]:
        status = state.get("status", "COMPLETED")
        if state["escalated_for_review"]:
            status = "ESCALATED"
        elif state["clarification_requested"]:
            status = "AWAITING_CLARIFICATION"
        elif state["evidence_challenge_requested"]:
            status = "AWAITING_EVIDENCE_RESPONSE"
        elif state.get("stop_action") == "STOP_QUALIFIED":
            status = "COMPLETED_QUALIFIED"
        elif status == "RUNNING":
            status = "COMPLETED"

        if state.get("task_id"):
            ctx.audit_service.update_task_status(
                business_id=ctx.business_id,
                task_id=state["task_id"],
                status=status,
                outcome_summary=(
                    f"Thread {state['thread_type']} finished with status={status}, "
                    f"visited_nodes={len(state['visited_nodes'])}, "
                    f"visited_rels={len(state['visited_relationships'])}."
                ),
            )
        return {"status": status}

    def route_after_reason(state: InvestigationThreadState) -> str:
        if state["pending_tool_calls"]:
            return "execute_tools"
        return "finalize_thread"

    def route_after_tools(state: InvestigationThreadState) -> str:
        if state["escalated_for_review"] or state["clarification_requested"] or state["evidence_challenge_requested"]:
            return "finalize_thread"
        if state.get("stop_action") == "STOP_QUALIFIED":
            return "finalize_thread"
        return "reason"

    graph = StateGraph(InvestigationThreadState)
    graph.add_node("reason", reason_node)
    graph.add_node("execute_tools", execute_tools_node)
    graph.add_node("finalize_thread", finalize_thread_node)

    graph.set_entry_point("reason")
    graph.add_conditional_edges(
        "reason",
        route_after_reason,
        {"execute_tools": "execute_tools", "finalize_thread": "finalize_thread"},
    )
    graph.add_conditional_edges(
        "execute_tools",
        route_after_tools,
        {"reason": "reason", "finalize_thread": "finalize_thread"},
    )
    graph.add_edge("finalize_thread", END)
    return graph.compile()
