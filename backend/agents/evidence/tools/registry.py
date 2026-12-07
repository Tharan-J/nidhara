"""Typed Tool Registry and permission-controlled execution layer for Evidence Agent."""

from dataclasses import dataclass, field
from enum import Enum
import time
from typing import Any, Callable
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ToolExecutionError
from app.core.logging import get_logger
from app.db.models import ToolExecutionTraceRecord
from app.graph.repository import EvidenceGraphRepository
from app.llm.base import ToolDefinition
from app.orchestrator.interface import OrchestratorHandoffInterface
from app.schemas.intake import IntakePackage
from app.services.classification_policy import EvidenceClassificationPolicyService
from app.services.reconciliation import TransactionReconciliationService

logger = get_logger(__name__)


class ToolPermission(str, Enum):
    """Access level for each Evidence Agent tool."""

    READ = "READ"
    WRITE = "WRITE"
    HANDOFF = "HANDOFF"


@dataclass
class ToolContext:
    """Execution context scoped to a single workflow and business."""

    workflow_id: str
    business_id: str
    db: Session
    intake: IntakePackage
    graph_repo: EvidenceGraphRepository
    classification_policy: EvidenceClassificationPolicyService
    reconciliation_service: TransactionReconciliationService
    orchestrator: OrchestratorHandoffInterface
    current_graph_version: str | None = None
    clarification_requested: bool = False
    pending_clarification_id: str | None = None
    verification_submitted: bool = False
    verification_package: dict[str, Any] | None = None
    cross_examination_response: dict[str, Any] | None = None
    proposed_entity_relationships: list[dict[str, Any]] = field(default_factory=list)
    proposed_transaction_relationships: list[dict[str, Any]] = field(default_factory=list)
    tool_timeout_seconds: float | None = None


@dataclass
class ToolSpec:
    """Definition of a typed, permission-controlled Evidence Agent tool."""

    name: str
    description: str
    permission: ToolPermission
    input_model: type[BaseModel]
    handler: Callable[[ToolContext, Any], dict[str, Any]]


