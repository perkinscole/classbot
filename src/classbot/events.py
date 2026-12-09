"""Typed events carried on the bus. SPEC section 4.3.

Modules talk to each other only through these. Every event is an immutable dataclass.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

BatteryLevel = Literal["ok", "low", "critical"]
ExpressionName = Literal[
    "idle", "listening", "thinking", "talking", "happy", "confused", "sleepy", "alarmed"
]


@dataclass(frozen=True)
class Event:
    """Base class for everything published on the bus."""


@dataclass(frozen=True)
class MotionIntent(Event):
    """A request to move. Only `safety` turns this into a `MotionCommand`."""

    linear_mps: float
    angular_rps: float
    source: str


@dataclass(frozen=True)
class MotionCommand(Event):
    """A limited velocity. Published only by `safety`, consumed only by `drive`."""

    linear_mps: float
    angular_rps: float


@dataclass(frozen=True)
class Odometry(Event):
    x_m: float
    y_m: float
    heading_rad: float
    left_mps: float
    right_mps: float


@dataclass(frozen=True)
class BatteryState(Event):
    volts: float
    level: BatteryLevel


@dataclass(frozen=True)
class ObstacleState(Event):
    nearest_m: dict[str, float]
    """Nearest distance in meters, keyed by sensor name."""
    blocked: bool


@dataclass(frozen=True)
class EStop(Event):
    reason: str
    latched: bool


@dataclass(frozen=True)
class PersonSeen(Event):
    track_id: int
    bbox: tuple[float, float, float, float]
    """x, y, width, height of the face as fractions of the camera frame (0 to 1)."""
    distance_m: float
    name: str | None = None
    """First name, only for an enrolled person."""


@dataclass(frozen=True)
class PersonLost(Event):
    track_id: int


@dataclass(frozen=True)
class WakeHeard(Event):
    timestamp: float


@dataclass(frozen=True)
class Transcript(Event):
    text: str
    confidence: float


@dataclass(frozen=True)
class Say(Event):
    text: str
    expression: ExpressionName | None = None
    urgent: bool = False


@dataclass(frozen=True)
class SpeakingStarted(Event):
    utterance_id: int


@dataclass(frozen=True)
class SpeakingFinished(Event):
    utterance_id: int


@dataclass(frozen=True)
class Expression(Event):
    name: ExpressionName


@dataclass(frozen=True)
class StateChanged(Event):
    from_state: str
    to_state: str


@dataclass(frozen=True)
class ShutdownRequested(Event):
    """Ask the app to exit in order, for example when the face window is closed."""

    reason: str
