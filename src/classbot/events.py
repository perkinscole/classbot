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
class LidarScan(Event):
    """What one lidar saw in one turn. Used to plan a path, never to decide a stop."""

    lidar: str
    taken_at: float
    """Event loop time in the middle of the turn."""
    ahead_m: float
    """How far the lidar sits in front of the point between the drive wheels."""
    points: tuple[tuple[float, float], ...]
    """Radians to the left of straight ahead and meters, in order of angle. A direction that
    gave no echo is left out."""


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
class KeyPressed(Event):
    """A key pressed in the face window, by name (for example "space")."""

    key: str


@dataclass(frozen=True)
class ListenTimeout(Event):
    """`hearing` was listening and nobody spoke."""


@dataclass(frozen=True)
class ReplyFinished(Event):
    """`brain` has published the last `Say` of a reply. `ok` is False if the model failed."""

    ok: bool


@dataclass(frozen=True)
class ActionRequested(Event):
    """The model asked for one of the robot actions in SPEC B7. Never carries a speed."""

    name: str


@dataclass(frozen=True)
class SpeechLevel(Event):
    """Loudness of the speech being played right now, 0 to 1. Moves the mouth (F3)."""

    level: float


@dataclass(frozen=True)
class ShutdownRequested(Event):
    """Ask the app to exit in order, for example when the face window is closed."""

    reason: str
