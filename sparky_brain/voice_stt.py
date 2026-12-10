"""Local low-latency Spanish microphone STT using Faster-Whisper (CPU int8, zero GPU VRAM)."""

from __future__ import annotations

import math
import threading
import time
from typing import Any, Callable

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel
from scipy.signal import resample_poly

PARIS_INITIAL_PROMPT = (
    "París, Notre-Dame, Louvre, Châtelet, Haussmann, Davioud, bouquinistes, "
    "Vert-Galant, Tour de Nesle, Place de Grève, Hôtel de Ville, Sena, "
    "Enrique IV, Templarios, Felipe Augusto, Coligny, San Bartolomé, Sparky."
)


class VoiceListener:
    """Captures microphone speech on demand with adaptive silence detection and Whisper transcription."""

    def __init__(self, model_size: str = "small") -> None:
        self._model_size = model_size
        self._model: WhisperModel | None = None
        self._model_ready = False
        self._mic_name = ""

        self._lock = threading.Lock()
        self._state = "idle"  # idle | listening | transcribing | ready | error
        self._utterance_id = 0
        self._text = ""
        self._error = ""
        self._stop_event = threading.Event()
        self._worker: threading.Thread | None = None

    @property
    def is_ready(self) -> bool:
        return self._model_ready

    @property
    def mic_name(self) -> str:
        return self._mic_name or self._detect_default_mic_name()

    def _query_input_info(self) -> dict[str, Any]:
        try:
            info = sd.query_devices(kind="input")
            if isinstance(info, dict) and int(info.get("max_input_channels", 0)) > 0:
                return info
        except Exception:
            pass
        for dev in sd.query_devices():
            if int(dev.get("max_input_channels", 0)) > 0:
                return dict(dev)
        return {}

    def _detect_default_mic_name(self) -> str:
        try:
            info = self._query_input_info()
            return str(info.get("name") or "Micrófono predeterminado")
        except Exception:
            return "Micrófono predeterminado"

    def initialize(self) -> bool:
        with self._lock:
            if self._model_ready and self._model is not None:
                return True
        self._mic_name = self._detect_default_mic_name()
        try:
            try:
                model = WhisperModel(self._model_size, device="cpu", compute_type="int8", local_files_only=True)
            except Exception:
                model = WhisperModel(self._model_size, device="cpu", compute_type="int8")
            with self._lock:
                self._model = model
                self._model_ready = True
            print(f"[sparky-stt] Faster-Whisper '{self._model_size}' listo en CPU int8 | Micrófono: {self._mic_name}", flush=True)
            return True
        except Exception as exc:
            print(f"[sparky-stt] Error cargando Whisper '{self._model_size}': {exc}", flush=True)
            return False

    def initialize_async(self) -> None:
        threading.Thread(target=self.initialize, name="sparky-stt-warmup", daemon=True).start()

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "state": self._state,
                "id": self._utterance_id,
                "text": self._text,
                "error": self._error,
                "mic_name": self._mic_name or self._detect_default_mic_name(),
                "model_ready": self._model_ready,
            }

    def toggle(self, on_start_cb: Callable[[], None] | None = None) -> dict[str, Any]:
        with self._lock:
            current = self._state
        if current == "listening":
            return self.stop()
        if current == "transcribing":
            return self.status()
        return self.start(on_start_cb=on_start_cb)

    def start(self, on_start_cb: Callable[[], None] | None = None) -> dict[str, Any]:
        if on_start_cb is not None:
            try:
                on_start_cb()
            except Exception:
                pass

        with self._lock:
            if self._state in ("listening", "transcribing"):
                return {
                    "state": self._state,
                    "id": self._utterance_id,
                    "text": self._text,
                    "error": self._error,
                    "mic_name": self._mic_name,
                    "model_ready": self._model_ready,
                }
            self._mic_name = self._detect_default_mic_name()
            self._state = "listening"
            self._text = ""
            self._error = ""
            self._stop_event.clear()
            self._worker = threading.Thread(target=self._record_and_transcribe, name="sparky-stt-rec", daemon=True)
            self._worker.start()

        return self.status()

    def stop(self) -> dict[str, Any]:
        self._stop_event.set()
        return self.status()

    def _open_input_stream(self, chunks: list[np.ndarray], stream_lock: threading.Lock) -> tuple[sd.InputStream, int]:
        def callback(indata: np.ndarray, frames: int, time_info: Any, status_flags: Any) -> None:
            if frames > 0:
                with stream_lock:
                    chunks.append(indata[:, 0].copy())

        info = self._query_input_info()
        dev_index = info.get("index")
        default_sr = int(round(float(info.get("default_samplerate") or 44100)))

        candidates = [16000]
        if default_sr != 16000:
            candidates.append(default_sr)
        for fallback_sr in (48000, 44100):
            if fallback_sr not in candidates:
                candidates.append(fallback_sr)

        last_exc: Exception | None = None
        for sr in candidates:
            try:
                block = max(256, int(round(sr * 0.05)))
                stream = sd.InputStream(
                    samplerate=sr,
                    device=dev_index,
                    channels=1,
                    dtype="float32",
                    blocksize=block,
                    callback=callback,
                )
                stream.start()
                return stream, sr
            except Exception as exc:
                last_exc = exc
        raise RuntimeError(f"No se pudo abrir el micrófono ({last_exc})")

    def _record_and_transcribe(self) -> None:
        chunks: list[np.ndarray] = []
        stream_lock = threading.Lock()
        captured_sr = 16000
        stream: sd.InputStream | None = None

        try:
            stream, captured_sr = self._open_input_stream(chunks, stream_lock)
            t_start = time.monotonic()
            max_duration = 18.0
            calib_duration = 0.30
            trailing_silence_limit = 1.50

            ambient_samples: list[float] = []
            threshold = 0.014
            calibrated = False
            speech_detected = False
            last_voice_time = t_start
            seen_chunks = 0

            while not self._stop_event.is_set():
                time.sleep(0.05)
                now = time.monotonic()
                elapsed = now - t_start
                if elapsed >= max_duration:
                    break

                with stream_lock:
                    new_chunks = chunks[seen_chunks:]
                    seen_chunks = len(chunks)

                if not new_chunks:
                    if speech_detected and (now - last_voice_time) >= trailing_silence_limit:
                        break
                    continue

                seg = np.concatenate(new_chunks) if len(new_chunks) > 1 else new_chunks[0]
                rms = float(np.sqrt(np.mean(seg * seg))) if len(seg) > 0 else 0.0

                if not calibrated:
                    ambient_samples.append(rms)
                    if elapsed >= calib_duration and ambient_samples:
                        ambient = float(np.median(ambient_samples))
                        threshold = max(0.010, ambient * 2.4)
                        calibrated = True
                else:
                    if rms >= threshold:
                        speech_detected = True
                        last_voice_time = now
                    elif speech_detected and (now - last_voice_time) >= trailing_silence_limit:
                        break

        except Exception as exc:
            with self._lock:
                self._state = "error"
                self._utterance_id += 1
                self._error = str(exc)
            return
        finally:
            if stream is not None:
                try:
                    stream.stop()
                    stream.close()
                except Exception:
                    pass

        with self._lock:
            self._state = "transcribing"

        with stream_lock:
            audio = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)

        if len(audio) < int(captured_sr * 0.25):
            with self._lock:
                self._state = "ready"
                self._utterance_id += 1
                self._text = ""
                self._error = ""
            return

        if captured_sr != 16000:
            g = math.gcd(16000, captured_sr)
            audio = resample_poly(audio, 16000 // g, captured_sr // g).astype(np.float32)

        if not self.initialize() or self._model is None:
            with self._lock:
                self._state = "error"
                self._utterance_id += 1
                self._error = "No se pudo inicializar el modelo Whisper local."
            return

        try:
            segments, _info = self._model.transcribe(
                audio,
                language="es",
                beam_size=1,
                vad_filter=True,
                initial_prompt=PARIS_INITIAL_PROMPT,
            )
            text = " ".join(seg.text.strip() for seg in segments if seg.text and seg.text.strip()).strip()
            with self._lock:
                self._state = "ready"
                self._utterance_id += 1
                self._text = text
                self._error = ""
            print(f"[sparky-stt] Transcrito ({len(audio) / 16000.0:.1f}s): {text!r}", flush=True)
        except Exception as exc:
            with self._lock:
                self._state = "error"
                self._utterance_id += 1
                self._error = str(exc)
