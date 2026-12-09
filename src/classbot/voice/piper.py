"""Text-to-speech with a local Piper voice. SPEC VO1."""

from __future__ import annotations

import threading
from pathlib import Path

import numpy as np

from classbot.config import VoiceConfig
from classbot.voice.interface import Audio, VoiceError


class PiperSynthesizer:
    def __init__(self, config: VoiceConfig, root: Path) -> None:
        self._path = root / config.piper_voice
        if not self._path.is_file():
            raise VoiceError(f"Piper voice not found: {self._path}")
        self._voice = None
        self._lock = threading.Lock()

    def synthesize(self, text: str) -> tuple[Audio, int]:
        with self._lock:
            if self._voice is None:
                self._voice = self._load()
            chunks = list(self._voice.synthesize(text))
        if not chunks:
            return np.zeros(0, np.float32), 22050
        audio = np.concatenate([np.asarray(c.audio_float_array, np.float32) for c in chunks])
        return audio, chunks[0].sample_rate

    def _load(self):
        try:
            try:
                from piper_tts import PiperVoice
            except ImportError:  # releases before the package was renamed
                from piper import PiperVoice
            return PiperVoice.load(str(self._path))
        except Exception as exc:
            raise VoiceError(f"could not load Piper voice ({type(exc).__name__}: {exc})") from exc
