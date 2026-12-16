import logging
from contextlib import contextmanager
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


def build_orchestrator_graph(with_checkpointer: bool = True):
    builder = StateGraph(AgentFlowState)

    builder.add_node("intake", intake_node)
    builder.add_node("evidence", evidence_node)
    builder.add_node("readiness_coach", readiness_coach_node)
    builder.add_node("receivables_monitor", receivables_monitor_node)
    builder.add_node("lsp", lsp_node)

    builder.set_entry_point("intake")
    builder.add_edge("intake", "evidence")
    builder.add_edge("evidence", "readiness_coach")
    builder.add_conditional_edges(
        "readiness_coach",
        lambda s: "needs_clarification" if s.get("pending_clarifications") else "clear",
        {"needs_clarification": "intake", "clear": "receivables_monitor"},
    )
    builder.add_edge("receivables_monitor", "lsp")
    builder.add_edge("lsp", END)

    if with_checkpointer:
        checkpointer = PostgresSaver(get_connection_pool())
        return builder.compile(checkpointer=checkpointer)
    return builder.compile()
