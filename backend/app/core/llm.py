import json
import logging
import os
import time
import uuid
from datetime import datetime, timezone
from typing import Type, TypeVar, Optional, Any
import litellm
from pydantic import BaseModel, ValidationError
from app.core.config import settings
from app.core.observability import (
    current_conversation_id_var,
    current_execution_id_var,
    current_turn_id_var,
    current_workflow_id_var,
)
from app.db.session import SessionLocal
from app.db.models import LLMCallLog

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


def _strip_markdown_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


def _safe_uuid(val: Optional[str]) -> Optional[uuid.UUID]:
    if not val:
        return None
    try:
        return uuid.UUID(str(val))
    except Exception:
        return None


def _split_provider_model(full_model: str) -> tuple[str, str]:
    if "/" in full_model:
        provider, model = full_model.split("/", 1)
        return provider, model
    return "gemini", full_model


def _extract_usage_and_cost(response: Any) -> tuple[Optional[int], Optional[int], Optional[int], Optional[float], Optional[float], Optional[float], Optional[str]]:
    usage = getattr(response, "usage", None)
    if usage is None:
        return None, None, None, None, None, None, None

    prompt_tokens = getattr(usage, "prompt_tokens", None)
    completion_tokens = getattr(usage, "completion_tokens", None)
    total_tokens = getattr(usage, "total_tokens", None)
    if total_tokens is None and prompt_tokens is not None and completion_tokens is not None:
        total_tokens = prompt_tokens + completion_tokens

    cost_usd: Optional[float] = None
    input_cost_usd: Optional[float] = None
    output_cost_usd: Optional[float] = None
    pricing_source: Optional[str] = None
    try:
        computed = litellm.completion_cost(completion_response=response)
        if computed is not None:
            cost_usd = float(computed)
            pricing_source = "litellm"
    except Exception:
        cost_usd = None

    return prompt_tokens, completion_tokens, total_tokens, input_cost_usd, output_cost_usd, cost_usd, pricing_source


def _log_llm_call(
    *,
    session_id: Optional[str],
    agent_name: str,
    full_model: str,
    response: Any,
    latency_ms: int,
    status: str,
    request_timestamp: datetime,
    response_timestamp: datetime,
    retry_count: int = 0,
    error_category: Optional[str] = None,
    timeout_ms: Optional[int] = None,
) -> None:
    try:
        provider, model_short = _split_provider_model(full_model)
        if response is not None:
            (
                prompt_tokens,
                completion_tokens,
                total_tokens,
                input_cost_usd,
                output_cost_usd,
                cost_usd,
                pricing_source,
            ) = _extract_usage_and_cost(response)
        else:
            prompt_tokens = completion_tokens = total_tokens = None
            input_cost_usd = output_cost_usd = cost_usd = None
            pricing_source = None

        sess_uuid = _safe_uuid(session_id)
        conv_uuid = _safe_uuid(current_conversation_id_var.get())
        turn_uuid = _safe_uuid(current_turn_id_var.get())
        exec_uuid = _safe_uuid(current_execution_id_var.get())
        wf_uuid = _safe_uuid(current_workflow_id_var.get()) or sess_uuid

        db = SessionLocal()
        try:
            row = LLMCallLog(
                call_id=uuid.uuid4(),
                session_id=sess_uuid,
                conversation_id=conv_uuid,
                turn_id=turn_uuid,
                execution_id=exec_uuid,
                workflow_id=wf_uuid,
                agent_name=agent_name,
                provider=provider,
                model=model_short,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                input_cost_usd=input_cost_usd,
                output_cost_usd=output_cost_usd,
                cost_usd=cost_usd,
                currency="USD",
                pricing_source=pricing_source,
                latency_ms=latency_ms,
                status=status,
                error_category=error_category,
                retry_count=retry_count,
                timeout_ms=timeout_ms,
                request_timestamp=request_timestamp,
                response_timestamp=response_timestamp,
            )
            db.add(row)
            db.commit()
        finally:
            db.close()
    except Exception as exc:
        logger.warning("Failed to log LLM call: %s", exc)


