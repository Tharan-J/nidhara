"""Chronological Activity Timeline aggregated from real backend API records."""

from typing import Any
import streamlit as st


def render_activity_timeline(
    *,
    session_data: dict[str, Any],
    snap: dict[str, Any],
) -> None:
    """Build and display a structured chronological timeline from existing backend APIs."""
    st.subheader("Activity Timeline")

    events: list[dict[str, str]] = []
    workflow_id = session_data.get("workflow_id", "")

    for turn in session_data.get("turns", []):
        events.append(
            {
                "ts": str(turn.get("created_at") or ""),
                "agent": "Intake",
                "event": f"{turn.get('speaker', 'OWNER')} {turn.get('input_modality', 'TEXT')} turn ({turn.get('language_code', '')})",
            }
        )

    for t in snap.get("admin_tasks", []):
        if workflow_id and t.get("workflow_id") != workflow_id:
            continue
        events.append(
            {
                "ts": str(t.get("updated_at") or t.get("created_at") or ""),
                "agent": str(t.get("receiving_agent") or "Coordinator"),
                "event": (
                    f"{t.get('task_type')} -> {t.get('status')} "
                    f"(attempts: {t.get('attempt_count', 0)}/{t.get('max_attempts', 3)})"
                ),
            }
        )

    for gv in snap.get("graph_versions", []):
        events.append(
            {
                "ts": str(gv.get("created_at") or ""),
                "agent": "Evidence",
                "event": f"Graph version `{gv.get('graph_version')}` created ({gv.get('version_reason', '')})",
            }
        )

    ev_run = snap.get("evidence_run") or {}
    for tr in ev_run.get("tool_traces", []):
        events.append(
            {
                "ts": str(tr.get("created_at") or ""),
                "agent": "Evidence",
                "event": f"Tool `{tr.get('tool_name')}` -> {tr.get('status')} ({tr.get('duration_ms')} ms)",
            }
        )

    ch = snap.get("case_history") or {}
    for ver in ch.get("versions", []):
        events.append(
            {
                "ts": str(ver.get("calculated_at") or ""),
                "agent": "Case",
                "event": (
                    f"Case assessment v{ver.get('version_number')} (`{ver.get('assessment_stage')}`) "
                    f"generated (graph `{ver.get('graph_version')}`)"
                ),
            }
        )

    ver_audit = snap.get("verification_audit") or {}
    for vt in ver_audit.get("tasks", []):
        events.append(
            {
                "ts": "",
                "agent": "Bravest",
                "event": f"Thread `{vt.get('thread_type')}` -> {vt.get('status')} *(timestamp not exposed by audit-trail API)*",
            }
        )

    events.sort(key=lambda e: e["ts"])
    if not events:
        st.caption("No backend activity events recorded yet.")
        return

    for ev in reversed(events):
        ts_label = ev["ts"] or "timestamp unavailable"
        st.markdown(f"- `{ts_label}` | **{ev['agent']}** — {ev['event']}")
