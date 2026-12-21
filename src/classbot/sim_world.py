"""The pretend room shared by the simulated motors and range sensors. SPEC section 4.2.

It holds where the robot really is, which the robot's own code never sees: `drive` works
from wheel movement and `safety` from range readings, as they would on the real robot.
Meters, seconds and radians. Thread-safe, because devices are read from worker threads.
"""

from __future__ import annotations

import math
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

_STEP_S = 0.01
_PERSON_WAIT_M = 0.4  # people leave this much room between themselves and the robot


@dataclass(frozen=True)
class Box:
    name: str
    x: float
    y: float
    w: float
    h: float

    def ray(self, ox: float, oy: float, dx: float, dy: float) -> float:
        """Distance along a ray to this box, or infinity."""
        near, far = 0.0, math.inf
        for o, d, low, high in (
            (ox, dx, self.x - self.w / 2, self.x + self.w / 2),
            (oy, dy, self.y - self.h / 2, self.y + self.h / 2),
        ):
            if abs(d) < 1e-12:
                if not low <= o <= high:
                    return math.inf
                continue
            a, b = sorted(((low - o) / d, (high - o) / d))
            near, far = max(near, a), min(far, b)
        return near if near <= far else math.inf

    def corners(self) -> list[tuple[float, float]]:
        w, h = self.w / 2, self.h / 2
        return [(self.x + a * w, self.y + b * h) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


@dataclass
class Person:
    path: list[tuple[float, float]]
    radius: float
    speed_mps: float
    x: float = 0.0
    y: float = 0.0
    target: int = 0

    def ray(self, ox: float, oy: float, dx: float, dy: float) -> float:
        cx, cy = self.x - ox, self.y - oy
        along = cx * dx + cy * dy
        inside = self.radius**2 - (cx * cx + cy * cy - along * along)
        if inside < 0 or along < 0:
            return math.inf
        return max(0.0, along - math.sqrt(inside))


@dataclass
class SimWorld:
    size: tuple[float, float]
    x: float
    y: float
    heading: float
    front_m: float
    rear_m: float
    half_width_m: float
    view_rad: float
    max_m: float
    sensors: dict[str, tuple[float, float]]
    """By name: meters left of the middle, and radians turned to the left."""
    boxes: list[Box] = field(default_factory=list)
    people: list[Person] = field(default_factory=list)
    touching: set[str] = field(default_factory=set)
    contacts: list[str] = field(default_factory=list)
    """Names of things the robot has run into, in order."""

    def __post_init__(self) -> None:
        self._lock = threading.Lock()

    @classmethod
    def load(cls, path: Path) -> SimWorld:
        with path.open("rb") as f:
            raw = tomllib.load(f)
        x, y, degrees = raw["start"]
        robot, sensors = raw["robot"], raw["sensors"]
        people = []
        for person in raw.get("person", []):
            points = [tuple(p) for p in person["path"]]
            people.append(
                Person(points, person["radius"], person["speed_mps"], *points[0], 1 % len(points))
            )
        return cls(
            size=tuple(raw["size"]),
            x=x,
            y=y,
            heading=math.radians(degrees),
            front_m=robot["front_m"],
            rear_m=robot["rear_m"],
            half_width_m=robot["half_width_m"],
            view_rad=math.radians(sensors["view_deg"]),
            max_m=sensors["max_m"],
            sensors={
                name: (at, math.radians(turn)) for name, (at, turn) in sensors["mounts"].items()
            },
            boxes=[Box(b["name"], *b["at"], *b["size"]) for b in raw.get("box", [])],
            people=people,
        )

    def advance(self, dt: float, linear: float, angular: float) -> None:
        """Move the robot and the people for `dt` seconds at a steady speed."""
        with self._lock:
            while dt > 1e-9:
                step = min(dt, _STEP_S)
                dt -= step
                middle = self.heading + angular * step / 2
                self.x += linear * step * math.cos(middle)
                self.y += linear * step * math.sin(middle)
                self.heading += angular * step
                for person in self.people:
                    self._walk(person, step)
                now = self._touched()
                if linear or angular:
                    self.contacts += sorted(now - self.touching)
                self.touching = now

    def ranges(self) -> dict[str, float]:
        """What each sensor reads. Infinity means nothing within its range."""
        with self._lock:
            return {name: self._read(*mount) for name, mount in self.sensors.items()}

    def outline(self) -> list[tuple[float, float]]:
        """The robot's four corners, for drawing and for finding contacts."""
        return [
            self._to_room(a, b)
            for a, b in (
                (self.front_m, self.half_width_m),
                (self.front_m, -self.half_width_m),
                (-self.rear_m, -self.half_width_m),
                (-self.rear_m, self.half_width_m),
            )
        ]

    def _to_room(self, ahead: float, left: float) -> tuple[float, float]:
        c, s = math.cos(self.heading), math.sin(self.heading)
        return self.x + ahead * c - left * s, self.y + ahead * s + left * c

    def _to_robot(self, x: float, y: float) -> tuple[float, float]:
        c, s = math.cos(self.heading), math.sin(self.heading)
        dx, dy = x - self.x, y - self.y
        return dx * c + dy * s, -dx * s + dy * c

    def _read(self, offset: float, turned: float) -> float:
        ox, oy = self._to_room(self.front_m, offset)
        nearest = math.inf
        for part in (-0.5, -0.25, 0.0, 0.25, 0.5):
            angle = self.heading + turned + part * self.view_rad
            dx, dy = math.cos(angle), math.sin(angle)
            for thing in (*self.boxes, *self.people):
                nearest = min(nearest, thing.ray(ox, oy, dx, dy))
            for o, d, size in ((ox, dx, self.size[0]), (oy, dy, self.size[1])):
                if abs(d) > 1e-12:
                    nearest = min(nearest, max(0.0, ((size if d > 0 else 0.0) - o) / d))
        return nearest if nearest <= self.max_m else math.inf

    def _gap(self, x: float, y: float) -> float:
        """Distance from a point to the robot's outline, zero inside it."""
        ahead, left = self._to_robot(x, y)
        a = max(-self.rear_m - ahead, 0.0, ahead - self.front_m)
        return math.hypot(a, max(0.0, abs(left) - self.half_width_m))

    def _walk(self, person: Person, dt: float) -> None:
        tx, ty = person.path[person.target]
        dx, dy = tx - person.x, ty - person.y
        distance = math.hypot(dx, dy)
        if distance < 0.02:
            person.target = (person.target + 1) % len(person.path)
            return
        step = min(distance, person.speed_mps * dt)
        x, y = person.x + dx / distance * step, person.y + dy / distance * step
        before, after = self._gap(person.x, person.y), self._gap(x, y)
        if after < person.radius + _PERSON_WAIT_M and after < before:
            return
        person.x, person.y = x, y

    def _touched(self) -> set[str]:
        touched = set()
        corners = self.outline()
        if any(not (0 <= x <= self.size[0] and 0 <= y <= self.size[1]) for x, y in corners):
            touched.add("wall")
        for i, person in enumerate(self.people):
            if self._gap(person.x, person.y) < person.radius:
                touched.add(f"person {i + 1}")
        axes = [
            (math.cos(self.heading), math.sin(self.heading)),
            (-math.sin(self.heading), math.cos(self.heading)),
            (1.0, 0.0),
            (0.0, 1.0),
        ]
        for box in self.boxes:
            theirs = box.corners()
            for ax, ay in axes:  # two rectangles overlap unless some axis separates them
                a = [x * ax + y * ay for x, y in corners]
                b = [x * ax + y * ay for x, y in theirs]
                if max(a) < min(b) or max(b) < min(a):
                    break
            else:
                touched.add(box.name)
        return touched
