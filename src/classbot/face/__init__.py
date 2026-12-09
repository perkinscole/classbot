"""The face module: listens for events on the bus and keeps the screen animated. SPEC 5.7."""

from __future__ import annotations

import asyncio
import random

from classbot.bus import Bus
from classbot.config import FaceConfig
from classbot.events import BatteryState, Expression, ShutdownRequested, StateChanged, Transcript
from classbot.face.expressions import EXPRESSIONS, FaceAnimator
from classbot.face.renderer import QUIT, Display, PygameDisplay

__all__ = ["Face"]

# Number keys preview each expression, for demos and checking the screen.
_PREVIEW_KEYS = {str(i + 1): name for i, name in enumerate(EXPRESSIONS)}


class Face:
    def __init__(
        self,
        bus: Bus,
        config: FaceConfig,
        display: Display | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self._bus = bus
        self._config = config
        self._display = display if display is not None else PygameDisplay(config)
        self.animator = FaceAnimator(config, rng)
        self.status_visible = False
        self._volts: float | None = None
        self._state: str | None = None
        self._transcript: str | None = None
        bus.subscribe(Expression, self._on_expression)
        bus.subscribe(BatteryState, self._on_battery)
        bus.subscribe(StateChanged, self._on_state)
        bus.subscribe(Transcript, self._on_transcript)

    async def run(self) -> None:
        """Draw frames until cancelled."""
        loop = asyncio.get_running_loop()
        period = 1.0 / self._config.fps
        last = loop.time()
        while True:
            now = loop.time()
            self.step(now - last)
            last = now
            await asyncio.sleep(max(0.0, period - (loop.time() - now)))

    def step(self, dt: float) -> None:
        """Handle input, advance the animation by `dt` seconds and draw one frame."""
        for key in self._display.poll():
            self._on_input(key)
        self.animator.update(dt)
        self._display.draw(self.animator.frame(), self.status_text())

    def close(self) -> None:
        self._display.close()

    def status_text(self) -> str | None:
        """Battery volts, state and last transcript (F6), or None while the strip is hidden."""
        if not self.status_visible:
            return None
        volts = "--.- V" if self._volts is None else f"{self._volts:.1f} V"
        return f"{volts}  |  {self._state or '--'}  |  {self._transcript or ''}"

    def _on_input(self, key: str) -> None:
        if key == QUIT or key == self._config.quit_key:
            self._bus.publish(ShutdownRequested("face window closed"))
        elif key == self._config.status_key:
            self.status_visible = not self.status_visible
        elif key in _PREVIEW_KEYS:
            self.animator.set_expression(_PREVIEW_KEYS[key])

    async def _on_expression(self, event: Expression) -> None:
        self.animator.set_expression(event.name)

    async def _on_battery(self, event: BatteryState) -> None:
        self._volts = event.volts

    async def _on_state(self, event: StateChanged) -> None:
        self._state = event.to_state

    async def _on_transcript(self, event: Transcript) -> None:
        # Held in memory for the status strip only. Never written anywhere (P7).
        self._transcript = event.text
