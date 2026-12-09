"""Unified 4-agent workflow dashboard and developer task observability panel."""

from typing import Any
import streamlit as st

from api_client import ApiError, NidharaApiClient


def fetch_workflow_snapshot(
    client: NidharaApiClient,
    *,
    business_id: str,
    session_data: dict[str, Any],
) -> dict[str, Any]:
    """Fetch all real backend workflow/agent state without inventing missing fields."""
    session_id = session_data["session_id"]
    workflow_id = session_data.get("workflow_id", "")

    admin_tasks: list[dict[str, Any]] = []
    tasks_error: str | None = None
    try:
        admin_tasks = client.list_admin_tasks(business_id=business_id).get("tasks", [])
    except ApiError as exc:
        tasks_error = str(exc)

    evidence_run: dict[str, Any] | None = None
    if workflow_id:
        try:
            evidence_run = client.get_evidence_run(workflow_id=workflow_id)
        except ApiError:
            evidence_run = None

    graph_versions: list[dict[str, Any]] = []
    try:
        graph_versions = client.get_graph_versions(business_id=business_id).get("versions", [])
    except ApiError:
        graph_versions = []

    graph_summary: dict[str, Any] | None = None
    active_gv = (evidence_run or {}).get("graph_version") or (
        graph_versions[-1].get("graph_version") if graph_versions else None
    )
    if active_gv:
        try:
            graph_summary = client.get_evidence_graph(
                business_id=business_id, graph_version=active_gv
            )
        except ApiError:
            graph_summary = None

    # Auto-discover case_id from Intake dossier endpoint if available
    intake_dossier: dict[str, Any] | None = None
    try:
        intake_dossier = client.get_intake_dossier(session_id=session_id, explain=False)
        if intake_dossier.get("case_id") and not st.session_state.get("case_id"):
            st.session_state["case_id"] = str(intake_dossier["case_id"])
    except ApiError:
        intake_dossier = None

    # Auto-discover verification_id from CASE_FINAL_ASSESSMENT correlation_id if present
    if not st.session_state.get("verification_id"):
        for t in admin_tasks:
            if t.get("task_type") == "CASE_FINAL_ASSESSMENT" and t.get("correlation_id"):
                st.session_state["verification_id"] = str(t["correlation_id"])
                break

    case_id = st.session_state.get("case_id", "").strip()
    case_status: dict[str, Any] | None = None
    case_history: dict[str, Any] | None = None
    if case_id:
        try:
            case_status = client.get_case_status(case_id=case_id)
            case_history = client.get_case_history(case_id=case_id)
            if not st.session_state.get("verification_id"):
                for ver in (case_history or {}).get("versions", []):
                    if ver.get("verification_id"):
                        st.session_state["verification_id"] = str(ver["verification_id"])
                        break
        except ApiError:
            case_status = None

    verification_id = st.session_state.get("verification_id", "").strip()
    verification_run: dict[str, Any] | None = None
    verification_audit: dict[str, Any] | None = None
    verification_clarifications: list[dict[str, Any]] = []
    if verification_id:
        try:
            verification_run = client.get_verification_run(verification_id=verification_id)
            verification_audit = client.get_verification_audit_trail(
                verification_id=verification_id
            )
            verification_clarifications = client.get_verification_clarifications(
                verification_id=verification_id
            ).get("clarifications", [])
        except ApiError:
            verification_run = None

    clarifications: list[dict[str, Any]] = []
    try:
        clarifications = client.list_clarifications(session_id=session_id).get(
            "clarifications", []
        )
    except ApiError:
        clarifications = []

    return {
        "admin_tasks": admin_tasks,
        "tasks_error": tasks_error,
        "evidence_run": evidence_run,
        "graph_versions": graph_versions,
        "graph_summary": graph_summary,
        "intake_dossier": intake_dossier,
        "case_id": case_id,
        "case_status": case_status,
        "case_history": case_history,
        "verification_id": verification_id,
        "verification_run": verification_run,
        "verification_audit": verification_audit,
        "verification_clarifications": verification_clarifications,
        "clarifications": clarifications,
    }


