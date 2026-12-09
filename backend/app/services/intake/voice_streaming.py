"""Real-time WebSocket streaming adapters for Sarvam Saaras v4 STT and Bulbul v4 Flash TTS.

These are transport/provider capabilities belonging to the existing Nidhara Intake Voice Agent.
"""

from collections.abc import AsyncIterator
import asyncio
from dataclasses import dataclass
import base64
import contextlib
import json
import threading
from typing import Any
from fastapi import WebSocket, WebSocketDisconnect
import websockets

from app.core.config import get_settings
from app.core.exceptions import ConfigurationError, VoiceProviderError
from app.core.logging import get_logger
from app.db.session import SessionLocal

logger = get_logger(__name__)


@dataclass(frozen=True)
class STTStreamEvent:
    """Normalized event emitted by SarvamStreamingSTTAdapter."""

    kind: str  # START_SPEECH | END_SPEECH | TRANSCRIPT | ERROR
    text: str = ""
    language_code: str = "ta-IN"
    audio_duration_seconds: float | None = None
    error: str | None = None


class SarvamStreamingSTTAdapter:
    """Async WebSocket streaming client for Sarvam saaras:v4 real-time STT with VAD."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        language_code: str = "ta-IN",
        sample_rate: int = 16000,
        input_audio_codec: str = "pcm_s16le",
    ) -> None:
        settings = get_settings()
        self._api_key = api_key if api_key is not None else settings.sarvam_api_key
        if not self._api_key:
            raise ConfigurationError("SARVAM_API_KEY is required for streaming STT.")
        raw_base = (base_url or settings.sarvam_base_url).rstrip("/")
        self._ws_base = raw_base.replace("https://", "wss://").replace("http://", "ws://")
        self._model = model or settings.sarvam_stt_model
        self._language_code = language_code
        self._sample_rate = sample_rate
        self._input_audio_codec = input_audio_codec
        self._ws: Any = None

    async def connect(self) -> None:
        url = (
            f"{self._ws_base}/speech-to-text/ws"
            f"?model={self._model}"
            f"&language-code={self._language_code}"
            f"&sample_rate={self._sample_rate}"
            f"&input_audio_codec={self._input_audio_codec}"
            f"&vad_signals=true"
            f"&flush_signal=true"
            f"&high_vad_sensitivity=true"
        )
        self._ws = await websockets.connect(
            url,
            additional_headers={"Api-Subscription-Key": self._api_key},
            ping_interval=20,
            ping_timeout=20,
        )

    async def send_audio_chunk(self, audio_bytes: bytes) -> None:
        if self._ws is None or not audio_bytes:
            return
        b64 = base64.b64encode(audio_bytes).decode("ascii")
        payload = json.dumps(
            {
                "audio": {
                    "data": b64,
                    "sample_rate": str(self._sample_rate),
                    "encoding": "audio/wav",
                }
            }
        )
        try:
            await self._ws.send(payload)
        except websockets.ConnectionClosed:
            await self.connect()
            if self._ws is not None:
                await self._ws.send(payload)

    async def flush(self) -> None:
        if self._ws is None:
            return
        await self._ws.send(json.dumps({"type": "flush"}))

    async def events(self) -> AsyncIterator[STTStreamEvent]:
        if self._ws is None:
            return
        try:
            async for raw in self._ws:
                msg = json.loads(raw)
                mtype = msg.get("type")
                data = msg.get("data") or {}
                if mtype == "events":
                    sig = str(data.get("signal_type") or "").upper()
                    if sig in {"START_SPEECH", "END_SPEECH"}:
                        yield STTStreamEvent(kind=sig, language_code=self._language_code)
                elif mtype == "data":
                    transcript = str(data.get("transcript") or "").strip()
                    lang = str(data.get("language_code") or self._language_code)
                    metrics = data.get("metrics") or {}
                    dur = metrics.get("audio_duration")
                    if transcript:
                        yield STTStreamEvent(
                            kind="TRANSCRIPT",
                            text=transcript,
                            language_code=lang,
                            audio_duration_seconds=float(dur) if dur is not None else None,
                        )
                elif mtype == "error":
                    yield STTStreamEvent(kind="ERROR", error=str(data))
        except websockets.ConnectionClosed:
            return

    async def close(self) -> None:
        if self._ws is not None:
            try:
                await self._ws.close()
            except Exception:
                pass
            self._ws = None


class SarvamStreamingTTSAdapter:
    """Async WebSocket streaming client for Sarvam bulbul:v4-flash real-time TTS."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        speaker: str | None = None,
    ) -> None:
        settings = get_settings()
        self._api_key = api_key if api_key is not None else settings.sarvam_api_key
        if not self._api_key:
            raise ConfigurationError("SARVAM_API_KEY is required for streaming TTS.")
        raw_base = (base_url or settings.sarvam_base_url).rstrip("/")
        self._ws_base = raw_base.replace("https://", "wss://").replace("http://", "ws://")
        self._model = model or settings.sarvam_tts_model
        self._speaker = speaker or settings.sarvam_tts_speaker
        self._ws: Any = None

    async def connect_and_configure(
        self,
        *,
        language_code: str = "ta-IN",
        output_audio_codec: str = "wav",
        min_buffer_size: int = 30,
    ) -> None:
        url = f"{self._ws_base}/text-to-speech/ws?model={self._model}&send_completion_event=true"
        self._ws = await websockets.connect(
            url,
            additional_headers={"Api-Subscription-Key": self._api_key},
            ping_interval=20,
            ping_timeout=20,
        )
        await self._ws.send(
            json.dumps(
                {
                    "type": "config",
                    "data": {
                        "target_language_code": language_code,
                        "speaker": self._speaker,
                        "output_audio_codec": output_audio_codec,
                        "min_buffer_size": min_buffer_size,
                    },
                }
            )
        )

    async def send_text(self, text: str) -> None:
        if self._ws is None or not text:
            return
        await self._ws.send(json.dumps({"type": "text", "data": {"text": text}}))

    async def flush(self) -> None:
        if self._ws is None:
            return
        await self._ws.send(json.dumps({"type": "flush"}))

    async def receive_chunks(self) -> AsyncIterator[tuple[str | None, bool]]:
        """Yield (audio_base64, is_final) tuples until Sarvam emits final event or closes."""
        if self._ws is None:
            return
        try:
            async for raw in self._ws:
                msg = json.loads(raw)
                mtype = msg.get("type")
                data = msg.get("data") or {}
                if mtype == "audio":
                    b64 = data.get("audio")
                    if b64:
                        yield str(b64), False
                elif mtype == "event" and str(data.get("event_type") or "").lower() == "final":
                    yield None, True
                    return
                elif mtype == "error":
                    raise VoiceProviderError(f"Sarvam streaming TTS error: {data}")
        except websockets.ConnectionClosed:
            return

    async def close(self) -> None:
        if self._ws is not None:
            try:
                await self._ws.close()
            except Exception:
                pass
            self._ws = None


