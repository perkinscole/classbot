"""Speech-to-text with a local Whisper model through faster-whisper. SPEC H3.

The model must already be on the machine (see scripts/fetch_models.py). It is never
downloaded while the robot is running, because the robot makes no network connections (P8).
"""

from __future__ import annotations

import math
import threading

from classbot.config import HearingConfig
from classbot.hearing.interface import Audio, SttError


class WhisperTranscriber:
    def __init__(self, config: HearingConfig) -> None:
        self._config = config
        self._model = None
        self._lock = threading.Lock()

    def load(self) -> None:
        with self._lock:
            if self._model is not None:
                return
            config = self._config
            try:
                from faster_whisper import WhisperModel

                self._model = WhisperModel(
                    config.stt_model,
                    device=config.stt_device,
                    compute_type=config.stt_compute_type,
                    local_files_only=True,
                )
            except Exception as exc:
                raise SttError(
                    f"could not load speech-to-text model {config.stt_model!r} "
                    f"({type(exc).__name__}). Run scripts/fetch_models.py once while online."
                ) from exc

    def transcribe(self, audio: Audio) -> tuple[str, float]:
        self.load()
        segments, _info = self._model.transcribe(
            audio, language=self._config.stt_language or None, vad_filter=False
        )
        texts, log_probs = [], []
        for segment in segments:
            texts.append(segment.text.strip())
            log_probs.append(segment.avg_logprob)
        text = " ".join(t for t in texts if t)
        confidence = math.exp(sum(log_probs) / len(log_probs)) if log_probs else 0.0
        return text, min(1.0, confidence)
