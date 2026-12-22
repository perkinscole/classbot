"""Roaming in smooth curves, using what the lidars have seen. SPEC 4.4.

`Surroundings` remembers where things are around the robot, because a curve swings the robot's
sides and rear past things that are no longer in view. `CurveWander` tries a fan of curves
against that memory, follows the best one, and turns on the spot only when no curve is open and
the corners have room to swing.

Like `wander`, this only suggests a speed. `safety` has the last word, and stops for the range
sensors no matter what is decided here. Without a working lidar the robot falls back to
`wander`: straight lines and turns on the spot.
"""

from __future__ import annotations

import math
import random
from bisect import bisect_left
from collections import deque

import numpy as np

from classbot.config import BehaviorConfig, RobotConfig
from classbot.events import LidarScan, Odometry

_CELL_M = 0.05  # one remembered point per square this size
_BEAM_RAD = 0.03  # a beam this close to a point's direction would have hit it
_THICK_M = 0.12  # and it must have gone this much further to show the point is gone
_LOOK_M = 2.2  # how far away a point can still matter to a curve
_CURVES = np.array([0, 0.35, -0.35, 0.7, -0.7, 1.1, -1.1, 1.7, -1.7, 2.6, -2.6])  # 1/radius, 1/m
_STEP_M, _STEPS = 0.08, 18  # how far ahead each curve is tried
_SWING = np.radians(
    np.arange(10, 181, 10, dtype=np.float32)
)  # how far round a turn on the spot is tried
_CLOSER_M = 0.005


class Surroundings:
    """Points seen by the lidars, in the frame that odometry counts in."""

    def __init__(self, keep_s: float, reach_m: float) -> None:
        self._keep_s = keep_s
        self._reach_m = reach_m
        self._poses: deque[tuple[float, float, float, float]] = deque(maxlen=40)
        self._points = np.zeros((0, 2))
        self._seen = np.zeros(0)
        self._from = np.zeros(0, int)  # which lidar saw it
        self._names: list[str] = []

    def on_pose(self, x: float, y: float, heading: float, now: float) -> None:
        self._poses.append((now, x, y, heading))

    def pose_age(self, now: float) -> float:
        return now - self._poses[-1][0] if self._poses else math.inf

    def on_scan(self, scan: LidarScan) -> None:
        if not self._poses or not scan.points:
            return
        x, y, heading = self._pose_at(scan.taken_at)
        if scan.lidar not in self._names:
            self._names.append(scan.lidar)
        source = self._names.index(scan.lidar)
        x, y = x + scan.ahead_m * math.cos(heading), y + scan.ahead_m * math.sin(heading)
        bearings, far = np.array(scan.points).T
        self._forget((x, y), heading, bearings, far, source, scan.taken_at)
        near = far < self._reach_m
        angles = heading + bearings[near]
        new = np.stack([x + far[near] * np.cos(angles), y + far[near] * np.sin(angles)], 1)
        points = np.vstack([new, self._points])
        seen = np.concatenate([np.full(len(new), scan.taken_at), self._seen])
        sources = np.concatenate([np.full(len(new), source), self._from])
        cells = np.column_stack([np.round(points / _CELL_M).astype(int), sources])
        _, keep = np.unique(cells, axis=0, return_index=True)  # the newest in each square
        self._points, self._seen, self._from = points[keep], seen[keep], sources[keep]

    def nearby(self) -> np.ndarray:
        """Points around the robot now: meters ahead and to the left."""
        if not self._poses:
            return np.zeros((0, 2))
        _, x, y, heading = self._poses[-1]
        d = self._points - (x, y)
        d = d[np.hypot(*d.T) < _LOOK_M]
        c, s = math.cos(heading), math.sin(heading)
        return np.stack([d[:, 0] * c + d[:, 1] * s, -d[:, 0] * s + d[:, 1] * c], 1)

    def _pose_at(self, when: float) -> tuple[float, float, float]:
        """Where the robot was then, between the two readings around it."""
        poses = self._poses
        i = bisect_left([p[0] for p in poses], when)
        if i == 0 or i == len(poses):
            return poses[min(i, len(poses) - 1)][1:]
        (t0, x0, y0, h0), (t1, x1, y1, h1) = poses[i - 1], poses[i]
        f = (when - t0) / (t1 - t0) if t1 > t0 else 1.0
        turn = math.remainder(h1 - h0, math.tau)
        return x0 + f * (x1 - x0), y0 + f * (y1 - y0), h0 + f * turn

    def _forget(self, at, heading, bearings, far, source, now) -> None:
        """Drop points that are old, and points that the same lidar now sees past."""
        if not len(self._points):
            return
        d = self._points - at
        away = np.hypot(*d.T)
        angle = np.angle(np.exp(1j * (np.arctan2(d[:, 1], d[:, 0]) - heading)))
        right = np.searchsorted(bearings, angle).clip(0, len(bearings) - 1)
        left = (right - 1).clip(0)
        beam = np.where(
            np.abs(bearings[left] - angle) < np.abs(bearings[right] - angle), left, right
        )
        looked = np.abs(bearings[beam] - angle) < _BEAM_RAD
        gone = (self._from == source) & looked & (far[beam] > away + _THICK_M)
        keep = ~gone & (now - self._seen < self._keep_s)
        self._points, self._seen, self._from = (
            self._points[keep],
            self._seen[keep],
            self._from[keep],
        )


