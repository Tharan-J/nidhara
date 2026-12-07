"""Tests for shared Gemini HTTP timeout, Neo4j query timeout, and deadlines across all 3 agents."""

from datetime import datetime, timezone
import time
import unittest
from unittest.mock import MagicMock, patch
from neo4j import Query
from pydantic import BaseModel
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from agents.evidence.graph_flow import build_evidence_agent_graph
from agents.evidence.tools.registry import ToolContext, ToolPermission, ToolRegistry, ToolSpec
from agents.verification.runtime import VerificationAgentRuntime
from agents.verification.tools.registry import (
    VerificationToolContext,
    VerificationToolRegistry,
    VerificationToolSpec,
)
from app.core.config import Settings
from app.core.exceptions import AgentExecutionLimitError
from app.db.base import Base
from app.db.models import (
    ToolExecutionTraceRecord,
    VerificationPackageRecord,
    VerificationRunRecord,
    VerificationToolExecutionRecord,
)
from app.graph.read_only import ReadOnlyEvidenceGraphReader
from app.llm.base import LLMProviderAdapter, LLMResponse, TokenUsage, ToolCallRequest, ToolDefinition
from app.llm.gemini_adapter import GeminiProviderAdapter, classify_gemini_error
from app.llm.usage_tracker import LLMUsageTracker
from app.services.verification_audit import VerificationAuditService


class _DummyArgs(BaseModel):
    x: str = "1"


class SharedTimeoutTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, autocommit=False, autoflush=False, expire_on_commit=False)
        self.db = self.SessionLocal()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_gemini_http_timeout_configuration_and_error_classification(self) -> None:
        settings = Settings(gemini_api_key="test-key", gemini_request_timeout_seconds=12.5)
        with (
            patch("app.llm.gemini_adapter.get_settings", return_value=settings),
            patch("app.llm.gemini_adapter.genai.Client") as mock_client_cls,
        ):
            GeminiProviderAdapter()
            mock_client_cls.assert_called_once()
            http_opts = mock_client_cls.call_args.kwargs["http_options"]
            self.assertEqual(http_opts.timeout, 12500)

        cls = classify_gemini_error(TimeoutError("Read timed out"))
        self.assertTrue(cls.retryable)

    def test_neo4j_native_query_timeout_and_session_cleanup(self) -> None:
        mock_session = MagicMock()
        mock_session.run.return_value = []
        mock_driver = MagicMock()
        mock_driver.session.return_value.__enter__.return_value = mock_session
        mock_client = MagicMock()
        mock_client.driver = mock_driver
        mock_client.database = "neo4j"

        reader = ReadOnlyEvidenceGraphReader(mock_client, query_timeout_seconds=9.5)
        reader.search_nodes(business_id="biz_1", graph_version="v1", limit=10)

        called_query = mock_session.run.call_args.args[0]
        self.assertIsInstance(called_query, Query)
        self.assertEqual(called_query.timeout, 9.5)
        mock_driver.session.return_value.__exit__.assert_called_once()

    def test_evidence_agent_tool_timeout_and_deadline(self) -> None:
        reg = ToolRegistry()
        reg.register(
            ToolSpec(
                name="slow_tool",
                description="Simulates timeout",
                permission=ToolPermission.READ,
                input_model=_DummyArgs,
                handler=lambda _ctx, _args: (_ for _ in ()).throw(TimeoutError("Neo4j query timeout")),
            )
        )
        ctx = ToolContext(
            workflow_id="wf_ev_1",
            business_id="biz_1",
            db=self.db,
            intake=MagicMock(),
            graph_repo=MagicMock(),
            classification_policy=MagicMock(),
            reconciliation_service=MagicMock(),
            orchestrator=MagicMock(),
            tool_timeout_seconds=1.0,
        )
        res = reg.execute(ctx=ctx, tool_name="slow_tool", raw_args={"x": "1"}, iteration=1)
        self.assertIn("timed out", res["error"])
        trace = self.db.scalar(select(ToolExecutionTraceRecord).where(ToolExecutionTraceRecord.workflow_id == "wf_ev_1"))
        self.assertIsNotNone(trace)
        self.assertEqual(trace.status, "TIMEOUT")

        class _NeverCalledLLM(LLMProviderAdapter):
            def generate_with_tools(self, *, system_instruction, messages, tools) -> LLMResponse:
                raise AssertionError("LLM should not be called after deadline expired")

        graph = build_evidence_agent_graph(
            llm=_NeverCalledLLM(),
            registry=reg,
            ctx=ctx,
            usage_tracker=LLMUsageTracker(self.db),
            deadline_monotonic=time.monotonic() - 1.0,
        )
        with self.assertRaises(AgentExecutionLimitError):
            graph.invoke(
                {
                    "workflow_id": "wf_ev_1",
                    "business_id": "biz_1",
                    "messages": [],
                    "pending_tool_calls": [],
                    "iterations": 0,
                    "tool_calls_count": 0,
                    "status": "RUNNING",
                    "graph_version": "v1",
                    "clarification_requested": False,
                    "pending_clarification_id": None,
                    "verification_submitted": False,
                    "cross_exam_submitted": False,
                    "error_message": None,
                }
            )

    def test_bravest_tool_timeout_and_overall_deadline(self) -> None:
        vreg = VerificationToolRegistry()
        vreg.register(
            VerificationToolSpec(
                name="slow_read",
                description="Simulates timeout",
                permission=ToolPermission.READ,
                input_model=_DummyArgs,
                handler=lambda _ctx, _args: (_ for _ in ()).throw(TimeoutError("Neo4j query timeout")),
            )
        )
        audit_svc = VerificationAuditService(self.db)
        vctx = VerificationToolContext(
            verification_id="ver_t1",
            workflow_id="wf_t1",
            business_id="biz_t1",
            graph_version="v1",
            db=self.db,
            graph_reader=MagicMock(),
            audit_service=audit_svc,
            tool_timeout_seconds=1.0,
        )
        # Seed parent verification run for FK
        self.db.add(
            VerificationRunRecord(
                verification_id="ver_t1",
                workflow_id="wf_t1",
                business_id="biz_t1",
                graph_version="v1",
                status="RUNNING",
            )
        )
        self.db.flush()
        vres = vreg.execute(ctx=vctx, tool_name="slow_read", raw_args={"x": "1"}, iteration=1)
        self.assertIn("timed out", vres["error"])
        vtrace = self.db.scalar(
            select(VerificationToolExecutionRecord).where(VerificationToolExecutionRecord.verification_id == "ver_t1")
        )
        self.assertIsNotNone(vtrace)
        self.assertEqual(vtrace.status, "TIMEOUT")

        # Bravest overall execution deadline marks run FAILED (never COMPLETED)
        self.db.add(
            VerificationPackageRecord(
                workflow_id="wf_t2",
                business_id="biz_t1",
                graph_version="v1",
                package_json={"business_id": "biz_t1", "workflow_id": "wf_t2", "graph_version": "v1"},
            )
        )
        self.db.commit()

        mock_neo4j = MagicMock()
        vruntime = VerificationAgentRuntime(self.db, mock_neo4j)
        with self.assertRaises(AgentExecutionLimitError):
            vruntime.start(
                workflow_id="wf_t2",
                llm=MagicMock(),
                deadline_monotonic=time.monotonic() - 1.0,
            )
        failed_run = self.db.scalar(
            select(VerificationRunRecord).where(VerificationRunRecord.workflow_id == "wf_t2")
        )
        self.assertIsNotNone(failed_run)
        self.assertEqual(failed_run.status, "FAILED")


if __name__ == "__main__":
    unittest.main()
