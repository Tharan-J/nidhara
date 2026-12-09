"""Live 4-agent workflow monitor and chronological activity log from backend records."""

from typing import Any
import streamlit as st

from api_client import ApiError, NidharaApiClient


def _normalize_status(raw_status: str | None) -> str:
    """Map backend status strings to the required 5 display categories."""
    s = (raw_status or "").strip().upper()
    if s in {"PENDING", "QUEUED", "CREATED"}:
        return "Queued"
    if s in {"IN_PROGRESS", "RUNNING", "STARTED", "PROCESSING", "ACTIVE"}:
        return "Running"
    if s in {"COMPLETED", "SUCCEEDED", "DONE", "READY", "SUBMITTED"}:
        return "Completed"
    if s in {"FAILED", "DEAD_LETTER", "ERROR"}:
        return "Failed"
    if "CLARIFICATION" in s or "WAITING" in s:
        return "Waiting for clarification"
    return raw_status or "Unknown"


def render_agent_monitor_panel(
    client: NidharaApiClient,
    business_id: str,
    session_data: dict[str, Any],
) -> None:
    """Render live status for all 4 agents and chronological activity logs."""
    st.subheader("Agent Workflow Monitor")

    workflow_id = session_data.get("workflow_id", "")

    col_v, col_c, col_r = st.columns([2, 2, 1])
    with col_v:
        verification_id = st.text_input(
            "Verification ID (Bravest)",
            value=st.session_state.get("verification_id", ""),
            placeholder="ver_...",
            key="monitor_verification_id_input",
        ).strip()
        st.session_state["verification_id"] = verification_id
    with col_c:
        case_id = st.text_input(
            "Case ID (Case Agent)",
            value=st.session_state.get("case_id", ""),
            placeholder="case_...",
            key="monitor_case_id_input",
        ).strip()
        st.session_state["case_id"] = case_id
    with col_r:
        st.write("")
        st.write("")
        st.button("Refresh", key="refresh_agent_monitor", use_container_width=True)

    # Fetch real data from existing endpoints
    admin_tasks: list[dict[str, Any]] = []
    tasks_error: str | None = None
    try:
        task_resp = client.list_admin_tasks(business_id=business_id)
        admin_tasks = task_resp.get("tasks", [])
    except ApiError as exc:
        tasks_error = str(exc)

    evidence_run: dict[str, Any] | None = None
    if workflow_id:
        try:
            evidence_run = client.get_evidence_run(workflow_id=workflow_id)
        except ApiError:
            evidence_run = None

    verification_run: dict[str, Any] | None = None
    verification_audit: dict[str, Any] | None = None
    if verification_id:
        try:
            verification_run = client.get_verification_run(verification_id=verification_id)
            verification_audit = client.get_verification_audit_trail(
                verification_id=verification_id
            )
        except ApiError as exc:
            st.warning(f"Bravest lookup ({verification_id}): {exc}")

    case_status: dict[str, Any] | None = None
    case_history: dict[str, Any] | None = None
    if case_id:
        try:
            case_status = client.get_case_status(case_id=case_id)
            case_history = client.get_case_history(case_id=case_id)
        except ApiError as exc:
            st.warning(f"Case lookup ({case_id}): {exc}")

    # 4-Agent Status Cards
    a1, a2 = st.columns(2)
    a3, a4 = st.columns(2)

    with a1:
        _render_agent_card(
            agent_name="1. Intake Agent",
            status=_normalize_status(session_data.get("status")),
            raw_status=session_data.get("status"),
            business_id=business_id,
            task_id=session_data.get("session_id"),
            summary=f"Workflow: {workflow_id} | Turns: {len(session_data.get('turns', []))}",
        )

    with a2:
        if evidence_run:
            _render_agent_card(
                agent_name="2. Evidence Agent",
                status=_normalize_status(evidence_run.get("status")),
                raw_status=evidence_run.get("status"),
                business_id=evidence_run.get("business_id", business_id),
                task_id=evidence_run.get("workflow_id"),
                start_time=evidence_run.get("created_at"),
                end_time=evidence_run.get("updated_at"),
                summary=(
                    f"Graph: {evidence_run.get('graph_version') or 'pending'} | "
                    f"Tool calls: {evidence_run.get('tool_calls_count', 0)}"
                ),
                error=evidence_run.get("error_message"),
            )
        else:
            _render_agent_card(
                agent_name="2. Evidence Agent",
                status="Queued" if _has_task_for(admin_tasks, "EVIDENCE") else "Not started",
                business_id=business_id,
                task_id=workflow_id or "—",
                summary="No Evidence run record found yet for this workflow_id.",
            )

    with a3:
        if verification_run:
            _render_agent_card(
                agent_name="3. Bravest Verification Agent",
                status=_normalize_status(verification_run.get("status")),
                raw_status=verification_run.get("status"),
                business_id=verification_run.get("business_id", business_id),
                task_id=verification_run.get("verification_id"),
                start_time=verification_run.get("created_at"),
                end_time=verification_run.get("updated_at"),
                summary=(
                    f"Tasks: {verification_run.get('tasks_count', 0)} | "
                    f"Findings: {verification_run.get('findings_count', 0)} | "
                    f"Conflicts: {verification_run.get('conflicts_count', 0)}"
                ),
                error=verification_run.get("error_message"),
            )
        else:
            _render_agent_card(
                agent_name="3. Bravest Verification Agent",
                status="Queued" if _has_task_for(admin_tasks, "VERIFICATION") else "Not started",
                business_id=business_id,
                task_id=verification_id or "—",
                summary="Enter Verification ID above once Bravest run starts.",
            )

    with a4:
        if case_status:
            active_job = case_status.get("active_job") or {}
            _render_agent_card(
                agent_name="4. Case Agent",
                status=_normalize_status(case_status.get("status")),
                raw_status=case_status.get("status"),
                business_id=case_status.get("business_id", business_id),
                task_id=case_status.get("case_id"),
                start_time=case_status.get("created_at"),
                end_time=case_status.get("updated_at"),
                summary=(
                    f"Stage: {case_status.get('latest_assessment_stage') or 'N/A'} | "
                    f"Version: {case_status.get('latest_version_number') or 'N/A'} | "
                    f"Job: {active_job.get('status') or 'none'}"
                ),
                error=case_status.get("error_message"),
            )
        else:
            _render_agent_card(
                agent_name="4. Case Agent",
                status="Queued" if _has_task_for(admin_tasks, "CASE") else "Not started",
                business_id=business_id,
                task_id=case_id or "—",
                summary="Enter Case ID above once Case assessment starts.",
            )

    # Durable AgentTaskRecords
    with st.expander(f"Durable Agent Tasks ({len(admin_tasks)})", expanded=False):
        if tasks_error:
            st.warning(f"Admin task list unavailable: {tasks_error}")
        elif not admin_tasks:
            st.caption("No AgentTaskRecord entries found for this business.")
        else:
            for t in admin_tasks:
                st.markdown(
                    f"- `{t.get('task_id')}` | **{t.get('originating_agent')} → {t.get('receiving_agent')}** "
                    f"| `{t.get('task_type')}` | Status: `{_normalize_status(t.get('status'))}` "
                    f"(`{t.get('status')}`) | Attempts: {t.get('attempt_count')}/{t.get('max_attempts')}"
                )
                if t.get("error_message"):
                    st.error(t["error_message"])

    # Chronological Activity Logs
    st.subheader("Live Execution Logs")
    logs = _build_chronological_logs(
        session_data=session_data,
        admin_tasks=admin_tasks,
        evidence_run=evidence_run,
        verification_audit=verification_audit,
        case_history=case_history,
    )
    if not logs:
        st.caption(
            "No backend execution log entries recorded yet for this business/workflow. "
            "Note: unified streaming events are not exposed; logs are aggregated from backend "
            "tasks, tool traces, audit trail, and case version records."
        )
    else:
        log_lines = [
            f"{entry['ts']}  {entry['agent']:<10}  {entry['message']}"
            for entry in logs
        ]
        st.code("\n".join(log_lines), language="text")


