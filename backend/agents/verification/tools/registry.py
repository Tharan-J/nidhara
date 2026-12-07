"""Typed, permission-controlled Tool Registry for Nidhara Verification Agent."""

from dataclasses import dataclass, field
import json
import time
from typing import Any, Callable
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from agents.evidence.tools.registry import ToolPermission, _clean_json_schema
from app.core.config import get_settings
from app.core.exceptions import ToolExecutionError
from app.core.logging import get_logger
from app.graph.read_only import ReadOnlyEvidenceGraphReader
from app.llm.base import ToolDefinition
from app.schemas.intake import IntakePackage
from app.services.verification_audit import VerificationAuditService

logger = get_logger(__name__)


@dataclass
class VerificationToolContext:
    """Execution context scoped to a single Verification Agent verification run and business."""

    verification_id: str
    workflow_id: str
    business_id: str
    graph_version: str
    db: Session
    graph_reader: ReadOnlyEvidenceGraphReader
    audit_service: VerificationAuditService
    intake: IntakePackage | None = None
    orchestrator: Any = None  # VerificationOrchestratorService
    calling_agent: str = "verification_agent_coordinator"
    thread_id: str = "coordinator"
    task_id: str | None = None
    clarification_requested: bool = False
    pending_clarification_id: str | None = None
    evidence_challenge_requested: bool = False
    pending_evidence_message_id: str | None = None
    escalated_for_review: bool = False
    stop_action: str | None = None
    visited_nodes: set[str] = field(default_factory=set)
    visited_relationships: set[str] = field(default_factory=set)
    retrieved_evidence_refs: set[str] = field(default_factory=set)
    tool_execution_ids: list[str] = field(default_factory=list)
    tool_timeout_seconds: float | None = None


@dataclass
class VerificationToolSpec:
    """Definition of a typed, permission-controlled Verification Agent tool."""

    name: str
    description: str
    permission: ToolPermission
    input_model: type[BaseModel]
    handler: Callable[[VerificationToolContext, Any], dict[str, Any]]


def _extract_target_entity(raw_args: dict[str, Any]) -> str:
    for key in (
        "node_id",
        "relationship_id",
        "document_id",
        "record_id",
        "task_id",
        "finding_id",
        "conflict_id",
        "clarification_id",
        "message_id",
        "interpretation_id",
        "start_node_id",
        "entity_id",
    ):
        val = raw_args.get(key)
        if isinstance(val, str) and val:
            return val
    return ""