def call_llm(
    agent_name: str,
    messages: list[dict[str, Any]],
    session_id: Optional[str] = None,
    response_model: Optional[Type[T]] = None,
    temperature: Optional[float] = None,
) -> tuple[Optional[Any], bool]:
    """
    Shared LiteLLM wrapper routing to Gemini.
    Retries once on malformed JSON / schema validation error.
    Logs both successful and failed invocations without fabricating token counts or costs.
    """
    api_key = settings.effective_gemini_api_key
    if api_key:
        os.environ["GEMINI_API_KEY"] = api_key

    model_name = settings.GEMINI_MODEL
    if not model_name.startswith("gemini/"):
        model_name = f"gemini/{model_name}"

    temp = temperature if temperature is not None else settings.GEMINI_TEMPERATURE
    max_attempts = 3
    current_messages = list(messages)

    for attempt in range(max_attempts):
        req_ts = datetime.now(timezone.utc)
        t0 = time.monotonic()
        try:
            kwargs: dict[str, Any] = {
                "model": model_name,
                "messages": current_messages,
                "temperature": temp,
                "max_tokens": settings.GEMINI_MAX_OUTPUT_TOKENS,
            }
            if response_model is not None:
                kwargs["response_format"] = {"type": "json_object"}

            response = litellm.completion(**kwargs)
            resp_ts = datetime.now(timezone.utc)
            latency_ms = int((time.monotonic() - t0) * 1000)

            content = response.choices[0].message.content or ""
            if response_model is None:
                _log_llm_call(
                    session_id=session_id,
                    agent_name=agent_name,
                    full_model=model_name,
                    response=response,
                    latency_ms=latency_ms,
                    status="SUCCESS",
                    request_timestamp=req_ts,
                    response_timestamp=resp_ts,
                    retry_count=attempt,
                )
                return content.strip(), True

            cleaned = _strip_markdown_fences(content)
            data = json.loads(cleaned)
            parsed = response_model.model_validate(data)
            _log_llm_call(
                session_id=session_id,
                agent_name=agent_name,
                full_model=model_name,
                response=response,
                latency_ms=latency_ms,
                status="SUCCESS",
                request_timestamp=req_ts,
                response_timestamp=resp_ts,
                retry_count=attempt,
            )
            return parsed, True

        except (json.JSONDecodeError, ValidationError) as parse_err:
            resp_ts = datetime.now(timezone.utc)
            latency_ms = int((time.monotonic() - t0) * 1000)
            _log_llm_call(
                session_id=session_id,
                agent_name=agent_name,
                full_model=model_name,
                response=None,
                latency_ms=latency_ms,
                status="FAILED",
                request_timestamp=req_ts,
                response_timestamp=resp_ts,
                retry_count=attempt,
                error_category="schema_validation_error",
            )
            logger.warning(
                "LLM JSON/validation error on attempt %d for %s: %s",
                attempt + 1,
                agent_name,
                parse_err,
            )
            if attempt == 0:
                current_messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"Your previous output was not valid JSON matching the required schema ({parse_err}). "
                            "Return ONLY valid JSON with no markdown fences."
                        ),
                    }
                )
                continue
            return None, False

        except Exception as exc:
            resp_ts = datetime.now(timezone.utc)
            latency_ms = int((time.monotonic() - t0) * 1000)
            _log_llm_call(
                session_id=session_id,
                agent_name=agent_name,
                full_model=model_name,
                response=None,
                latency_ms=latency_ms,
                status="FAILED",
                request_timestamp=req_ts,
                response_timestamp=resp_ts,
                retry_count=attempt,
                error_category=type(exc).__name__,
            )
            logger.error("LLM call failed on attempt %d for %s: %s", attempt + 1, agent_name, exc)
            if attempt < max_attempts - 1:
                time.sleep(0.8 * (attempt + 1))
                continue
            return None, False

    return None, False
