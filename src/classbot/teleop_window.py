"""The window for `classbot teleop`: keyboard, gamepad and, in the simulator, a map. SPEC 4.2.

Pygame is imported inside the class so the rest of the app can be imported without it.
"""

from __future__ import annotations

import os
from collections.abc import Iterable

from classbot.config import SafetyConfig, TeleopConfig
from classbot.lidar import Mount
from classbot.sim_world import SimWorld
from classbot.teleop import Controls

SCALE = 100  # pixels per meter
HELP_HEIGHT = 56
FLOOR, WALL, DESK = (238, 232, 220), (70, 74, 84), (176, 140, 100)
ROBOT, TRIM, PERSON, TRAIL = (200, 56, 42), (38, 140, 132), (70, 110, 180), (205, 190, 165)
TEXT = (235, 235, 235)
LOWER, UPPER = (38, 140, 132), (150, 60, 160)  # what each lidar sees


class PygamePanel:
    def __init__(
        self,
        teleop: TeleopConfig,
        safety: SafetyConfig,
        world: SimWorld | None = None,
        lidars: Iterable[Mount] = (),
    ) -> None:
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        os.environ.setdefault("SDL_NO_SIGNAL_HANDLERS", "1")
        import pygame

        self._pg = pygame
        self._teleop = teleop
        self._safety = safety
        self._world = world
        self._lidars = tuple(lidars)
        pygame.display.init()
        pygame.font.init()
        pygame.joystick.init()
        room = world.size if world is not None else (6.0, 0.0)
        self._map_height = round(room[1] * SCALE)
        size = (round(room[0] * SCALE), self._map_height + HELP_HEIGHT)
        self._screen = pygame.display.set_mode(size)
        pygame.display.set_caption("Classbot driving")
        self._font = pygame.font.Font(None, 22)
        self._pad = None
        self._trail: list[tuple[float, float]] = []

    def read(self) -> Controls:
        pg = self._pg
        stop = clear = quit_ = False
        for event in pg.event.get():
            if event.type == pg.QUIT:
                quit_ = True
            elif event.type == pg.KEYDOWN:
                name = pg.key.name(event.key)
                stop |= name in (self._safety.stop_key, "space")
                clear |= name == self._safety.clear_key
                quit_ |= name == "escape"
            elif event.type == pg.JOYDEVICEADDED:
                self._pad = pg.joystick.Joystick(event.device_index)
            elif event.type == pg.JOYDEVICEREMOVED:
                self._pad = None
            elif event.type == pg.JOYBUTTONDOWN:
                # The first four buttons stop, so grabbing the pad in a hurry works. Start
                # clears. TODO: measure on robot (button numbers of the gamepad in use).
                stop |= event.button < 4
                clear |= event.button == 7
        self._draw()
        forward, turn = self._sticks()
        # A window that is not in front hears no keys, so nothing can stay held by accident.
        if pg.key.get_focused():
            keys = pg.key.get_pressed()
            forward += keys[pg.K_UP] - keys[pg.K_DOWN]
            turn += keys[pg.K_LEFT] - keys[pg.K_RIGHT]
        limit = lambda v: max(-1.0, min(1.0, float(v)))  # noqa: E731
        return Controls(limit(forward), limit(turn), stop, clear, quit_)

    def close(self) -> None:
        self._pg.joystick.quit()
        self._pg.display.quit()
        self._pg.font.quit()

    def _sticks(self) -> tuple[float, float]:
        if self._pad is None or self._pad.get_numaxes() < 2:
            return 0.0, 0.0
        turn, forward = -self._pad.get_axis(0), -self._pad.get_axis(1)
        dead = self._teleop.stick_deadzone
        return (forward if abs(forward) > dead else 0.0), (turn if abs(turn) > dead else 0.0)

    def _draw(self) -> None:
        pg, screen = self._pg, self._screen
        screen.fill(WALL)
        if self._world is not None:
            self._draw_map(self._world)
        lines = [
            "Arrows drive while held.  X or Space: emergency stop.  C: clear the stop.  Esc: quit.",
            "A gamepad works too: left stick drives, any face button stops, Start clears.",
        ]
        for i, line in enumerate(lines):
            text = self._font.render(line, True, TEXT)
            screen.blit(text, (10, self._map_height + 8 + 22 * i))
        pg.display.flip()

    def _at(self, x: float, y: float) -> tuple[int, int]:
        return round(x * SCALE), round(self._map_height - y * SCALE)

    def _draw_map(self, world: SimWorld) -> None:
        pg, screen = self._pg, self._screen
        pg.draw.rect(screen, FLOOR, (0, 0, screen.get_width(), self._map_height))
        for box in world.boxes:
            pg.draw.polygon(screen, DESK, [self._at(*p) for p in box.corners()])
        here = (world.x, world.y)
        if (
            not self._trail
            or abs(here[0] - self._trail[-1][0]) + abs(here[1] - self._trail[-1][1]) > 0.03
        ):
            self._trail = [*self._trail[-2000:], here]
        if len(self._trail) > 1:
            pg.draw.lines(screen, TRAIL, False, [self._at(*p) for p in self._trail], 3)
        for person in world.people:
            pg.draw.circle(
                screen, PERSON, self._at(person.x, person.y), round(person.radius * SCALE)
            )
        for lidar in self._lidars:
            for x, y in world.echoes(lidar.ahead_m, lidar.high, lidar.view):
                pg.draw.circle(screen, UPPER if lidar.high else LOWER, self._at(x, y), 2)
        corners = [self._at(*p) for p in world.outline()]
        pg.draw.polygon(screen, ROBOT, corners)
        pg.draw.line(screen, TRIM, corners[0], corners[1], 6)  # the front