class CurveWander:
    def __init__(
        self,
        config: BehaviorConfig,
        robot: RobotConfig,
        lidars: tuple[str, ...],
        stale_s: float,
        rng: random.Random | None = None,
    ) -> None:
        self._config = config
        self._robot = robot
        self._stale_s = stale_s
        self._rng = rng or random.Random()
        self._around = Surroundings(config.curve_memory_s, config.curve_memory_m)
        self._scanned = dict.fromkeys(lidars, -math.inf)
        # Where the robot is after each step of each curve.
        bend = np.where(_CURVES == 0, 1e-6, _CURVES)[:, None]
        turned = bend * (np.arange(1, _STEPS + 1) * _STEP_M)[None]
        fan = (np.sin(turned) / bend, (1 - np.cos(turned)) / bend, turned)
        self._fan = tuple(part.astype(np.float32) for part in fan)
        self.reset()

    def reset(self) -> None:
        self._bend = 0.0  # what it is following now, 1/m, positive to the left
        self._whim = 0.0  # a slowly changing taste for one side, so it does not repeat a path
        self._spin = 0  # +1 turning left on the spot, -1 right, 0 driving
        self._speeds = (0.0, 0.0)
        self._heard = set(self._scanned)  # lidars that reported since the last decision

    def on_odometry(self, event: Odometry, now: float) -> None:
        self._around.on_pose(event.x_m, event.y_m, event.heading_rad, now)

    def on_scan(self, event: LidarScan) -> None:
        if event.lidar in self._scanned:
            self._around.on_scan(event)
            self._scanned[event.lidar] = event.taken_at
            self._heard.add(event.lidar)

    def ready(self, now: float) -> bool:
        """Every lidar and the wheel sensors are reporting. With one missing, curves are not
        allowed: the lower lidar does not see tabletops and the upper one does not see feet."""
        return self._around.pose_age(now) < self._stale_s and all(
            now - at < self._stale_s for at in self._scanned.values()
        )

    def step(self, ahead_m: float) -> tuple[float, float]:
        """Forward m/s and turn rad/s. `ahead_m` is the nearest range sensor reading."""
        if len(self._heard) == len(self._scanned):
            self._heard.clear()
            self._speeds = self._decide(self._around.nearby(), ahead_m)
        if ahead_m < self._config.curve_stop_m and self._speeds[0] > 0:
            return 0.0, 0.0  # decide again with the next scan
        return self._speeds

    def _decide(self, points: np.ndarray, ahead_m: float) -> tuple[float, float]:
        c = self._config
        free = self._free(points)
        blocked = ahead_m < c.curve_stop_m
        if self._rng.random() < c.curve_whim_chance:
            self._whim = self._rng.uniform(-0.5, 0.5)
        if self._spin and (blocked or free[0] < c.curve_clear_m):
            return 0.0, self._turn(points)
        self._spin = 0
        score = np.minimum(free, 1.3)
        score = score - 0.12 * np.abs(_CURVES - self._bend) - 0.10 * np.abs(_CURVES - self._whim)
        score[free < c.curve_turn_m] = -math.inf
        best = int(score.argmax())
        if blocked or score[best] == -math.inf:
            self._bend = 0.0
            return 0.0, self._turn(points)
        self._bend += max(-0.25, min(0.25, _CURVES[best] - self._bend))
        speed = min(c.wander_speed_mps, c.wander_turn_rps / max(abs(self._bend), 0.01))
        speed *= max(0.5, min(1.0, free[best] / c.curve_clear_m))
        return speed, speed * self._bend

    def _turn(self, points: np.ndarray) -> float:
        """Turn on the spot toward the nearer opening, or stand still if a corner would hit."""
        need = math.radians(30)  # room to come to rest in
        room = {side: self._swing_room(points, side) for side in (1, -1)}
        if self._spin == 0 or room[self._spin] < need:
            sides = [side for side in room if room[side] >= need]
            self._rng.shuffle(sides)
            self._spin = min(sides, key=lambda s: self._to_opening(points, s, room[s]), default=0)
        return self._spin * self._config.wander_turn_rps

    def _free(self, points: np.ndarray) -> np.ndarray:
        """Meters each curve can be followed before something is too close."""
        x, y, turned = self._fan
        if not len(points):
            return np.full(len(_CURVES), _STEPS * _STEP_M)
        hit = self._closing(points, x, y, turned, self._config.curve_margin_m)
        return np.where(hit.any(1), hit.argmax(1) * _STEP_M, _STEPS * _STEP_M)

    def _swing_room(self, points: np.ndarray, side: int) -> float:
        """Radians it can turn on the spot before a corner comes too close to something."""
        if not len(points):
            return math.pi
        zero = np.zeros_like(_SWING)
        hit = self._closing(points, zero, zero, side * _SWING, self._config.curve_swing_margin_m)
        return float(_SWING[hit.argmax()] - _SWING[0]) if hit.any() else math.pi

    def _to_opening(self, points: np.ndarray, side: int, room: float) -> float:
        """Radians to the first direction with a clear way ahead."""
        for angle in _SWING[_SWING <= room]:
            c, s = math.cos(side * angle), math.sin(side * angle)
            turned = np.stack(
                [points[:, 0] * c + points[:, 1] * s, -points[:, 0] * s + points[:, 1] * c], 1
            )
            if self._free(turned)[0] >= self._config.curve_clear_m:
                return float(angle)
        return math.tau - room

    def _closing(self, points, x, y, turned, margin: float) -> np.ndarray:
        """For each pose: is anything within the margin, and closer than it is now? Things that
        are already close must not trap the robot, as long as it moves away from them."""
        points = points.astype(np.float32)
        dx, dy = points[:, 0] - x[..., None], points[:, 1] - y[..., None]
        c, s = np.cos(turned)[..., None], np.sin(turned)[..., None]
        gap = self._gap(dx * c + dy * s, -dx * s + dy * c)
        return ((gap < margin) & (gap < self._gap(*points.T) - _CLOSER_M)).any(-1)

    def _gap(self, ahead: np.ndarray, left: np.ndarray) -> np.ndarray:
        """How far outside the robot's outline a point is, negative inside."""
        r = self._robot
        along = np.maximum(ahead - r.front_m, -r.rear_m - ahead)
        return np.maximum(along, np.abs(left) - r.half_width_m)
