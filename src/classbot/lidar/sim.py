"""A pretend lidar in the simulated room."""

from __future__ import annotations

import time

from classbot.lidar.interface import Mount
from classbot.sim_world import SimWorld


class RoomLidar:
    def __init__(self, world: SimWorld, mount: Mount) -> None:
        self._world = world
        self._mount = mount

    def read_turn(self) -> list[tuple[float, float]]:
        time.sleep(self._world.scan_s)
        m = self._mount
        return [(b - m.turned, d) for b, d in self._world.scan(m.ahead_m, m.high, m.view)]

    def close(self) -> None:
        pass