def _derive_overall_and_stage(
    session_data: dict[str, Any], snap: dict[str, Any]
) -> tuple[str, str, str]:
    """Derive overall status, current active stage, and last-updated timestamp from real APIs."""
    tasks = snap["admin_tasks"]
    wf_tasks = [t for t in tasks if t.get("workflow_id") == session_data.get("workflow_id")]
    last_updated = max(
        [str(t.get("updated_at") or "") for t in wf_tasks] or ["—"]
    )

    running_tasks = [t for t in wf_tasks if t.get("status") in {"RUNNING", "CLAIMED"}]
    pending_tasks = [t for t in wf_tasks if t.get("status") in {"PENDING", "RETRY_WAIT"}]
    waiting_tasks = [t for t in wf_tasks if t.get("status") == "WAITING_DEPENDENCY"]
    failed_tasks = [t for t in wf_tasks if t.get("status") == "DEAD_LETTER"]

    case_status = snap["case_status"] or {}
    ver_run = snap["verification_run"] or {}
    ev_run = snap["evidence_run"] or {}

    if case_status.get("latest_assessment_stage") in {"UPDATED", "FINAL_QUALIFIED"}:
        overall = f"FINAL_DOSSIER_READY ({case_status.get('latest_assessment_stage')})"
    elif case_status.get("latest_assessment_stage") == "INITIAL":
        overall = "INITIAL_DOSSIER_READY (Bravest / Final pending)"
    elif running_tasks or pending_tasks:
        overall = "PROCESSING"
    elif ev_run.get("status") == "COMPLETED":
        overall = "EVIDENCE_COMPLETED"
    elif failed_tasks:
        overall = "FAILED_TASKS_PRESENT"
    else:
        overall = f"INTAKE_{session_data.get('status', 'ACTIVE')}"

    if running_tasks:
        stage = f"{running_tasks[0].get('receiving_agent')} ({running_tasks[0].get('task_type')})"
    elif pending_tasks:
        stage = f"Queued: {pending_tasks[0].get('task_type')}"
    elif waiting_tasks:
        stage = f"Waiting dependency: {waiting_tasks[0].get('task_type')}"
    elif ver_run.get("status") in {"RUNNING", "AWAITING_CLARIFICATION"}:
        stage = f"Bravest ({ver_run.get('status')})"
    elif case_status.get("status") in {"RUNNING", "CLARIFICATION_REQUIRED"}:
        stage = f"Case ({case_status.get('status')})"
    else:
        stage = "Intake / Ready"

    return overall, stage, last_updated


