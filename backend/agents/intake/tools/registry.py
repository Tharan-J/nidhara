"""Typed Tool Registry for Intake Agent logging to ToolExecutionTraceRecord."""

from dataclasses import dataclass, field
import time
from typing import Any, Callable
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.core.exceptions import ToolExecutionError
from app.core.logging import get_logger
from app.db.models import ToolExecutionTraceRecord
from app.llm.base import ToolDefinition
from app.orchestrator.intake_orchestrator import IntakeOrchestratorBridge
from app.services.intake.clarification_handler import IntakeClarificationHandler
from app.services.intake.event_handler import IntakeEventHandler
from app.services.intake.profile_service import ProgressiveProfileService
from agents.evidence.tools.registry import _clean_json_schema

logger = get_logger(__name__)


@dataclass
class IntakeToolContext:
    """Execution context scoped to a single Intake session, workflow, and business."""

    session_id: str
    workflow_id: str
    business_id: str
    turn_id: str
    input_modality: str
    preferred_language: str
    responder_identity: str
    db: Session
    profile_service: ProgressiveProfileService
    clarification_handler: IntakeClarificationHandler
    event_handler: IntakeEventHandler
    orchestrator_bridge: IntakeOrchestratorBridge
    updated_fact_ids: list[str] = field(default_factory=list)
    requested_documents: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class IntakeToolSpec:
    """Definition of a typed Intake Agent tool."""

    name: str
    description: str
    input_model: type[BaseModel]
    handler: Callable[[IntakeToolContext, Any], dict[str, Any]]


class IntakeToolRegistry:
    """Validates, executes, and traces all Intake Agent tool calls to ToolExecutionTraceRecord."""

    def __init__(self) -> None:
        self._tools: dict[str, IntakeToolSpec] = {}

    def register(self, spec: IntakeToolSpec) -> None:
        self._tools[spec.name] = spec

    def get_llm_tool_definitions(self) -> list[ToolDefinition]:
        return [
            ToolDefinition(
                name=spec.name,
                description=spec.description,
                parameters=_clean_json_schema(spec.input_model.model_json_schema()),
            )
            for spec in self._tools.values()
        ]

    def execute(
        self,
        *,
        ctx: IntakeToolContext,
        tool_name: str,
        raw_args: dict[str, Any],
        iteration: int,
    ) -> dict[str, Any]:
        t0 = time.monotonic()
        spec = self._tools.get(tool_name)
        if spec is None:
            result = {"error": f"Unknown tool '{tool_name}'."}
            self._record_trace(ctx, iteration, tool_name, raw_args, result, "ERROR", result["error"], t0)
            return result

        try:
            validated = spec.input_model.model_validate(raw_args or {})
        except ValidationError as exc:
            result = {"error": f"Invalid arguments for '{tool_name}': {exc}"}
            self._record_trace(ctx, iteration, tool_name, raw_args, result, "ERROR", result["error"], t0)
            return result

        try:
            result = spec.handler(ctx, validated)
            self._record_trace(ctx, iteration, tool_name, raw_args, result, "SUCCESS", None, t0)
            return result
        except ToolExecutionError as exc:
            result = {"error": str(exc)}
            self._record_trace(ctx, iteration, tool_name, raw_args, result, "ERROR", str(exc), t0)
            return result
        except Exception as exc:
            logger.error("intake_tool_execution_error", tool=tool_name, error=str(exc))
            result = {"error": f"Tool execution failed: {exc}"}
            self._record_trace(ctx, iteration, tool_name, raw_args, result, "ERROR", str(exc), t0)
            return result

    def _record_trace(
        self,
        ctx: IntakeToolContext,
        iteration: int,
        tool_name: str,
        raw_args: dict[str, Any],
        result: dict[str, Any],
        status: str,
        error_message: str | None,
        t0: float,
    ) -> None:
        duration_ms = int((time.monotonic() - t0) * 1000)
        ctx.db.add(
            ToolExecutionTraceRecord(
                workflow_id=ctx.workflow_id,
                business_id=ctx.business_id,
                iteration=iteration,
                tool_name=f"intake:{tool_name}",
                arguments_json=raw_args or {},
                result_json=result,
                status=status,
                error_message=error_message,
                duration_ms=duration_ms,
            )
        )
        ctx.db.flush()