def _clean_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Strip Pydantic $defs/title fields not needed by Gemini FunctionDeclaration."""
    defs = schema.pop("$defs", None)

    def _resolve(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node and defs:
                ref_name = node["$ref"].split("/")[-1]
                if ref_name in defs:
                    return _resolve(dict(defs[ref_name]))
            cleaned: dict[str, Any] = {}
            for k, v in node.items():
                if k in {
                    "title",
                    "default",
                    "exclusiveMinimum",
                    "exclusiveMaximum",
                    "minLength",
                    "maxLength",
                    "minItems",
                    "maxItems",
                    "additionalProperties",
                    "minimum",
                    "maximum",
                }:
                    continue
                if k == "anyOf" and isinstance(v, list):
                    # Simplify Optional[T] -> T for Gemini schema compatibility
                    non_null = [item for item in v if item.get("type") != "null"]
                    if len(non_null) == 1:
                        resolved = _resolve(non_null[0])
                        cleaned.update(resolved)
                        continue
                cleaned[k] = _resolve(v)
            return cleaned
        if isinstance(node, list):
            return [_resolve(item) for item in node]
        return node

    return _resolve(schema)


class ToolRegistry:
    """Registry that validates, executes, and traces all Evidence Agent tool calls."""

    def __init__(self, allowed_permissions: set[ToolPermission] | None = None) -> None:
        self._tools: dict[str, ToolSpec] = {}
        self._allowed_permissions = allowed_permissions or {
            ToolPermission.READ,
            ToolPermission.WRITE,
            ToolPermission.HANDOFF,
        }

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._tools:
            raise ValueError(f"Duplicate tool registration: {spec.name}")
        self._tools[spec.name] = spec

    def get_llm_tool_definitions(self) -> list[ToolDefinition]:
        definitions: list[ToolDefinition] = []
        for spec in self._tools.values():
            if spec.permission not in self._allowed_permissions:
                continue
            raw_schema = spec.input_model.model_json_schema()
            definitions.append(
                ToolDefinition(
                    name=spec.name,
                    description=spec.description,
                    parameters=_clean_json_schema(raw_schema),
                )
            )
        return definitions

    def execute(
        self,
        ctx: ToolContext,
        tool_name: str,
        raw_args: dict[str, Any],
        iteration: int,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        """Validate permissions & inputs, run tool, and persist an execution trace."""
        start = time.monotonic()
        effective_timeout = (
            float(timeout_seconds)
            if timeout_seconds is not None
            else (
                float(ctx.tool_timeout_seconds)
                if ctx.tool_timeout_seconds is not None
                else float(get_settings().evidence_agent_tool_timeout_seconds)
            )
        )
        spec = self._tools.get(tool_name)
        if spec is None:
            self._record_trace(
                ctx=ctx,
                iteration=iteration,
                tool_name=tool_name,
                args=raw_args,
                result=None,
                status="DENIED",
                error_message=f"Unknown tool '{tool_name}'.",
                duration_ms=0,
            )
            return {"error": f"Unknown tool '{tool_name}'."}

        if spec.permission not in self._allowed_permissions:
            msg = f"Permission denied for tool '{tool_name}' ({spec.permission.value})."
            self._record_trace(
                ctx=ctx,
                iteration=iteration,
                tool_name=tool_name,
                args=raw_args,
                result=None,
                status="DENIED",
                error_message=msg,
                duration_ms=0,
            )
            return {"error": msg}

        try:
            validated_args = spec.input_model(**raw_args)
        except ValidationError as exc:
            duration_ms = int((time.monotonic() - start) * 1000)
            msg = f"Invalid arguments for '{tool_name}': {exc}"
            self._record_trace(
                ctx=ctx,
                iteration=iteration,
                tool_name=tool_name,
                args=raw_args,
                result=None,
                status="ERROR",
                error_message=msg,
                duration_ms=duration_ms,
            )
            return {"error": msg}

        try:
            result = spec.handler(ctx, validated_args)
            elapsed = time.monotonic() - start
            duration_ms = int(elapsed * 1000)
            if elapsed > effective_timeout:
                msg = f"Tool '{tool_name}' exceeded timeout of {effective_timeout:.2f}s (elapsed {elapsed:.2f}s)."
                self._record_trace(
                    ctx=ctx,
                    iteration=iteration,
                    tool_name=tool_name,
                    args=raw_args,
                    result=None,
                    status="TIMEOUT",
                    error_message=msg,
                    duration_ms=duration_ms,
                )
                return {"error": msg}
            self._record_trace(
                ctx=ctx,
                iteration=iteration,
                tool_name=tool_name,
                args=raw_args,
                result=result,
                status="SUCCESS",
                error_message=None,
                duration_ms=duration_ms,
            )
            return result
        except TimeoutError as exc:
            duration_ms = int((time.monotonic() - start) * 1000)
            msg = f"Tool '{tool_name}' timed out: {exc}"
            self._record_trace(
                ctx=ctx,
                iteration=iteration,
                tool_name=tool_name,
                args=raw_args,
                result=None,
                status="TIMEOUT",
                error_message=msg,
                duration_ms=duration_ms,
            )
            return {"error": msg}
        except ToolExecutionError as exc:
            duration_ms = int((time.monotonic() - start) * 1000)
            self._record_trace(
                ctx=ctx,
                iteration=iteration,
                tool_name=tool_name,
                args=raw_args,
                result=None,
                status="ERROR",
                error_message=str(exc),
                duration_ms=duration_ms,
            )
            return {"error": str(exc)}
        except Exception as exc:
            duration_ms = int((time.monotonic() - start) * 1000)
            logger.exception("tool_execution_unexpected_error", tool_name=tool_name)
            self._record_trace(
                ctx=ctx,
                iteration=iteration,
                tool_name=tool_name,
                args=raw_args,
                result=None,
                status="ERROR",
                error_message=f"Unexpected tool error: {exc}",
                duration_ms=duration_ms,
            )
            return {"error": f"Unexpected tool error: {exc}"}

    def _record_trace(
        self,
        *,
        ctx: ToolContext,
        iteration: int,
        tool_name: str,
        args: dict[str, Any],
        result: dict[str, Any] | None,
        status: str,
        error_message: str | None,
        duration_ms: int,
    ) -> None:
        trace = ToolExecutionTraceRecord(
            workflow_id=ctx.workflow_id,
            business_id=ctx.business_id,
            iteration=iteration,
            tool_name=tool_name,
            arguments_json=args,
            result_json=result,
            status=status,
            error_message=error_message,
            duration_ms=duration_ms,
        )
        ctx.db.add(trace)
        ctx.db.flush()
