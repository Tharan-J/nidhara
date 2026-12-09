"""Stage D — Pending Clarification Notifications with text, voice, and document response."""

import base64
from pathlib import Path
from typing import Any
import streamlit as st

from api_client import ApiError, NidharaApiClient
from config import MIME_BY_EXTENSION, SUPPORTED_UPLOAD_EXTENSIONS


def render_clarifications_panel(
    client: NidharaApiClient,
    *,
    session_id: str,
    language_code: str,
    snap: dict[str, Any],
    on_state_changed: Any,
) -> None:
    """Display pending clarifications and let the applicant respond via text, voice, or upload."""
    st.subheader("Stage D — Pending Clarifications")

    clarifications = snap.get("clarifications") or []
    ver_clars = {
        c.get("clarification_id"): c for c in (snap.get("verification_clarifications") or [])
    }

    if not clarifications:
        st.caption("No pending clarifications for this business right now.")
        return

    for c in clarifications:
        cid = c["clarification_id"]
        enriched = ver_clars.get(cid, {})
        req_agent = c.get("requesting_agent") or enriched.get("requested_by_agent") or "AGENT"
        priority = c.get("priority") or enriched.get("priority") or "MEDIUM"
        materiality = enriched.get("materiality", "N/A (not exposed on Intake list API)")
        thread_ref = enriched.get("thread_id") or enriched.get("task_id") or "—"
        status_label = c.get("status", "PENDING")

        with st.expander(
            f"[{req_agent}] {c.get('question', '')} — Status: {status_label} (Priority: {priority})",
            expanded=True,
        ):
            st.markdown(
                f"- **Clarification ID**: `{cid}`\n"
                f"- **Requesting Agent**: `{req_agent}` | **Thread / Task Ref**: `{thread_ref}`\n"
                f"- **Priority**: `{priority}` | **Materiality**: `{materiality}`\n"
                f"- **Status**: `{status_label}` *(Note: `PRESENTED` means delivered, not answered)*"
            )
            if enriched.get("created_at") or enriched.get("presented_at"):
                st.caption(
                    f"Created: `{enriched.get('created_at', '—')}` | "
                    f"Presented: `{enriched.get('presented_at', '—')}`"
                )
            if c.get("why_it_matters"):
                st.caption(f"Why it matters: {c['why_it_matters']}")

            # Voice transcript helper for this clarification
            if hasattr(st, "audio_input"):
                rec = st.audio_input(
                    f"Optional voice answer for {cid}",
                    key=f"clar_voice_{cid}",
                )
                if rec is not None and st.button(
                    "Transcribe & Submit Voice Clarification", key=f"clar_vbtn_{cid}"
                ):
                    try:
                        turn = client.send_intake_turn(
                            session_id=session_id,
                            audio_base64=base64.b64encode(rec.getvalue()).decode("ascii"),
                            audio_mime_type=getattr(rec, "type", None) or "audio/wav",
                            language_hint=language_code,
                            return_audio=False,
                        )
                        transcript = (turn.get("transcript") or "").strip()
                        if not transcript:
                            st.warning("Could not transcribe voice answer.")
                        else:
                            client.respond_to_clarification(
                                session_id=session_id,
                                clarification_id=cid,
                                owner_response=transcript,
                                language_code=language_code,
                                transcript_text=transcript,
                                input_modality="VOICE",
                            )
                            st.success(f"Voice clarification submitted: '{transcript}'")
                            on_state_changed()
                            st.rerun()
                    except ApiError as exc:
                        st.error(str(exc))

            # Text + optional supporting document response
            with st.form(key=f"clar_form_{cid}", clear_on_submit=True):
                reply = st.text_input("Owner response (text)", key=f"clar_input_{cid}")
                support_doc = st.file_uploader(
                    "Optional supporting document / photo",
                    type=list(SUPPORTED_UPLOAD_EXTENSIONS),
                    key=f"clar_doc_{cid}",
                )
                if st.form_submit_button("Submit Clarification Response", use_container_width=True):
                    attachment_refs: list[str] = []
                    if support_doc is not None:
                        ext = Path(support_doc.name).suffix.lower().lstrip(".")
                        mime = MIME_BY_EXTENSION.get(ext) or support_doc.type or "application/octet-stream"
                        try:
                            up = client.upload_document(
                                session_id=session_id,
                                filename=support_doc.name,
                                mime_type=mime,
                                file_bytes=support_doc.getvalue(),
                                document_category="OTHER",
                                upload_source="GUIDED_REQUEST",
                                enqueue_job=True,
                            )
                            attachment_refs.append(up["document_id"])
                        except ApiError as exc:
                            st.error(f"Supporting document upload failed: {exc}")
                            st.stop()

                    cleaned_reply = (reply or "").strip()
                    if not cleaned_reply and attachment_refs:
                        cleaned_reply = f"Uploaded supporting document: {attachment_refs[0]}"
                    if not cleaned_reply:
                        st.warning("Please enter a text response or attach a supporting document.")
                    else:
                        try:
                            client.respond_to_clarification(
                                session_id=session_id,
                                clarification_id=cid,
                                owner_response=cleaned_reply,
                                language_code=language_code,
                                attachment_refs=attachment_refs,
                                input_modality="DOCUMENT" if attachment_refs else "TEXT",
                            )
                            st.success(f"Clarification {cid} submitted.")
                            on_state_changed()
                            st.rerun()
                        except ApiError as exc:
                            st.error(str(exc))
