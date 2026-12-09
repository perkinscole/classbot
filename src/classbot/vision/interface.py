"""What the vision module needs from a camera and from a face detector. SPEC 4.2."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

Frame = Any
"""One camera image: a height x width x 3 array of blue, green, red bytes."""


class CameraError(Exception):
    """The camera could not be opened."""


class Camera(Protocol):
    def read(self) -> Frame | None:
        """Wait for the next frame and return it, or None if the camera stopped working."""

    def close(self) -> None: ...


@dataclass(frozen=True)
class Detection:
    """A face found in one frame. Position and size are fractions of the frame, 0 to 1."""

    x: float
    y: float
    w: float
    h: float
    score: float = 1.0


class FaceDetector(Protocol):
    def detect(self, frame: Frame) -> list[Detection]: ...
