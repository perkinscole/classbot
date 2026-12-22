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

import numpy as np

_STEP_S = 0.01
_RAYS = 9  # how finely each sensor looks across its view
_PERSON_WAIT_M = 0.4  # people leave this much room between themselves and the robot


@dataclass(frozen=True)
class Box:
    name: str
    x: float
    y: float
    w: float
    h: float
    leg_m: float = 0.0
    """Zero for a solid thing. A desk has legs this thick and a top that sensors near the
    floor look under."""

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

    def legs(self) -> list[Box]:
        w, h, leg = self.w - self.leg_m, self.h - self.leg_m, self.leg_m
        return [Box(self.name, x, y, leg, leg) for x, y in Box("", self.x, self.y, w, h).corners()]


@dataclass(frozen=True)
class Mount:
    left_m: float
    """From the robot's middle."""
    turned: float
    """Radians to the left."""
    high: bool
    """At tabletop height. The others are near the floor and look under desks."""


@dataclass(frozen=True)
class Outline:
    """A rectangle around the point between the drive wheels."""

    front_m: float
    rear_m: float
    half_width_m: float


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
    base: Outline
    body: Outline
    """The robot at tabletop height, where it is slimmer."""
    view_rad: float
    max_m: float
    sensors: dict[str, Mount]
    boxes: list[Box] = field(default_factory=list)
    people: list[Person] = field(default_factory=list)
    lidar_step_rad: float = math.radians(1)
    lidar_max_m: float = 12.0
    lidar_noise_m: float = 0.0
    scan_s: float = 0.1
    """How long a lidar takes for one turn."""
    touching: set[str] = field(default_factory=set)
    contacts: list[str] = field(default_factory=list)
    """Names of things the robot has run into, in order."""

    def __post_init__(self) -> None:
        self._lock = threading.Lock()
        self._rng = np.random.default_rng(0)
        self._low = [part for b in self.boxes for part in (b.legs() if b.leg_m else [b])]

    @classmethod
    def load(cls, path: Path) -> SimWorld:
        with path.open("rb") as f:
            raw = tomllib.load(f)
        x, y, degrees = raw["start"]
        robot, sensors, lidar = raw["robot"], raw["sensors"], raw["lidar"]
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
            base=Outline(**robot["base"]),
            body=Outline(**robot["body"]),
            view_rad=math.radians(sensors["view_deg"]),
            max_m=sensors["max_m"],
            sensors={
                name: Mount(m["left_m"], math.radians(m["turned_deg"]), m["high"])
                for name, m in sensors["mounts"].items()
            },
            boxes=[
                Box(b["name"], *b["at"], *b["size"], b.get("leg_m", 0.0))
                for b in raw.get("box", [])
            ],
            people=people,
            lidar_step_rad=math.radians(lidar["step_deg"]),
            lidar_max_m=lidar["max_m"],
            lidar_noise_m=lidar["noise_m"],
            scan_s=lidar["scan_s"],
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
        """What each sensor reads, counted from the front of the base, which is the first part
        to reach anything. Infinity means nothing within its range."""
        with self._lock:
            return {name: self._read(mount) for name, mount in self.sensors.items()}

    def scan(self, ahead: float, high: bool, view: float) -> list[tuple[float, float]]:
        """What a lidar on the middle line sees: radians to the left of straight ahead, and
        meters. It looks `view` to each side. Directions with no echo are left out."""
        beams = np.arange(-view, view + 1e-9, self.lidar_step_rad)
        with self._lock:
            ox, oy = self._to_room(ahead, 0.0)
            dx, dy = np.cos(self.heading + beams), np.sin(self.heading + beams)
            dx, dy = np.where(dx == 0, 1e-12, dx), np.where(dy == 0, 1e-12, dy)
            width, depth = self.size
            far = np.minimum(
                ((dx > 0) * width - ox) / dx,
                ((dy > 0) * depth - oy) / dy,
            )
            for box in self.boxes if high else self._low:
                a = (box.x - box.w / 2 - ox) / dx, (box.x + box.w / 2 - ox) / dx
                b = (box.y - box.h / 2 - oy) / dy, (box.y + box.h / 2 - oy) / dy
                enter = np.maximum(np.minimum(*a), np.minimum(*b))
                leave = np.minimum(np.maximum(*a), np.maximum(*b))
                hit = (enter <= leave) & (leave > 0)
                far = np.where(hit, np.minimum(far, np.maximum(enter, 0)), far)
            for person in self.people:
                cx, cy = person.x - ox, person.y - oy
                along = cx * dx + cy * dy
                inside = person.radius**2 - (cx * cx + cy * cy - along * along)
                hit = (inside > 0) & (along > 0)
                far = np.where(hit, np.minimum(far, along - np.sqrt(np.maximum(inside, 0))), far)
            far = far + self._rng.normal(0, self.lidar_noise_m, len(far))
        seen = (far > 0) & (far < self.lidar_max_m)
        return list(zip(beams[seen].tolist(), far[seen].tolist(), strict=True))

    def echoes(self, ahead: float, high: bool, view: float) -> list[tuple[float, float]]:
        """The same scan as places in the room, for drawing."""
        seen = self.scan(ahead, high, view)
        with self._lock:
            return [self._to_room(ahead + d * math.cos(b), d * math.sin(b)) for b, d in seen]

    def outline(self, part: Outline | None = None) -> list[tuple[float, float]]:
        """The four corners of the base, or of another part, for drawing and finding contacts."""
        part = part or self.base
        return [
            self._to_room(a, b)
            for a, b in (
                (part.front_m, part.half_width_m),
                (part.front_m, -part.half_width_m),
                (-part.rear_m, -part.half_width_m),
                (-part.rear_m, part.half_width_m),
            )
        ]

    def _to_room(self, ahead: float, left: float) -> tuple[float, float]:
        c, s = math.cos(self.heading), math.sin(self.heading)
        return self.x + ahead * c - left * s, self.y + ahead * s + left * c

    def _to_robot(self, x: float, y: float) -> tuple[float, float]:
        c, s = math.cos(self.heading), math.sin(self.heading)
        dx, dy = x - self.x, y - self.y
        return dx * c + dy * s, -dx * s + dy * c

    def _read(self, mount: Mount) -> float:
        front = self.body.front_m if mount.high else self.base.front_m
        ox, oy = self._to_room(front, mount.left_m)
        middle = self.heading + mount.turned
        reach = self.max_m
        things = [
            thing
            for thing in (*(self.boxes if mount.high else self._low), *self.people)
            if self._in_view(thing, ox, oy, middle)
        ]
        nearest = math.inf
        for i in range(_RAYS):
            angle = middle + (i / (_RAYS - 1) - 0.5) * self.view_rad
            dx, dy = math.cos(angle), math.sin(angle)
            for thing in things:
                nearest = min(nearest, thing.ray(ox, oy, dx, dy))
            for o, d, size in ((ox, dx, self.size[0]), (oy, dy, self.size[1])):
                if abs(d) > 1e-12:
                    nearest = min(nearest, max(0.0, ((size if d > 0 else 0.0) - o) / d))
        if nearest > reach:
            return math.inf
        return max(0.0, nearest - (self.base.front_m - front))

    def _in_view(self, thing: Box | Person, ox: float, oy: float, middle: float) -> bool:
        """Quickly rules out most things, so that each ray has few to check."""
        size = math.hypot(thing.w, thing.h) / 2 if isinstance(thing, Box) else thing.radius
        dx, dy = thing.x - ox, thing.y - oy
        distance = math.hypot(dx, dy)
        if distance <= size:
            return True
        off = abs(math.remainder(math.atan2(dy, dx) - middle, math.tau))
        return distance - size < self.max_m and off < self.view_rad / 2 + math.asin(size / distance)

    def _gap(self, x: float, y: float) -> float:
        """Distance from a point to the robot's outline, zero inside it."""
        ahead, left = self._to_robot(x, y)
        a = max(-self.base.rear_m - ahead, 0.0, ahead - self.base.front_m)
        return math.hypot(a, max(0.0, abs(left) - self.base.half_width_m))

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
        touched |= {box.name for box in self._low if self._overlap(corners, box)}
        body = self.outline(self.body)
        touched |= {box.name for box in self.boxes if box.leg_m and self._overlap(body, box)}
        return touched

    def _overlap(self, corners: list[tuple[float, float]], box: Box) -> bool:
        reach = math.hypot(box.w, box.h) / 2 + math.dist(corners[0], corners[2])
        if math.hypot(box.x - self.x, box.y - self.y) > reach:
            return False
        c, s = math.cos(self.heading), math.sin(self.heading)
        theirs = box.corners()
        for ax, ay in ((c, s), (-s, c), (1.0, 0.0), (0.0, 1.0)):
            # Two rectangles overlap unless some axis separates them.
            a = [x * ax + y * ay for x, y in corners]
            b = [x * ax + y * ay for x, y in theirs]
            if max(a) < min(b) or max(b) < min(a):
                return False
        return True
