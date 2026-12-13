"""Draws the face with Pygame. SPEC F1, F2, F6.

One implementation serves both profiles (SPEC 4.2): full screen on the robot, a window
in the simulator, chosen by `[face] fullscreen`. Pygame is imported inside the class so
the rest of the app can be imported without it.
"""

from __future__ import annotations

import math
import os
from typing import Protocol

from classbot.config import FaceConfig
from classbot.face.expressions import FaceParams

BACKGROUND = (14, 16, 26)
LINE = (110, 215, 255)  # lids, brows and the mouth line
EYE_WHITE = (250, 247, 240)
IRIS_RIM = (24, 92, 150)
IRIS = (52, 160, 222)
IRIS_LIGHT = (130, 218, 246)
PUPIL = (16, 18, 30)
HIGHLIGHT = (255, 255, 255)
LID_SHADOW = (20, 30, 70, 70)
MOUTH_INSIDE = (62, 24, 48)
TONGUE = (240, 118, 140)
BLUSH = (255, 120, 150)
STRIP_BACKGROUND = (40, 44, 60)
STRIP_TEXT = (230, 230, 230)

QUIT = "quit"


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


class Display(Protocol):
    def poll(self) -> list[str]:
        """Names of keys pressed since the last call, plus `QUIT` if the window was closed."""

    def draw(self, params: FaceParams, status: str | None) -> None:
        """Draw one frame. `status` is the status strip text, or None to hide the strip."""

    def close(self) -> None: ...


