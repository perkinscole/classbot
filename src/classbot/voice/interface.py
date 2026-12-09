"""What the voice module needs from text-to-speech and from a speaker. SPEC 4.2."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any, Protocol

Audio = Any
"""Mono sound as a numpy array of float32 samples between -1 and 1."""


class VoiceError(Exception):
    """Speech could not be made or played."""


class Synthesizer(Protocol):
    def synthesize(self, text: str) -> tuple[Audio, int]:
        """Turn text into sound. Returns the samples and their sample rate."""


class Speaker(Protocol):
    def play(
        self,
        audio: Audio,
        sample_rate: int,
        on_level: Callable[[float], None],
        stop: threading.Event,
    ) -> None:
        """Play the sound and return when it ends, or early once `stop` is set.

        Calls `on_level` with the loudness (0 to 1 before gain) of each short piece as it plays.
        """

    def close(self) -> None: ...
