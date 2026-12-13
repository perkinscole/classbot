"""Face parameters, the target set for each expression, and the animation between them.

Pure logic with no drawing, so it can be tested without a screen. SPEC F2 to F4.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, fields, replace

from classbot.config import FaceConfig


@dataclass(frozen=True)
class FaceParams:
    """Everything the renderer needs to draw one frame."""

    eye_open: float = 0.9
    """0 is shut, 1 is wide open."""
    eye_scale: float = 1.0
    pupil_scale: float = 1.0
    brow_raise: float = 0.0
    """-1 is lowered, 1 is raised."""
    brow_skew: float = 0.0
    """One brow up and the other down, for a puzzled look."""
    mouth_curve: float = 0.0
    """-1 is a frown, 1 is a smile."""
    mouth_open: float = 0.0
    mouth_width: float = 1.0
    gaze_x: float = 0.0
    """-1 is far left, 1 is far right, as seen on the screen."""
    gaze_y: float = 0.0
    """-1 is up, 1 is down."""
    lower_lid: float = 0.0
    """How far the lower lid pushes up, 0 to 1. Makes the eyes smile."""
    cheek: float = 0.0
    """Blush on the cheeks, 0 to 1."""
    sparkle: float = 1.0
    """Size of the highlights in the eyes."""
    tilt: float = 0.0
    """Head tilt, -1 to 1. Positive leans to the right of the screen."""
    stretch: float = 0.0
    """Squash (negative) and stretch (positive) of the eyes. Set by the animator while moving."""
    bob: float = 0.0
    """The whole face a little up (negative) or down. Set by the animator: breathing."""


EXPRESSIONS: dict[str, FaceParams] = {
    "idle": FaceParams(mouth_curve=0.3, cheek=0.3),
    "listening": FaceParams(
        eye_open=1.0,
        eye_scale=1.08,
        pupil_scale=1.2,
        brow_raise=0.4,
        mouth_curve=0.2,
        sparkle=1.3,
        tilt=0.35,
    ),
    "thinking": FaceParams(
        eye_open=0.75,
        brow_raise=0.2,
        brow_skew=0.5,
        mouth_width=0.7,
        gaze_x=-0.6,
        gaze_y=-0.7,
        lower_lid=0.1,
        tilt=-0.4,
    ),
    "talking": FaceParams(mouth_curve=0.25, mouth_open=0.15, cheek=0.25),
    "happy": FaceParams(
        eye_open=0.9,
        pupil_scale=1.1,
        brow_raise=0.45,
        mouth_curve=1.0,
        mouth_open=0.35,
        lower_lid=0.55,
        cheek=1.0,
        sparkle=1.4,
    ),
    "confused": FaceParams(
        eye_open=0.85,
        pupil_scale=0.9,
        brow_skew=1.0,
        mouth_curve=-0.3,
        mouth_width=0.6,
        tilt=0.8,
    ),
    "sleepy": FaceParams(
        eye_open=0.3, brow_raise=-0.5, mouth_width=0.8, gaze_y=0.4, sparkle=0.6, tilt=-0.2
    ),
    "alarmed": FaceParams(
        eye_open=1.0,
        eye_scale=1.2,
        pupil_scale=0.55,
        brow_raise=1.0,
        mouth_curve=-0.2,
        mouth_open=0.7,
        mouth_width=0.55,
    ),
}

# Set by the animator every frame, not by an expression.
_DERIVED = ("stretch", "bob")


def blend(current: FaceParams, target: FaceParams, amount: float) -> FaceParams:
    """Move every parameter `amount` (0 to 1) of the way from `current` to `target`."""
    values = {}
    for f in fields(FaceParams):
        a, b = getattr(current, f.name), getattr(target, f.name)
        values[f.name] = a + (b - a) * amount
    return FaceParams(**values)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def spring(
    x: float, v: float, target: float, rate: float, damping: float, dt: float
) -> tuple[float, float]:
    """Move a value and its speed `dt` seconds along a damped spring toward `target`.

    This is the exact solution, so the result does not depend on the frame rate. With
    `damping` below 1 the value overshoots a little and settles, which reads as weight.
    """
    a = x - target
    if damping >= 1.0:
        e = math.exp(-rate * dt)
        b = v + rate * a
        return target + (a + b * dt) * e, (b - rate * (a + b * dt)) * e
    k = damping * rate
    wd = rate * math.sqrt(1.0 - damping * damping)
    b = (v + k * a) / wd
    e = math.exp(-k * dt)
    c, s = math.cos(wd * dt), math.sin(wd * dt)
    return target + e * (a * c + b * s), e * ((b * wd - k * a) * c - (a * wd + k * b) * s)


class FaceAnimator:
    """Springs toward the current expression and adds blinks, glances, gaze, mouth movement,
    breathing, and squash and stretch."""

    def __init__(self, config: FaceConfig, rng: random.Random | None = None) -> None:
        self._config = config
        self._rng = rng or random.Random()
        self.expression = "idle"
        self._current = EXPRESSIONS["idle"]
        self._speed = dict.fromkeys((f.name for f in fields(FaceParams)), 0.0)
        self._time = 0.0
        self._blink_in = self._next_blink()
        self._blink_elapsed: float | None = None
        self._glance_in = self._next_glance()
        self._glance_target = (0.0, 0.0)
        self._glance = (0.0, 0.0)
        self._mouth_target = 0.0
        self._mouth = 0.0
        self._look_at: tuple[float, float] | None = None

    def set_expression(self, name: str) -> None:
        if name not in EXPRESSIONS:
            raise ValueError(f"unknown expression: {name!r}")
        self.expression = name

    def set_mouth_level(self, level: float) -> None:
        """Loudness of the speech being played, 0 to 1. Opens the mouth further (F3)."""
        self._mouth_target = _clamp(level, 0.0, 1.0)

    def look_at(self, gaze: tuple[float, float] | None) -> None:
        """Turn the eyes toward a point (gaze x and y, -1 to 1), or None to stop (F5)."""
        if gaze is None:
            self._look_at = None
        else:
            self._look_at = (_clamp(gaze[0], -1.0, 1.0), _clamp(gaze[1], -1.0, 1.0))

    def update(self, dt: float) -> None:
        """Advance the animation by `dt` seconds."""
        if dt <= 0:
            return
        config = self._config
        self._time += dt
        amount = 1.0 - math.exp(-config.ease_rate_per_s * dt)
        target = EXPRESSIONS[self.expression]
        values = {}
        for f in fields(FaceParams):
            if f.name in _DERIVED:
                continue
            values[f.name], self._speed[f.name] = spring(
                getattr(self._current, f.name),
                self._speed[f.name],
                getattr(target, f.name),
                config.ease_rate_per_s,
                config.ease_damping,
                dt,
            )
        self._current = FaceParams(**values)
        self._mouth += (self._mouth_target - self._mouth) * amount
        self._update_blink(dt)
        self._update_glance(dt, amount)

    def frame(self) -> FaceParams:
        """The parameters to draw right now."""
        current = self._current
        config = self._config
        # Eyes stretch tall while they pop open or grow, and squash flat in a blink.
        moving = self._speed["eye_open"] + 2.0 * self._speed["eye_scale"]
        stretch = config.stretch_gain * (moving - self.blink_closure)
        breath = math.sin(2.0 * math.pi * self._time / config.breath_period_s)
        return replace(
            current,
            stretch=_clamp(stretch, -0.2, 0.2),
            bob=config.breath_amount * breath,
            eye_open=current.eye_open * (1.0 - self.blink_closure),
            mouth_open=_clamp(current.mouth_open + self._mouth, 0.0, 1.0),
            gaze_x=_clamp(current.gaze_x + self._glance[0], -1.0, 1.0),
            gaze_y=_clamp(current.gaze_y + self._glance[1], -1.0, 1.0),
        )

    @property
    def blink_closure(self) -> float:
        """0 when not blinking, rising to 1 at the middle of a blink."""
        if self._blink_elapsed is None:
            return 0.0
        return 1.0 - abs(2.0 * self._blink_elapsed / self._config.blink_duration_s - 1.0)

    def _update_blink(self, dt: float) -> None:
        if self._blink_elapsed is None:
            self._blink_in -= dt
            if self._blink_in <= 0:
                self._blink_elapsed = 0.0
            return
        self._blink_elapsed += dt
        if self._blink_elapsed >= self._config.blink_duration_s:
            self._blink_elapsed = None
            self._blink_in = self._next_blink()

    def _update_glance(self, dt: float, amount: float) -> None:
        if self._look_at is not None:
            self._glance_target = self._look_at
        elif self.expression == "idle":
            self._glance_in -= dt
            if self._glance_in <= 0:
                reach = self._config.glance_range
                self._glance_target = (
                    self._rng.uniform(-reach, reach),
                    self._rng.uniform(-reach, reach),
                )
                self._glance_in = self._next_glance()
        else:
            self._glance_target = (0.0, 0.0)
        gx, gy = self._glance
        tx, ty = self._glance_target
        self._glance = (gx + (tx - gx) * amount, gy + (ty - gy) * amount)

    def _next_blink(self) -> float:
        return self._rng.uniform(self._config.blink_min_s, self._config.blink_max_s)

    def _next_glance(self) -> float:
        return self._rng.uniform(self._config.glance_min_s, self._config.glance_max_s)
