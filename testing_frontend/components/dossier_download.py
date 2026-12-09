"""Stage E — Case Assessment & Dossier Management (Initial, Final/Qualified, and History)."""

from typing import Any
import streamlit as st

from api_client import ApiError, NidharaApiClient


def _derive_case_stage_label(snap: dict[str, Any]) -> str:
    cs = snap.get("case_status") or {}
    wf_tasks = snap.get("admin_tasks") or []
    running_init = any(
        t.get("task_type") in {"CASE_INITIAL_ASSESSMENT", "CASE_RESUME_INITIAL_ASSESSMENT"}
        and t.get("status") in {"PENDING", "CLAIMED", "RUNNING"}
        for t in wf_tasks
    )
    running_final = any(
        t.get("task_type") in {"CASE_FINAL_ASSESSMENT", "CASE_REASSESSMENT"}
        and t.get("status") in {"PENDING", "CLAIMED", "RUNNING"}
        for t in wf_tasks
    )
    stage = cs.get("latest_assessment_stage")
    if running_final:
        return "Final assessment running"
    if stage == "FINAL_QUALIFIED":
        return "Qualified final dossier ready"
    if stage == "UPDATED":
        return "Final dossier ready"
    if running_init:
        return "Initial assessment running"
    if stage == "INITIAL":
        return "Initial dossier ready"
    if cs.get("status") == "CLARIFICATION_REQUIRED":
        return "Waiting for material clarification"
    return cs.get("status") or "Not yet started"


def render_dossier_download_panel(
    client: NidharaApiClient,
    session_id: str,
    snap: dict[str, Any] | None = None,
) -> None:
    """Render Case stage status, Initial Preliminary Dossier, Final/Qualified Dossier, and Version History."""
    st.subheader("Stage E — Case Assessment & Lender Dossiers")

    snap = snap or {}
    case_id = (snap.get("case_id") or st.session_state.get("case_id", "")).strip()
    if snap:
        st.caption(f"Case Stage State: **{_derive_case_stage_label(snap)}**")

    report_lang = st.selectbox(
        "Report PDF Language",
        options=["en", "ta", "ml", "hi", "kn", "te"],
        index=0,
        key="dossier_pdf_lang",
    )

    if not case_id:
        st.info(
            "Case Assessment has not produced a `case_id` yet. Once Evidence completes, "
            "Case Initial Assessment starts automatically and `case_id` will appear here."
        )
        _render_intake_dossier_preview(client, session_id)
        return

    col_init, col_upd = st.columns(2)
    with col_init:
        _render_stage_dossier_card(
            client=client,
            case_id=case_id,
            stage="INITIAL",
            title="1. Initial Preliminary Dossier",
            subtitle="PRELIMINARY — NOT INDEPENDENTLY VERIFIED (preserved separately from Final).",
            report_lang=report_lang,
            is_preliminary=True,
        )
    with col_upd:
        _render_stage_dossier_card(
            client=client,
            case_id=case_id,
            stage="UPDATED",
            title="2. Final / Qualified Verified Dossier",
            subtitle="Generated after Bravest verification, materiality check, and Case reassessment.",
            report_lang=report_lang,
            is_preliminary=False,
        )

    # Previous Dossier Versions from Case History
    case_history = snap.get("case_history") or {}
    versions = case_history.get("versions", [])
    if versions:
        with st.expander(f"All Case Assessment & Dossier Versions ({len(versions)})", expanded=False):
            for v in reversed(versions):
                vid = v.get("version_id", "")
                vnum = v.get("version_number")
                vstage = v.get("assessment_stage")
                st.markdown(
                    f"- **v{vnum}** (`{vstage}`) | `version_id={vid}` | "
                    f"Graph: `{v.get('graph_version')}` | Verification: `{v.get('verification_id') or 'none'}` | "
                    f"Calculated: `{v.get('calculated_at')}`"
                )


def _render_stage_dossier_card(
    *,
    client: NidharaApiClient,
    case_id: str,
    stage: str,
    title: str,
    subtitle: str,
    report_lang: str,
    is_preliminary: bool,
) -> None:
    with st.container(border=True):
        st.markdown(f"### {title}")
        if is_preliminary:
            st.warning("PRELIMINARY — NOT INDEPENDENTLY VERIFIED")
        st.caption(subtitle)

        dossier: dict[str, Any] | None = None
        not_ready_reason: str | None = None
        try:
            dossier = client.get_case_dossier(case_id=case_id, stage=stage)
        except ApiError as exc:
            not_ready_reason = str(exc)

        if dossier is None:
            st.info(f"Not yet available from backend ({not_ready_reason}).")
            st.button(
                f"Download {stage} PDF",
                disabled=True,
                key=f"disabled_pdf_{stage}_{case_id}",
                use_container_width=True,
            )
            return

        version_id = dossier.get("version_id", "")
        actual_stage = dossier.get("assessment_stage", stage)
        st.markdown(
            f"- **Dossier ID**: `{dossier.get('dossier_id')}`\n"
            f"- **Version ID**: `{version_id}`\n"
            f"- **Stage**: `{actual_stage}`\n"
            f"- **Generated At**: `{dossier.get('generated_at')}`\n"
            f"- **Graph Version**: `{dossier.get('graph_version')}`"
        )

        cache_key = f"pdf_bytes_{case_id}_{version_id}_{report_lang}"
        if st.button(f"Prepare {stage} PDF", key=f"prep_pdf_{stage}_{case_id}", use_container_width=True):
            with st.spinner(f"Fetching {stage} Lender Report PDF from backend..."):
                try:
                    pdf_bytes, resp_headers = client.download_lender_report_pdf(
                        case_id=case_id,
                        version_id=version_id,
                        language=report_lang,
                    )
                    st.session_state[cache_key] = pdf_bytes
                    st.session_state[f"{cache_key}_headers"] = resp_headers
                except ApiError as exc:
                    st.error(str(exc))

        cached_pdf = st.session_state.get(cache_key)
        if cached_pdf:
            hdrs = st.session_state.get(f"{cache_key}_headers", {})
            if hdrs.get("X-Nidhara-Narrative-Method"):
                st.caption(
                    f"Narrative: {hdrs.get('X-Nidhara-Narrative-Method')} | "
                    f"Localization: {hdrs.get('X-Nidhara-Localization-Status', 'ok')}"
                )
            st.download_button(
                label=f"Download {stage} PDF ({len(cached_pdf):,} bytes)",
                data=cached_pdf,
                file_name=f"nidhara_{stage.lower()}_dossier_{case_id}_{version_id}.pdf",
                mime="application/pdf",
                key=f"dl_pdf_{stage}_{case_id}_{version_id}",
                use_container_width=True,
            )


def _render_intake_dossier_preview(client: NidharaApiClient, session_id: str) -> None:
    try:
        res = client.get_intake_dossier(session_id=session_id, explain=False)
        if res.get("ready"):
            st.success(
                f"Intake dossier ready: case_id={res.get('case_id')}, "
                f"stage={res.get('assessment_stage')}, generated_at={res.get('generated_at')}"
            )
        else:
            st.caption(res.get("message", "Dossier not yet generated."))
    except ApiError:
        pass
