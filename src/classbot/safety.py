"""The safety module: every movement passes through here on its way to the motors. SPEC 5.2.

These rules protect children standing next to a meter-tall robot. Do not weaken them.

`SafetyRules` holds the rules and takes the time as an argument, so each one can be tested on
its own. `Safety` connects them to the bus and the range sensors.

Ordinary speed changes are ramped (S2). An emergency stop, a lost heartbeat, a blocked path, a
lost sensor and an empty battery stop the wheels at once, because the stop has to happen within
200 ms (SPEC section 6). At 0.3 m/s that is far too gentle to tip the robot.
"""

from __future__ import annotations

import asyncio
import logging
import math
import re

from classbot.bus import Bus
from classbot.config import Config, RobotConfig, SafetyConfig
from classbot.events import (
    BatteryLevel,
    BatteryState,
    EStop,
    KeyPressed,
    MotionCommand,
    MotionIntent,
    ObstacleState,
    Transcript,
)
from classbot.ranging import RangeSensor

__all__ = ["Safety", "SafetyRules"]

log = logging.getLogger(__name__)

TELEOP = "teleop"
WANDER = "wander"


def _limit(value: float, most: float) -> float:
    return max(-most, min(most, value)) if math.isfinite(value) else 0.0


def _toward(now: float, target: float, step: float) -> float:
    return now + max(-step, min(step, target - now))


class SafetyRules:
    def __init__(self, config: SafetyConfig, robot: RobotConfig, range_stale_s: float) -> None:
        self._config = config
        self._heartbeat_s = config.heartbeat_timeout_ms / 1000
        self._stale_s = range_stale_s
        # The turn rate at which each wheel speeds up as fast as S2 allows.
        self._max_turn_accel = config.max_accel_mps2 / (robot.track_width_m / 2)
        self._intents: dict[bool, tuple[MotionIntent, float]] = {}  # by "is it teleop"
        self._ranges: dict[str, float] = {}
        self._ranges_at = -math.inf
        self._battery: BatteryLevel = "ok"
        self._last_step: float | None = None
        self.stopped = False
        self.linear = 0.0
        self.angular = 0.0

    def on_intent(self, intent: MotionIntent, now: float) -> None:
        self._intents[intent.source == TELEOP] = (intent, now)

    def on_ranges(self, readings: dict[str, float | None], now: float) -> None:
        """Keep the readings that make sense. A sensor that reads None or nonsense is broken."""
        self._ranges = {
            name: value
            for name, value in readings.items()
            if value is not None and not math.isnan(value) and value >= 0
        }
        self._ranges_at = now

    def on_battery(self, level: BatteryLevel) -> None:
        if self._battery != "critical":  # an empty battery stays empty until a restart
            self._battery = level

    def emergency_stop(self) -> None:
        self.stopped = True
        self._intents.clear()

    def clear(self) -> None:
        self.stopped = False
        self._intents.clear()  # nothing asked for before the stop may move it afterwards

    def ranges(self, now: float) -> dict[str, float]:
        """Working sensors and what they read. Empty once the readings are old."""
        return self._ranges if now - self._ranges_at <= self._stale_s else {}

    def blocked(self, now: float) -> bool:
        return any(m < self._config.obstacle_stop_m for m in self.ranges(now).values())

    def step(self, now: float) -> tuple[float, float]:
        """The speed the robot may have right now: forward m/s and turn rad/s."""
        dt = 0.0 if self._last_step is None else max(0.0, now - self._last_step)
        self._last_step = now
        intent = self._current(now)
        if self.stopped or self._battery == "critical" or intent is None:
            self.linear = self.angular = 0.0  # S3, S6, S7
            return 0.0, 0.0
        linear = _limit(intent.linear_mps, self._config.max_linear_mps)  # S1
        angular = _limit(intent.angular_rps, self._config.max_angular_rps)
        dt = min(dt, self._heartbeat_s)  # a stalled program must not cause a jump in speed
        self.linear = _toward(self.linear, linear, self._config.max_accel_mps2 * dt)  # S2
        self.angular = _toward(self.angular, angular, self._max_turn_accel * dt)
        if self.blocked(now):  # S4. Turning in place and reversing stay allowed
            self.linear = min(0.0, self.linear)
        return self.linear, self.angular

    def _current(self, now: float) -> MotionIntent | None:
        """The request to follow: a person driving first, then the robot's own idea."""
        for teleop in (True, False):
            intent, at = self._intents.get(teleop, (None, -math.inf))
            if intent is None or now - at > self._heartbeat_s:  # S3
                continue
            if not teleop and not self.ranges(now):  # S5
                continue
            if intent.source == WANDER and self._battery != "ok":  # S7
                continue
            return intent
        return None


