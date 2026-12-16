import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import (
    AgentTrace,
    Business,
    Clarification,
    Dossier,
    EvidenceGraph,
    LLMCallLog,
    Scheme,
    WorkflowExecution,
)
from app.db.session import get_db

admin_router = APIRouter()

# Registered LangGraph agents in the Nidhara pipeline
REGISTERED_AGENTS = [
    {
        "agent_id": "intake",
        "key": "intake",
        "name": "Intake Voice Agent",
        "responsibility": "Onboarding, voice/text intake, and initial state normalization.",
    },
    {
        "agent_id": "evidence",
        "key": "evidence",
        "name": "Evidence Intelligence Agent",
        "responsibility": "Extract and reconcile financial evidence into the Evidence Graph.",
    },
    {
        "agent_id": "readiness_coach",
        "key": "readiness_coach",
        "name": "Readiness Coach Agent",
        "responsibility": "Identify discrepancies and raise owner clarifications.",
    },
    {
        "agent_id": "receivables_monitor",
        "key": "receivables_monitor",
        "name": "Receivables Monitor Agent",
        "responsibility": "Scan overdue receivables and prepare MSME Samadhaan drafts.",
    },
    {
        "agent_id": "lsp",
        "key": "lsp",
        "name": "LSP & Case Agent",
        "responsibility": "Credit purpose classification, prudence checks, scheme matching, and dossier assembly.",
    },
]

_AGENT_ALIAS_MAP = {
    "INTAKE_AGENT": "intake",
    "EVIDENCE_AGENT": "evidence",
    "VERIFICATION_AGENT": "readiness_coach",
    "CASE_AGENT": "lsp",
}


def _resolve_agent_filter(agent: Optional[str]) -> Optional[str]:
    if not agent or agent == "ALL":
        return None
    return _AGENT_ALIAS_MAP.get(agent, agent)


def _safe_uuid(val: Optional[str]) -> Optional[uuid.UUID]:
    if not val:
        return None
    try:
        return uuid.UUID(str(val))
    except Exception:
        return None


def _iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _serialize_trace(r: AgentTrace) -> dict[str, Any]:
    return {
        "execution_id": str(r.event_id),
        "event_id": str(r.event_id),
        "agent_id": r.agent_name,
        "agent_name": r.agent_name,
        "workflow_id": str(r.workflow_id or r.session_id) if (r.workflow_id or r.session_id) else None,
        "session_id": str(r.session_id) if r.session_id else None,
        "business_id": str(r.business_id) if r.business_id else "—",
        "parent_execution_id": str(r.parent_execution_id) if r.parent_execution_id else None,
        "task_type": r.task_type or "pipeline_step",
        "status": r.status or "COMPLETED",
        "started_at": _iso(r.node_entered_at),
        "ended_at": _iso(r.node_exited_at),
        "created_at": _iso(r.node_entered_at),
        "duration_ms": r.duration_ms,
        "input_summary": r.input_summary,
        "output_summary": r.output_summary,
        "decision_taken": r.decision_taken,
        "next_node": r.next_node,
        "error_message": r.error_message,
    }


def _serialize_llm_call(r: LLMCallLog) -> dict[str, Any]:
    return {
        "id": str(r.call_id),
        "call_id": str(r.call_id),
        "agent_id": r.agent_name,
        "agent_name": r.agent_name,
        "agent": r.agent_name,
        "execution_id": str(r.execution_id) if r.execution_id else None,
        "workflow_id": str(r.workflow_id or r.session_id) if (r.workflow_id or r.session_id) else None,
        "provider": r.provider or "gemini",
        "model": r.model,
        "model_name": r.model,
        "input_tokens": r.prompt_tokens,
        "prompt_tokens": r.prompt_tokens,
        "output_tokens": r.completion_tokens,
        "completion_tokens": r.completion_tokens,
        "total_tokens": r.total_tokens,
        "input_cost_usd": float(r.input_cost_usd) if r.input_cost_usd is not None else None,
        "output_cost_usd": float(r.output_cost_usd) if r.output_cost_usd is not None else None,
        "cost_usd": float(r.cost_usd) if r.cost_usd is not None else None,
        "recorded_cost": float(r.cost_usd) if r.cost_usd is not None else None,
        "currency": r.currency or "USD",
        "pricing_source": r.pricing_source,
        "latency_ms": r.latency_ms,
        "status": r.status or "SUCCESS",
        "error_category": r.error_category,
        "retry_count": r.retry_count or 0,
        "timeout_ms": r.timeout_ms,
        "request_timestamp": _iso(r.request_timestamp),
        "response_timestamp": _iso(r.response_timestamp),
        "created_at": _iso(r.timestamp),
    }


