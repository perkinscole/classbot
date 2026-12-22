"""Wheel speeds from robot speed and back, and following position from wheel travel. SPEC D2.

Forward is positive, and a positive turn is to the left.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


def wheel_speeds(linear: float, angular: float, track_m: float) -> tuple[float, float]:
    """Left and right wheel speeds in m/s."""
    side = angular * track_m / 2
    return linear - side, linear + side


def body_speeds(left: float, right: float, track_m: float) -> tuple[float, float]:
    """Forward speed in m/s and turn rate in rad/s."""
    return (left + right) / 2, (right - left) / track_m


def counts_per_meter(counts_per_rev: float, wheel_diameter_m: float) -> float:
    return counts_per_rev / (math.pi * wheel_diameter_m)


@dataclass
class Pose:
    x: float = 0.0
    y: float = 0.0
    heading: float = 0.0

    def move(self, left_m: float, right_m: float, track_m: float) -> None:
        """Update from how far each wheel has rolled since the last call."""
        distance, turn = (left_m + right_m) / 2, (right_m - left_m) / track_m
        middle = self.heading + turn / 2
        self.x += distance * math.cos(middle)
        self.y += distance * math.sin(middle)
        self.heading = math.remainder(self.heading + turn, 2 * math.pi)
