"""LangGraph StateGraph definition for the Nidhara Intake Agent."""

import json
import threading
import time
from typing import Any, Callable
from langgraph.graph import END, StateGraph

from agents.intake.state import IntakeAgentState
from agents.intake.system_prompt import INTAKE_SYSTEM_PROMPT, INTAKE_SYSTEM_PROMPT_VERSION
from agents.intake.tools.registry import IntakeToolContext, IntakeToolRegistry
from app.core.config import get_settings
from app.core.exceptions import AgentExecutionLimitError, LLMProviderError
from app.core.logging import get_logger
from app.llm.base import LLMProviderAdapter, TokenUsage
from app.llm.usage_tracker import LLMUsageTracker
from app.services.intake.package_builder import IntakePackageBuilder
from app.services.intake.readiness_recovery import build_readiness_context

logger = get_logger(__name__)


def build_intake_agent_graph(
    *,
    llm: LLMProviderAdapter,
    registry: IntakeToolRegistry,
    ctx: IntakeToolContext,
    usage_tracker: LLMUsageTracker,
    deadline_monotonic: float | None = None,
    on_text_delta: Callable[[str], None] | None = None,
    cancel_event: threading.Event | None = None,
):
    """Compile and return the LangGraph StateGraph for a single Intake conversation turn."""
    settings = get_settings()
    deadline = (
        deadline_monotonic
        if deadline_monotonic is not None
        else (time.monotonic() + float(settings.intake_agent_execution_timeout_seconds))
    )
    tool_defs = registry.get_llm_tool_definitions()

    def build_system_instruction(state: IntakeAgentState) -> str:
        context_block = {
            "preferred_language": state["preferred_language"],
            "completeness": state["completeness_summary"],
            "readiness_evaluation": state.get("readiness_evaluation", {}),
            "known_facts_count": len(state["profile_snapshot"]),
            "profile_snapshot": state["profile_snapshot"][:40],
            "pending_clarifications": state["pending_clarifications"],
            "recent_documents": state["recent_documents"],
        }
        return (
            f"[System Prompt v{INTAKE_SYSTEM_PROMPT_VERSION}]\n\n"
            f"{INTAKE_SYSTEM_PROMPT}\n\n"
            f"CURRENT_CONTEXT:\n{json.dumps(context_block, ensure_ascii=False, default=str)}"
        )

    def reason_node(state: IntakeAgentState) -> dict[str, Any]:
        if time.monotonic() > deadline:
            raise AgentExecutionLimitError("Intake Agent exceeded turn execution deadline.")
        if state["iterations"] >= settings.intake_agent_max_iterations:
            raise AgentExecutionLimitError("Intake Agent exceeded max iterations for turn.")
        if state["tool_calls_count"] >= settings.intake_agent_max_tool_calls:
            raise AgentExecutionLimitError("Intake Agent exceeded max tool calls for turn.")

        next_iter = state["iterations"] + 1
        sys_inst = build_system_instruction(state)
        try:
            if on_text_delta is not None and hasattr(llm, "generate_with_tools_stream"):
                response = llm.generate_with_tools_stream(
                    system_instruction=sys_inst,
                    messages=state["messages"],
                    tools=tool_defs,
                    on_text_delta=on_text_delta,
                    cancel_event=cancel_event,
                )
            else:
                response = llm.generate_with_tools(
                    system_instruction=sys_inst,
                    messages=state["messages"],
                    tools=tool_defs,
                )
        except LLMProviderError as exc:
            error_category = getattr(exc, "error_category", "llm_provider_error")
            usage_tracker.record_usage(
                workflow_id=state["workflow_id"],
                business_id=state["business_id"],
                provider="gemini",
                model=settings.gemini_model,
                usage=TokenUsage(),
                agent_name="intake_agent",
                execution_id=state["session_id"],
                component=error_category,
                request_id=f"turn:{state['turn_id']}:iter:{next_iter}",
                status=f"FAILED:{error_category}",
            )
            raise

        usage_tracker.record_usage(
            workflow_id=state["workflow_id"],
            business_id=state["business_id"],
            provider=response.provider,
            model=response.model,
            usage=response.usage,
            agent_name="intake_agent",
            execution_id=state["session_id"],
            component="conversation_turn",
            request_id=f"turn:{state['turn_id']}:iter:{next_iter}",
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
            "reply_text": response.text or state["reply_text"],
        }

    def execute_tools_node(state: IntakeAgentState) -> dict[str, Any]:
        tool_results: list[dict[str, Any]] = []
        calls_executed = 0
        for tc in state["pending_tool_calls"]:
            if time.monotonic() > deadline:
                raise AgentExecutionLimitError("Intake Agent exceeded turn deadline during tool execution.")
            result = registry.execute(
                ctx=ctx,
                tool_name=tc["name"],
                raw_args=tc.get("arguments", {}),
                iteration=state["iterations"],
            )
            tool_results.append({"id": tc["id"], "name": tc["name"], "response": result})
            calls_executed += 1

        refreshed_facts = ctx.profile_service.get_current_facts(
            session_id=state["session_id"], business_id=state["business_id"]
        )
        refreshed_snapshot = [
            {
                "fact_id": f.fact_id,
                "domain": f.domain,
                "field_path": f.field_path,
                "value": f.value_json,
                "availability_status": f.availability_status,
                "source_type": f.source_type,
            }
            for f in refreshed_facts
        ]
        refreshed_completeness = ctx.profile_service.get_completeness_summary(
            session_id=state["session_id"], business_id=state["business_id"]
        )
        refreshed_readiness = IntakePackageBuilder(ctx.db).evaluate_readiness(
            session_id=state["session_id"], business_id=state["business_id"]
        )
        prev_recovered = (state.get("readiness_evaluation") or {}).get("recovered_facts") or []

        return {
            "messages": [*state["messages"], {"role": "tool", "tool_results": tool_results}],
            "profile_snapshot": refreshed_snapshot,
            "completeness_summary": refreshed_completeness,
            "readiness_evaluation": build_readiness_context(
                refreshed_readiness, recovered_facts=prev_recovered
            ),
            "pending_tool_calls": [],
            "tool_calls_count": state["tool_calls_count"] + calls_executed,
            "updated_fact_ids": list(ctx.updated_fact_ids),
            "requested_documents": list(ctx.requested_documents),
        }

    def finalize_node(state: IntakeAgentState) -> dict[str, Any]:
        return {
            "status": "ACTIVE",
            "updated_fact_ids": list(ctx.updated_fact_ids),
            "requested_documents": list(ctx.requested_documents),
        }

    def route_after_reason(state: IntakeAgentState) -> str:
        return "execute_tools" if state["pending_tool_calls"] else "finalize"

    graph = StateGraph(IntakeAgentState)
    graph.add_node("reason", reason_node)
    graph.add_node("execute_tools", execute_tools_node)
    graph.add_node("finalize", finalize_node)

    graph.set_entry_point("reason")
    graph.add_conditional_edges(
        "reason",
        route_after_reason,
        {"execute_tools": "execute_tools", "finalize": "finalize"},
    )
    graph.add_edge("execute_tools", "reason")
    graph.add_edge("finalize", END)

    return graph.compile()
