"""Real-time WebSocket voice interface (continuous mic, live transcript, streaming TTS, barge-in)
plus turn-based voice fallback for the Nidhara Streamlit testing frontend.
"""

import base64
import hashlib
import json
from urllib.parse import urlencode
import streamlit as st
import streamlit.components.v1 as components

from config import SUPPORTED_LANGUAGES, get_config


def _build_ws_url(session_id: str, language_code: str) -> str:
    cfg = get_config()
    ws_base = cfg.backend_url.replace("https://", "wss://").replace("http://", "ws://")
    params: dict[str, str] = {
        "language_code": language_code,
        "subject": cfg.subject_id,
        "role": cfg.role,
    }
    if cfg.business_ids:
        params["business_ids"] = cfg.business_ids
    return f"{ws_base}/api/v1/intake/sessions/{session_id}/voice/stream?{urlencode(params)}"


def render_realtime_voice_widget(session_id: str, language_code: str) -> None:
    """Embed an HTML5 WebAudio + WebSocket real-time voice client for the Intake Agent."""
    ws_url = _build_ws_url(session_id, language_code)
    ws_url_json = json.dumps(ws_url)

    html_code = f"""
    <div id="nidhara-rt-voice" style="border:1px solid #d0d7de;border-radius:10px;padding:12px;background:#f8fafc;font-family:sans-serif;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
        <div>
          <strong>Real-Time Conversational Voice (Sarvam Saaras v4 + Gemini + Bulbul v4)</strong>
          <div id="rt-status" style="font-size:12px;color:#475569;margin-top:2px;">Status: DISCONNECTED</div>
        </div>
        <div style="display:flex;gap:8px;">
          <button id="rt-toggle-btn" style="padding:8px 14px;border:none;border-radius:6px;background:#0f766e;color:#fff;font-weight:600;cursor:pointer;">
            Start Live Voice
          </button>
          <button id="rt-flush-btn" disabled style="padding:8px 12px;border:1px solid #cbd5e1;border-radius:6px;background:#fff;color:#334155;cursor:pointer;">
            End Utterance Now
          </button>
        </div>
      </div>
      <div style="margin-top:10px;font-size:13px;">
        <div><span style="color:#64748b;">Live Transcript:</span> <span id="rt-transcript" style="color:#0f172a;font-weight:500;">—</span></div>
        <div style="margin-top:4px;"><span style="color:#64748b;">Agent Reply:</span> <span id="rt-agent-text" style="color:#1e293b;">—</span></div>
        <div id="rt-error" style="margin-top:4px;color:#b91c1c;font-size:12px;"></div>
      </div>
    </div>

    <script>
    (() => {{
      const wsUrl = {ws_url_json};
      const toggleBtn = document.getElementById("rt-toggle-btn");
      const flushBtn = document.getElementById("rt-flush-btn");
      const statusEl = document.getElementById("rt-status");
      const transcriptEl = document.getElementById("rt-transcript");
      const agentTextEl = document.getElementById("rt-agent-text");
      const errorEl = document.getElementById("rt-error");

      let ws = null;
      let micStream = null;
      let audioCtx = null;
      let processor = null;
      let running = false;
      let agentState = "DISCONNECTED";
      let playbackCtx = null;
      let activeSources = [];
      let nextPlayTime = 0;
      let speechFramesDuringPlayback = 0;
      let ttsStreamFormat = null;

      function setStatus(s) {{
        agentState = s;
        statusEl.textContent = "Status: " + s;
      }}

      function stopPlayback() {{
        for (const src of activeSources) {{
          try {{ src.stop(); }} catch (e) {{}}
        }}
        activeSources = [];
        ttsStreamFormat = null;
        if (playbackCtx) {{
          nextPlayTime = playbackCtx.currentTime;
        }}
      }}

      function parseWavHeader(bytes) {{
        if (bytes.length < 44) return null;
        const riff = String.fromCharCode(bytes[0], bytes[1], bytes[2], bytes[3]);
        const wave = String.fromCharCode(bytes[8], bytes[9], bytes[10], bytes[11]);
        if (riff !== "RIFF" || wave !== "WAVE") return null;
        const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
        const channels = view.getUint16(22, true) || 1;
        const sampleRate = view.getUint32(24, true) || 22050;
        const bitsPerSample = view.getUint16(34, true) || 16;
        // Locate "data" subchunk (standard offset is 36 -> payload at 44)
        let dataOffset = 44;
        let offset = 12;
        while (offset + 8 <= bytes.length) {{
          const chunkId = String.fromCharCode(
            bytes[offset], bytes[offset + 1], bytes[offset + 2], bytes[offset + 3]
          );
          const chunkSize = view.getUint32(offset + 4, true);
          if (chunkId === "data") {{
            dataOffset = offset + 8;
            break;
          }}
          offset += 8 + chunkSize;
        }}
        return {{ channels, sampleRate, bitsPerSample, dataOffset }};
      }}

      function schedulePcm16(pcmBytes, sampleRate, channels) {{
        const bytesPerFrame = 2 * channels;
        const frameCount = Math.floor(pcmBytes.length / bytesPerFrame);
        if (frameCount <= 0) return;
        const audioBuf = playbackCtx.createBuffer(channels, frameCount, sampleRate);
        const view = new DataView(pcmBytes.buffer, pcmBytes.byteOffset, frameCount * bytesPerFrame);
        for (let ch = 0; ch < channels; ch++) {{
          const chData = audioBuf.getChannelData(ch);
          for (let i = 0; i < frameCount; i++) {{
            const sample = view.getInt16((i * channels + ch) * 2, true);
            chData[i] = sample / 32768.0;
          }}
        }}
        const src = playbackCtx.createBufferSource();
        src.buffer = audioBuf;
        src.connect(playbackCtx.destination);
        const startAt = Math.max(playbackCtx.currentTime, nextPlayTime);
        src.start(startAt);
        nextPlayTime = startAt + audioBuf.duration;
        activeSources.push(src);
        src.onended = () => {{
          activeSources = activeSources.filter(s => s !== src);
        }};
      }}

      async function enqueueWavBase64(b64) {{
        try {{
          if (!playbackCtx) {{
            playbackCtx = new (window.AudioContext || window.webkitAudioContext)();
            nextPlayTime = playbackCtx.currentTime;
          }}
          if (playbackCtx.state === "suspended") {{
            await playbackCtx.resume();
          }}
          const bin = atob(b64);
          const bytes = new Uint8Array(bin.length);
          for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);

          const wavInfo = parseWavHeader(bytes);
          if (wavInfo) {{
            ttsStreamFormat = {{
              sampleRate: wavInfo.sampleRate,
              channels: wavInfo.channels,
              bitsPerSample: wavInfo.bitsPerSample,
            }};
            if (bytes.length <= wavInfo.dataOffset) {{
              return;
            }}
            const pcmSlice = bytes.subarray(wavInfo.dataOffset);
            schedulePcm16(pcmSlice, wavInfo.sampleRate, wavInfo.channels);
            return;
          }}

          const fmt = ttsStreamFormat || {{ sampleRate: 22050, channels: 1, bitsPerSample: 16 }};
          if (fmt.bitsPerSample === 16) {{
            schedulePcm16(bytes, fmt.sampleRate, fmt.channels);
            return;
          }}

          const audioBuf = await playbackCtx.decodeAudioData(bytes.buffer.slice(0));
          const src = playbackCtx.createBufferSource();
          src.buffer = audioBuf;
          src.connect(playbackCtx.destination);
          const startAt = Math.max(playbackCtx.currentTime, nextPlayTime);
          src.start(startAt);
          nextPlayTime = startAt + audioBuf.duration;
          activeSources.push(src);
          src.onended = () => {{
            activeSources = activeSources.filter(s => s !== src);
          }};
        }} catch (err) {{
          errorEl.textContent = "Audio playback error: " + err;
        }}
      }}

      function downsampleTo16k(float32Buf, inputRate) {{
        if (inputRate === 16000) {{
          const out = new Int16Array(float32Buf.length);
          for (let i = 0; i < float32Buf.length; i++) {{
            const s = Math.max(-1, Math.min(1, float32Buf[i]));
            out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
          }}
          return out;
        }}
        const ratio = inputRate / 16000;
        const newLen = Math.floor(float32Buf.length / ratio);
        const out = new Int16Array(newLen);
        for (let i = 0; i < newLen; i++) {{
          const idx = Math.floor(i * ratio);
          const s = Math.max(-1, Math.min(1, float32Buf[idx]));
          out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
        }}
        return out;
      }}

      function computeRms(float32Buf) {{
        let sum = 0;
        for (let i = 0; i < float32Buf.length; i++) sum += float32Buf[i] * float32Buf[i];
        return Math.sqrt(sum / float32Buf.length);
      }}

      async function start() {{
        errorEl.textContent = "";
        try {{
          micStream = await navigator.mediaDevices.getUserMedia({{
            audio: {{ echoCancellation: true, noiseSuppression: true, autoGainControl: true }}
          }});
        }} catch (err) {{
          errorEl.textContent = "Microphone permission denied or unavailable: " + err;
          return;
        }}

        ws = new WebSocket(wsUrl);
        ws.binaryType = "arraybuffer";

        ws.onopen = () => {{
          running = true;
          toggleBtn.textContent = "Stop Live Voice";
          toggleBtn.style.background = "#b91c1c";
          flushBtn.disabled = false;
          setStatus("CONNECTING...");

          audioCtx = new (window.AudioContext || window.webkitAudioContext)();
          const source = audioCtx.createMediaStreamSource(micStream);
          processor = audioCtx.createScriptProcessor(4096, 1, 1);
          processor.onaudioprocess = (ev) => {{
            if (!running || !ws || ws.readyState !== WebSocket.OPEN) return;
            const input = ev.inputBuffer.getChannelData(0);
            const rms = computeRms(input);
            // Client-side barge-in VAD while agent is speaking/thinking
            if ((agentState === "SPEAKING" || agentState === "THINKING" || activeSources.length > 0) && rms > 0.045) {{
              speechFramesDuringPlayback += 1;
              if (speechFramesDuringPlayback >= 2) {{
                speechFramesDuringPlayback = 0;
                stopPlayback();
                ws.send(JSON.stringify({{ type: "barge_in" }}));
              }}
            }} else {{
              speechFramesDuringPlayback = 0;
            }}
            const pcm16 = downsampleTo16k(input, audioCtx.sampleRate);
            ws.send(pcm16.buffer);
          }};
          source.connect(processor);
          processor.connect(audioCtx.destination);
        }};

        ws.onmessage = async (ev) => {{
          let msg;
          try {{ msg = JSON.parse(ev.data); }} catch (e) {{ return; }}
          if (msg.type === "agent_state") {{
            setStatus(msg.state);
            if (msg.state === "THINKING") {{
              agentTextEl.textContent = "";
              ttsStreamFormat = null;
            }}
          }} else if (msg.type === "transcript") {{
            transcriptEl.textContent = (msg.is_final ? "[Final] " : "[Live] ") + (msg.text || "");
          }} else if (msg.type === "agent_text_delta") {{
            if (agentTextEl.textContent === "—") agentTextEl.textContent = "";
            agentTextEl.textContent += msg.delta || "";
          }} else if (msg.type === "agent_text_done") {{
            agentTextEl.textContent = msg.text || "";
          }} else if (msg.type === "tts_audio" && msg.audio_base64) {{
            await enqueueWavBase64(msg.audio_base64);
          }} else if (msg.type === "barge_in_ack") {{
            stopPlayback();
          }} else if (msg.type === "error") {{
            errorEl.textContent = msg.detail || "Voice stream error";
          }}
        }};

        ws.onerror = () => {{
          errorEl.textContent = "WebSocket error connecting to " + wsUrl;
        }};
        ws.onclose = () => {{
          stop();
        }};
      }}

      function stop() {{
        running = false;
        toggleBtn.textContent = "Start Live Voice";
        toggleBtn.style.background = "#0f766e";
        flushBtn.disabled = true;
        setStatus("DISCONNECTED");
        stopPlayback();
        if (processor) {{ try {{ processor.disconnect(); }} catch (e) {{}} processor = null; }}
        if (audioCtx) {{ try {{ audioCtx.close(); }} catch (e) {{}} audioCtx = null; }}
        if (micStream) {{ micStream.getTracks().forEach(t => t.stop()); micStream = null; }}
        if (ws && ws.readyState === WebSocket.OPEN) {{
          try {{ ws.send(JSON.stringify({{ type: "stop" }})); ws.close(); }} catch (e) {{}}
        }}
        ws = null;
      }}

      toggleBtn.onclick = () => {{ if (running) stop(); else start(); }};
      flushBtn.onclick = () => {{
        if (ws && ws.readyState === WebSocket.OPEN) {{
          ws.send(JSON.stringify({{ type: "end_of_utterance" }}));
        }}
      }};
    }})();
    </script>
    """
    components.html(html_code, height=195)


