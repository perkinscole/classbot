"""Simulated motors that push the robot around a `SimWorld`. SPEC section 4.2."""

from __future__ import annotations

import math
import time
from collections.abc import Callable

from classbot.config import RobotConfig, SimConfig
from classbot.drive.interface import WheelReading
from classbot.drive.kinematics import body_speeds
from classbot.sim_world import SimWorld

_STEP_S = 0.01


class SimMotors:
    def __init__(
        self,
        world: SimWorld,
        sim: SimConfig,
        robot: RobotConfig,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._world = world
        self._sim = sim
        self._track = robot.track_width_m
        self._clock = clock
        self._last = clock()
        self._target = [0.0, 0.0]
        self._speed = [0.0, 0.0]
        self._rolled = [0.0, 0.0]

    def set_speeds(self, left_mps: float, right_mps: float) -> None:
        self._catch_up()
        self._target = [left_mps, right_mps]

    def read_wheels(self) -> WheelReading:
        self._catch_up()
        return WheelReading(*self._rolled, *self._speed)

    def read_volts(self) -> float:
        return self._sim.battery_v

    def close(self) -> None:
        self.set_speeds(0.0, 0.0)

    def _catch_up(self) -> None:
        """Move the world on to the present."""
        now = self._clock()
        left = now - self._last
        self._last = now
        while left > 1e-9:
            dt = min(left, _STEP_S)
            left -= dt
            follow = 1.0 - math.exp(-dt / self._sim.motor_lag_s)
            for i in (0, 1):
                self._speed[i] += follow * (self._target[i] - self._speed[i])
                if abs(self._speed[i]) < 1e-4 and self._target[i] == 0:
                    self._speed[i] = 0.0
                self._rolled[i] += self._speed[i] * dt
            self._world.advance(dt, *body_speeds(*self._speed, self._track))
