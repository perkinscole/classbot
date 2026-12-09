"""What the hearing module needs from a microphone and from speech-to-text. SPEC 4.2."""

from __future__ import annotations

from typing import Any, Protocol

Audio = Any
"""Mono sound as a numpy array of float32 samples between -1 and 1."""


class MicrophoneError(Exception):
    """The microphone could not be opened or stopped working."""


class SttError(Exception):
    """Speech-to-text is not available."""


class Microphone(Protocol):
    def read(self) -> Audio | None:
        """Wait for the next short chunk of sound. None means the microphone failed."""

    def close(self) -> None: ...


class Transcriber(Protocol):
    def load(self) -> None:
        """Get ready to transcribe. Slow the first time. Raises SttError if it cannot."""

    def transcribe(self, audio: Audio) -> tuple[str, float]:
        """Return the words spoken and a confidence from 0 to 1."""