def _has_task_for(tasks: list[dict[str, Any]], agent_keyword: str) -> bool:
    return any(
        agent_keyword in (t.get("receiving_agent") or "").upper()
        and (t.get("status") or "").upper() in {"PENDING", "IN_PROGRESS", "QUEUED"}
        for t in tasks
    )


def _render_agent_card(
    *,
    agent_name: str,
    status: str,
    raw_status: str | None = None,
    business_id: str = "",
    task_id: str | None = None,
    start_time: Any = None,
    end_time: Any = None,
    summary: str = "",
    error: str | None = None,
) -> None:
    with st.container(border=True):
        st.markdown(f"**{agent_name}**")
        badge = f"`{status}`" + (f" ({raw_status})" if raw_status and raw_status != status else "")
        st.markdown(f"Status: {badge}")
        st.caption(f"ID: {task_id or '—'} | Business: {business_id}")
        if start_time or end_time:
            st.caption(f"Start: {start_time or '—'} | Updated: {end_time or '—'}")
        if summary:
            st.caption(summary)
        if error:
            st.error(error)


def _build_chronological_logs(
    *,
    session_data: dict[str, Any],
    admin_tasks: list[dict[str, Any]],
    evidence_run: dict[str, Any] | None,
    verification_audit: dict[str, Any] | None,
    case_history: dict[str, Any] | None,
) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []

    for turn in session_data.get("turns", []):
        ts = str(turn.get("created_at") or "")
        speaker = turn.get("speaker", "OWNER")
        modality = turn.get("input_modality", "TEXT")
        entries.append(
            {
                "ts": ts,
                "agent": "Intake",
                "message": f"{speaker} {modality} turn recorded (lang={turn.get('language_code')})",
            }
        )

    for t in admin_tasks:
        entries.append(
            {
                "ts": str(t.get("updated_at") or t.get("created_at") or ""),
                "agent": str(t.get("receiving_agent") or "Orchestrator"),
                "message": f"Task {t.get('task_id')} [{t.get('task_type')}] -> {t.get('status')}",
            }
        )

    if evidence_run:
        for tr in evidence_run.get("tool_traces", []):
            entries.append(
                {
                    "ts": str(tr.get("created_at") or ""),
                    "agent": "Evidence",
                    "message": (
                        f"Tool {tr.get('tool_name')} (iter {tr.get('iteration')}) -> "
                        f"{tr.get('status')} ({tr.get('duration_ms')} ms)"
                    ),
                }
            )

    if verification_audit:
        for vt in verification_audit.get("tasks", []):
            entries.append(
                {
                    "ts": "",
                    "agent": "Bravest",
                    "message": f"Thread {vt.get('task_id')} [{vt.get('thread_type')}] -> {vt.get('status')}",
                }
            )
        for f in verification_audit.get("findings", []):
            entries.append(
                {
                    "ts": "",
                    "agent": "Bravest",
                    "message": f"Finding {f.get('finding_id')} -> {f.get('status')} ({f.get('evidence_strength')})",
                }
            )

    if case_history:
        for v in case_history.get("versions", []):
            entries.append(
                {
                    "ts": str(v.get("calculated_at") or ""),
                    "agent": "Case",
                    "message": (
                        f"Assessment v{v.get('version_number')} ({v.get('assessment_stage')}) "
                        f"version_id={v.get('version_id')} tier={v.get('consistency_tier')}"
                    ),
                }
            )

    entries.sort(key=lambda e: e["ts"])
    return entries
