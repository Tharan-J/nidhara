"""Nidhara Testing Console — Standalone Streamlit frontend for testing the 4-agent workflow."""

import uuid
from typing import Any
import streamlit as st

from api_client import ApiError, NidharaApiClient
from components.activity_timeline import render_activity_timeline
from components.bravest_threads import render_bravest_threads_panel
from components.business_profile import render_business_profile_panel
from components.clarifications import render_clarifications_panel
from components.conversation import render_conversation_panel
from components.document_upload import render_document_upload_panel
from components.dossier_download import render_dossier_download_panel
from components.workflow_dashboard import fetch_workflow_snapshot, render_workflow_dashboard
from config import SUPPORTED_LANGUAGES, get_config

st.set_page_config(
    page_title="Nidhara Testing Console",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _refresh_session(client: NidharaApiClient, session_id: str) -> dict[str, Any] | None:
    try:
        data = client.get_intake_session(session_id=session_id, include_history=True)
        st.session_state["active_session_data"] = data
        return data
    except ApiError as exc:
        st.error(f"Failed to load session '{session_id}': {exc}")
        return None


def _render_sidebar(client: NidharaApiClient) -> None:
    st.sidebar.title("Nidhara Testing Console")
    st.sidebar.caption(f"Backend: `{client.base_url}`")

    try:
        health = client.get_health()
        status_str = health.get("status", "unknown")
        if status_str == "ok":
            st.sidebar.success(
                f"Backend: {status_str} (PG: {health.get('postgres')}, Neo4j: {health.get('neo4j')})"
            )
        else:
            st.sidebar.warning(f"Backend degraded: {health}")
    except ApiError as exc:
        st.sidebar.error(f"Backend unreachable: {exc}")

    st.sidebar.divider()
    st.sidebar.subheader("Business & Session Setup")

    known_sessions: list[dict[str, str]] = st.session_state.setdefault("known_sessions", [])
    business_labels: dict[str, str] = st.session_state.setdefault("business_labels", {})

    # Returning Applicant: reconnect to existing Session ID without creating a new workflow
    with st.sidebar.form("reconnect_session_form"):
        st.markdown("**Returning Applicant (Resume Existing)**")
        existing_sid = st.text_input("Existing Session ID", placeholder="isess_...")
        load_btn = st.form_submit_button("Resume Session", use_container_width=True)
    if load_btn and existing_sid.strip():
        sid = existing_sid.strip()
        loaded = _refresh_session(client, sid)
        if loaded is not None:
            bid = loaded["business_id"]
            st.session_state["active_session_id"] = sid
            st.session_state["active_business_id"] = bid
            st.session_state.pop("case_id", None)
            st.session_state.pop("verification_id", None)
            if not any(s["session_id"] == sid for s in known_sessions):
                known_sessions.append(
                    {
                        "session_id": sid,
                        "business_id": bid,
                        "label": business_labels.get(bid, bid),
                    }
                )
            st.rerun()

    if known_sessions:
        st.sidebar.markdown("**Recent Test Sessions**")
        options = [s["session_id"] for s in known_sessions]
        labels = {s["session_id"]: f"{s['label']} ({s['session_id']})" for s in known_sessions}
        cur_sid = st.session_state.get("active_session_id")
        cur_idx = options.index(cur_sid) if cur_sid in options else len(options) - 1
        chosen_sid = st.sidebar.selectbox(
            "Switch session",
            options=options,
            index=cur_idx,
            format_func=lambda s: labels.get(s, s),
        )
        if chosen_sid != cur_sid:
            match = next((s for s in known_sessions if s["session_id"] == chosen_sid), None)
            st.session_state["active_session_id"] = chosen_sid
            if match:
                st.session_state["active_business_id"] = match["business_id"]
            st.session_state.pop("active_session_data", None)
            st.session_state.pop("case_id", None)
            st.session_state.pop("verification_id", None)
            st.rerun()

    # Create New Business + Intake Session
    with st.sidebar.form("create_session_form"):
        st.markdown("**New Business / Session**")
        default_biz = f"biz_{uuid.uuid4().hex[:8]}"
        biz_id_input = st.text_input("Business ID", value=default_biz)
        biz_label_input = st.text_input(
            "Display Name (local label)",
            placeholder="e.g. Lakshmi Tailoring Unit",
        )
        lang_codes = [c for c, _ in SUPPORTED_LANGUAGES]
        lang_labels = {c: l for c, l in SUPPORTED_LANGUAGES}
        pref_lang = st.selectbox(
            "Preferred Language",
            options=lang_codes,
            format_func=lambda c: lang_labels.get(c, c),
        )
        create_btn = st.form_submit_button("Start New Intake Session", use_container_width=True)

    if create_btn:
        bid = biz_id_input.strip()
        if not bid:
            st.sidebar.warning("Business ID is required.")
        else:
            try:
                created = client.create_intake_session(
                    business_id=bid, preferred_language=pref_lang
                )
                sid = created["session_id"]
                if biz_label_input.strip():
                    business_labels[bid] = biz_label_input.strip()
                known_sessions.append(
                    {
                        "session_id": sid,
                        "business_id": bid,
                        "label": business_labels.get(bid, bid),
                    }
                )
                st.session_state["active_session_id"] = sid
                st.session_state["active_business_id"] = bid
                st.session_state["preferred_language"] = pref_lang
                st.session_state.pop("active_session_data", None)
                st.session_state.pop("case_id", None)
                st.session_state.pop("verification_id", None)
                st.sidebar.success(f"Started session `{sid}`")
                st.rerun()
            except ApiError as exc:
                st.sidebar.error(str(exc))


def main() -> None:
    cfg = get_config()
    client = NidharaApiClient(cfg)

    _render_sidebar(client)

    st.title("Nidhara Testing Console")
    st.caption(
        "Temporary testing client for Nidhara's 4-agent workflow "
        "(Intake → Evidence → Bravest Verification → Case). FastAPI is the sole source of truth."
    )

    active_sid = st.session_state.get("active_session_id")
    if not active_sid:
        st.info(
            "Create a new Business & Intake Session or resume an existing Session ID in the left sidebar."
        )
        return

    session_data = st.session_state.get("active_session_data")
    if session_data is None or session_data.get("session_id") != active_sid:
        session_data = _refresh_session(client, active_sid)
        if session_data is None:
            return

    business_id = session_data["business_id"]
    biz_labels = st.session_state.get("business_labels", {})
    display_name = biz_labels.get(business_id, business_id)

    def on_state_changed() -> None:
        _refresh_session(client, active_sid)

    snap = fetch_workflow_snapshot(client, business_id=business_id, session_data=session_data)

    # Top: Unified 4-Agent Workflow Dashboard + Developer Observability
    render_workflow_dashboard(
        client,
        business_id=business_id,
        display_name=display_name,
        session_data=session_data,
        snap=snap,
    )

    st.divider()

    # Separate Applicant Interaction vs Workflow Stage Observability
    tab_applicant, tab_stages, tab_dossiers = st.tabs(
        ["Applicant Interaction (Intake)", "Bravest Threads & Activity Timeline", "Case & Dossiers"]
    )

    with tab_applicant:
        left_col, right_col = st.columns([1.15, 1.0], gap="large")
        with left_col:
            lang = render_conversation_panel(client, session_data, on_state_changed)
            st.divider()
            render_document_upload_panel(client, active_sid, on_state_changed)
        with right_col:
            render_clarifications_panel(
                client,
                session_id=active_sid,
                language_code=lang,
                snap=snap,
                on_state_changed=on_state_changed,
            )
            st.divider()
            render_business_profile_panel(client, session_data, on_state_changed)

    with tab_stages:
        render_bravest_threads_panel(snap)
        st.divider()
        render_activity_timeline(session_data=session_data, snap=snap)

    with tab_dossiers:
        render_dossier_download_panel(client, active_sid, snap=snap)


if __name__ == "__main__":
    main()
