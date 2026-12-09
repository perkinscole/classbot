"""What starts the robot listening.

Only push to talk exists so far: a key pressed in the face window. Whether the robot gets
a wake word or a chest button instead is still open (SPEC section 12 item 2). Whatever is
chosen only has to publish `WakeHeard`.
"""

from __future__ import annotations

import asyncio

from classbot.bus import Bus
from classbot.config import HearingConfig
from classbot.events import KeyPressed, WakeHeard


class KeyWake:
    def __init__(self, bus: Bus, config: HearingConfig) -> None:
        self._bus = bus
        self._key = config.talk_key
        bus.subscribe(KeyPressed, self._on_key)

    async def _on_key(self, event: KeyPressed) -> None:
        if event.key == self._key:
            self._bus.publish(WakeHeard(asyncio.get_running_loop().time()))