def render_voice_controls(session_id: str) -> tuple[str, bool, bytes | None, str]:
    """Render language selector, live real-time voice widget, and single-clip fallback."""
    lang_codes = [code for code, _ in SUPPORTED_LANGUAGES]
    lang_labels = {code: label for code, label in SUPPORTED_LANGUAGES}

    col_lang, col_tts = st.columns([2, 1])
    with col_lang:
        current_lang = st.session_state.get("preferred_language", "ta-IN")
        idx = lang_codes.index(current_lang) if current_lang in lang_codes else 0
        language_code = st.selectbox(
            "Language",
            options=lang_codes,
            index=idx,
            format_func=lambda c: lang_labels.get(c, c),
            key=f"voice_lang_{session_id}",
        )
        st.session_state["preferred_language"] = language_code
    with col_tts:
        return_audio = st.checkbox(
            "Speak reply (TTS)",
            value=st.session_state.get("return_audio", True),
            key=f"return_audio_{session_id}",
        )
        st.session_state["return_audio"] = return_audio

    render_realtime_voice_widget(session_id=session_id, language_code=language_code)

    audio_bytes: bytes | None = None
    audio_mime = "audio/wav"

    with st.expander("Turn-based single-clip voice fallback", expanded=False):
        if hasattr(st, "audio_input"):
            recorded = st.audio_input(
                "Record single voice clip",
                key=f"mic_input_{session_id}",
            )
            if recorded is not None:
                raw = recorded.getvalue()
                audio_hash = hashlib.sha256(raw).hexdigest()
                if st.button("Send Recorded Voice", key=f"send_voice_{session_id}_{audio_hash[:8]}"):
                    if st.session_state.get("last_submitted_audio_hash") != audio_hash:
                        st.session_state["last_submitted_audio_hash"] = audio_hash
                        audio_bytes = raw
                        audio_mime = getattr(recorded, "type", None) or "audio/wav"
                    else:
                        st.info("This recording was already submitted.")

    return language_code, return_audio, audio_bytes, audio_mime


def render_tts_audio(audio_base64: str | None) -> None:
    """Play base64-encoded WAV audio returned by the Intake backend."""
    if not audio_base64:
        return
    try:
        raw = base64.b64decode(audio_base64)
        st.audio(raw, format="audio/wav", autoplay=True)
    except Exception as exc:
        st.warning(f"Could not decode TTS audio response: {exc}")
