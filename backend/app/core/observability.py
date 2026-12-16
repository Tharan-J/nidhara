import contextvars
import functools
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Callable, Optional
from app.db.session import SessionLocal
from app.db.models import AgentTrace, WorkflowExecution

logger = logging.getLogger(__name__)

# Correlation context vars so nested LLM calls and agent executions keep separate IDs:
# conversation_id, turn_id, workflow_id, execution_id
current_conversation_id_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "current_conversation_id", default=None
)
current_turn_id_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "current_turn_id", default=None
)
current_execution_id_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "current_execution_id", default=None
)
current_workflow_id_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "current_workflow_id", default=None
)


def _safe_uuid(val: Optional[str]) -> Optional[uuid.UUID]:
    if not val:
        return None
    try:
        return uuid.UUID(str(val))
    except Exception:
        return None


def record_workflow_start(
    workflow_id: str,
    business_id: Optional[str] = None,
    workflow_type: str = "msme_credit_readiness",
    current_stage: str = "intake",
    conversation_id: Optional[str] = None,
    turn_id: Optional[str] = None,
) -> None:
    try:
        wf_uuid = _safe_uuid(workflow_id)
        if not wf_uuid:
            return
        conv_uuid = _safe_uuid(conversation_id or current_conversation_id_var.get())
        turn_uuid = _safe_uuid(turn_id or current_turn_id_var.get())
        db = SessionLocal()
        try:
            existing = db.query(WorkflowExecution).filter(WorkflowExecution.workflow_id == wf_uuid).first()
            if existing:
                existing.status = "RUNNING"
                existing.current_stage = current_stage
                existing.conversation_id = conv_uuid or existing.conversation_id
                existing.turn_id = turn_uuid or existing.turn_id
                existing.revision = (existing.revision or 1) + 1
            else:
                db.add(
                    WorkflowExecution(
                        workflow_id=wf_uuid,
                        conversation_id=conv_uuid,
                        turn_id=turn_uuid,
                        business_id=_safe_uuid(business_id),
                        workflow_type=workflow_type,
                        status="RUNNING",
                        current_stage=current_stage,
                        active_agent="intake",
                        started_at=datetime.now(timezone.utc),
                    )
                )
            db.commit()
        finally:
            db.close()
    except Exception as exc:
        logger.warning("Failed to record workflow start: %s", exc)


def record_workflow_end(
    workflow_id: str,
    status: str,
    current_stage: Optional[str] = None,
    active_agent: Optional[str] = None,
    error_message: Optional[str] = None,
) -> None:
    try:
        wf_uuid = _safe_uuid(workflow_id)
        if not wf_uuid:
            return
        now = datetime.now(timezone.utc)
        db = SessionLocal()
        try:
            row = db.query(WorkflowExecution).filter(WorkflowExecution.workflow_id == wf_uuid).first()
            if not row:
                row = WorkflowExecution(
                    workflow_id=wf_uuid,
                    status=status,
                    current_stage=current_stage,
                    active_agent=active_agent,
                    started_at=now,
                    ended_at=now,
                    duration_ms=0,
                    error_message=error_message,
                )
                db.add(row)
            else:
                row.status = status
                if current_stage is not None:
                    row.current_stage = current_stage
                row.active_agent = active_agent
                if status in ("COMPLETED", "FAILED", "CANCELLED"):
                    row.ended_at = now
                    if row.started_at:
                        row.duration_ms = max(0, int((now - row.started_at).total_seconds() * 1000))
                if error_message:
                    row.error_message = error_message[:1000]
                row.revision = (row.revision or 1) + 1
            db.commit()
        finally:
            db.close()
    except Exception as exc:
        logger.warning("Failed to record workflow end: %s", exc)


