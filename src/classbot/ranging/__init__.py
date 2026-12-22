"""Range sensors: how far away the nearest thing is. Read only by `safety`. SPEC 4.2, S4, S5.

Sensor names start with "left" or "right", which tells the rest of the app which side of the
robot's middle they look out from.
"""

from __future__ import annotations

from typing import Protocol

from classbot.config import RangeConfig
from classbot.sim_world import SimWorld

__all__ = ["RangeSensor", "ScriptedRange", "open_range_sensor"]


class RangeSensor(Protocol):
    def read(self) -> dict[str, float | None]:
        """Meters by sensor name. Infinity: working, nothing near. None: not working."""

    def close(self) -> None: ...


class NoRange:
    """No sensors fitted, so the robot may never move by itself (S5)."""

    def read(self) -> dict[str, float | None]:
        return {}

    def close(self) -> None:
        pass


class ScriptedRange:
    """Plays back a list of readings and then repeats the last one."""

    def __init__(self, *readings: dict[str, float | None]) -> None:
        self._readings = list(readings) or [{}]

    def read(self) -> dict[str, float | None]:
        return self._readings.pop(0) if len(self._readings) > 1 else self._readings[0]

    def close(self) -> None:
        pass


class RoomRange:
    """Looks around the simulated room."""

    def __init__(self, world: SimWorld) -> None:
        self._world = world

    def read(self) -> dict[str, float | None]:
        return dict(self._world.ranges())

    def close(self) -> None:
        pass


def open_range_sensor(config: RangeConfig, world: SimWorld | None) -> RangeSensor:
    if config.driver == "sim" and world is not None:
        return RoomRange(world)
    return NoRange()
