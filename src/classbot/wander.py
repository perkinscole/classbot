"""Deciding where to roam: drive, slow down near things, turn toward the open side. SPEC 4.4.

It drives in straight lines and turns only on the spot. The sensors look forward, so on a curve
the robot's side or rear corner can swing into something they never saw. In the simulator curves
hit desks and people, and straight lines did not.

This only suggests a speed. `behavior` publishes it as a `MotionIntent` and `safety` has the
last word.
"""

from __future__ import annotations

import math
import random

from classbot.config import BehaviorConfig


class Wander:
    def __init__(self, config: BehaviorConfig, rng: random.Random | None = None) -> None:
        self._config = config
        self._rng = rng or random.Random()
        self.reset()

    def reset(self) -> None:
        self._turn = 0  # +1 turning left, -1 turning right, 0 driving
        self._turn_until = -math.inf

    def step(self, nearest: dict[str, float], now: float) -> tuple[float, float]:
        """Forward m/s and turn rad/s, given what each working range sensor reads."""
        c = self._config
        if not nearest:
            return 0.0, 0.0
        ahead = min(nearest.values())
        if self._turn:
            if ahead < c.wander_clear_m or now < self._turn_until:
                return 0.0, self._turn * c.wander_turn_rps
            self._turn = 0
        if ahead < c.wander_turn_m:
            self._turn = self._open_side(nearest)
            self._turn_until = now + self._rng.uniform(c.wander_turn_min_s, c.wander_turn_max_s)
            return 0.0, self._turn * c.wander_turn_rps
        room = (ahead - c.wander_turn_m) / (c.wander_slow_m - c.wander_turn_m)
        return c.wander_speed_mps * max(0.3, min(1.0, room)), 0.0

    def _open_side(self, nearest: dict[str, float]) -> int:
        def room(side: str) -> float:
            return min((m for name, m in nearest.items() if name.startswith(side)), default=0.0)

        left, right = room("left"), room("right")
        if left == right:
            return self._rng.choice((-1, 1))
        return 1 if left > right else -1
