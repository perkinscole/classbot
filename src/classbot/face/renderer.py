"""Draws the face with Pygame. SPEC F1, F2, F6.

One implementation serves both profiles (SPEC 4.2): full screen on the robot, a window
in the simulator, chosen by `[face] fullscreen`. Pygame is imported inside the class so
the rest of the app can be imported without it.
"""

from __future__ import annotations

import os
from typing import Protocol

from classbot.config import FaceConfig
from classbot.face.expressions import FaceParams

BACKGROUND = (14, 16, 26)
FEATURE = (110, 215, 255)
STRIP_BACKGROUND = (40, 44, 60)
STRIP_TEXT = (230, 230, 230)

QUIT = "quit"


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
        self._u = config.height / 480.0  # drawing unit: one pixel on the 800x480 screen
        self._font = pygame.font.Font(None, max(12, round(24 * self._u)))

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
        self._screen.fill(BACKGROUND)
        for side in (-1, 1):
            self._draw_eye(params, side)
        self._draw_mouth(params)
        if status is not None:
            self._draw_status(status)
        self._pg.display.flip()

    def close(self) -> None:
        self._pg.display.quit()
        self._pg.font.quit()

    def _draw_eye(self, p: FaceParams, side: int) -> None:
        pg, u = self._pg, self._u
        cx = self._w * (0.5 + side * 0.2)
        cy = self._h * 0.42
        rx = 70 * u * p.eye_scale
        full_ry = 85 * u * p.eye_scale
        ry = max(3 * u, full_ry * p.eye_open)
        pg.draw.ellipse(self._screen, FEATURE, pg.Rect(cx - rx, cy - ry, 2 * rx, 2 * ry))

        pupil_rx = 26 * u * p.pupil_scale
        pupil_ry = min(pupil_rx, ry * 0.8)
        px = cx + p.gaze_x * (rx - pupil_rx) * 0.8
        py = cy + p.gaze_y * max(0.0, ry - pupil_ry) * 0.8
        pupil = pg.Rect(px - pupil_rx, py - pupil_ry, 2 * pupil_rx, 2 * pupil_ry)
        pg.draw.ellipse(self._screen, BACKGROUND, pupil)

        brow_y = cy - full_ry - 22 * u - p.brow_raise * 18 * u
        # Skew slopes both brows the same way and lifts one above the other.
        slope = p.brow_skew * 16 * u
        lift = side * p.brow_skew * 10 * u
        half = 58 * u
        pg.draw.line(
            self._screen,
            FEATURE,
            (cx - half, brow_y - slope - lift),
            (cx + half, brow_y + slope - lift),
            max(2, round(8 * u)),
        )

    def _draw_mouth(self, p: FaceParams) -> None:
        pg, u = self._pg, self._u
        cx, cy = self._w * 0.5, self._h * 0.78
        half = 110 * u * p.mouth_width
        corner_y = cy - p.mouth_curve * 12 * u
        upper = self._arc(cx, half, corner_y, cy + p.mouth_curve * 40 * u - p.mouth_open * 14 * u)
        lower = self._arc(cx, half, corner_y, cy + p.mouth_curve * 40 * u + p.mouth_open * 60 * u)
        if p.mouth_open > 0.02:
            pg.draw.polygon(self._screen, FEATURE, upper + lower[::-1])
        pg.draw.lines(self._screen, FEATURE, False, lower, max(2, round(7 * u)))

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
        pg, u = self._pg, self._u
        height = round(30 * u)
        strip = pg.Rect(0, self._h - height, self._w, height)
        pg.draw.rect(self._screen, STRIP_BACKGROUND, strip)
        text = self._font.render(status, True, STRIP_TEXT)
        clip = pg.Rect(0, 0, self._w - round(16 * u), text.get_height())
        y = strip.y + (height - text.get_height()) // 2
        self._screen.blit(text, (round(8 * u), y), clip)