class IntakeVoiceStreamSession:
    """Full-duplex real-time voice transport for the existing Intake Agent.

    Owns no separate agent identity or state; delegates every turn to
    IntakeAgentRuntime.process_streaming_text_turn() and streams TTS audio back.
    """

    def __init__(
        self,
        *,
        websocket: WebSocket,
        session_id: str,
        business_id: str,
        responder_identity: str,
        preferred_language: str,
        neo4j_client: Any = None,
    ) -> None:
        self.ws = websocket
        self.session_id = session_id
        self.business_id = business_id
        self.responder_identity = responder_identity
        self.language_code = preferred_language or "ta-IN"
        self.neo4j_client = neo4j_client

        self._stt = SarvamStreamingSTTAdapter(language_code=self.language_code)
        self._utterance_parts: list[str] = []
        self._utterance_duration: float = 0.0
        self._speech_ended = False
        self._finalize_timer: asyncio.Task[Any] | None = None

        self._active_turn_task: asyncio.Task[Any] | None = None
        self._active_cancel_event: threading.Event | None = None
        self._active_tts: SarvamStreamingTTSAdapter | None = None
        self._closed = False
        self._send_lock = asyncio.Lock()

    async def _send_json(self, payload: dict[str, Any]) -> None:
        if self._closed:
            return
        async with self._send_lock:
            try:
                await self.ws.send_json(payload)
            except Exception:
                self._closed = True

    async def _cancel_active_response(self, reason: str = "barge_in") -> None:
        if self._active_cancel_event is not None:
            self._active_cancel_event.set()
        if self._active_tts is not None:
            await self._active_tts.close()
            self._active_tts = None
        task = self._active_turn_task
        self._active_turn_task = None
        if task is not None and not task.done():
            try:
                await asyncio.wait_for(asyncio.shield(task), timeout=2.5)
            except (asyncio.TimeoutError, asyncio.CancelledError, Exception):
                if not task.done():
                    task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
            await self._send_json({"type": "barge_in_ack", "reason": reason})
            await self._send_json({"type": "agent_state", "state": "INTERRUPTED"})
            await self._send_json({"type": "agent_state", "state": "LISTENING"})

    async def _schedule_finalize(self, delay_s: float = 0.35) -> None:
        if self._finalize_timer is not None and not self._finalize_timer.done():
            self._finalize_timer.cancel()

        async def _wait_and_flush() -> None:
            await asyncio.sleep(delay_s)
            await self._dispatch_utterance()

        self._finalize_timer = asyncio.create_task(_wait_and_flush())

    async def _dispatch_utterance(self) -> None:
        transcript = " ".join(self._utterance_parts).strip()
        duration = self._utterance_duration
        self._utterance_parts.clear()
        self._utterance_duration = 0.0
        self._speech_ended = False
        if not transcript:
            return

        await self._send_json(
            {
                "type": "transcript",
                "is_final": True,
                "text": transcript,
                "language_code": self.language_code,
            }
        )
        await self._cancel_active_response(reason="new_utterance")

        cancel_ev = threading.Event()
        self._active_cancel_event = cancel_ev
        self._active_turn_task = asyncio.create_task(
            self._run_streaming_response(
                transcript=transcript,
                duration_s=duration,
                cancel_event=cancel_ev,
            )
        )

    async def _run_streaming_response(
        self,
        *,
        transcript: str,
        duration_s: float,
        cancel_event: threading.Event,
    ) -> None:
        from agents.intake.runtime import IntakeAgentRuntime

        loop = asyncio.get_running_loop()
        delta_queue: asyncio.Queue[str | None] = asyncio.Queue()

        def on_delta(chunk: str) -> None:
            if not cancel_event.is_set():
                loop.call_soon_threadsafe(delta_queue.put_nowait, chunk)

        await self._send_json({"type": "agent_state", "state": "THINKING"})

        tts = SarvamStreamingTTSAdapter()
        self._active_tts = tts
        tts_connected = False
        try:
            await tts.connect_and_configure(language_code=self.language_code, output_audio_codec="wav")
            tts_connected = True
        except Exception as exc:
            logger.warning("sarvam_tts_ws_connect_failed", error=str(exc))

        async def _tts_sender() -> None:
            buf = ""
            while True:
                item = await delta_queue.get()
                if item is None or cancel_event.is_set():
                    if buf.strip() and tts_connected and not cancel_event.is_set():
                        await tts.send_text(buf.strip())
                    if tts_connected and not cancel_event.is_set():
                        await tts.flush()
                    break
                await self._send_json({"type": "agent_text_delta", "delta": item})
                buf += item
                if len(buf) >= 35 and any(buf.endswith(p) for p in (". ", "? ", "! ", "। ", "\n", ", ")):
                    if tts_connected:
                        await tts.send_text(buf.strip())
                    buf = ""

        async def _tts_receiver() -> None:
            if not tts_connected:
                return
            first_audio = True
            async for audio_b64, is_final in tts.receive_chunks():
                if cancel_event.is_set():
                    break
                if audio_b64:
                    if first_audio:
                        first_audio = False
                        await self._send_json({"type": "agent_state", "state": "SPEAKING"})
                    await self._send_json(
                        {
                            "type": "tts_audio",
                            "audio_base64": audio_b64,
                            "mime_type": "audio/wav",
                        }
                    )
                if is_final:
                    break

        sender_task = asyncio.create_task(_tts_sender())
        receiver_task = asyncio.create_task(_tts_receiver())

        def _run_runtime() -> dict[str, Any]:
            db = SessionLocal()
            try:
                runtime = IntakeAgentRuntime(db, neo4j_client=self.neo4j_client)
                return runtime.process_streaming_text_turn(
                    session_id=self.session_id,
                    business_id=self.business_id,
                    transcript=transcript,
                    language_code=self.language_code,
                    responder_identity=self.responder_identity,
                    audio_duration_seconds=duration_s or None,
                    on_text_delta=on_delta,
                    cancel_event=cancel_event,
                )
            finally:
                db.close()

        try:
            turn_result = await asyncio.to_thread(_run_runtime)
            delta_queue.put_nowait(None)
            await asyncio.gather(sender_task, receiver_task, return_exceptions=True)

            if not cancel_event.is_set():
                await self._send_json(
                    {
                        "type": "agent_text_done",
                        "turn_id": turn_result.get("turn_id"),
                        "text": turn_result.get("agent_reply_text", ""),
                        "updated_fact_ids": turn_result.get("updated_fact_ids", []),
                        "completeness": turn_result.get("completeness"),
                    }
                )
                await self._send_json({"type": "tts_done", "turn_id": turn_result.get("turn_id")})
                await self._send_json({"type": "agent_state", "state": "LISTENING"})
        except asyncio.CancelledError:
            cancel_event.set()
            delta_queue.put_nowait(None)
            sender_task.cancel()
            receiver_task.cancel()
            raise
        except Exception as exc:
            delta_queue.put_nowait(None)
            sender_task.cancel()
            receiver_task.cancel()
            await self._send_json({"type": "error", "detail": str(exc)})
            await self._send_json({"type": "agent_state", "state": "LISTENING"})
        finally:
            await tts.close()
            if self._active_tts is tts:
                self._active_tts = None

    async def _stt_reader_loop(self) -> None:
        async for ev in self._stt.events():
            if self._closed:
                break
            if ev.kind == "START_SPEECH":
                self._speech_ended = False
                if self._finalize_timer is not None and not self._finalize_timer.done():
                    self._finalize_timer.cancel()
                await self._send_json({"type": "vad", "signal": "START_SPEECH"})
                await self._cancel_active_response(reason="vad_barge_in")
            elif ev.kind == "END_SPEECH":
                self._speech_ended = True
                await self._send_json({"type": "vad", "signal": "END_SPEECH"})
                await self._schedule_finalize(0.45)
            elif ev.kind == "TRANSCRIPT":
                self._utterance_parts.append(ev.text)
                if ev.audio_duration_seconds:
                    self._utterance_duration += ev.audio_duration_seconds
                if ev.language_code:
                    self.language_code = ev.language_code
                await self._send_json(
                    {
                        "type": "transcript",
                        "is_final": False,
                        "text": " ".join(self._utterance_parts),
                        "language_code": self.language_code,
                    }
                )
                if self._speech_ended:
                    await self._schedule_finalize(0.15)
            elif ev.kind == "ERROR":
                await self._send_json({"type": "error", "detail": ev.error or "STT stream error"})

    async def run(self) -> None:
        await self.ws.accept()
        await self._stt.connect()
        await self._send_json(
            {
                "type": "session_ready",
                "session_id": self.session_id,
                "business_id": self.business_id,
                "language_code": self.language_code,
            }
        )
        await self._send_json({"type": "agent_state", "state": "LISTENING"})

        stt_task = asyncio.create_task(self._stt_reader_loop())
        try:
            while not self._closed:
                message = await self.ws.receive()
                if message.get("type") == "websocket.disconnect":
                    break
                raw_bytes = message.get("bytes")
                if raw_bytes:
                    await self._stt.send_audio_chunk(raw_bytes)
                    continue
                raw_text = message.get("text")
                if not raw_text:
                    continue
                try:
                    ctrl = json.loads(raw_text)
                except ValueError:
                    continue
                ctype = str(ctrl.get("type") or "").lower()
                if ctype == "audio" and ctrl.get("data"):
                    await self._stt.send_audio_chunk(base64.b64decode(ctrl["data"]))
                elif ctype == "barge_in":
                    await self._cancel_active_response(reason="client_barge_in")
                elif ctype in {"flush", "end_of_utterance"}:
                    self._speech_ended = True
                    await self._stt.flush()
                    await self._schedule_finalize(0.35)
                elif ctype == "config" and ctrl.get("language_code"):
                    self.language_code = str(ctrl["language_code"])
                elif ctype == "stop":
                    break
        except WebSocketDisconnect:
            pass
        finally:
            self._closed = True
            await self._cancel_active_response(reason="disconnect")
            stt_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await stt_task
            await self._stt.close()
