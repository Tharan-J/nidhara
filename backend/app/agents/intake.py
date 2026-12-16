import logging
from typing import Any
from langgraph.types import interrupt
from app.core.observability import trace_node
from app.core.sarvam import sarvam_client

logger = logging.getLogger(__name__)


@trace_node("intake", next_node_fn=lambda s, r: "evidence")
def intake_node(state: dict[str, Any]) -> dict[str, Any]:
    """
    Only user-facing agent.
    - On initial entry: passes raw_input forward to Evidence Agent.
    - When routed back from Readiness Coach with pending_clarifications:
      formats the clarification question (with optional Sarvam TTS) and
      pauses via LangGraph interrupt() until the owner answers.
    """
    pending = state.get("pending_clarifications") or []
    if pending:
        questions = [c.get("question", "") for c in pending]
        combined_q = " ".join(q for q in questions if q)
        tts_audio = None
        if (state.get("raw_input") or {}).get("want_tts"):
            tts_audio = sarvam_client.synthesize_speech(combined_q)

        # Pause graph execution and surface clarification to the user
        owner_payload = interrupt(
            {
                "status": "clarification_required",
                "questions": pending,
                "message": combined_q,
                "tts_audio_b64": tts_audio,
            }
        )
        # Resumed with owner's response
        raw_input = dict(state.get("raw_input") or {})
        raw_input["clarification_answer"] = owner_payload
        return {
            "raw_input": raw_input,
            "pending_clarifications": [],
            "intake_response": {
                "status": "clarification_received",
                "owner_payload": owner_payload,
            },
        }

    return {
        "intake_response": {
            "status": "ingested",
            "source_type": (state.get("raw_input") or {}).get("source_type", "manual_text"),
        }
    }
