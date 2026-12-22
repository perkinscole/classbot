"""What every lidar driver offers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class LidarError(Exception):
    """The lidar is missing or stopped answering."""


@dataclass(frozen=True)
class Mount:
    port: str
    ahead_m: float
    """How far in front of the point between the drive wheels. Both sit on the middle line."""
    turned: float
    """Radians to the left that its own zero points away from straight ahead."""
    view: float
    """Radians to each side of straight ahead that the robot's own body does not block."""
    high: bool
    """At tabletop height."""


class LidarDevice(Protocol):
    def read_turn(self) -> list[tuple[float, float]]:
        """Wait for one full turn. Pairs of radians to the left of its zero, and meters.
        Directions with no echo are left out, because no echo does not mean nothing is there.
        Raises `LidarError`. Called from a worker thread."""

    def close(self) -> None: ...
