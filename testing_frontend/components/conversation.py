"""Intake conversation component (text + real-time voice)."""

from typing import Any
import streamlit as st

from api_client import ApiError, NidharaApiClient
from components.voice_interface import render_tts_audio, render_voice_controls


def render_conversation_panel(
    client: NidharaApiClient,
    session_data: dict[str, Any],
    on_state_changed: Any,
) -> str:
    """Render Intake conversation history and text/voice input. Returns selected language_code."""
    session_id = session_data["session_id"]
    st.subheader("Stage A — Intake Conversation (Text & Real-Time Voice)")

    col_hist, col_sync = st.columns([4, 1])
    with col_hist:
        st.caption("Persisted Intake conversation turns (Tamil / English). Readiness auto-triggers Evidence.")
    with col_sync:
        if st.button("Sync Turns", key=f"sync_turns_{session_id}", use_container_width=True):
            on_state_changed()
            st.rerun()

    turns: list[dict[str, Any]] = session_data.get("turns", [])
    history_box = st.container(height=300)
    with history_box:
        if not turns:
            st.caption("No conversation turns yet. Introduce your business in Tamil or English below.")
        for idx, turn in enumerate(turns):
            speaker = turn.get("speaker", "UNKNOWN")
            role = "user" if speaker == "OWNER" else "assistant"
            modality = turn.get("input_modality", "TEXT")
            lang = turn.get("language_code", "")
            with st.chat_message(role):
                st.caption(f"{speaker} • {modality} • {lang}")
                st.write(turn.get("text", ""))
                if (
                    speaker == "AGENT"
                    and idx == len(turns) - 1
                    and st.session_state.get("last_agent_audio_turn_id") == turn.get("turn_id")
                ):
                    render_tts_audio(st.session_state.get("last_agent_audio_b64"))

    if st.session_state.get("last_transcript"):
        st.info(f"Recognized voice transcript: {st.session_state['last_transcript']}")

    language_code, return_audio, voice_bytes, voice_mime = render_voice_controls(session_id)
    if voice_bytes is not None:
        import base64

        with st.spinner("Sending voice to Intake Agent (Sarvam STT + Gemini + TTS)..."):
            try:
                res = client.send_intake_turn(
                    session_id=session_id,
                    audio_base64=base64.b64encode(voice_bytes).decode("ascii"),
                    audio_mime_type=voice_mime,
                    language_hint=language_code,
                    return_audio=return_audio,
                )
                _store_turn_feedback(res)
                on_state_changed()
                st.rerun()
            except ApiError as exc:
                st.error(str(exc))

    with st.form(key=f"text_turn_form_{session_id}", clear_on_submit=True):
        col_input, col_btn = st.columns([5, 1])
        with col_input:
            user_text = st.text_input(
                "Message to Intake Agent",
                placeholder="Type in Tamil or English (e.g. 'My name is Lakshmi, I run Lakshmi Tailoring in Madurai')",
                label_visibility="collapsed",
            )
        with col_btn:
            submitted = st.form_submit_button("Send", use_container_width=True)

    if submitted:
        cleaned = (user_text or "").strip()
        if not cleaned:
            st.warning("Please enter a message before clicking Send.")
        else:
            with st.spinner("Intake Agent is thinking..."):
                try:
                    res = client.send_intake_turn(
                        session_id=session_id,
                        text=cleaned,
                        language_hint=language_code,
                        return_audio=return_audio,
                    )
                    st.session_state["last_transcript"] = None
                    _store_turn_feedback(res)
                    on_state_changed()
                    st.rerun()
                except ApiError as exc:
                    st.error(str(exc))

    return language_code


def _store_turn_feedback(res: dict[str, Any]) -> None:
    if res.get("transcript"):
        st.session_state["last_transcript"] = res["transcript"]
    st.session_state["last_agent_audio_turn_id"] = res.get("turn_id")
    st.session_state["last_agent_audio_b64"] = res.get("agent_reply_audio_base64")
