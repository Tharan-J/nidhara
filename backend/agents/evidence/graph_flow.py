"""LangGraph StateGraph definition for the Evidence Agent."""

from typing import Any
from langgraph.graph import END, StateGraph

from app.core.config import get_settings
from app.core.exceptions import AgentExecutionLimitError
from app.core.logging import get_logger
from app.llm.base import LLMProviderAdapter
from app.llm.usage_tracker import LLMUsageTracker
from agents.evidence.prompts.system_prompt import (
    EVIDENCE_AGENT_SYSTEM_PROMPT,
    SYSTEM_PROMPT_VERSION,
)
from agents.evidence.prompts.tool_guide import (
    EVIDENCE_AGENT_TOOL_GUIDE,
    TOOL_GUIDE_VERSION,
)
from agents.evidence.state import EvidenceAgentState
from agents.evidence.tools.registry import ToolContext, ToolRegistry

logger = get_logger(__name__)


def build_evidence_agent_graph(
    *,
    llm: LLMProviderAdapter,
    registry: ToolRegistry,
    ctx: ToolContext,
    usage_tracker: LLMUsageTracker,
):
    """Compile and return the LangGraph StateGraph for Evidence Agent execution."""
    settings = get_settings()
    system_instruction = (
        f"[System Prompt v{SYSTEM_PROMPT_VERSION} | Tool Guide v{TOOL_GUIDE_VERSION}]\n\n"
        f"{EVIDENCE_AGENT_SYSTEM_PROMPT}\n\n"
        f"{EVIDENCE_AGENT_TOOL_GUIDE}"
    )
    tool_defs = registry.get_llm_tool_definitions()

    def reason_node(state: EvidenceAgentState) -> dict[str, Any]:
        if state["iterations"] >= settings.evidence_agent_max_iterations:
            raise AgentExecutionLimitError(
                f"Exceeded max iterations ({settings.evidence_agent_max_iterations})."
            )
        if state["tool_calls_count"] >= settings.evidence_agent_max_tool_calls:
            raise AgentExecutionLimitError(
                f"Exceeded max tool calls ({settings.evidence_agent_max_tool_calls})."
            )

        next_iter = state["iterations"] + 1
        response = llm.generate_with_tools(
            system_instruction=system_instruction,
            messages=state["messages"],
            tools=tool_defs,
        )

        usage_tracker.record_usage(
            workflow_id=state["workflow_id"],
            business_id=state["business_id"],
            provider=response.provider,
            model=response.model,
            usage=response.usage,
            agent_name="evidence_agent",
        )

        tc_dicts = [tc.model_dump() for tc in response.tool_calls]
        assistant_msg: dict[str, Any] = {
            "role": "assistant",
            "content": response.text,
            "tool_calls": tc_dicts,
        }
        updated_messages = [*state["messages"], assistant_msg]

        logger.info(
            "evidence_agent_reason_step",
            workflow_id=state["workflow_id"],
            iteration=next_iter,
            tool_calls_requested=len(tc_dicts),
            total_tokens=response.usage.total_tokens,
        )

        return {
            "messages": updated_messages,
            "pending_tool_calls": tc_dicts,
            "iterations": next_iter,
        }

    def execute_tools_node(state: EvidenceAgentState) -> dict[str, Any]:
        tool_results: list[dict[str, Any]] = []
        calls_executed = 0

        for tc in state["pending_tool_calls"]:
            if state["tool_calls_count"] + calls_executed >= settings.evidence_agent_max_tool_calls:
                raise AgentExecutionLimitError(
                    f"Exceeded max tool calls ({settings.evidence_agent_max_tool_calls})."
                )
            result = registry.execute(
                ctx=ctx,
                tool_name=tc["name"],
                raw_args=tc.get("arguments", {}),
                iteration=state["iterations"],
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
            "graph_version": ctx.current_graph_version,
            "clarification_requested": ctx.clarification_requested,
            "pending_clarification_id": ctx.pending_clarification_id,
            "verification_submitted": ctx.verification_submitted,
            "cross_exam_submitted": ctx.cross_examination_response is not None,
        }

    def pause_for_clarification_node(state: EvidenceAgentState) -> dict[str, Any]:
        return {"status": "AWAITING_CLARIFICATION"}

    def finalize_node(state: EvidenceAgentState) -> dict[str, Any]:
        final_status = (
            "COMPLETED"
            if (state["verification_submitted"] or state.get("cross_exam_submitted"))
            else "PARTIAL"
        )
        return {"status": final_status}

    def route_after_reason(state: EvidenceAgentState) -> str:
        if state["pending_tool_calls"]:
            return "execute_tools"
        return "finalize"

    def route_after_tools(state: EvidenceAgentState) -> str:
        if state["verification_submitted"] or state.get("cross_exam_submitted"):
            return "finalize"
        if state["clarification_requested"]:
            return "pause_for_clarification"
        return "reason"

    graph = StateGraph(EvidenceAgentState)
    graph.add_node("reason", reason_node)
    graph.add_node("execute_tools", execute_tools_node)
    graph.add_node("pause_for_clarification", pause_for_clarification_node)
    graph.add_node("finalize", finalize_node)

    graph.set_entry_point("reason")
    graph.add_conditional_edges(
        "reason",
        route_after_reason,
        {"execute_tools": "execute_tools", "finalize": "finalize"},
    )
    graph.add_conditional_edges(
        "execute_tools",
        route_after_tools,
        {
            "reason": "reason",
            "pause_for_clarification": "pause_for_clarification",
            "finalize": "finalize",
        },
    )
    graph.add_edge("pause_for_clarification", END)
    graph.add_edge("finalize", END)

    return graph.compile()