def trace_node(agent_name: str, next_node_fn: Callable[[dict, dict], str] | None = None):
    """
    Decorator for LangGraph node functions.
    Records start (RUNNING), completion (COMPLETED), or failure (FAILED) in agent_trace,
    sets correlation contextvars for nested LLM calls, and appends to state["agent_trace"].
    """

    def decorator(fn: Callable[[dict], dict]):
        @functools.wraps(fn)
        def wrapper(state: dict) -> dict:
            entered_at = datetime.now(timezone.utc)
            t0 = time.monotonic()
            event_id = uuid.uuid4()
            session_id = state.get("session_id")
            business_id = state.get("user_id")
            raw_input = state.get("raw_input") or {}
            task_type = str(raw_input.get("source_type") or "pipeline_step")
            input_summary = f"source={task_type}, pending={len(state.get('pending_clarifications') or [])}"

            sess_uuid = _safe_uuid(session_id)
            wf_uuid = _safe_uuid(state.get("workflow_id") or current_workflow_id_var.get() or session_id)
            conv_uuid = _safe_uuid(state.get("conversation_id") or current_conversation_id_var.get())
            turn_uuid = _safe_uuid(state.get("turn_id") or current_turn_id_var.get())
            biz_uuid = _safe_uuid(business_id)
            parent_exec_uuid = _safe_uuid(current_execution_id_var.get())

            # 1. Persist RUNNING record before execution
            try:
                db = SessionLocal()
                try:
                    db.add(
                        AgentTrace(
                            event_id=event_id,
                            session_id=sess_uuid,
                            conversation_id=conv_uuid,
                            turn_id=turn_uuid,
                            workflow_id=wf_uuid,
                            business_id=biz_uuid,
                            parent_execution_id=parent_exec_uuid,
                            agent_name=agent_name,
                            task_type=task_type,
                            status="RUNNING",
                            node_entered_at=entered_at,
                            input_summary=input_summary,
                        )
                    )
                    if wf_uuid:
                        wf = db.query(WorkflowExecution).filter(WorkflowExecution.workflow_id == wf_uuid).first()
                        if wf:
                            wf.current_stage = agent_name
                            wf.active_agent = agent_name
                    db.commit()
                finally:
                    db.close()
            except Exception as exc:
                logger.warning("Failed to persist RUNNING agent_trace row: %s", exc)

            exec_tok = current_execution_id_var.set(str(event_id))
            wf_tok = current_workflow_id_var.set(str(session_id) if session_id else None)

            try:
                result = fn(state)
            except BaseException as exc:
                exited_at = datetime.now(timezone.utc)
                duration_ms = max(0, int((time.monotonic() - t0) * 1000))
                is_interrupt = type(exc).__name__ == "GraphInterrupt"
                err_status = "COMPLETED" if is_interrupt else "FAILED"
                err_msg = None if is_interrupt else f"{type(exc).__name__}: {exc}"[:1000]
                try:
                    db = SessionLocal()
                    try:
                        row = db.query(AgentTrace).filter(AgentTrace.event_id == event_id).first()
                        if row:
                            row.status = err_status
                            row.node_exited_at = exited_at
                            row.duration_ms = duration_ms
                            row.decision_taken = "interrupt" if is_interrupt else "error"
                            row.error_message = err_msg
                            db.commit()
                    finally:
                        db.close()
                except Exception as db_exc:
                    logger.warning("Failed to update failed agent_trace row: %s", db_exc)
                raise
            finally:
                current_execution_id_var.reset(exec_tok)
                current_workflow_id_var.reset(wf_tok)

            exited_at = datetime.now(timezone.utc)
            duration_ms = max(0, int((time.monotonic() - t0) * 1000))
            decision = (
                result.get("prudence_decision")
                or result.get("purpose_classification")
                or ("clarification_needed" if result.get("pending_clarifications") else "ok")
            )
            next_node = next_node_fn(state, result) if next_node_fn else "next"
            output_summary = (
                f"pending={len(result.get('pending_clarifications', state.get('pending_clarifications') or []))}, "
                f"node_id={result.get('last_created_node_id', state.get('last_created_node_id'))}"
            )

            trace_entry = {
                "event_id": str(event_id),
                "session_id": session_id,
                "agent_name": agent_name,
                "status": "COMPLETED",
                "node_entered_at": entered_at.isoformat(),
                "node_exited_at": exited_at.isoformat(),
                "duration_ms": duration_ms,
                "input_summary": input_summary,
                "output_summary": output_summary,
                "decision_taken": str(decision),
                "next_node": next_node,
            }

            existing_trace = list(state.get("agent_trace") or [])
            existing_trace.append(trace_entry)
            result["agent_trace"] = existing_trace
            completed = list(state.get("completed_nodes") or [])
            if agent_name not in completed:
                completed.append(agent_name)
            result["completed_nodes"] = completed
            result["current_node"] = agent_name

            try:
                db = SessionLocal()
                try:
                    row = db.query(AgentTrace).filter(AgentTrace.event_id == event_id).first()
                    if row:
                        row.status = "COMPLETED"
                        row.node_exited_at = exited_at
                        row.duration_ms = duration_ms
                        row.output_summary = output_summary
                        row.decision_taken = str(decision)
                        row.next_node = next_node
                    if wf_uuid:
                        wf = db.query(WorkflowExecution).filter(WorkflowExecution.workflow_id == wf_uuid).first()
                        if wf:
                            wf.completed_nodes_json = completed
                            pending_clars = result.get("pending_clarifications")
                            if pending_clars is not None:
                                wf.pending_clarification_json = pending_clars[0] if pending_clars else None
                    else:
                        db.add(
                            AgentTrace(
                                event_id=event_id,
                                session_id=sess_uuid,
                                workflow_id=sess_uuid,
                                business_id=biz_uuid,
                                parent_execution_id=parent_exec_uuid,
                                agent_name=agent_name,
                                task_type=task_type,
                                status="COMPLETED",
                                node_entered_at=entered_at,
                                node_exited_at=exited_at,
                                duration_ms=duration_ms,
                                input_summary=input_summary,
                                output_summary=output_summary,
                                decision_taken=str(decision),
                                next_node=next_node,
                            )
                        )
                    db.commit()
                finally:
                    db.close()
            except Exception as exc:
                logger.warning("Failed to update COMPLETED agent_trace row: %s", exc)

            return result

        return wrapper

    return decorator
