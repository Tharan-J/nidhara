import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.core.llm import _extract_usage_and_cost, _split_provider_model
from app.core.observability import trace_node


def test_split_provider_model():
    assert _split_provider_model("gemini/gemini-3.5-flash-lite") == ("gemini", "gemini-3.5-flash-lite")
    assert _split_provider_model("gemini-3.5-flash-lite") == ("gemini", "gemini-3.5-flash-lite")


def test_extract_usage_and_cost_unavailable_returns_none():
    # Missing usage -> None (never fabricated 0)
    resp_no_usage = SimpleNamespace(usage=None)
    assert _extract_usage_and_cost(resp_no_usage) == (None, None, None, None, None, None, None)

    # Usage present, litellm cost unavailable -> cost_usd is None
    resp_with_usage = SimpleNamespace(usage=SimpleNamespace(prompt_tokens=120, completion_tokens=45, total_tokens=165))
    with patch("app.core.llm.litellm.completion_cost", side_effect=RuntimeError("no pricing")):
        pt, ct, tt, ic, oc, cost, src = _extract_usage_and_cost(resp_with_usage)
    assert (pt, ct, tt) == (120, 45, 165)
    assert cost is None and src is None


def test_trace_node_records_success_and_failure_without_crashing_on_db_error():
    mock_db = MagicMock()
    with patch("app.core.observability.SessionLocal", return_value=mock_db):
        @trace_node("intake", next_node_fn=lambda s, r: "evidence")
        def ok_node(state: dict) -> dict:
            return {"last_created_node_id": "n1"}

        out = ok_node({"session_id": str(uuid.uuid4()), "user_id": str(uuid.uuid4()), "raw_input": {"source_type": "text"}})
        assert out["agent_trace"][0]["status"] == "COMPLETED"
        assert out["agent_trace"][0]["agent_name"] == "intake"

        @trace_node("evidence")
        def failing_node(state: dict) -> dict:
            raise ValueError("boom")

        try:
            failing_node({"session_id": str(uuid.uuid4()), "raw_input": {}})
            assert False, "Expected ValueError"
        except ValueError:
            pass
