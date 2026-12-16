import logging
from typing import Optional
import httpx
from app.core.config import settings

logger = logging.getLogger(__name__)


class SarvamClient:
    """External HTTP client for Sarvam AI (STT, TTS, Vision OCR)."""

    def __init__(self):
        self.base_url = settings.SARVAM_BASE_URL.rstrip("/")
        self.api_key = settings.SARVAM_API_KEY
        self.timeout = settings.SARVAM_TIMEOUT_SECONDS

    def _headers(self) -> dict[str, str]:
        return {"api-subscription-key": self.api_key or ""}

    def transcribe_audio(
        self,
        audio_bytes: bytes,
        filename: str = "audio.wav",
        language_code: str = "unknown",
    ) -> dict:
        """
        Calls Sarvam STT (/speech-to-text).
        Returns {"transcript": str, "language_code": str, "confidence": float, "ok": bool, "message": str}.
        """
        if not self.api_key:
            return {
                "transcript": "",
                "language_code": language_code,
                "confidence": 0.0,
                "ok": False,
                "message": "SARVAM_API_KEY not configured",
            }

        url = f"{self.base_url}/speech-to-text"
        files = {"file": (filename, audio_bytes, "audio/wav")}
        data = {
            "model": settings.SARVAM_STT_MODEL,
            "language_code": language_code,
        }

        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(url, headers=self._headers(), files=files, data=data)
                resp.raise_for_status()
                body = resp.json()

            transcript = (body.get("transcript") or "").strip()
            detected_lang = body.get("language_code") or language_code
            confidence = body.get("confidence", 1.0 if transcript else 0.0)

            if not transcript or (isinstance(confidence, (int, float)) and confidence < 0.35):
                return {
                    "transcript": transcript,
                    "language_code": detected_lang,
                    "confidence": float(confidence or 0.0),
                    "ok": False,
                    "message": "I didn't catch that clearly, can you repeat or type it instead?",
                }

            return {
                "transcript": transcript,
                "language_code": detected_lang,
                "confidence": float(confidence or 1.0),
                "ok": True,
                "message": "ok",
            }
        except Exception as exc:
            logger.warning("Sarvam STT failed: %s", exc)
            return {
                "transcript": "",
                "language_code": language_code,
                "confidence": 0.0,
                "ok": False,
                "message": "I didn't catch that clearly, can you repeat or type it instead?",
            }

    def synthesize_speech(
        self,
        text: str,
        target_language_code: str = "en-IN",
    ) -> Optional[str]:
        """Calls Sarvam TTS (/text-to-speech) using backend-old's proven bulbul:v4-flash payload.
        Returns base64 WAV audio string or None.
        """
        cleaned = " ".join((text or "").split()).strip()
        if not self.api_key or not cleaned:
            return None

        lang = target_language_code if "-" in (target_language_code or "") else f"{target_language_code or 'en'}-IN"
        url = f"{self.base_url}/text-to-speech"
        max_chars = settings.SARVAM_TTS_MAX_CHARS
        chunks = [cleaned[i : i + max_chars] for i in range(0, len(cleaned), max_chars)]

        try:
            audio_parts: list[bytes] = []
            with httpx.Client(timeout=self.timeout) as client:
                for chunk in chunks:
                    payload = {
                        "text": chunk,
                        "target_language_code": lang,
                        "speaker": settings.SARVAM_TTS_SPEAKER,
                        "model": settings.SARVAM_TTS_MODEL,
                    }
                    resp = client.post(url, headers=self._headers(), json=payload)
                    resp.raise_for_status()
                    body = resp.json()
                    audios = body.get("audios") or []
                    if not audios:
                        logger.warning("Sarvam TTS returned empty audios list: %s", body)
                        return None
                    import base64 as _b64
                    audio_parts.append(_b64.b64decode(audios[0]))

            if len(audio_parts) == 1:
                import base64 as _b64
                return _b64.b64encode(audio_parts[0]).decode("ascii")

            import base64 as _b64, io, wave
            out = io.BytesIO()
            params = None
            frames_list: list[bytes] = []
            for part in audio_parts:
                with wave.open(io.BytesIO(part), "rb") as wf:
                    if params is None:
                        params = wf.getparams()
                    frames_list.append(wf.readframes(wf.getnframes()))
            if params is not None:
                with wave.open(out, "wb") as out_wf:
                    out_wf.setparams(params)
                    for fr in frames_list:
                        out_wf.writeframes(fr)
                return _b64.b64encode(out.getvalue()).decode("ascii")
            return _b64.b64encode(b"".join(audio_parts)).decode("ascii")
        except Exception as exc:
            logger.warning("Sarvam TTS failed: %s", exc)
            return None


sarvam_client = SarvamClient()
