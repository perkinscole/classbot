"""Microphones: a real one through sounddevice, or a WAV file for the simulator. SPEC 4.2."""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

from classbot.config import HearingConfig
from classbot.hearing.interface import Audio, Microphone, MicrophoneError


def chunk_samples(config: HearingConfig) -> int:
    return config.sample_rate * config.chunk_ms // 1000


class SoundDeviceMicrophone:
    """The default microphone, or the one named in `[hearing] mic_device`."""

    def __init__(self, config: HearingConfig) -> None:
        try:
            import sounddevice
        except OSError as exc:  # PortAudio is not installed
            raise MicrophoneError(f"sound library not available: {exc}") from exc
        self._frames = chunk_samples(config)
        try:
            self._stream = sounddevice.InputStream(
                samplerate=config.sample_rate,
                channels=1,
                dtype="float32",
                blocksize=self._frames,
                device=config.mic_device or None,
            )
            self._stream.start()
        except (sounddevice.PortAudioError, ValueError) as exc:
            raise MicrophoneError(f"could not open the microphone: {exc}") from exc
        self._error = sounddevice.PortAudioError

    def read(self) -> Audio | None:
        try:
            data, _overflowed = self._stream.read(self._frames)
        except self._error:
            return None
        return data[:, 0].copy()

    def close(self) -> None:
        try:
            self._stream.stop()
            self._stream.close()
        except self._error:
            pass


class WavMicrophone:
    """Plays a WAV file as if it were heard, then silence. Does not wait in real time."""

    def __init__(self, config: HearingConfig, root: Path) -> None:
        if not config.wav_in:
            raise MicrophoneError("[hearing] wav_in is not set")
        path = root / config.wav_in
        try:
            with wave.open(str(path), "rb") as wav:
                layout = (wav.getnchannels(), wav.getsampwidth(), wav.getframerate())
                raw = wav.readframes(wav.getnframes())
        except (OSError, wave.Error) as exc:
            raise MicrophoneError(f"could not read {path}: {exc}") from exc
        if layout != (1, 2, config.sample_rate):
            raise MicrophoneError(f"{path} must be 16-bit mono at {config.sample_rate} Hz")
        self._samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        self._frames = chunk_samples(config)
        self._position = 0

    def read(self) -> Audio | None:
        chunk = self._samples[self._position : self._position + self._frames]
        self._position += self._frames
        if len(chunk) < self._frames:
            chunk = np.concatenate([chunk, np.zeros(self._frames - len(chunk), np.float32)])
        return chunk

    def close(self) -> None:
        pass


def open_microphone(config: HearingConfig, root: Path) -> Microphone:
    """Open the microphone named by `[hearing] mic_driver`."""
    if config.mic_driver == "wav":
        return WavMicrophone(config, root)
    return SoundDeviceMicrophone(config)
