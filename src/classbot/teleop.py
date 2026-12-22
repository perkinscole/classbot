"""Driving by keyboard or gamepad, for testing and demos. SPEC 4.1, S6.

The robot moves only while a key or stick is held. It only asks for movement: `safety` still
limits the speed and stops for obstacles.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Protocol

from classbot.bus import Bus
from classbot.config import TeleopConfig
from classbot.events import EStop, MotionIntent, ShutdownRequested


@dataclass(frozen=True)
class Controls:
    forward: float = 0.0
    """-1 to 1, forward positive."""
    turn: float = 0.0
    """-1 to 1, left positive."""
    stop: bool = False
    clear: bool = False
    quit: bool = False


class ControlPanel(Protocol):
    def read(self) -> Controls: ...

    def close(self) -> None: ...


class Teleop:
    def __init__(self, bus: Bus, config: TeleopConfig, panel: ControlPanel) -> None:
        self._bus = bus
        self._config = config
        self._panel = panel
        self._held_at = float("-inf")

    async def run(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            self.step(self._panel.read(), loop.time())
            await asyncio.sleep(self._config.period_ms / 1000)

    def step(self, controls: Controls, now: float) -> None:
        if controls.quit:
            self._bus.publish(ShutdownRequested("teleop window closed"))
        if controls.stop:
            self._bus.publish(EStop("teleop", latched=True))
            return
        if controls.clear:
            self._bus.publish(EStop("cleared by a person", latched=False))
        if controls.forward or controls.turn:
            self._held_at = now
        # After the controls are let go, keep asking for zero so the robot slows down gently.
        # Then go quiet, which hands control back to the robot.
        if now - self._held_at <= self._config.release_s:
            self._bus.publish(
                MotionIntent(
                    controls.forward * self._config.linear_mps,
                    controls.turn * self._config.angular_rps,
                    "teleop",
                )
            )

    def close(self) -> None:
        self._panel.close()
