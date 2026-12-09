"""Provider-independent voice (STT/TTS) interfaces and Sarvam AI adapter (saaras:v4 + bulbul:v4-flash)."""

from abc import ABC, abstractmethod
import base64
import io
import time
from typing import Any
import wave
import httpx
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.exceptions import ConfigurationError, VoiceProviderError
from app.core.logging import get_logger

logger = get_logger(__name__)

SUPPORTED_LANGUAGES = {"ta-IN", "en-IN"}


class STTResult(BaseModel):
    """Normalized speech-to-text result."""

    transcript: str
    language_code: str = "ta-IN"
    confidence: float | None = None
    audio_duration_seconds: float | None = None
    used_batch_api: bool = False
    provider: str
    model: str
    raw_metadata: dict[str, Any] = Field(default_factory=dict)


class TTSResult(BaseModel):
    """Normalized text-to-speech result."""

    audio_bytes: bytes
    mime_type: str = "audio/wav"
    language_code: str = "ta-IN"
    character_count: int = 0
    chunk_count: int = 1
    provider: str
    model: str


class SpeechToTextProvider(ABC):
    """Provider-independent Speech-to-Text interface."""

    @abstractmethod
    def transcribe(
        self,
        *,
        audio_bytes: bytes,
        mime_type: str = "audio/wav",
        language_hint: str = "ta-IN",
        duration_seconds: float | None = None,
    ) -> STTResult:
        """Transcribe audio bytes to text."""


class TextToSpeechProvider(ABC):
    """Provider-independent Text-to-Speech interface."""

    @abstractmethod
    def synthesize(
        self,
        *,
        text: str,
        language_code: str = "ta-IN",
    ) -> TTSResult:
        """Synthesize text into audio bytes."""


def _estimate_wav_duration_seconds(audio_bytes: bytes) -> float | None:
    """Return WAV duration in seconds if header is valid RIFF/WAVE, else None."""
    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            if rate > 0:
                return round(frames / float(rate), 3)
    except Exception:
        return None
    return None


def _chunk_tts_text(text: str, max_chars: int) -> list[str]:
    """Split long text into chunks <= max_chars without cutting words mid-token."""
    cleaned = " ".join((text or "").split())
    if len(cleaned) <= max_chars:
        return [cleaned] if cleaned else []
    chunks: list[str] = []
    remaining = cleaned
    while remaining:
        if len(remaining) <= max_chars:
            chunks.append(remaining)
            break
        split_at = -1
        for sep in (". ", "। ", "? ", "! ", ", ", " "):
            idx = remaining.rfind(sep, 0, max_chars + 1)
            if idx > 0:
                split_at = idx + len(sep) - 1
                break
        if split_at <= 0:
            split_at = max_chars
        chunks.append(remaining[:split_at].strip())
        remaining = remaining[split_at:].strip()
    return [c for c in chunks if c]


def _concat_wav_chunks(wav_chunks: list[bytes]) -> bytes:
    """Concatenate PCM WAV chunks if all are valid WAVs; otherwise join bytes."""
    if len(wav_chunks) == 1:
        return wav_chunks[0]
    try:
        out = io.BytesIO()
        params = None
        frames_list: list[bytes] = []
        for chunk in wav_chunks:
            with wave.open(io.BytesIO(chunk), "rb") as wf:
                if params is None:
                    params = wf.getparams()
                frames_list.append(wf.readframes(wf.getnframes()))
        if params is not None:
            with wave.open(out, "wb") as out_wf:
                out_wf.setparams(params)
                for fr in frames_list:
                    out_wf.writeframes(fr)
            return out.getvalue()
    except Exception:
        pass
    return b"".join(wav_chunks)


