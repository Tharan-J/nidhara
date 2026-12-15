"""Safe unit tests for evaluation/runner.py (no live Gemini or DB writes)."""

import unittest

from evaluation.runner import (
    AgentExecutionBoundary,
    EvaluatorBoundary,
    validate_live_prerequisites,
)


class _DummyResponse:
    def __init__(self, status_code: int, data: dict):
        self.status_code = status_code
        self._data = data
        self.text = str(data)

    def json(self):
        return self._data


class _DummyHealthClient:
    def get(self, url: str, **kwargs):
        if url == "/api/v1/health":
            return _DummyResponse(200, {"status": "ok", "postgres": "ok", "neo4j": "ok"})
        return _DummyResponse(404, {})

    def post(self, url: str, **kwargs):
        raise AssertionError("Safe unit test must not call POST")


class TestEvaluationRunnerSafety(unittest.TestCase):
    def test_scoped_intake_isolation_and_no_disk_mutation(self):
        boundary = AgentExecutionBoundary(_DummyHealthClient())
        pkg_a = boundary.load_scoped_intake("S01", "eval_run_a")
        pkg_b = boundary.load_scoped_intake("S01", "eval_run_b")

        self.assertEqual(pkg_a.metadata.business_id, "biz_s01_eval_run_a")
        self.assertEqual(pkg_b.metadata.business_id, "biz_s01_eval_run_b")
        self.assertNotEqual(pkg_a.metadata.workflow_id, pkg_b.metadata.workflow_id)
        self.assertEqual(pkg_a.business_profile.business_id, pkg_a.metadata.business_id)
        self.assertFalse(boundary.ground_truth_loaded_during_agent_exec)

    def test_payload_isolation_rejects_ground_truth_tokens(self):
        boundary = AgentExecutionBoundary(_DummyHealthClient())
        pkg = boundary.load_scoped_intake("S08", "eval_run_1")
        clean_payload = {"intake_package": pkg.model_dump(mode="json")}
        self.assertTrue(boundary.verify_payload_isolation(clean_payload))

        tainted = {"intake_package": {"notes": "expected_findings leaked"}}
        self.assertFalse(boundary.verify_payload_isolation(tainted))

    def test_evaluator_boundary_loads_ground_truth_separately(self):
        gt = EvaluatorBoundary.load_ground_truth("S02")
        self.assertEqual(gt["scenario_id"], "S02")
        self.assertFalse(gt["economic_events"]["invoice_level_allocation_established"])

    def test_live_prerequisites_check(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        fake_settings = SimpleNamespace(
            gemini_api_key="test-key",
            gemini_api_key_general="test-key",
            gemini_model="gemini-3.5-flash-lite",
        )
        with patch("evaluation.runner.get_settings", return_value=fake_settings):
            res = validate_live_prerequisites(_DummyHealthClient())
        self.assertEqual(res["gemini_model"], "gemini-3.5-flash-lite")
        self.assertTrue(res["gemini_key_configured"])
        self.assertEqual(res["health"]["postgres"], "ok")
        self.assertEqual(res["health"]["neo4j"], "ok")

    def test_token_attribution_no_double_counting(self):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from app.db.base import Base
        from app.llm.base import TokenUsage
        from app.llm.usage_tracker import LLMUsageTracker

        engine = create_engine("sqlite:///:memory:", future=True)
        Base.metadata.create_all(bind=engine)
        Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
        with Session() as db:
            tracker = LLMUsageTracker(db)
            tracker.record_usage(
                workflow_id="wf_tok",
                business_id="biz_tok",
                provider="gemini",
                model="gemini-3.5-flash-lite",
                usage=TokenUsage(prompt_tokens=100, completion_tokens=20, total_tokens=120),
                agent_name="evidence_agent",
            )
            tracker.record_usage(
                workflow_id="wf_tok",
                business_id="biz_tok",
                provider="gemini",
                model="gemini-3.5-flash-lite",
                usage=TokenUsage(prompt_tokens=300, completion_tokens=50, total_tokens=350),
                agent_name="verification_agent",
            )
            db.flush()

            breakdown = tracker.get_workflow_breakdown("wf_tok")
            self.assertEqual(breakdown["evidence_agent"], {"prompt_tokens": 100, "completion_tokens": 20, "cached_tokens": 0, "total_tokens": 120})
            self.assertEqual(breakdown["verification_agent"], {"prompt_tokens": 300, "completion_tokens": 50, "cached_tokens": 0, "total_tokens": 350})
            self.assertEqual(breakdown["overall"], {"prompt_tokens": 400, "completion_tokens": 70, "cached_tokens": 0, "total_tokens": 470})


if __name__ == "__main__":
    unittest.main()
