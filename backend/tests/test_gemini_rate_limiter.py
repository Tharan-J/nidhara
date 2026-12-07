"""Focused tests for GeminiRateLimiter and GeminiProviderAdapter retry handling."""

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import unittest

from app.core.exceptions import LLMProviderError
from app.llm.gemini_adapter import (
    GeminiProviderAdapter,
    GeminiRateLimiter,
    classify_gemini_error,
    get_shared_gemini_rate_limiter,
    reset_shared_gemini_rate_limiter_for_tests,
)


class _FakeClock:
    def __init__(self) -> None:
        self.now = 100.0
        self.sleeps: list[float] = []

    def time(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class _FakeAPIError(Exception):
    def __init__(self, code: int, message: str, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.details = details


class _FakeModels:
    def __init__(self, outcomes: list[object]):
        self._outcomes = list(outcomes)
        self.calls = 0

    def generate_content(self, **kwargs):
        self.calls += 1
        item = self._outcomes.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class _FakeGenAIClient:
    def __init__(self, outcomes: list[object]):
        self.models = _FakeModels(outcomes)


def _ok_response(text: str = "OK"):
    part = SimpleNamespace(text=text, function_call=None)
    cand = SimpleNamespace(content=SimpleNamespace(parts=[part]))
    usage = SimpleNamespace(prompt_token_count=10, candidates_token_count=2, total_token_count=12)
    return SimpleNamespace(candidates=[cand], usage_metadata=usage)


class TestGeminiRateLimiterAndRetry(unittest.TestCase):
    def tearDown(self) -> None:
        reset_shared_gemini_rate_limiter_for_tests(None)

    def test_shared_limiter_singleton_and_concurrent_spacing(self):
        l1 = get_shared_gemini_rate_limiter()
        l2 = get_shared_gemini_rate_limiter()
        self.assertIs(l1, l2)

        # Concurrent threads reserving slots on a fast test limiter
        import time
        recorded_times: list[float] = []
        limiter = GeminiRateLimiter(max_requests_per_minute=10, min_interval_seconds=0.05)

        def _worker():
            limiter.acquire()
            recorded_times.append(time.monotonic())

        with ThreadPoolExecutor(max_workers=4) as ex:
            list(ex.map(lambda _: _worker(), range(4)))

        self.assertEqual(limiter.total_requests, 4)
        recorded_times.sort()
        for i in range(1, len(recorded_times)):
            self.assertGreaterEqual(recorded_times[i] - recorded_times[i - 1], 0.049)

    def test_max_rpm_rolling_window_enforced(self):
        clk = _FakeClock()
        limiter = GeminiRateLimiter(
            max_requests_per_minute=3,
            min_interval_seconds=6.0,
            clock=clk.time,
            sleeper=clk.sleep,
        )
        # 3 requests at t=100, 106, 112 (spaced by 6s)
        w1 = limiter.acquire()
        clk.now = 106.0
        w2 = limiter.acquire()
        clk.now = 112.0
        w3 = limiter.acquire()
        self.assertEqual((w1, w2, w3), (0.0, 0.0, 0.0))

        # 4th request at t=118 must wait until t=160 (60s after t=100)
        clk.now = 118.0
        w4 = limiter.acquire()
        self.assertAlmostEqual(w4, 42.0, places=3)

    def test_retry_delay_and_quota_classification(self):
        err_rpm = _FakeAPIError(
            429,
            "429 RESOURCE_EXHAUSTED",
            details={
                "error": {
                    "code": 429,
                    "details": [
                        {"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"}]},
                        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "14s"},
                    ],
                }
            },
        )
        c1 = classify_gemini_error(err_rpm)
        self.assertTrue(c1.retryable)
        self.assertEqual(c1.status_code, 429)
        self.assertEqual(c1.quota_id, "GenerateRequestsPerMinutePerProjectPerModel-FreeTier")
        self.assertEqual(c1.google_retry_delay_s, 14.0)

        err_daily = _FakeAPIError(
            429,
            "429 RESOURCE_EXHAUSTED",
            details={
                "error": {
                    "code": 429,
                    "details": [
                        {"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]},
                    ],
                }
            },
        )
        c2 = classify_gemini_error(err_daily)
        self.assertFalse(c2.retryable)
        self.assertEqual(c2.error_category, "daily_or_billing_quota")

    def test_tpm_429_with_billing_boilerplate_is_retryable(self):
        clk = _FakeClock()
        limiter = GeminiRateLimiter(max_requests_per_minute=10, min_interval_seconds=0.0, clock=clk.time, sleeper=clk.sleep)
        err_tpm = _FakeAPIError(
            429,
            "You exceeded your current quota, please check your plan and billing details. "
            "Quota exceeded for metric: generativelanguage.googleapis.com/generate_content_free_tier_input_token_count, "
            "limit: 250000, model: gemini-3.5-flash-lite. Please retry in 3.34s.",
            details={
                "error": {
                    "code": 429,
                    "details": [
                        {
                            "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                            "violations": [{"quotaId": "GenerateContentInputTokensPerModelPerMinute-FreeTier"}],
                        },
                        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "3s"},
                    ],
                }
            },
        )
        c = classify_gemini_error(err_tpm)
        self.assertTrue(c.retryable)
        self.assertEqual(c.error_category, "transient_rate_limit")
        self.assertEqual(c.google_retry_delay_s, 3.0)

        fake_client = _FakeGenAIClient([err_tpm, _ok_response("TPM recovered")])
        adapter = GeminiProviderAdapter(rate_limiter=limiter, client=fake_client, sleeper=clk.sleep)
        resp = adapter.generate_with_tools(
            system_instruction="sys",
            messages=[{"role": "user", "content": "hi"}],
            tools=[],
        )
        self.assertEqual(resp.text, "TPM recovered")
        self.assertEqual(resp.retry_count, 1)
        self.assertEqual(fake_client.models.calls, 2)
        self.assertGreaterEqual(clk.sleeps[0], 3.0)

    def test_permanent_daily_quota_not_retried_and_carries_category(self):
        clk = _FakeClock()
        limiter = GeminiRateLimiter(max_requests_per_minute=10, min_interval_seconds=0.0, clock=clk.time, sleeper=clk.sleep)
        err_daily = _FakeAPIError(
            429,
            "You exceeded your current quota, please check your plan and billing details.",
            details={
                "error": {
                    "code": 429,
                    "details": [
                        {
                            "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                            "violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}],
                        }
                    ],
                }
            },
        )
        fake_client = _FakeGenAIClient([err_daily, _ok_response("Should not reach")])
        adapter = GeminiProviderAdapter(rate_limiter=limiter, client=fake_client, sleeper=clk.sleep)
        with self.assertRaises(LLMProviderError) as ctx:
            adapter.generate_with_tools(
                system_instruction="sys",
                messages=[{"role": "user", "content": "hi"}],
                tools=[],
            )
        self.assertEqual(fake_client.models.calls, 1)
        self.assertEqual(getattr(ctx.exception, "error_category", None), "daily_or_billing_quota")
        self.assertEqual(getattr(ctx.exception, "retry_count", None), 0)

    def test_successful_retry_after_transient_429(self):
        clk = _FakeClock()
        limiter = GeminiRateLimiter(max_requests_per_minute=10, min_interval_seconds=0.0, clock=clk.time, sleeper=clk.sleep)
        err_429 = _FakeAPIError(
            429,
            "Rate limit; Please retry in 5s",
            details={"error": {"code": 429, "details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "5s"}]}},
        )
        fake_client = _FakeGenAIClient([err_429, _ok_response("Recovered")])
        adapter = GeminiProviderAdapter(rate_limiter=limiter, client=fake_client, sleeper=clk.sleep)

        resp = adapter.generate_with_tools(
            system_instruction="sys",
            messages=[{"role": "user", "content": "hi"}],
            tools=[],
        )
        self.assertEqual(resp.text, "Recovered")
        self.assertEqual(fake_client.models.calls, 2)
        self.assertGreaterEqual(clk.sleeps[0], 5.0)

    def test_bounded_retry_count_stops_after_4_retries(self):
        clk = _FakeClock()
        limiter = GeminiRateLimiter(max_requests_per_minute=10, min_interval_seconds=0.0, clock=clk.time, sleeper=clk.sleep)
        err_503 = _FakeAPIError(503, "503 UNAVAILABLE")
        fake_client = _FakeGenAIClient([err_503] * 10)
        adapter = GeminiProviderAdapter(rate_limiter=limiter, client=fake_client, sleeper=clk.sleep)

        with self.assertRaises(LLMProviderError):
            adapter.generate_with_tools(
                system_instruction="sys",
                messages=[{"role": "user", "content": "hi"}],
                tools=[],
            )
        # 1 initial + 4 retries = 5 total calls
        self.assertEqual(fake_client.models.calls, 5)

    def test_permanent_errors_not_retried(self):
        clk = _FakeClock()
        limiter = GeminiRateLimiter(max_requests_per_minute=10, min_interval_seconds=0.0, clock=clk.time, sleeper=clk.sleep)
        for code in (400, 401, 402, 403):
            fake_client = _FakeGenAIClient([_FakeAPIError(code, f"HTTP {code} error")])
            adapter = GeminiProviderAdapter(rate_limiter=limiter, client=fake_client, sleeper=clk.sleep)
            with self.assertRaises(LLMProviderError):
                adapter.generate_with_tools(
                    system_instruction="sys",
                    messages=[{"role": "user", "content": "hi"}],
                    tools=[],
                )
            self.assertEqual(fake_client.models.calls, 1)


if __name__ == "__main__":
    unittest.main()
