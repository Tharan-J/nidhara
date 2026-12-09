"""Stage C — Bravest Verification 5-Thread independent monitor."""

from typing import Any
import streamlit as st

_EXPECTED_THREADS: tuple[str, ...] = (
    "REVENUE",
    "EXPENSES",
    "TRANSACTIONS",
    "ORDERS",
    "COUNTERPARTIES",
)


def render_bravest_threads_panel(snap: dict[str, Any]) -> None:
    """Display Bravest overall verification status and 5 independent investigation threads."""
    st.subheader("Stage C — Bravest Verification (5 Independent Threads)")

    ver_run = snap.get("verification_run")
    audit = snap.get("verification_audit") or {}
    ver_clars = snap.get("verification_clarifications") or []

    if not ver_run:
        st.info(
            "Bravest Verification run details are not loaded yet. Once Evidence completes and "
            "`verification_id` is available (auto-discovered on Final Case or entered in Developer Observability), "
            "all 5 threads will appear here."
        )
        return

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Overall Verification Status", ver_run.get("status", "UNKNOWN"))
    m2.metric("Graph Version", ver_run.get("graph_version", "—"))
    m3.metric("Total Findings", ver_run.get("findings_count", 0))
    m4.metric("Open Conflicts", ver_run.get("conflicts_count", 0))

    tasks = audit.get("tasks", [])
    findings = audit.get("findings", [])
    messages = audit.get("agent_messages", [])

    tasks_by_type: dict[str, dict[str, Any]] = {}
    for t in tasks:
        tt = str(t.get("thread_type") or "").upper()
        if tt:
            tasks_by_type[tt] = t

    findings_by_task: dict[str, list[dict[str, Any]]] = {}
    for f in findings:
        findings_by_task.setdefault(str(f.get("task_id") or ""), []).append(f)

    # Render each of the 5 threads independently
    for thread_type in _EXPECTED_THREADS:
        t = tasks_by_type.get(thread_type)
        t_status = (t or {}).get("status", "NOT_YET_DISPATCHED")
        task_id = (t or {}).get("task_id", "")
        t_findings = findings_by_task.get(task_id, [])
        t_clars = [c for c in ver_clars if str(c.get("thread_id") or "") == task_id or str(c.get("task_id") or "") == task_id]
        rework_msgs = [m for m in messages if m.get("status") == "PENDING"]

        with st.expander(
            f"Thread: {thread_type} — Status: {t_status} | Findings: {len(t_findings)}",
            expanded=(t_status in {"RUNNING", "AWAITING_CLARIFICATION", "AWAITING_EVIDENCE_REWORK"}),
        ):
            if t is None:
                st.caption("No InvestigationTaskRecord recorded for this thread yet.")
                continue

            st.caption(f"Task ID: `{task_id}` | Objective: {t.get('objective', '')}")
            if t_clars:
                st.markdown("**Outstanding / Thread Clarifications:**")
                for c in t_clars:
                    st.markdown(
                        f"- `{c.get('clarification_id')}` [{c.get('status')}] "
                        f"(Materiality: `{c.get('materiality', 'N/A')}`, Priority: `{c.get('priority', 'N/A')}`): "
                        f"{c.get('question')}"
                    )
            if rework_msgs and t_status == "AWAITING_EVIDENCE_REWORK":
                st.warning("This thread is awaiting targeted Evidence rework (`agent_messages`).")
            if t_findings:
                st.markdown("**Thread Findings:**")
                for f in t_findings:
                    st.markdown(
                        f"- `{f.get('finding_id')}` | **{f.get('status')}** "
                        f"(`{f.get('evidence_strength')}`): {f.get('reasoning_summary')}"
                    )
