"""What `drive` needs from a motor controller. SPEC section 4.2."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class DriveError(Exception):
    """The motor controller is missing, stopped answering, or is not set up."""


@dataclass(frozen=True)
class WheelReading:
    left_m: float
    """How far the wheel has rolled since the controller was opened."""
    right_m: float
    left_mps: float
    right_mps: float


class MotorController(Protocol):
    """Every method may block for a moment and may raise `DriveError`."""

    def set_speeds(self, left_mps: float, right_mps: float) -> None: ...

    def read_wheels(self) -> WheelReading: ...

    def read_volts(self) -> float: ...

    def close(self) -> None:
        """Stop the motors and let go of the device. Never raises."""
