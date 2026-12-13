import asyncio
import random
from dataclasses import replace
from pathlib import Path

import pytest

from classbot.bus import Bus
from classbot.config import load_config
from classbot.events import BatteryState, Expression, ShutdownRequested, StateChanged, Transcript
from classbot.face import Face
from classbot.face.expressions import EXPRESSIONS
from classbot.face.renderer import BACKGROUND, QUIT, PygameDisplay

CONFIG = load_config("sim", Path(__file__).resolve().parents[1] / "config", {}).face


class FakeDisplay:
    def __init__(self):
        self.inputs = []
        self.frames = []
        self.closed = False

    def press(self, *keys):
        self.inputs.extend(keys)

    def poll(self):
        inputs, self.inputs = self.inputs, []
        return inputs

    def draw(self, params, status):
        self.frames.append((params, status))

    def close(self):
        self.closed = True


def with_face(scenario):
    async def main():
        bus = Bus()
        display = FakeDisplay()
        face = Face(bus, CONFIG, display, random.Random(1))
        try:
            return await scenario(bus, face, display)
        finally:
            await bus.stop()

    return asyncio.run(main())


def test_expression_event_changes_the_face():
    async def scenario(bus, face, display):
        bus.publish(Expression("happy"))
        await bus.drain()
        for _ in range(CONFIG.fps):
            face.step(1 / CONFIG.fps)
        return face.animator.expression, display.frames[-1][0]

    expression, params = with_face(scenario)
    assert expression == "happy"
    assert params.mouth_curve == pytest.approx(EXPRESSIONS["happy"].mouth_curve, abs=0.01)


def test_status_strip_is_hidden_until_the_key_is_pressed():
    async def scenario(bus, face, display):
        bus.publish(BatteryState(11.42, "ok"))
        bus.publish(StateChanged("IDLE", "CONVERSE"))
        bus.publish(Transcript("what is your favorite planet", 0.9))
        await bus.drain()
        face.step(0.03)
        display.press(CONFIG.status_key)
        face.step(0.03)
        display.press(CONFIG.status_key)
        face.step(0.03)
        return [status for _, status in display.frames]

    hidden, shown, hidden_again = with_face(scenario)
    assert hidden is None and hidden_again is None
    assert "11.4 V" in shown
    assert "CONVERSE" in shown
    assert "what is your favorite planet" in shown


def test_status_strip_before_any_readings():
    async def scenario(bus, face, display):
        display.press(CONFIG.status_key)
        face.step(0.03)
        return display.frames[-1][1]

    assert "--.- V" in with_face(scenario)


@pytest.mark.parametrize("key", [QUIT, CONFIG.quit_key])
def test_closing_the_window_or_pressing_quit_requests_shutdown(key):
    async def scenario(bus, face, display):
        reasons = []

        async def on_shutdown(event: ShutdownRequested):
            reasons.append(event.reason)

        bus.subscribe(ShutdownRequested, on_shutdown)
        display.press(key)
        face.step(0.03)
        await bus.drain()
        return reasons

    assert len(with_face(scenario)) == 1


def test_number_keys_preview_each_expression():
    async def scenario(bus, face, display):
        seen = []
        for number in range(1, len(EXPRESSIONS) + 1):
            display.press(str(number))
            face.step(0.03)
            seen.append(face.animator.expression)
        return seen

    assert with_face(scenario) == list(EXPRESSIONS)


def test_run_draws_at_about_the_configured_rate_until_cancelled():
    async def scenario(bus, face, display):
        task = asyncio.create_task(face.run())
        await asyncio.sleep(0.5)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        face.close()
        return len(display.frames), display.closed

    frames, closed = with_face(scenario)
    assert 0.5 * CONFIG.fps * 0.6 <= frames <= 0.5 * CONFIG.fps + 2
    assert closed


@pytest.mark.parametrize("size", [(800, 480), (400, 240)])
def test_pygame_display_draws_every_expression(size):
    """Uses SDL's dummy video driver (set in conftest), so no window opens."""
    config = replace(CONFIG, width=size[0], height=size[1])
    display = PygameDisplay(config)
    try:
        pictures = set()
        for params in EXPRESSIONS.values():
            display.draw(params, None)
            pictures.add(display._pg.image.tostring(display._screen, "RGB"))
        assert len(pictures) == len(EXPRESSIONS)  # each expression draws a different picture

        display.draw(EXPRESSIONS["idle"], None)
        assert display._screen.get_at((size[0] // 2, size[1] - 2))[:3] == BACKGROUND
        display.draw(EXPRESSIONS["idle"], "11.4 V  |  IDLE  |  " + "long text " * 40)
        assert display._screen.get_at((size[0] // 2, size[1] - 2))[:3] != BACKGROUND
        assert display.poll() == []
    finally:
        display.close()


@pytest.mark.parametrize("supersample", [1, 2])
def test_pygame_display_draws_closed_eyes_and_out_of_range_values(supersample):
    display = PygameDisplay(replace(CONFIG, supersample=supersample))
    try:
        idle = EXPRESSIONS["idle"]
        # Shut eyes still show as a lid line where the eye is.
        display.draw(replace(idle, eye_open=0.0), None)
        left_eye = (round(CONFIG.width * 0.3), round(CONFIG.height * 0.42))
        row = [display._screen.get_at((left_eye[0], y))[:3] for y in range(150, 260)]
        assert any(pixel != BACKGROUND for pixel in row)
        # Springs overshoot, so values a little outside their range must still draw.
        wild = replace(
            idle,
            eye_open=1.3,
            eye_scale=1.4,
            pupil_scale=-0.2,
            mouth_open=1.5,
            mouth_width=0.0,
            lower_lid=1.4,
            cheek=2.0,
            sparkle=-1.0,
            tilt=3.0,
            stretch=0.9,
            bob=-4.0,
            gaze_x=2.0,
            gaze_y=-2.0,
        )
        display.draw(wild, None)
        display.draw(replace(idle, eye_open=-0.5, lower_lid=1.0), None)
    finally:
        display.close()