def render_workflow_dashboard(
    client: NidharaApiClient,
    *,
    business_id: str,
    display_name: str,
    session_data: dict[str, Any],
    snap: dict[str, Any],
) -> None:
    """Render the unified 4-agent workflow overview and developer task observability."""
    workflow_id = session_data.get("workflow_id", "")
    overall, active_stage, last_updated = _derive_overall_and_stage(session_data, snap)
    completeness = session_data.get("completeness") or {}
    wf_tasks = [
        t for t in snap["admin_tasks"] if t.get("workflow_id") == workflow_id
    ]
    retries_or_errors = [
        t for t in wf_tasks if (t.get("attempt_count", 0) > 0 or t.get("error_message"))
    ]

    with st.container(border=True):
        st.markdown("### Unified Workflow Overview")
        h1, h2, h3, h4 = st.columns(4)
        h1.metric("Business", f"{display_name}", help=f"business_id: {business_id}")
        h2.metric("Overall Status", overall)
        h3.metric("Current Active Stage", active_stage)
        h4.metric("Workflow ID", workflow_id or "—")

        st.caption(
            f"Business ID: `{business_id}` | Last task update: `{last_updated}` | "
            "Workflow Mode (`FIRST_TIME` vs `RETURNING`): *not directly exposed by current REST API*"
        )
        if retries_or_errors:
            st.warning(
                f"{len(retries_or_errors)} task(s) with retries or errors detected in this workflow. "
                "See Developer Observability below."
            )

        # 4-Agent Stage Layout
        c_in, c_ev, c_br, c_ca = st.columns(4)
        with c_in:
            with st.container(border=True):
                st.markdown("**1. Intake Agent**")
                st.caption(f"Session: `{session_data.get('session_id')}` (`{session_data.get('status')}`)")
                st.caption(
                    f"Completeness: `{completeness.get('completeness_pct', 0)}%` "
                    f"({completeness.get('total_facts', 0)} facts)"
                )
                ev_tasks = [t for t in wf_tasks if t.get("task_type") == "EVIDENCE_PROCESS_PACKAGE"]
                readiness_txt = "Auto-handoff triggered" if ev_tasks else "Collecting profile / docs"
                st.caption(f"Readiness: {readiness_txt}")

        with c_ev:
            with st.container(border=True):
                st.markdown("**2. Evidence Agent**")
                ev_run = snap["evidence_run"]
                ev_tasks = [t for t in wf_tasks if "EVIDENCE" in (t.get("task_type") or "")]
                latest_ev_task = ev_tasks[0] if ev_tasks else None
                if ev_run:
                    st.caption(f"Run Status: `{ev_run.get('status')}`")
                    st.caption(f"Graph Version: `{ev_run.get('graph_version') or 'pending'}`")
                    gs = snap["graph_summary"] or {}
                    if gs.get("nodes") is not None:
                        st.caption(
                            f"Graph: {len(gs.get('nodes', []))} nodes, {len(gs.get('relationships', []))} edges"
                        )
                    if ev_run.get("error_message"):
                        st.error(ev_run["error_message"])
                elif latest_ev_task:
                    st.caption(f"Task Status: `{latest_ev_task.get('status')}`")
                    st.caption(f"Type: `{latest_ev_task.get('task_type')}`")
                else:
                    st.caption("Status: `NOT_STARTED` (awaits Intake readiness)")

        with c_br:
            with st.container(border=True):
                st.markdown("**3. Bravest Verification**")
                ver_run = snap["verification_run"]
                ver_tasks = [t for t in wf_tasks if "VERIFICATION" in (t.get("task_type") or "")]
                if ver_run:
                    st.caption(f"Overall Status: `{ver_run.get('status')}`")
                    st.caption(
                        f"Threads/Tasks: {ver_run.get('tasks_count', 0)} | "
                        f"Findings: {ver_run.get('findings_count', 0)}"
                    )
                    st.caption(f"Verification ID: `{ver_run.get('verification_id')}`")
                    if ver_run.get("error_message"):
                        st.error(ver_run["error_message"])
                elif ver_tasks:
                    st.caption(f"Task Status: `{ver_tasks[0].get('status')}`")
                    st.caption("Paste `ver_...` below if running to inspect 5 threads.")
                else:
                    st.caption("Status: `NOT_STARTED` (starts after Evidence)")

        with c_ca:
            with st.container(border=True):
                st.markdown("**4. Case Agent**")
                cs = snap["case_status"]
                ch = snap["case_history"] or {}
                versions = ch.get("versions", [])
                case_tasks = [t for t in wf_tasks if "CASE_" in (t.get("task_type") or "")]
                if cs:
                    st.caption(f"Case Status: `{cs.get('status')}`")
                    st.caption(
                        f"Latest Stage: `{cs.get('latest_assessment_stage') or 'N/A'}` "
                        f"(v{cs.get('latest_version_number') or 0})"
                    )
                    stages_done = [v.get("assessment_stage") for v in versions]
                    st.caption(f"Versions: {', '.join(stages_done) if stages_done else 'none'}")
                    if cs.get("error_message"):
                        st.error(cs["error_message"])
                elif case_tasks:
                    st.caption(f"Task Status: `{case_tasks[0].get('status')}`")
                    st.caption(f"Type: `{case_tasks[0].get('task_type')}`")
                else:
                    st.caption("Status: `NOT_STARTED` (Initial starts after Evidence)")

    # Developer Observability & ID Connectors
    with st.expander("Developer Observability & Task Queue (Admin / Debug)", expanded=False):
        c_v, c_c, c_ref = st.columns([2, 2, 1])
        with c_v:
            new_vid = st.text_input(
                "Verification ID (Bravest lookup)",
                value=st.session_state.get("verification_id", ""),
                placeholder="ver_...",
                key="dbg_verification_id",
            ).strip()
            st.session_state["verification_id"] = new_vid
        with c_c:
            new_cid = st.text_input(
                "Case ID (Case lookup)",
                value=st.session_state.get("case_id", ""),
                placeholder="case_...",
                key="dbg_case_id",
            ).strip()
            st.session_state["case_id"] = new_cid
        with c_ref:
            st.write("")
            st.write("")
            if st.button("Refresh All", key="dbg_refresh_all", use_container_width=True):
                st.rerun()

        if snap["tasks_error"]:
            st.warning(f"Admin tasks error: {snap['tasks_error']}")
        elif not wf_tasks:
            st.caption("No AgentTaskRecord rows found for this workflow yet.")
        else:
            st.markdown("**AgentTaskRecord Queue (`GET /api/v1/intake/admin/tasks`)**")
            for t in wf_tasks:
                st.markdown(
                    f"- `{t.get('task_id')}` | `{t.get('task_type')}` | "
                    f"**{t.get('originating_agent')} → {t.get('receiving_agent')}** | "
                    f"Status: `{t.get('status')}` | Attempts: `{t.get('attempt_count')}/{t.get('max_attempts')}` | "
                    f"Updated: `{t.get('updated_at')}`"
                )
                if t.get("error_message"):
                    st.error(t["error_message"])

        if snap["graph_versions"]:
            st.markdown("**Graph Versions (`GET /api/v1/evidence/businesses/{business_id}/versions`)**")
            st.json(snap["graph_versions"])
