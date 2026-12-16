import logging
from typing import Any
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg_pool import ConnectionPool

from app.core.config import settings
from app.schemas.state import AgentFlowState
from app.agents.intake import intake_node
from app.agents.evidence import evidence_node
from app.agents.readiness_coach import readiness_coach_node
from app.agents.receivables_monitor import receivables_monitor_node
from app.agents.lsp import lsp_node
from app.services.business_intelligence import business_intelligence_node

logger = logging.getLogger(__name__)

_pool: ConnectionPool | None = None


def get_connection_pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = ConnectionPool(
            conninfo=settings.DATABASE_URL,
            max_size=10,
            kwargs={"autocommit": True, "prepare_threshold": 0},
        )
    return _pool


def setup_checkpointer() -> None:
    pool = get_connection_pool()
    checkpointer = PostgresSaver(pool)
    checkpointer.setup()


def _route_entry(state: dict[str, Any]) -> str:
    wf_type = state.get("workflow_type") or "msme_credit_readiness"
    if wf_type == "business_intelligence":
        return "business_intelligence"
    if wf_type == "loan_assessment":
        return "lsp"
    if wf_type == "receivables_analysis":
        return "receivables_monitor"
    if wf_type in ("collection_processing", "transaction_ingest"):
        return "evidence"
    return "intake"


def _route_after_readiness(state: dict[str, Any]) -> str:
    if state.get("pending_clarifications"):
        return "intake"
    wf_type = state.get("workflow_type") or "msme_credit_readiness"
    raw_input = state.get("raw_input") or {}
    if wf_type in ("collection_processing", "msme_credit_readiness") or raw_input.get("is_credit_tx"):
        return "receivables_monitor"
    return END


def _route_after_receivables(state: dict[str, Any]) -> str:
    wf_type = state.get("workflow_type") or "msme_credit_readiness"
    if wf_type == "msme_credit_readiness":
        return "lsp"
    return END


def build_orchestrator_graph(with_checkpointer: bool = True):
    builder = StateGraph(AgentFlowState)

    builder.add_node("intake", intake_node)
    builder.add_node("evidence", evidence_node)
    builder.add_node("readiness_coach", readiness_coach_node)
    builder.add_node("receivables_monitor", receivables_monitor_node)
    builder.add_node("business_intelligence", business_intelligence_node)
    builder.add_node("lsp", lsp_node)

    builder.set_conditional_entry_point(
        _route_entry,
        {
            "intake": "intake",
            "evidence": "evidence",
            "receivables_monitor": "receivables_monitor",
            "business_intelligence": "business_intelligence",
            "lsp": "lsp",
        },
    )

    builder.add_edge("intake", "evidence")
    builder.add_edge("evidence", "readiness_coach")
    builder.add_conditional_edges(
        "readiness_coach",
        _route_after_readiness,
        {
            "intake": "intake",
            "receivables_monitor": "receivables_monitor",
            END: END,
        },
    )
    builder.add_conditional_edges(
        "receivables_monitor",
        _route_after_receivables,
        {
            "lsp": "lsp",
            END: END,
        },
    )
    builder.add_edge("business_intelligence", END)
    builder.add_edge("lsp", END)

    if with_checkpointer:
        checkpointer = PostgresSaver(get_connection_pool())
        return builder.compile(checkpointer=checkpointer)
    return builder.compile()
