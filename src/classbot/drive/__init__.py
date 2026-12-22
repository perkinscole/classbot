"""The drive module: turns `MotionCommand` into wheel speeds and reports back. SPEC 5.1.

It obeys only `MotionCommand`, which only `safety` publishes (D1).
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Callable

from classbot.bus import Bus
from classbot.config import Config, SafetyConfig
from classbot.drive.interface import DriveError, MotorController, WheelReading
from classbot.drive.kinematics import Pose, wheel_speeds
from classbot.events import BatteryLevel, BatteryState, EStop, MotionCommand, Odometry
from classbot.sim_world import SimWorld

__all__ = ["Drive", "battery_level", "open_motors"]

log = logging.getLogger(__name__)


def open_motors(config: Config, world: SimWorld | None) -> MotorController:
    """Open the controller named by `[drive] driver`."""
    if config.drive.driver == "roboclaw":
        from classbot.drive.roboclaw import RoboClawMotors

        return RoboClawMotors(config.drive, config.robot, config.safety)
    from classbot.drive.sim import SimMotors

    if world is None:
        raise DriveError("the sim driver needs a simulated room")
    return SimMotors(world, config.sim, config.robot)


def battery_level(volts: float, before: BatteryLevel, config: SafetyConfig) -> BatteryLevel:
    """S7. The voltage sags while driving, so a level only improves by a clear margin."""
    order: list[BatteryLevel] = ["critical", "low", "ok"]

    def level(v: float) -> BatteryLevel:
        if v <= config.battery_critical_v:
            return "critical"
        return "low" if v <= config.battery_low_v else "ok"

    now = level(volts)
    if order.index(now) > order.index(before):
        now = max(before, level(volts - config.battery_hysteresis_v), key=order.index)
    return now


class Drive:
    def __init__(
        self,
        bus: Bus,
        config: Config,
        world: SimWorld | None = None,
        motors_factory: Callable[[], MotorController] | None = None,
    ) -> None:
        self._bus = bus
        self._config = config
        self._open = motors_factory or (lambda: open_motors(config, world))
        self._motors: MotorController | None = None
        self._lock = threading.Lock()  # held while a worker thread is using the controller
        self._command = MotionCommand(0.0, 0.0)
        self._command_at = float("-inf")
        self._pose = Pose()
        self._level: BatteryLevel = "ok"
        bus.subscribe(MotionCommand, self._on_command)

    async def run(self) -> None:
        """Talk to the motor controller until cancelled. A lost one is retried (D5)."""
        loop = asyncio.get_running_loop()
        period = 1.0 / self._config.drive.odometry_hz
        warned = False
        try:
            while True:
                try:
                    self._motors = await asyncio.to_thread(self._open)
                    if warned:
                        log.info("motor controller is working")
                    warned = False
                    await self._drive(loop, period)
                except DriveError as exc:
                    if not warned:
                        log.warning("%s Trying again every %g s.", exc, self._config.drive.retry_s)
                        self._bus.publish(EStop("motor controller lost", latched=True))
                        warned = True
                self.close()
                await asyncio.sleep(self._config.drive.retry_s)
        finally:
            self.close()

    def close(self) -> None:
        with self._lock:
            if self._motors is not None:
                self._motors.close()
                self._motors = None

    async def _drive(self, loop: asyncio.AbstractEventLoop, period: float) -> None:
        last: WheelReading | None = None
        next_volts = loop.time()
        while True:
            started = loop.time()
            speeds = wheel_speeds(*self._wanted(started), self._config.robot.track_width_m)
            want_volts = started >= next_volts
            wheels, volts = await asyncio.to_thread(self._exchange, speeds, want_volts)
            if last is not None:
                self._pose.move(
                    wheels.left_m - last.left_m,
                    wheels.right_m - last.right_m,
                    self._config.robot.track_width_m,
                )
            last = wheels
            pose = self._pose
            self._bus.publish(
                Odometry(pose.x, pose.y, pose.heading, wheels.left_mps, wheels.right_mps)
            )
            if volts is not None:
                next_volts = started + 1.0 / self._config.drive.battery_hz
                self._level = battery_level(volts, self._level, self._config.safety)
                self._bus.publish(BatteryState(volts, self._level))
            await asyncio.sleep(max(0.0, period - (loop.time() - started)))

    def _wanted(self, now: float) -> tuple[float, float]:
        """The latest command, or a standstill if `safety` has gone quiet (S3)."""
        if now - self._command_at > self._config.safety.heartbeat_timeout_ms / 1000:
            return 0.0, 0.0
        return self._command.linear_mps, self._command.angular_rps

    def _exchange(
        self, speeds: tuple[float, float], want_volts: bool
    ) -> tuple[WheelReading, float | None]:
        """Runs in a worker thread, because the serial port can be slow."""
        with self._lock:
            if self._motors is None:
                raise DriveError("the motor controller was closed.")
            self._motors.set_speeds(*speeds)
            return self._motors.read_wheels(), self._motors.read_volts() if want_volts else None

    async def _on_command(self, event: MotionCommand) -> None:
        self._command = event
        self._command_at = asyncio.get_running_loop().time()