class VerificationToolRegistry:
    """Registry that validates, executes, and records structured audit traces for Verification Agent."""

    def __init__(self, allowed_permissions: set[ToolPermission] | None = None) -> None:
        self._tools: dict[str, VerificationToolSpec] = {}
        # Verification Agent never has graph WRITE permission
        self._allowed_permissions = allowed_permissions or {
            ToolPermission.READ,
            ToolPermission.HANDOFF,
        }

    def register(self, spec: VerificationToolSpec) -> None:
        if spec.name in self._tools:
            raise ValueError(f"Duplicate Verification Agent tool registration: {spec.name}")
        self._tools[spec.name] = spec

    def list_tool_names(self) -> list[str]:
        return sorted(self._tools.keys())

    def get_llm_tool_definitions(self, names: set[str] | None = None) -> list[ToolDefinition]:
        definitions: list[ToolDefinition] = []
        for spec in self._tools.values():
            if spec.permission not in self._allowed_permissions:
                continue
            if names is not None and spec.name not in names:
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
        ctx: VerificationToolContext,
        tool_name: str,
        raw_args: dict[str, Any],
        iteration: int,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        """Validate permissions & inputs, execute tool, and persist typed execution trace."""
        start = time.monotonic()
        effective_timeout = (
            float(timeout_seconds)
            if timeout_seconds is not None
            else (
                float(ctx.tool_timeout_seconds)
                if ctx.tool_timeout_seconds is not None
                else float(get_settings().verification_agent_tool_timeout_seconds)
            )
        )
        target_entity = _extract_target_entity(raw_args)
        args_summary = json.dumps(raw_args, default=str)[:2000]

        spec = self._tools.get(tool_name)
        if spec is None:
            rec = ctx.audit_service.record_tool_execution(
                verification_id=ctx.verification_id,
                workflow_id=ctx.workflow_id,
                business_id=ctx.business_id,
                calling_agent=ctx.calling_agent,
                thread_id=ctx.thread_id,
                iteration=iteration,
                tool_name=tool_name,
                target_entity_id=target_entity,
                graph_version=ctx.graph_version,
                input_parameters_summary=args_summary,
                structured_result_summary="",
                status="DENIED",
                error_message=f"Unknown tool '{tool_name}'.",
                duration_ms=0,
            )
            ctx.tool_execution_ids.append(rec.execution_id)
            return {"error": f"Unknown tool '{tool_name}'."}

        if spec.permission not in self._allowed_permissions:
            msg = f"Permission denied for tool '{tool_name}' ({spec.permission.value})."
            rec = ctx.audit_service.record_tool_execution(
                verification_id=ctx.verification_id,
                workflow_id=ctx.workflow_id,
                business_id=ctx.business_id,
                calling_agent=ctx.calling_agent,
                thread_id=ctx.thread_id,
                iteration=iteration,
                tool_name=tool_name,
                target_entity_id=target_entity,
                graph_version=ctx.graph_version,
                input_parameters_summary=args_summary,
                structured_result_summary="",
                status="DENIED",
                error_message=msg,
                duration_ms=0,
            )
            ctx.tool_execution_ids.append(rec.execution_id)
            return {"error": msg}

        try:
            validated_args = spec.input_model(**raw_args)
        except ValidationError as exc:
            duration_ms = int((time.monotonic() - start) * 1000)
            msg = f"Invalid arguments for '{tool_name}': {exc}"
            rec = ctx.audit_service.record_tool_execution(
                verification_id=ctx.verification_id,
                workflow_id=ctx.workflow_id,
                business_id=ctx.business_id,
                calling_agent=ctx.calling_agent,
                thread_id=ctx.thread_id,
                iteration=iteration,
                tool_name=tool_name,
                target_entity_id=target_entity,
                graph_version=ctx.graph_version,
                input_parameters_summary=args_summary,
                structured_result_summary="",
                status="ERROR",
                error_message=msg,
                duration_ms=duration_ms,
            )
            ctx.tool_execution_ids.append(rec.execution_id)
            return {"error": msg}

        try:
            result = spec.handler(ctx, validated_args)
            elapsed = time.monotonic() - start
            duration_ms = int(elapsed * 1000)
            if elapsed > effective_timeout:
                msg = f"Tool '{tool_name}' exceeded timeout of {effective_timeout:.2f}s (elapsed {elapsed:.2f}s)."
                rec = ctx.audit_service.record_tool_execution(
                    verification_id=ctx.verification_id,
                    workflow_id=ctx.workflow_id,
                    business_id=ctx.business_id,
                    calling_agent=ctx.calling_agent,
                    thread_id=ctx.thread_id,
                    iteration=iteration,
                    tool_name=tool_name,
                    target_entity_id=target_entity,
                    graph_version=ctx.graph_version,
                    input_parameters_summary=args_summary,
                    structured_result_summary="",
                    status="TIMEOUT",
                    error_message=msg,
                    duration_ms=duration_ms,
                )
                ctx.tool_execution_ids.append(rec.execution_id)
                return {"error": msg}
            result_summary = json.dumps(result, default=str)[:4000]
            rec = ctx.audit_service.record_tool_execution(
                verification_id=ctx.verification_id,
                workflow_id=ctx.workflow_id,
                business_id=ctx.business_id,
                calling_agent=ctx.calling_agent,
                thread_id=ctx.thread_id,
                iteration=iteration,
                tool_name=tool_name,
                target_entity_id=target_entity,
                graph_version=ctx.graph_version,
                input_parameters_summary=args_summary,
                structured_result_summary=result_summary,
                status="SUCCESS",
                error_message=None,
                duration_ms=duration_ms,
            )
            ctx.tool_execution_ids.append(rec.execution_id)
            return result
        except TimeoutError as exc:
            duration_ms = int((time.monotonic() - start) * 1000)
            msg = f"Tool '{tool_name}' timed out: {exc}"
            rec = ctx.audit_service.record_tool_execution(
                verification_id=ctx.verification_id,
                workflow_id=ctx.workflow_id,
                business_id=ctx.business_id,
                calling_agent=ctx.calling_agent,
                thread_id=ctx.thread_id,
                iteration=iteration,
                tool_name=tool_name,
                target_entity_id=target_entity,
                graph_version=ctx.graph_version,
                input_parameters_summary=args_summary,
                structured_result_summary="",
                status="TIMEOUT",
                error_message=msg,
                duration_ms=duration_ms,
            )
            ctx.tool_execution_ids.append(rec.execution_id)
            return {"error": msg}
        except ToolExecutionError as exc:
            duration_ms = int((time.monotonic() - start) * 1000)
            rec = ctx.audit_service.record_tool_execution(
                verification_id=ctx.verification_id,
                workflow_id=ctx.workflow_id,
                business_id=ctx.business_id,
                calling_agent=ctx.calling_agent,
                thread_id=ctx.thread_id,
                iteration=iteration,
                tool_name=tool_name,
                target_entity_id=target_entity,
                graph_version=ctx.graph_version,
                input_parameters_summary=args_summary,
                structured_result_summary="",
                status="ERROR",
                error_message=str(exc),
                duration_ms=duration_ms,
            )
            ctx.tool_execution_ids.append(rec.execution_id)
            return {"error": str(exc)}
        except Exception as exc:
            duration_ms = int((time.monotonic() - start) * 1000)
            logger.exception("verification_agent_tool_unexpected_error", tool_name=tool_name)
            rec = ctx.audit_service.record_tool_execution(
                verification_id=ctx.verification_id,
                workflow_id=ctx.workflow_id,
                business_id=ctx.business_id,
                calling_agent=ctx.calling_agent,
                thread_id=ctx.thread_id,
                iteration=iteration,
                tool_name=tool_name,
                target_entity_id=target_entity,
                graph_version=ctx.graph_version,
                input_parameters_summary=args_summary,
                structured_result_summary="",
                status="ERROR",
                error_message=f"Unexpected tool error: {exc}",
                duration_ms=duration_ms,
            )
            ctx.tool_execution_ids.append(rec.execution_id)
            return {"error": f"Unexpected tool error: {exc}"}