# ── Dashboard & Operations Summaries ──────────────────────────────────────────

@admin_router.get("/api/v1/admin/dashboard/summary")
def admin_dashboard_summary(db: Session = Depends(get_db)):
    total_msmes = db.query(func.count(Business.user_id)).scalar() or 0
    verified_profiles = db.query(func.count(EvidenceGraph.user_id)).scalar() or 0
    scheme_eligible = db.query(func.count(Dossier.dossier_id)).scalar() or 0
    pending_reviews = (
        db.query(func.count(Clarification.exchange_id))
        .filter(Clarification.resolution.is_(None))
        .scalar()
        or 0
    )
    return {
        "total_msmes": int(total_msmes),
        "verified_profiles": int(verified_profiles),
        "scheme_eligible": int(scheme_eligible),
        "pending_reviews": int(pending_reviews),
    }


@admin_router.get("/api/v1/admin/operations/summary")
def admin_operations_summary(db: Session = Depends(get_db)):
    total_executions = db.query(func.count(AgentTrace.event_id)).scalar() or 0
    failed_executions = (
        db.query(func.count(AgentTrace.event_id))
        .filter(AgentTrace.status == "FAILED")
        .scalar()
        or 0
    )
    total_llm_calls = db.query(func.count(LLMCallLog.call_id)).scalar() or 0
    total_workflows = db.query(func.count(WorkflowExecution.workflow_id)).scalar() or 0
    return {
        "total_executions": int(total_executions),
        "failed_executions": int(failed_executions),
        "total_llm_calls": int(total_llm_calls),
        "total_workflows": int(total_workflows),
    }


# ── Agent Monitoring ──────────────────────────────────────────────────────────

@admin_router.get("/api/v1/admin/agents")
@admin_router.get("/api/v1/admin/agents/status")
def admin_agents_status(db: Session = Depends(get_db)):
    rows = db.query(AgentTrace).all()
    by_agent: dict[str, list[AgentTrace]] = {}
    for r in rows:
        key = r.agent_name or "unknown"
        by_agent.setdefault(key, []).append(r)

    agents_out = []
    for spec in REGISTERED_AGENTS:
        key = spec["key"]
        traces = by_agent.get(key, [])
        completed = sum(1 for t in traces if (t.status or "COMPLETED") == "COMPLETED")
        failed = sum(1 for t in traces if t.status == "FAILED")
        running = sum(1 for t in traces if t.status in ("RUNNING", "PENDING"))
        last_trace = max(traces, key=lambda t: t.node_entered_at or datetime.min.replace(tzinfo=timezone.utc)) if traces else None

        # Derive health from actual execution history rather than module import alone
        if running > 0:
            status = "Running"
        elif failed > 0 and completed == 0:
            status = "Degraded"
        elif completed > 0:
            status = "Healthy"
        else:
            status = "Idle"

        agents_out.append({
            "agent_id": spec["agent_id"],
            "key": key,
            "name": spec["name"],
            "responsibility": spec["responsibility"],
            "status": status,
            "total_executions": len(traces),
            "completed_executions": completed,
            "failed_executions": failed,
            "active_executions": running,
            "last_execution_at": _iso(last_trace.node_entered_at) if last_trace else None,
        })

    return {"agents": agents_out}