class PygameDisplay:
    def __init__(self, config: FaceConfig, title: str = "Classbot") -> None:
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        # Leave Ctrl-C and SIGTERM to the app so it can shut down in order.
        os.environ.setdefault("SDL_NO_SIGNAL_HANDLERS", "1")
        import pygame

        self._pg = pygame
        pygame.display.init()
        pygame.font.init()
        flags = pygame.FULLSCREEN if config.fullscreen else 0
        self._screen = pygame.display.set_mode((config.width, config.height), flags)
        pygame.display.set_caption(title)
        pygame.mouse.set_visible(not config.fullscreen)
        self._w, self._h = config.width, config.height
        # The face is drawn larger than the screen and shrunk onto it, which smooths edges.
        self._ss = max(1, config.supersample)
        self._W, self._H = self._w * self._ss, self._h * self._ss
        self._canvas = pygame.Surface((self._W, self._H)) if self._ss > 1 else self._screen
        self._u = self._H / 480.0  # drawing unit: one pixel on the 800x480 screen
        self._tilt_max = math.radians(config.tilt_max_deg)
        self._sin, self._cos, self._bob = 0.0, 1.0, 0.0
        self._blush = self._make_blush(round(64 * self._u))
        self._font = pygame.font.Font(None, max(12, round(24 * self._h / 480.0)))

    def poll(self) -> list[str]:
        pg = self._pg
        inputs = []
        for event in pg.event.get():
            if event.type == pg.QUIT:
                inputs.append(QUIT)
            elif event.type == pg.KEYDOWN:
                inputs.append(pg.key.name(event.key))
        return inputs

    def draw(self, params: FaceParams, status: str | None) -> None:
        p = params
        angle = _clamp(p.tilt, -1.0, 1.0) * self._tilt_max
        self._sin, self._cos = math.sin(angle), math.cos(angle)
        self._bob = _clamp(p.bob, -1.0, 1.0) * 8 * self._u
        self._canvas.fill(BACKGROUND)
        self._draw_cheeks(p)
        for side in (-1, 1):
            self._draw_eye(p, side)
            self._draw_brow(p, side)
        self._draw_mouth(p)
        if self._ss > 1:
            self._pg.transform.smoothscale(self._canvas, (self._w, self._h), self._screen)
        if status is not None:
            self._draw_status(status)
        self._pg.display.flip()

    def close(self) -> None:
        self._pg.display.quit()
        self._pg.font.quit()

    def _place(self, x: float, y: float) -> tuple[float, float]:
        """Where a point of the untilted face lands: head tilt about the middle, plus breathing."""
        px, py = self._W * 0.5, self._H * 0.5
        dx, dy = x - px, y - py
        return (
            px + dx * self._cos - dy * self._sin,
            py + dx * self._sin + dy * self._cos + self._bob,
        )

    def _eye_centre(self, side: int) -> tuple[float, float]:
        return self._W * (0.5 + side * 0.2), self._H * 0.42

    def _make_blush(self, radius: int):
        """A soft round patch that fades out toward its edge."""
        pg = self._pg
        patch = pg.Surface((2 * radius, 2 * radius), pg.SRCALPHA)
        for r in range(radius, 0, -1):
            alpha = round(255 * (1.0 - r / radius) ** 1.5)
            pg.draw.circle(patch, (*BLUSH, alpha), (radius, radius), r)
        return patch

    def _draw_cheeks(self, p: FaceParams) -> None:
        alpha = round(_clamp(p.cheek, 0.0, 1.0) * 170)
        if alpha <= 0:
            return
        patch = self._blush.copy()
        patch.set_alpha(alpha)
        half = patch.get_width() / 2
        for side in (-1, 1):
            x, y = self._place(self._W * (0.5 + side * 0.31), self._H * 0.62)
            self._canvas.blit(patch, (x - half, y - half))

    def _draw_eye(self, p: FaceParams, side: int) -> None:
        pg, u = self._pg, self._u
        cx, cy = self._place(*self._eye_centre(side))
        scale = max(0.2, p.eye_scale)
        stretch = _clamp(p.stretch, -0.2, 0.2)
        rx = 80 * u * scale * (1.0 - 0.5 * stretch)
        ry = 94 * u * scale * (1.0 + stretch)
        opened = _clamp(p.eye_open, 0.0, 1.0)
        raised = _clamp(p.lower_lid, 0.0, 1.0)
        line_w = max(2, round(7 * u))
        pad = 2 * line_w
        size = (round(2 * rx) + 2 * pad, round(2 * ry) + 2 * pad)
        ox, oy = size[0] / 2, size[1] / 2

        # The lids. Open, each follows the round outline of the eye; closing, the upper lid
        # comes down to a soft curve and the lower lid pushes up into a smile.
        upper, lower = [], []
        steps = 24
        for i in range(steps + 1):
            t = -1.0 + 2.0 * i / steps
            arch = math.sqrt(max(0.0, 1.0 - t * t))
            dome = 1.0 - t * t
            yu = -ry * arch * opened + 0.22 * ry * dome * (1.0 - opened)
            yl = ry * arch * (1.0 - raised) - 0.15 * ry * dome * raised
            upper.append((ox + rx * t, oy + yu))
            lower.append((ox + rx * t, oy + max(yl, yu)))
        outline = upper + lower[::-1]

        eye = pg.Surface(size, pg.SRCALPHA)
        if opened > 0.02:
            pg.draw.polygon(eye, EYE_WHITE, outline)
            inside = pg.Surface(size, pg.SRCALPHA)
            self._draw_iris(inside, p, ox, oy, rx, ry, scale)
            shadow = [(x, y + 14 * u) for x, y in upper]
            pg.draw.polygon(inside, LID_SHADOW, upper + shadow[::-1])
            # Keep the iris and the shadow inside the open part of the eye.
            mask = pg.Surface(size, pg.SRCALPHA)
            pg.draw.polygon(mask, (255, 255, 255, 255), outline)
            inside.blit(mask, (0, 0), special_flags=pg.BLEND_RGBA_MIN)
            eye.blit(inside, (0, 0))
        self._stroke(eye, upper, line_w)
        if raised > 0.05:
            self._stroke(eye, lower, max(2, line_w // 2))
        self._canvas.blit(eye, (cx - ox, cy - oy))

    def _draw_iris(self, surface, p: FaceParams, ox, oy, rx, ry, scale) -> None:
        pg, u = self._pg, self._u
        r = 56 * u * scale
        x = ox + _clamp(p.gaze_x, -1.0, 1.0) * max(0.0, rx - r * 0.7)
        y = oy + _clamp(p.gaze_y, -1.0, 1.0) * max(0.0, ry - r * 0.75)
        pg.draw.circle(surface, IRIS_RIM, (x, y), r)
        pg.draw.circle(surface, IRIS, (x, y), r * 0.86)
        pg.draw.circle(surface, IRIS_LIGHT, (x, y + r * 0.22), r * 0.58)
        pupil = min(27 * u * scale * max(0.0, p.pupil_scale), r * 0.78)
        pg.draw.circle(surface, PUPIL, (x, y), pupil)
        sparkle = _clamp(p.sparkle, 0.0, 2.0)
        pg.draw.circle(surface, HIGHLIGHT, (x - r * 0.36, y - r * 0.4), r * 0.27 * sparkle)
        pg.draw.circle(surface, HIGHLIGHT, (x + r * 0.4, y + r * 0.36), r * 0.11 * sparkle)

    def _stroke(self, surface, points, width: int, closed: bool = False) -> None:
        """A thick smooth line through `points`, with round ends."""
        pg = self._pg
        n = len(points)
        left, right = [], []
        for i, (x, y) in enumerate(points):
            ax, ay = points[i - 1] if (closed or i > 0) else points[i]
            bx, by = points[(i + 1) % n] if (closed or i < n - 1) else points[i]
            length = math.hypot(bx - ax, by - ay) or 1.0
            nx, ny = -(by - ay) / length * width / 2, (bx - ax) / length * width / 2
            left.append((x + nx, y + ny))
            right.append((x - nx, y - ny))
        for i in range(n if closed else n - 1):
            k = (i + 1) % n
            pg.draw.polygon(surface, LINE, [left[i], left[k], right[k], right[i]])
        for point in points if closed else (points[0], points[-1]):
            pg.draw.circle(surface, LINE, point, width / 2)

    def _draw_brow(self, p: FaceParams, side: int) -> None:
        pg, u = self._pg, self._u
        ex, ey = self._eye_centre(side)
        base = ey - 94 * u * max(0.2, p.eye_scale) - 26 * u - p.brow_raise * 20 * u
        # Skew slopes both brows the same way and lifts one above the other.
        slope = p.brow_skew * 16 * u
        lift = side * p.brow_skew * 10 * u
        arch = (9 + 6 * max(0.0, p.brow_raise)) * u
        top, bottom = [], []
        steps = 12
        for i in range(steps + 1):
            t = -1.0 + 2.0 * i / steps  # -1 is the left end on the screen
            x = ex + t * 60 * u
            y = base + t * slope - lift - arch * (1.0 - t * t)
            outward = (t * side + 1.0) / 2.0  # 0 at the end by the nose, 1 at the far end
            half = (7.5 - 4.0 * outward) * u
            top.append(self._place(x, y - half))
            bottom.append(self._place(x, y + half))
        pg.draw.polygon(self._canvas, LINE, top + bottom[::-1])
        for a, b in ((top[0], bottom[0]), (top[-1], bottom[-1])):
            middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            pg.draw.circle(self._canvas, LINE, middle, math.dist(a, b) / 2)

    def _draw_mouth(self, p: FaceParams) -> None:
        pg, u = self._pg, self._u
        cx, cy = self._W * 0.5, self._H * 0.76
        half = 105 * u * max(0.1, p.mouth_width)
        opened = _clamp(p.mouth_open, 0.0, 1.0)
        corner_y = cy - p.mouth_curve * 14 * u
        middle = cy + p.mouth_curve * 38 * u
        upper = self._arc(cx, half, corner_y, middle - opened * 12 * u)
        lower = self._arc(cx, half, corner_y, middle + opened * 58 * u)
        line_w = max(2, round(7 * u))
        if opened <= 0.03:
            self._stroke(self._canvas, [self._place(x, y) for x, y in lower], line_w)
            return
        outline = [self._place(x, y) for x, y in upper + lower[::-1]]
        pg.draw.polygon(self._canvas, MOUTH_INSIDE, outline)
        if opened > 0.15:
            # The tongue: a low mound resting on the lower lip.
            n = len(lower) - 1
            first, last = n // 5, n - n // 5
            mound = [
                (x, y - opened * 26 * u * math.sin(math.pi * (i - first) / (last - first)))
                for i, (x, y) in enumerate(lower)
                if first <= i <= last
            ]
            tongue = lower[first : last + 1] + mound[::-1]
            pg.draw.polygon(self._canvas, TONGUE, [self._place(x, y) for x, y in tongue])
        self._stroke(self._canvas, outline, line_w, closed=True)

    @staticmethod
    def _arc(cx: float, half: float, corner_y: float, middle_y: float, steps: int = 24):
        """Points on a curve from the left mouth corner to the right, through `middle_y`."""
        control_y = 2 * middle_y - corner_y
        points = []
        for i in range(steps + 1):
            t = i / steps
            x = cx - half + 2 * half * t
            y = (1 - t) ** 2 * corner_y + 2 * t * (1 - t) * control_y + t**2 * corner_y
            points.append((x, y))
        return points

    def _draw_status(self, status: str) -> None:
        pg, u = self._pg, self._h / 480.0
        height = round(30 * u)
        strip = pg.Rect(0, self._h - height, self._w, height)
        pg.draw.rect(self._screen, STRIP_BACKGROUND, strip)
        text = self._font.render(status, True, STRIP_TEXT)
        clip = pg.Rect(0, 0, self._w - round(16 * u), text.get_height())
        y = strip.y + (height - text.get_height()) // 2
        self._screen.blit(text, (round(8 * u), y), clip)
