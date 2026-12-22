"""The lidars: spinning distance sensors that see the outline of the room. SPEC 4.2.

There are two. The lower one, on the base, sees legs, feet and walls. The upper one, on the
chest, sees tabletops. Each is read in its own worker thread and publishes a `LidarScan` per
turn. They help the robot plan where to roam. They do not replace the range sensors, which are
what `safety` stops for.
"""

from __future__ import annotations

import asyncio
import logging
import math
import threading

from classbot.bus import Bus
from classbot.config import LidarConfig
from classbot.events import LidarScan
from classbot.lidar.interface import LidarDevice, LidarError, Mount
from classbot.lidar.sim import RoomLidar
from classbot.sim_world import SimWorld

__all__ = ["Lidar", "LidarDevice", "LidarError", "Mount", "mounts", "open_lidar"]

log = logging.getLogger(__name__)


def mounts(config: LidarConfig) -> dict[str, Mount]:
    """Where each lidar sits, by name."""
    return {
        "lower": Mount(
            config.lower_port,
            config.lower_ahead_m,
            math.radians(config.lower_turned_deg),
            math.radians(config.lower_view_deg) / 2,
            high=False,
        ),
        "upper": Mount(
            config.upper_port,
            config.upper_ahead_m,
            math.radians(config.upper_turned_deg),
            math.radians(config.upper_view_deg) / 2,
            high=True,
        ),
    }


def open_lidar(config: LidarConfig, mount: Mount, world: SimWorld | None) -> LidarDevice:
    if config.driver == "sim":
        if world is None:
            raise LidarError("the simulated lidar needs the simulated room")
        return RoomLidar(world, mount)
    from classbot.lidar.rplidar import RpLidar

    return RpLidar(mount.port, config.baud, config.scan_timeout_s)


class Lidar:
    def __init__(self, bus: Bus, config: LidarConfig, world: SimWorld | None = None) -> None:
        self._bus = bus
        self._config = config
        self._world = world
        self._open = open_lidar  # a test can put a fake here
        self._devices: dict[str, LidarDevice] = {}
        self._locks = {name: threading.Lock() for name in mounts(config)}
        self._closed = False

    async def run(self) -> None:
        if self._config.driver == "none":
            return await asyncio.Event().wait()
        await asyncio.gather(*(self._follow(n, m) for n, m in mounts(self._config).items()))

    def close(self) -> None:
        """Waits for a read that is under way, so call it from a worker thread."""
        self._closed = True
        for name in self._locks:
            self._drop(name)

    async def _follow(self, name: str, mount: Mount) -> None:
        loop = asyncio.get_running_loop()
        failed = False
        while True:
            try:
                turn = await asyncio.to_thread(self._read, name, mount)
            except LidarError as exc:
                if not failed:
                    log.warning("no %s lidar, trying again now and then: %s", name, exc)
                failed = True
                await asyncio.to_thread(self._drop, name)
                await asyncio.sleep(self._config.retry_s)
                continue
            if failed:
                log.info("the %s lidar is back", name)
            failed = False
            # A turn takes a tenth of a second or so. Its middle is the fairest single time.
            taken = loop.time() - self._config.turn_s / 2
            seen = []
            for bearing, distance in turn:
                bearing = math.remainder(bearing + mount.turned, math.tau)
                if abs(bearing) <= mount.view and self._config.min_m <= distance:
                    seen.append((bearing, distance))
            seen.sort()
            self._bus.publish(LidarScan(name, taken, mount.ahead_m, tuple(seen)))

    def _read(self, name: str, mount: Mount) -> list[tuple[float, float]]:
        with self._locks[name]:
            if self._closed:
                raise LidarError("closed")
            if name not in self._devices:
                self._devices[name] = self._open(self._config, mount, self._world)
            return self._devices[name].read_turn()

    def _drop(self, name: str) -> None:
        with self._locks[name]:
            device = self._devices.pop(name, None)
            if device is not None:
                device.close()
