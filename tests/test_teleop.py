import asyncio

import pytest

from classbot.bus import Bus
from classbot.events import EStop, MotionIntent, ShutdownRequested
from classbot.sim_world import SimWorld
from classbot.teleop import Controls, Teleop
from classbot.teleop_window import PygamePanel
from fakes import FULL, Recorder

CONFIG = FULL.teleop


def steps(*timed):
    async def main():
        bus = Bus()
        out = Recorder(bus, MotionIntent, EStop, ShutdownRequested)
        teleop = Teleop(bus, CONFIG, None)
        for controls, now in timed:
            teleop.step(controls, now)
        await bus.drain()
        await bus.stop()
        return out.events

    return asyncio.run(main())


def test_holding_a_key_asks_to_move():
    assert steps((Controls(forward=1.0, turn=-0.5), 0.0)) == [
        MotionIntent(CONFIG.linear_mps, -0.5 * CONFIG.angular_rps, "teleop")
    ]


def test_letting_go_asks_for_zero_and_then_goes_quiet():
    events = steps((Controls(forward=1.0), 0.0), (Controls(), 0.5), (Controls(), 9.0))
    assert events[1:] == [MotionIntent(0.0, 0.0, "teleop")]


def test_doing_nothing_asks_for_nothing():
    assert steps((Controls(), 0.0)) == []


def test_s6_stop_beats_every_other_control():
    assert steps((Controls(forward=1.0, stop=True, clear=True), 0.0)) == [
        EStop("teleop", latched=True)
    ]


def test_clear_and_quit():
    events = steps((Controls(clear=True, quit=True), 0.0))
    assert EStop("cleared by a person", latched=False) in events
    assert any(isinstance(e, ShutdownRequested) for e in events)


@pytest.mark.parametrize(
    "key, field", [("x", "stop"), ("space", "stop"), ("c", "clear"), ("escape", "quit")]
)
def test_window_keys(key, field):
    import pygame

    panel = PygamePanel(CONFIG, FULL.safety, SimWorld.load(FULL.root / FULL.sim.room_file))
    try:
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.key.key_code(key)))
        controls = panel.read()
    finally:
        panel.close()
    assert getattr(controls, field) is True
    assert (controls.forward, controls.turn) == (0.0, 0.0)
