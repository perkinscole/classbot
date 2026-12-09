"""Speakers: a real one through sounddevice, or a WAV file for the simulator. SPEC 4.2."""

from __future__ import annotations

import threading
import time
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


def faded(audio: Audio, sample_rate: int, fade_ms: int) -> Audio:
    """A copy that starts and ends at silence. A sound that starts or stops dead clicks."""
    count = min(len(audio) // 2, sample_rate * fade_ms // 1000)
    out = np.array(audio, dtype=np.float32)
    if count > 0:
        ramp = np.linspace(0.0, 1.0, count, dtype=np.float32)
        out[:count] *= ramp
        out[-count:] *= ramp[::-1]
    return out


def loudness(piece: Audio) -> float:
    return float(np.sqrt(np.mean(np.square(piece, dtype=np.float64)))) if len(piece) else 0.0


class SoundDeviceSpeaker:
    """The default speaker, or the one named in `[voice] speaker_device`.

    The output stays open between utterances, so sentences follow each other without a gap
    and the device does not have to wake up for each one. After a quiet spell a short
    silence is played first, because a speaker that is waking up drops the start of the sound.
    """

    def __init__(self, config: VoiceConfig) -> None:
        self._config = config
        self._lock = threading.Lock()
        self._stream = None
        self._rate = 0
        self._last_sound = float("-inf")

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
        with self._lock:
            try:
                stream = self._open(sounddevice, sample_rate)
                audio = faded(audio, sample_rate, self._config.fade_ms)
                if time.monotonic() - self._last_sound > self._config.lead_in_idle_s:
                    lead_in = sample_rate * self._config.lead_in_ms // 1000
                    stream.write(np.zeros((lead_in, 1), np.float32))
                for piece in pieces(audio, sample_rate, self._config.level_interval_ms):
                    if stop.is_set():
                        self._shut(abort=True)  # drop what is still waiting to be played
                        return
                    on_level(loudness(piece))
                    stream.write(np.ascontiguousarray(piece, np.float32).reshape(-1, 1))
                self._last_sound = time.monotonic()
            except (sounddevice.PortAudioError, ValueError) as exc:
                self._shut(abort=True)
                raise VoiceError(f"could not play sound: {exc}") from exc

    def close(self) -> None:
        with self._lock:
            self._shut(abort=False)

    def _open(self, sounddevice, sample_rate: int):
        if self._stream is not None and self._rate != sample_rate:
            self._shut(abort=False)
        if self._stream is None:
            self._stream = sounddevice.OutputStream(
                samplerate=sample_rate,
                channels=1,
                dtype="float32",
                device=self._config.speaker_device or None,
            )
            self._stream.start()
            self._rate = sample_rate
            self._last_sound = float("-inf")
        return self._stream

    def _shut(self, abort: bool) -> None:
        stream, self._stream = self._stream, None
        if stream is None:
            return
        try:
            if abort:
                stream.abort()
            stream.close()
        except Exception:  # the device may already be gone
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
