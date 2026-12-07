"""Gemini API provider adapter with process-local pacing and bounded retry."""

import base64
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
import random
import re
import threading
import time
from typing import Any, Callable
import uuid

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.core.config import get_settings
from app.core.exceptions import ConfigurationError, LLMProviderError
from app.core.logging import get_logger
from app.llm.base import (
    LLMProviderAdapter,
    LLMResponse,
    TokenUsage,
    ToolCallRequest,
    ToolDefinition,
)

logger = get_logger(__name__)

_RETRY_DELAY_RE = re.compile(r"(\d+(?:\.\d+)?)\s*s")
_QUOTA_ID_RE = re.compile(r"quotaId['\"]?\s*:\s*['\"]([^'\"]+)['\"]")
_RETRY_IN_RE = re.compile(r"retry in\s+(\d+(?:\.\d+)?)s", re.IGNORECASE)


class GeminiRateLimiter:
    """Thread-safe, process-local request rate limiter shared across all agents.

    Coordinates Evidence Agent and all Verification Agent worker threads within a
    single Python process by enforcing both a rolling 60-second request cap and a
    minimum interval between consecutive outgoing requests.

    Limitation: Because state is process-local, this limiter does not coordinate
    requests across multiple separate OS processes or containers.
    """

    def __init__(
        self,
        *,
        max_requests_per_minute: int = 10,
        min_interval_seconds: float = 6.0,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self._max_rpm = max(1, max_requests_per_minute)
        self._min_interval = max(0.0, min_interval_seconds)
        self._clock = clock
        self._sleeper = sleeper
        self._lock = threading.Lock()
        self._timestamps: deque[float] = deque()
        self._last_request_ts: float | None = None
        self.total_requests = 0
        self.total_wait_seconds = 0.0

    def acquire(self) -> float:
        """Reserve the next permitted request slot and sleep if required.

        Returns the number of seconds waited.
        """
        with self._lock:
            now = self._clock()
            while self._timestamps and (now - self._timestamps[0]) >= 60.0:
                self._timestamps.popleft()

            slot = now
            if self._last_request_ts is not None:
                slot = max(slot, self._last_request_ts + self._min_interval)

            if len(self._timestamps) >= self._max_rpm:
                slot = max(slot, self._timestamps[0] + 60.0)

            wait_s = max(0.0, slot - now)
            self._last_request_ts = slot
            self._timestamps.append(slot)
            while len(self._timestamps) > self._max_rpm:
                self._timestamps.popleft()
            self.total_requests += 1
            self.total_wait_seconds += wait_s

        if wait_s > 0.0:
            self._sleeper(wait_s)
        return wait_s


_LIMITER_LOCK = threading.Lock()
_SHARED_LIMITER: GeminiRateLimiter | None = None


def get_shared_gemini_rate_limiter() -> GeminiRateLimiter:
    """Return the process-wide shared GeminiRateLimiter singleton."""
    global _SHARED_LIMITER
    with _LIMITER_LOCK:
        if _SHARED_LIMITER is None:
            settings = get_settings()
            _SHARED_LIMITER = GeminiRateLimiter(
                max_requests_per_minute=settings.gemini_max_requests_per_minute,
                min_interval_seconds=settings.gemini_min_request_interval_seconds,
            )
        return _SHARED_LIMITER


def reset_shared_gemini_rate_limiter_for_tests(limiter: GeminiRateLimiter | None = None) -> None:
    """Reset the shared limiter singleton (for isolated unit tests only)."""
    global _SHARED_LIMITER
    with _LIMITER_LOCK:
        _SHARED_LIMITER = limiter


@dataclass
class GeminiErrorClassification:
    """Structured classification of a Gemini API failure."""

    status_code: int | None
    quota_id: str | None
    google_retry_delay_s: float | None
    retryable: bool
    reason: str
    error_category: str = "non_retryable_error"


def _parse_seconds(raw: Any) -> float | None:
    if isinstance(raw, (int, float)):
        return float(raw)
    if isinstance(raw, str):
        m = _RETRY_DELAY_RE.search(raw)
        if m:
            return float(m.group(1))
    return None


def classify_gemini_error(exc: Exception) -> GeminiErrorClassification:
    """Classify a Gemini SDK exception into retryable vs permanent failure."""
    status_code: int | None = getattr(exc, "code", None)
    if status_code is None:
        status_code = getattr(exc, "status_code", None)

    quota_id: str | None = None
    google_retry_delay_s: float | None = None

    details = getattr(exc, "details", None)
    detail_list: list[dict[str, Any]] = []
    if isinstance(details, dict):
        err_obj = details.get("error", details)
        if status_code is None and isinstance(err_obj.get("code"), int):
            status_code = err_obj["code"]
        raw_details = err_obj.get("details", [])
        if isinstance(raw_details, list):
            detail_list = [d for d in raw_details if isinstance(d, dict)]
    elif isinstance(details, list):
        detail_list = [d for d in details if isinstance(d, dict)]

    for item in detail_list:
        t = str(item.get("@type", ""))
        if "RetryInfo" in t and "retryDelay" in item:
            google_retry_delay_s = _parse_seconds(item["retryDelay"])
        elif "QuotaFailure" in t:
            for v in item.get("violations", []) or []:
                if isinstance(v, dict) and v.get("quotaId"):
                    quota_id = str(v["quotaId"])

    msg = str(exc)
    if status_code is None:
        m_code = re.search(r"\b(400|401|402|403|404|429|500|502|503|504)\b", msg)
        if m_code:
            status_code = int(m_code.group(1))
    if quota_id is None:
        m_q = _QUOTA_ID_RE.search(msg)
        if m_q:
            quota_id = m_q.group(1)
    if google_retry_delay_s is None:
        m_r = _RETRY_IN_RE.search(msg)
        if m_r:
            google_retry_delay_s = float(m_r.group(1))
        else:
            m_rd = re.search(r"retryDelay['\"]?\s*:\s*['\"]([^'\"]+)['\"]", msg)
            if m_rd:
                google_retry_delay_s = _parse_seconds(m_rd.group(1))

    # Non-retryable client/auth/billing errors
    if status_code in {400, 401, 402, 403, 404}:
        return GeminiErrorClassification(
            status_code=status_code,
            quota_id=quota_id,
            google_retry_delay_s=google_retry_delay_s,
            retryable=False,
            reason=f"Permanent HTTP {status_code} error",
            error_category="permanent_http_error",
        )

    if status_code == 429:
        q_lower = (quota_id or "").lower()
        msg_lower = msg.lower()
        is_per_minute = (
            "perminute" in q_lower
            or "per_minute" in q_lower
            or "per minute" in msg_lower
            or "rate limit" in msg_lower
        )
        is_daily_or_billing = (
            "perday" in q_lower
            or "per_day" in q_lower
            or "daily" in q_lower
            or "per day" in msg_lower
            or "daily limit" in msg_lower
            or "billing account" in msg_lower
            or "billing not enabled" in msg_lower
            or "limit: 0" in msg_lower
            or (
                "billing" in msg_lower
                and "check your plan and billing details" not in msg_lower
                and not is_per_minute
            )
        )
        if is_daily_or_billing:
            return GeminiErrorClassification(
                status_code=429,
                quota_id=quota_id,
                google_retry_delay_s=google_retry_delay_s,
                retryable=False,
                reason="Daily or billing quota exhausted; not retrying",
                error_category="daily_or_billing_quota",
            )
        return GeminiErrorClassification(
            status_code=429,
            quota_id=quota_id,
            google_retry_delay_s=google_retry_delay_s,
            retryable=True,
            reason="Transient 429 rate-limit exhausted",
            error_category="transient_rate_limit",
        )

    if status_code in {500, 502, 503, 504}:
        return GeminiErrorClassification(
            status_code=status_code,
            quota_id=quota_id,
            google_retry_delay_s=google_retry_delay_s,
            retryable=True,
            reason=f"Transient HTTP {status_code} server error",
            error_category="transient_server_error",
        )

    # Network-level transient failures
    if any(tok in type(exc).__name__ for tok in ("ConnectError", "Timeout", "ReadError", "RemoteProtocolError", "ProtocolError")) or "server disconnected" in msg.lower():
        return GeminiErrorClassification(
            status_code=status_code,
            quota_id=quota_id,
            google_retry_delay_s=google_retry_delay_s,
            retryable=True,
            reason=f"Transient network error: {type(exc).__name__}",
            error_category="transient_network_error",
        )

    return GeminiErrorClassification(
        status_code=status_code,
        quota_id=quota_id,
        google_retry_delay_s=google_retry_delay_s,
        retryable=False,
        reason="Non-retryable error",
        error_category="non_retryable_error",
    )


class GeminiProviderAdapter(LLMProviderAdapter):
    """Genuine Gemini function-calling adapter with shared pacing & bounded retries."""

    def __init__(
        self,
        *,
        rate_limiter: GeminiRateLimiter | None = None,
        client: Any | None = None,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        settings = get_settings()
        if client is None and (
            not settings.gemini_api_key or settings.gemini_api_key == "your-gemini-api-key"
        ):
            raise ConfigurationError(
                "GEMINI_API_KEY is not configured. Refusing to run without a real Gemini API key."
            )
        self._model = settings.gemini_model
        self._temperature = settings.gemini_temperature
        self._max_output_tokens = settings.gemini_max_output_tokens
        self._max_retries = settings.gemini_max_retries
        self._max_retry_delay = settings.gemini_max_retry_delay_seconds
        self._retry_jitter = settings.gemini_retry_jitter
        self._request_timeout_ms = int(settings.gemini_request_timeout_seconds * 1000)
        self._limiter = rate_limiter or get_shared_gemini_rate_limiter()
        self._sleeper = sleeper

        if client is not None:
            self._client = client
        else:
            # Disable SDK-level retries so GeminiProviderAdapter owns the exact retry budget
            http_opts = types.HttpOptions(
                timeout=self._request_timeout_ms,
                retry_options=types.HttpRetryOptions(attempts=1),
            )
            self._client = genai.Client(
                api_key=settings.gemini_api_key,
                http_options=http_opts,
            )

    def _build_tools(self, tools: list[ToolDefinition]) -> list[types.Tool]:
        declarations = [
            types.FunctionDeclaration(
                name=t.name,
                description=t.description,
                parameters=t.parameters,
            )
            for t in tools
        ]
        return [types.Tool(function_declarations=declarations)]

    def _build_contents(self, messages: list[dict[str, Any]]) -> list[types.Content]:
        contents: list[types.Content] = []
        for msg in messages:
            role = msg["role"]
            if role == "user":
                contents.append(
                    types.Content(
                        role="user",
                        parts=[types.Part.from_text(text=msg["content"])],
                    )
                )
            elif role == "assistant":
                parts: list[types.Part] = []
                if msg.get("content"):
                    parts.append(types.Part.from_text(text=msg["content"]))
                for tc in msg.get("tool_calls", []):
                    sig_b64 = tc.get("thought_signature")
                    if sig_b64:
                        parts.append(
                            types.Part(
                                function_call=types.FunctionCall(
                                    name=tc["name"],
                                    args=tc.get("arguments", {}),
                                ),
                                thought_signature=base64.b64decode(sig_b64),
                            )
                        )
                    else:
                        parts.append(
                            types.Part.from_function_call(
                                name=tc["name"],
                                args=tc.get("arguments", {}),
                            )
                        )
                if parts:
                    contents.append(types.Content(role="model", parts=parts))
            elif role == "tool":
                parts = []
                for tr in msg.get("tool_results", []):
                    parts.append(
                        types.Part.from_function_response(
                            name=tr["name"],
                            response=tr["response"],
                        )
                    )
                if parts:
                    contents.append(types.Content(role="user", parts=parts))
        return contents

    def _compute_retry_delay(self, attempt: int, google_retry_delay_s: float | None) -> float:
        fallback = min(float(2 ** (attempt + 1)), self._max_retry_delay)
        base = max(google_retry_delay_s or 0.0, fallback)
        if self._retry_jitter:
            jitter = random.uniform(0.0, min(2.0, max(0.25, base * 0.15)))
            base = base + jitter
        return min(base, self._max_retry_delay)

    def generate_with_tools(
        self,
        *,
        system_instruction: str,
        messages: list[dict[str, Any]],
        tools: list[ToolDefinition],
    ) -> LLMResponse:
        """Call Gemini with shared pacing, bounded retries, and structured observability."""
        config_kwargs: dict[str, Any] = {
            "system_instruction": system_instruction,
            "temperature": self._temperature,
            "max_output_tokens": self._max_output_tokens,
        }
        if tools:
            config_kwargs["tools"] = self._build_tools(tools)
            config_kwargs["tool_config"] = types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(mode="AUTO")
            )
        config = types.GenerateContentConfig(**config_kwargs)
        contents = self._build_contents(messages)

        response = None
        retries_used = 0
        for attempt in range(self._max_retries + 1):
            wait_s = self._limiter.acquire()
            req_ts = datetime.now(timezone.utc).isoformat()
            try:
                response = self._client.models.generate_content(
                    model=self._model,
                    contents=contents,
                    config=config,
                )
                retries_used = attempt
                logger.info(
                    "gemini_api_request",
                    model=self._model,
                    request_timestamp=req_ts,
                    retry_attempt=attempt,
                    status_code=200,
                    quota_id=None,
                    google_retry_delay_s=None,
                    actual_retry_delay_s=0.0,
                    rate_limit_wait_s=round(wait_s, 3),
                    outcome="SUCCESS",
                    error_category=None,
                )
                break
            except Exception as exc:
                classified = classify_gemini_error(exc)
                can_retry = (
                    classified.retryable
                    and attempt < self._max_retries
                    and (
                        classified.google_retry_delay_s is None
                        or classified.google_retry_delay_s <= self._max_retry_delay
                    )
                )
                if not can_retry:
                    logger.error(
                        "gemini_api_request",
                        model=self._model,
                        request_timestamp=req_ts,
                        retry_attempt=attempt,
                        status_code=classified.status_code,
                        quota_id=classified.quota_id,
                        google_retry_delay_s=classified.google_retry_delay_s,
                        actual_retry_delay_s=0.0,
                        rate_limit_wait_s=round(wait_s, 3),
                        outcome="FAILED",
                        reason=classified.reason,
                        error_category=classified.error_category,
                    )
                    err = LLMProviderError(
                        f"Gemini API call failed [{classified.error_category}, retries={attempt}]: {exc}"
                    )
                    err.error_category = classified.error_category  # type: ignore[attr-defined]
                    err.retry_count = attempt  # type: ignore[attr-defined]
                    err.status_code = classified.status_code  # type: ignore[attr-defined]
                    err.quota_id = classified.quota_id  # type: ignore[attr-defined]
                    raise err from exc

                delay_s = self._compute_retry_delay(attempt, classified.google_retry_delay_s)
                logger.warning(
                    "gemini_api_request",
                    model=self._model,
                    request_timestamp=req_ts,
                    retry_attempt=attempt,
                    status_code=classified.status_code,
                    quota_id=classified.quota_id,
                    google_retry_delay_s=classified.google_retry_delay_s,
                    actual_retry_delay_s=round(delay_s, 3),
                    rate_limit_wait_s=round(wait_s, 3),
                    outcome="RETRY",
                    reason=classified.reason,
                    error_category=classified.error_category,
                )
                self._sleeper(delay_s)

        text_parts: list[str] = []
        tool_calls: list[ToolCallRequest] = []

        if response and response.candidates:
            candidate = response.candidates[0]
            if candidate.content and candidate.content.parts:
                for part in candidate.content.parts:
                    if part.text:
                        text_parts.append(part.text)
                    if part.function_call:
                        fc = part.function_call
                        raw_sig = getattr(part, "thought_signature", None)
                        sig_b64 = (
                            base64.b64encode(raw_sig).decode("ascii")
                            if isinstance(raw_sig, (bytes, bytearray))
                            else raw_sig
                        )
                        tool_calls.append(
                            ToolCallRequest(
                                id=f"tc_{uuid.uuid4().hex[:12]}",
                                name=fc.name,
                                arguments=dict(fc.args) if fc.args else {},
                                thought_signature=sig_b64,
                            )
                        )

        usage_meta = getattr(response, "usage_metadata", None) if response else None
        usage = TokenUsage(
            prompt_tokens=getattr(usage_meta, "prompt_token_count", 0) or 0,
            completion_tokens=getattr(usage_meta, "candidates_token_count", 0) or 0,
            cached_tokens=getattr(usage_meta, "cached_content_token_count", 0) or 0,
            total_tokens=getattr(usage_meta, "total_token_count", 0) or 0,
        )

        return LLMResponse(
            text="\n".join(text_parts).strip(),
            tool_calls=tool_calls,
            usage=usage,
            model=self._model,
            provider="gemini",
            retry_count=retries_used,
        )