class Safety:
    def __init__(self, bus: Bus, config: Config, sensor: RangeSensor) -> None:
        self._bus = bus
        self._config = config
        self._sensor = sensor
        self.rules = SafetyRules(config.safety, config.robot, config.range.stale_ms / 1000)
        self._stop_word = re.compile(rf"\b{re.escape(config.safety.stop_word)}\b", re.IGNORECASE)
        self._sensor_failed = False
        bus.subscribe(MotionIntent, self._on_intent)
        bus.subscribe(BatteryState, self._on_battery)
        bus.subscribe((EStop, KeyPressed, Transcript), self._on_stop)

    async def run(self) -> None:
        """Apply the rules many times a second until cancelled."""
        sensing = asyncio.create_task(self._sense(), name="ranges")
        loop = asyncio.get_running_loop()
        try:
            while True:
                if sensing.done():
                    sensing.result()  # raises, which stops the app and the motors
                self._bus.publish(MotionCommand(*self.rules.step(loop.time())))
                await asyncio.sleep(self._config.safety.tick_ms / 1000)
        finally:
            sensing.cancel()
            self._bus.publish(MotionCommand(0.0, 0.0))

    def close(self) -> None:
        self._sensor.close()

    async def _sense(self) -> None:
        loop = asyncio.get_running_loop()
        period = self._config.range.period_ms / 1000
        while True:
            started = loop.time()
            readings = await asyncio.to_thread(self._read)
            self.rules.on_ranges(readings, started)
            now = loop.time()
            self._bus.publish(ObstacleState(dict(self.rules.ranges(now)), self.rules.blocked(now)))
            await asyncio.sleep(max(0.0, period - (loop.time() - started)))

    def _read(self) -> dict[str, float | None]:
        """Runs in a worker thread. A sensor that fails reports nothing, which blocks S5."""
        try:
            readings = self._sensor.read()
        except Exception:
            if not self._sensor_failed:
                log.exception("the range sensors stopped working")
            self._sensor_failed = True
            return {}
        self._sensor_failed = False
        return readings

    async def _on_intent(self, event: MotionIntent) -> None:
        self.rules.on_intent(event, asyncio.get_running_loop().time())

    async def _on_battery(self, event: BatteryState) -> None:
        self.rules.on_battery(event.level)

    async def _on_stop(self, event: EStop | KeyPressed | Transcript) -> None:
        """S6. Stopping is easy to do. Moving again takes a person pressing a key."""
        safety = self._config.safety
        if isinstance(event, EStop):
            if event.latched:
                self.rules.emergency_stop()
            else:
                self.rules.clear()
        elif isinstance(event, Transcript):
            if self._stop_word.search(event.text):
                self._stop("someone said stop")
        elif event.key == safety.stop_key:
            self._stop("stop key")
        elif event.key == safety.clear_key and self.rules.stopped:
            self._bus.publish(EStop("cleared by a person", latched=False))

    def _stop(self, reason: str) -> None:
        self.rules.emergency_stop()  # at once, before the event goes round
        log.warning("emergency stop: %s", reason)
        self._bus.publish(EStop(reason, latched=True))