@admin_router.get("/api/v1/admin/agents/executions")
@admin_router.get("/api/v1/admin/agent-executions")
def admin_agent_executions(
    agent: Optional[str] = None,
    status: Optional[str] = None,
    workflow_id: Optional[str] = None,
    search: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    q = db.query(AgentTrace)
    resolved_agent = _resolve_agent_filter(agent)
    if resolved_agent:
        q = q.filter(AgentTrace.agent_name == resolved_agent)
    if status and status != "ALL":
        q = q.filter(AgentTrace.status == status)
    if workflow_id:
        wf_uuid = _safe_uuid(workflow_id)
        if wf_uuid:
            q = q.filter((AgentTrace.workflow_id == wf_uuid) | (AgentTrace.session_id == wf_uuid))

    total = q.count()
    rows = (
        q.order_by(AgentTrace.node_entered_at.desc().nullslast())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    items = [_serialize_trace(r) for r in rows]
    if search and search.strip():
        sq = search.strip().lower()
        items = [
            it for it in items
            if sq in (it["execution_id"] or "").lower()
            or sq in (it["business_id"] or "").lower()
            or sq in (it["agent_name"] or "").lower()
        ]

    return {
        "executions": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@admin_router.get("/api/v1/admin/agents/{agent_id}")
def admin_agent_detail(agent_id: str, db: Session = Depends(get_db)):
    key = _resolve_agent_filter(agent_id) or agent_id
    spec = next((a for a in REGISTERED_AGENTS if a["agent_id"] == key or a["key"] == key), None)
    if not spec:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_id}' not found")
    traces = (
        db.query(AgentTrace)
        .filter(AgentTrace.agent_name == key)
        .order_by(AgentTrace.node_entered_at.desc().nullslast())
        .limit(20)
        .all()
    )
    return {
        **spec,
        "recent_executions": [_serialize_trace(t) for t in traces],
    }


@admin_router.get("/api/v1/admin/agents/{agent_id}/executions")
def admin_single_agent_executions(
    agent_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    key = _resolve_agent_filter(agent_id) or agent_id
    q = db.query(AgentTrace).filter(AgentTrace.agent_name == key)
    total = q.count()
    rows = (
        q.order_by(AgentTrace.node_entered_at.desc().nullslast())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "agent_id": key,
        "executions": [_serialize_trace(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@admin_router.get("/api/v1/admin/agent-executions/{execution_id}")
def admin_execution_detail(execution_id: str, db: Session = Depends(get_db)):
    eid = _safe_uuid(execution_id)
    if not eid:
        raise HTTPException(status_code=400, detail="Invalid execution_id UUID")
    row = db.query(AgentTrace).filter(AgentTrace.event_id == eid).first()
    if not row:
        raise HTTPException(status_code=404, detail="Execution not found")
    llm_calls = db.query(LLMCallLog).filter(LLMCallLog.execution_id == eid).all()
    return {
        "execution": _serialize_trace(row),
        "llm_calls": [_serialize_llm_call(c) for c in llm_calls],
    }


# ── LLM Monitoring ────────────────────────────────────────────────────────────

def _build_llm_query(
    db: Session,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    status: Optional[str] = None,
    agent: Optional[str] = None,
    workflow_id: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
):
    q = db.query(LLMCallLog)
    if provider and provider != "ALL":
        q = q.filter(LLMCallLog.provider == provider)
    if model and model != "ALL":
        q = q.filter(LLMCallLog.model == model)
    if status and status != "ALL":
        q = q.filter(LLMCallLog.status == status)
    resolved_agent = _resolve_agent_filter(agent)
    if resolved_agent:
        q = q.filter(LLMCallLog.agent_name == resolved_agent)
    if workflow_id:
        wf_uuid = _safe_uuid(workflow_id)
        if wf_uuid:
            q = q.filter((LLMCallLog.workflow_id == wf_uuid) | (LLMCallLog.session_id == wf_uuid))
    if start_date:
        try:
            q = q.filter(LLMCallLog.timestamp >= datetime.fromisoformat(start_date))
        except Exception:
            pass
    if end_date:
        try:
            q = q.filter(LLMCallLog.timestamp <= datetime.fromisoformat(end_date))
        except Exception:
            pass
    return q


@admin_router.get("/api/v1/admin/llm-usage")
@admin_router.get("/api/v1/admin/llm/usage")
def admin_llm_usage(
    provider: Optional[str] = None,
    model: Optional[str] = None,
    status: Optional[str] = None,
    agent: Optional[str] = None,
    workflow_id: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    q = _build_llm_query(db, provider, model, status, agent, workflow_id, start_date, end_date)
    all_rows = q.order_by(LLMCallLog.timestamp.desc().nullslast()).all()
    total_count = len(all_rows)

    total_input = sum(int(r.prompt_tokens) for r in all_rows if r.prompt_tokens is not None)
    total_output = sum(int(r.completion_tokens) for r in all_rows if r.completion_tokens is not None)
    total_tokens = sum(int(r.total_tokens) for r in all_rows if r.total_tokens is not None)
    cost_values = [float(r.cost_usd) for r in all_rows if r.cost_usd is not None]
    total_cost = round(sum(cost_values), 6) if cost_values else None
    latencies = [int(r.latency_ms) for r in all_rows if r.latency_ms is not None]
    avg_latency_ms = round(sum(latencies) / len(latencies), 1) if latencies else None
    failed_count = sum(1 for r in all_rows if r.status == "FAILED")
    failure_rate = round((failed_count / total_count) * 100, 2) if total_count > 0 else 0.0

    # Breakdowns
    by_provider: dict[str, dict[str, Any]] = {}
    by_model: dict[str, dict[str, Any]] = {}
    for r in all_rows:
        p = r.provider or "gemini"
        m = r.model or "unknown"
        for bucket, key in ((by_provider, p), (by_model, m)):
            entry = bucket.setdefault(key, {"calls": 0, "tokens": 0, "cost_usd": None})
            entry["calls"] += 1
            if r.total_tokens is not None:
                entry["tokens"] += int(r.total_tokens)
            if r.cost_usd is not None:
                entry["cost_usd"] = round((entry["cost_usd"] or 0.0) + float(r.cost_usd), 6)

    offset = (page - 1) * page_size
    paged_rows = all_rows[offset : offset + page_size]

    return {
        "total_invocations": total_count,
        "total_input_tokens": total_input,
        "total_output_tokens": total_output,
        "total_tokens": total_tokens,
        "total_cost_usd": total_cost,
        "avg_latency_ms": avg_latency_ms,
        "failed_calls": failed_count,
        "failure_rate_pct": failure_rate,
        "by_provider": by_provider,
        "by_model": by_model,
        "records": [_serialize_llm_call(r) for r in paged_rows],
        "page": page,
        "page_size": page_size,
        "total": total_count,
    }


@admin_router.get("/api/v1/admin/llm/calls")
def admin_llm_calls(
    provider: Optional[str] = None,
    model: Optional[str] = None,
    status: Optional[str] = None,
    agent: Optional[str] = None,
    workflow_id: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    q = _build_llm_query(db, provider, model, status, agent, workflow_id, start_date, end_date)
    total = q.count()
    rows = (
        q.order_by(LLMCallLog.timestamp.desc().nullslast())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "calls": [_serialize_llm_call(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@admin_router.get("/api/v1/admin/llm/calls/{call_id}")
def admin_llm_call_detail(call_id: str, db: Session = Depends(get_db)):
    cid = _safe_uuid(call_id)
    if not cid:
        raise HTTPException(status_code=400, detail="Invalid call_id UUID")
    row = db.query(LLMCallLog).filter(LLMCallLog.call_id == cid).first()
    if not row:
        raise HTTPException(status_code=404, detail="LLM call not found")
    return {"call": _serialize_llm_call(row)}


@admin_router.get("/api/v1/admin/llm/providers")
def admin_llm_providers(db: Session = Depends(get_db)):
    rows = db.query(
        LLMCallLog.provider,
        LLMCallLog.model,
        func.count(LLMCallLog.call_id),
        func.coalesce(func.sum(LLMCallLog.total_tokens), 0),
    ).group_by(LLMCallLog.provider, LLMCallLog.model).all()

    return {
        "providers": [
            {
                "provider": r[0] or "gemini",
                "model": r[1],
                "calls": int(r[2] or 0),
                "total_tokens": int(r[3] or 0),
                "configured": bool(settings.effective_gemini_api_key) if (r[0] or "gemini") == "gemini" else bool(settings.SARVAM_API_KEY),
            }
            for r in rows
        ]
    }


# ── Workflow Monitoring ───────────────────────────────────────────────────────

@admin_router.get("/api/v1/orchestrator/admin/workflows")
@admin_router.get("/api/v1/admin/workflows")
def admin_workflows(
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    q = db.query(WorkflowExecution)
    if status and status != "ALL":
        q = q.filter(WorkflowExecution.status == status)

    total = q.count()
    wf_rows = (
        q.order_by(WorkflowExecution.started_at.desc().nullslast())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    biz_ids = [w.business_id for w in wf_rows if w.business_id]
    biz_map = {}
    if biz_ids:
        for b in db.query(Business).filter(Business.user_id.in_(biz_ids)).all():
            biz_map[str(b.user_id)] = b.name

    workflows_out = []
    for w in wf_rows:
        traces = (
            db.query(AgentTrace)
            .filter((AgentTrace.workflow_id == w.workflow_id) | (AgentTrace.session_id == w.workflow_id))
            .order_by(AgentTrace.node_entered_at.asc().nullslast())
            .all()
        )
        participating = list(dict.fromkeys(t.agent_name for t in traces if t.agent_name))
        failed_stages = [t.agent_name for t in traces if t.status == "FAILED" and t.agent_name]
        workflows_out.append({
            "global_workflow_id": str(w.workflow_id),
            "workflow_id": str(w.workflow_id),
            "workflow_type": w.workflow_type,
            "business_id": str(w.business_id) if w.business_id else None,
            "business_name": biz_map.get(str(w.business_id)) if w.business_id else None,
            "status": w.status,
            "current_stage": w.current_stage or "unknown",
            "active_agent": w.active_agent,
            "started_at": _iso(w.started_at),
            "ended_at": _iso(w.ended_at),
            "duration_ms": w.duration_ms,
            "error_message": w.error_message,
            "participating_agents": participating,
            "failed_stages": failed_stages,
            "revision": w.revision or 1,
        })

    return {
        "workflows": workflows_out,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@admin_router.get("/api/v1/admin/workflows/{workflow_id}")
@admin_router.get("/api/v1/admin/workflow-executions/{workflow_id}")
def admin_workflow_detail(workflow_id: str, db: Session = Depends(get_db)):
    wf_uuid = _safe_uuid(workflow_id)
    if not wf_uuid:
        raise HTTPException(status_code=400, detail="Invalid workflow_id UUID")
    w = db.query(WorkflowExecution).filter(WorkflowExecution.workflow_id == wf_uuid).first()
    if not w:
        raise HTTPException(status_code=404, detail="Workflow execution not found")
    traces = (
        db.query(AgentTrace)
        .filter((AgentTrace.workflow_id == wf_uuid) | (AgentTrace.session_id == wf_uuid))
        .order_by(AgentTrace.node_entered_at.asc().nullslast())
        .all()
    )
    return {
        "workflow": {
            "global_workflow_id": str(w.workflow_id),
            "workflow_id": str(w.workflow_id),
            "workflow_type": w.workflow_type,
            "business_id": str(w.business_id) if w.business_id else None,
            "status": w.status,
            "current_stage": w.current_stage,
            "active_agent": w.active_agent,
            "started_at": _iso(w.started_at),
            "ended_at": _iso(w.ended_at),
            "duration_ms": w.duration_ms,
            "error_message": w.error_message,
            "revision": w.revision,
        },
        "timeline": [_serialize_trace(t) for t in traces],
    }


# ── Audit Logs ────────────────────────────────────────────────────────────────

@admin_router.get("/api/v1/admin/audit-logs")
def admin_audit_logs(
    event_type: Optional[str] = None,
    agent: Optional[str] = None,
    workflow_id: Optional[str] = None,
    severity: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    events: list[dict[str, Any]] = []

    traces = db.query(AgentTrace).order_by(AgentTrace.node_entered_at.desc().nullslast()).limit(200).all()
    for t in traces:
        is_failed = t.status == "FAILED"
        events.append({
            "event_id": str(t.event_id),
            "event_type": "AGENT_FAILED" if is_failed else "AGENT_EXECUTION",
            "actor": t.agent_name or "agent",
            "actor_agent": t.agent_name,
            "workflow_id": str(t.workflow_id or t.session_id) if (t.workflow_id or t.session_id) else None,
            "resource": str(t.workflow_id or t.session_id or t.event_id),
            "severity": "ERROR" if is_failed else "INFO",
            "outcome": "Failed" if is_failed else "Success",
            "status": t.status,
            "created_at": _iso(t.node_entered_at),
            "summary": t.error_message or f"Decision={t.decision_taken or 'ok'}; {t.output_summary or ''}".strip(),
            "error_details": t.error_message,
        })

    llm_failures = (
        db.query(LLMCallLog)
        .filter(LLMCallLog.status == "FAILED")
        .order_by(LLMCallLog.timestamp.desc().nullslast())
        .limit(100)
        .all()
    )
    for c in llm_failures:
        events.append({
            "event_id": str(c.call_id),
            "event_type": "LLM_CALL_FAILED",
            "actor": c.agent_name or "llm",
            "actor_agent": c.agent_name,
            "workflow_id": str(c.workflow_id or c.session_id) if (c.workflow_id or c.session_id) else None,
            "resource": f"{c.provider or 'gemini'}/{c.model}",
            "severity": "ERROR",
            "outcome": "Failed",
            "status": "FAILED",
            "created_at": _iso(c.timestamp),
            "summary": f"LLM call failed ({c.error_category or 'error'})",
            "error_details": c.error_category,
        })

    events.sort(key=lambda e: e["created_at"] or "", reverse=True)

    resolved_agent = _resolve_agent_filter(agent)
    filtered = []
    for e in events:
        if event_type and event_type != "ALL" and e["event_type"] != event_type:
            continue
        if resolved_agent and e["actor_agent"] != resolved_agent:
            continue
        if workflow_id and e["workflow_id"] != workflow_id:
            continue
        if severity and severity != "ALL" and e["severity"] != severity:
            continue
        filtered.append(e)

    total = len(filtered)
    offset = (page - 1) * page_size
    paged = filtered[offset : offset + page_size]
    return {
        "events": paged,
        "logs": paged,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


# ── System Health ─────────────────────────────────────────────────────────────

@admin_router.get("/api/v1/admin/system/health")
@admin_router.get("/api/v1/admin/health")
def admin_system_health(db: Session = Depends(get_db)):
    postgres_ok = False
    try:
        db.execute(text("SELECT 1"))
        postgres_ok = True
    except Exception:
        postgres_ok = False

    last_success = (
        db.query(AgentTrace)
        .filter(AgentTrace.status == "COMPLETED")
        .order_by(AgentTrace.node_exited_at.desc().nullslast())
        .first()
    )
    recent_failures = (
        db.query(func.count(AgentTrace.event_id))
        .filter(AgentTrace.status == "FAILED")
        .scalar()
        or 0
    )

    return {
        "status": "ok" if postgres_ok else "degraded",
        "postgres_ok": postgres_ok,
        "database_ok": postgres_ok,
        "neo4j_ok": False,  # NetworkX-backed EvidenceGraph in PostgreSQL; no Neo4j service configured
        "gemini_configured": bool(settings.effective_gemini_api_key),
        "sarvam_configured": bool(settings.SARVAM_API_KEY),
        "recent_agent_failures": int(recent_failures),
        "last_successful_execution_at": _iso(last_success.node_exited_at) if last_success else None,
    }


@admin_router.get("/api/v1/case/health")
def case_agent_health(db: Session = Depends(get_db)):
    scheme_count = db.query(func.count(Scheme.scheme_code)).scalar() or 0
    return {
        "runtime_available": True,
        "schemes_loaded": int(scheme_count),
    }


@admin_router.get("/api/v1/admin/health/agents")
def admin_health_agents(db: Session = Depends(get_db)):
    return admin_agents_status(db=db)


@admin_router.get("/api/v1/admin/health/providers")
def admin_health_providers(db: Session = Depends(get_db)):
    return admin_llm_providers(db=db)