class SarvamVoiceAdapter(SpeechToTextProvider, TextToSpeechProvider):
    """Sarvam AI STT (saaras:v4 sync + batch) and TTS (bulbul:v4-flash) adapter."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        stt_model: str | None = None,
        stt_sync_max_seconds: float | None = None,
        tts_model: str | None = None,
        tts_speaker: str | None = None,
        tts_max_chars: int | None = None,
        timeout_seconds: float | None = None,
        max_retries: int | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        settings = get_settings()
        self._api_key = api_key if api_key is not None else settings.sarvam_api_key
        self._base_url = (base_url or settings.sarvam_base_url).rstrip("/")
        self._stt_model = stt_model or settings.sarvam_stt_model
        self._stt_sync_max_seconds = (
            stt_sync_max_seconds
            if stt_sync_max_seconds is not None
            else settings.sarvam_stt_sync_max_seconds
        )
        self._tts_model = tts_model or settings.sarvam_tts_model
        self._tts_speaker = tts_speaker or settings.sarvam_tts_speaker
        self._tts_max_chars = tts_max_chars if tts_max_chars is not None else settings.sarvam_tts_max_chars
        self._timeout = timeout_seconds if timeout_seconds is not None else settings.sarvam_timeout_seconds
        self._max_retries = max_retries if max_retries is not None else settings.sarvam_max_retries
        self._client = http_client

    def _require_key(self) -> str:
        if not self._api_key or self._api_key == "your-sarvam-api-key":
            raise ConfigurationError("SARVAM_API_KEY is not configured.")
        return self._api_key

    def _normalize_lang(self, lang: str) -> str:
        cleaned = (lang or "ta-IN").strip()
        if cleaned in SUPPORTED_LANGUAGES:
            return cleaned
        if cleaned.lower().startswith("ta"):
            return "ta-IN"
        if cleaned.lower().startswith("en"):
            return "en-IN"
        return "ta-IN"

    def _request_with_retry(self, method: str, url: str, *, include_auth: bool = True, **kwargs: Any) -> httpx.Response:
        headers = kwargs.pop("headers", {})
        if include_auth:
            headers["api-subscription-key"] = self._require_key()
        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                if self._client is not None:
                    resp = self._client.request(method, url, headers=headers, timeout=self._timeout, **kwargs)
                else:
                    with httpx.Client(timeout=self._timeout) as client:
                        resp = client.request(method, url, headers=headers, **kwargs)
                if resp.status_code in {429, 500, 502, 503, 504} and attempt < self._max_retries:
                    time.sleep(min(2.0 ** attempt, 8.0))
                    continue
                if resp.status_code >= 400:
                    raise VoiceProviderError(
                        f"Sarvam API error HTTP {resp.status_code}: {resp.text[:300]}"
                    )
                return resp
            except httpx.RequestError as exc:
                last_exc = exc
                if attempt < self._max_retries:
                    time.sleep(min(2.0 ** attempt, 8.0))
                    continue
                raise VoiceProviderError(f"Sarvam network error: {exc}") from exc
        raise VoiceProviderError(f"Sarvam request failed: {last_exc}")

    def transcribe(
        self,
        *,
        audio_bytes: bytes,
        mime_type: str = "audio/wav",
        language_hint: str = "ta-IN",
        duration_seconds: float | None = None,
    ) -> STTResult:
        if not audio_bytes:
            raise VoiceProviderError("Cannot transcribe empty audio payload.")
        lang = self._normalize_lang(language_hint)
        est_duration = duration_seconds if duration_seconds is not None else _estimate_wav_duration_seconds(audio_bytes)
        ext = "wav" if "wav" in mime_type else ("webm" if "webm" in mime_type else "mp3")

        # Long audio (>30s) uses Sarvam Batch API (/speech-to-text/job/v1) so recordings are never truncated
        if est_duration is not None and est_duration > self._stt_sync_max_seconds:
            return self._transcribe_long_batch(
                audio_bytes=audio_bytes,
                filename=f"audio.{ext}",
                mime_type=mime_type,
                lang=lang,
                est_duration=est_duration,
            )

        resp = self._request_with_retry(
            "POST",
            f"{self._base_url}/speech-to-text",
            files={"file": (f"audio.{ext}", audio_bytes, mime_type)},
            data={"model": self._stt_model, "mode": "transcribe", "language_code": lang},
        )
        data = resp.json()
        transcript = str(data.get("transcript") or "").strip()
        detected = str(data.get("language_code") or lang)
        logger.info("sarvam_stt_completed", model=self._stt_model, language=detected, chars=len(transcript))
        return STTResult(
            transcript=transcript,
            language_code=detected,
            confidence=data.get("confidence"),
            audio_duration_seconds=est_duration,
            used_batch_api=False,
            provider="sarvam",
            model=self._stt_model,
            raw_metadata={k: v for k, v in data.items() if k != "transcript"},
        )

    def _transcribe_long_batch(
        self,
        *,
        audio_bytes: bytes,
        filename: str,
        mime_type: str,
        lang: str,
        est_duration: float,
    ) -> STTResult:
        init_resp = self._request_with_retry(
            "POST",
            f"{self._base_url}/speech-to-text/job/v1",
            json={
                "job_parameters": {
                    "model": self._stt_model,
                    "mode": "transcribe",
                    "language_code": lang,
                }
            },
        )
        job_data = init_resp.json()
        job_id = str(job_data.get("job_id") or "")
        if not job_id:
            raise VoiceProviderError("Sarvam STT batch initiation did not return job_id.")

        upload_resp = self._request_with_retry(
            "POST",
            f"{self._base_url}/speech-to-text/job/v1/upload-files",
            json={"job_id": job_id, "files": [filename]},
        )
        upload_urls = upload_resp.json().get("upload_urls") or {}
        raw_upload_entry = upload_urls.get(filename) or (next(iter(upload_urls.values()), None))
        presigned_url = (
            raw_upload_entry.get("file_url")
            if isinstance(raw_upload_entry, dict)
            else raw_upload_entry
        )
        if presigned_url:
            self._request_with_retry(
                "PUT",
                str(presigned_url),
                include_auth=False,
                content=audio_bytes,
                headers={"Content-Type": mime_type},
            )

        self._request_with_retry("POST", f"{self._base_url}/speech-to-text/job/v1/{job_id}/start")

        status_data: dict[str, Any] = {}
        for _ in range(30):
            st_resp = self._request_with_retry(
                "GET", f"{self._base_url}/speech-to-text/job/v1/{job_id}/status"
            )
            status_data = st_resp.json()
            state = str(status_data.get("job_state") or status_data.get("status") or "").lower()
            if state in {"completed", "succeeded"}:
                break
            if state in {"failed", "rejected"}:
                raise VoiceProviderError(f"Sarvam STT batch job '{job_id}' failed: {status_data}")
            time.sleep(0.5)
        else:
            raise VoiceProviderError(f"Sarvam STT batch job '{job_id}' timed out polling status.")

        output_files: list[str] = []
        for detail in status_data.get("job_details") or []:
            if isinstance(detail, dict):
                for out in detail.get("outputs") or []:
                    if isinstance(out, dict) and out.get("file_name"):
                        output_files.append(str(out["file_name"]))

        dl_resp = self._request_with_retry(
            "POST",
            f"{self._base_url}/speech-to-text/job/v1/download-files",
            json={"job_id": job_id, "files": output_files or [filename]},
        )
        dl_data = dl_resp.json()
        transcript = str(dl_data.get("transcript") or status_data.get("transcript") or "").strip()
        detected_lang = lang
        download_urls = dl_data.get("download_urls") or {}
        if not transcript and isinstance(download_urls, dict) and download_urls:
            raw_dl_entry = next(iter(download_urls.values()), None)
            dl_url = (
                raw_dl_entry.get("file_url")
                if isinstance(raw_dl_entry, dict)
                else raw_dl_entry
            )
            if dl_url:
                out_resp = self._request_with_retry("GET", str(dl_url), include_auth=False)
                out_json = out_resp.json()
                transcript = str(out_json.get("transcript") or "").strip()
                if out_json.get("language_code"):
                    detected_lang = str(out_json["language_code"])
        logger.info("sarvam_stt_batch_completed", job_id=job_id, model=self._stt_model, chars=len(transcript))
        return STTResult(
            transcript=transcript,
            language_code=detected_lang,
            audio_duration_seconds=est_duration,
            used_batch_api=True,
            provider="sarvam",
            model=self._stt_model,
            raw_metadata={"job_id": job_id},
        )

    def synthesize(
        self,
        *,
        text: str,
        language_code: str = "ta-IN",
    ) -> TTSResult:
        cleaned = (text or "").strip()
        if not cleaned:
            raise VoiceProviderError("Cannot synthesize empty text.")
        lang = self._normalize_lang(language_code)
        chunks = _chunk_tts_text(cleaned, self._tts_max_chars)
        audio_parts: list[bytes] = []
        for chunk in chunks:
            resp = self._request_with_retry(
                "POST",
                f"{self._base_url}/text-to-speech",
                json={
                    "text": chunk,
                    "target_language_code": lang,
                    "speaker": self._tts_speaker,
                    "model": self._tts_model,
                },
            )
            data = resp.json()
            audios = data.get("audios") or []
            if not audios:
                raise VoiceProviderError("Sarvam TTS returned no audio payload.")
            audio_parts.append(base64.b64decode(audios[0]))

        combined = _concat_wav_chunks(audio_parts)
        logger.info(
            "sarvam_tts_completed",
            model=self._tts_model,
            language=lang,
            chunks=len(chunks),
            chars=len(cleaned),
            bytes=len(combined),
        )
        return TTSResult(
            audio_bytes=combined,
            mime_type="audio/wav",
            language_code=lang,
            character_count=len(cleaned),
            chunk_count=len(chunks),
            provider="sarvam",
            model=self._tts_model,
        )


class VoiceService:
    """Turn-based voice orchestration service delegating to STT/TTS providers."""

    def __init__(
        self,
        *,
        stt: SpeechToTextProvider | None = None,
        tts: TextToSpeechProvider | None = None,
    ) -> None:
        adapter: SarvamVoiceAdapter | None = None
        if stt is None or tts is None:
            adapter = SarvamVoiceAdapter()
        self.stt = stt or adapter  # type: ignore[assignment]
        self.tts = tts or adapter  # type: ignore[assignment]

    def transcribe_owner_audio(
        self,
        *,
        audio_bytes: bytes,
        mime_type: str = "audio/wav",
        language_hint: str = "ta-IN",
        duration_seconds: float | None = None,
    ) -> STTResult:
        return self.stt.transcribe(
            audio_bytes=audio_bytes,
            mime_type=mime_type,
            language_hint=language_hint,
            duration_seconds=duration_seconds,
        )

    def synthesize_agent_reply(self, *, text: str, language_code: str = "ta-IN") -> TTSResult:
        return self.tts.synthesize(text=text, language_code=language_code)
