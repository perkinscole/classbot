"""Speakers: a real one through sounddevice, or a WAV file for the simulator. SPEC 4.2."""

from __future__ import annotations

import threading
import wave
from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np

from classbot.config import VoiceConfig
from classbot.voice.interface import Audio, Speaker, VoiceError


def pieces(audio: Audio, sample_rate: int, interval_ms: int) -> Iterator[Audio]:
    """Cut sound into short pieces, one per mouth update."""
    step = max(1, sample_rate * interval_ms // 1000)
    for start in range(0, len(audio), step):
        yield audio[start : start + step]


def loudness(piece: Audio) -> float:
    return float(np.sqrt(np.mean(np.square(piece, dtype=np.float64)))) if len(piece) else 0.0


class SoundDeviceSpeaker:
    """The default speaker, or the one named in `[voice] speaker_device`."""

    def __init__(self, config: VoiceConfig) -> None:
        self._config = config

    def play(
        self,
        audio: Audio,
        sample_rate: int,
        on_level: Callable[[float], None],
        stop: threading.Event,
    ) -> None:
        try:
            import sounddevice
        except OSError as exc:  # PortAudio is not installed
            raise VoiceError(f"sound library not available: {exc}") from exc
        try:
            with sounddevice.OutputStream(
                samplerate=sample_rate,
                channels=1,
                dtype="float32",
                device=self._config.speaker_device or None,
            ) as stream:
                for piece in pieces(audio, sample_rate, self._config.level_interval_ms):
                    if stop.is_set():
                        stream.abort()
                        return
                    on_level(loudness(piece))
                    stream.write(np.ascontiguousarray(piece, np.float32).reshape(-1, 1))
        except (sounddevice.PortAudioError, ValueError) as exc:
            raise VoiceError(f"could not play sound: {exc}") from exc

    def close(self) -> None:
        pass


class WavSpeaker:
    """Writes the robot's own speech to a WAV file instead of playing it. Does not wait."""

    def __init__(self, config: VoiceConfig, root: Path) -> None:
        if not config.wav_out:
            raise VoiceError("[voice] wav_out is not set")
        self._path = root / config.wav_out
        self._config = config

    def play(
        self,
        audio: Audio,
        sample_rate: int,
        on_level: Callable[[float], None],
        stop: threading.Event,
    ) -> None:
        for piece in pieces(audio, sample_rate, self._config.level_interval_ms):
            if stop.is_set():
                return
            on_level(loudness(piece))
        samples = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
        try:
            with wave.open(str(self._path), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(sample_rate)
                wav.writeframes(samples.tobytes())
        except OSError as exc:
            raise VoiceError(f"could not write {self._path}: {exc}") from exc

    def close(self) -> None:
        pass


def open_speaker(config: VoiceConfig, root: Path) -> Speaker:
    """Open the speaker named by `[voice] speaker_driver`."""
    if config.speaker_driver == "wav":
        return WavSpeaker(config, root)
    return SoundDeviceSpeaker(config)
