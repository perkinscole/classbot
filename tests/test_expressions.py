import random
from dataclasses import replace
from pathlib import Path
from typing import get_args

import pytest

from classbot.config import load_config
from classbot.events import ExpressionName
from classbot.face.expressions import EXPRESSIONS, FaceAnimator, FaceParams, blend, spring

CONFIG = load_config("sim", Path(__file__).resolve().parents[1] / "config", {}).face
FRAME = 1.0 / CONFIG.fps


def animator(seed=1):
    return FaceAnimator(CONFIG, random.Random(seed))


def run(anim, seconds, dt=FRAME):
    frames = []
    for _ in range(round(seconds / dt)):
        anim.update(dt)
        frames.append(anim.frame())
    return frames


def test_every_expression_in_the_spec_has_parameters():
    assert set(EXPRESSIONS) == set(get_args(ExpressionName))


def test_every_expression_looks_different():
    assert len(set(EXPRESSIONS.values())) == len(EXPRESSIONS)


def test_blend_endpoints_and_midpoint():
    a, b = FaceParams(eye_open=0.0), FaceParams(eye_open=1.0)
    assert blend(a, b, 0.0) == a
    assert blend(a, b, 1.0) == b
    assert blend(a, b, 0.5).eye_open == pytest.approx(0.5)


def test_starts_idle_and_rejects_unknown_expressions():
    anim = animator()
    assert anim.expression == "idle"
    with pytest.raises(ValueError):
        anim.set_expression("grumpy")


def test_eases_toward_a_new_expression_without_jumping():
    anim = animator()
    start = anim.frame().mouth_curve
    target = EXPRESSIONS["happy"].mouth_curve
    anim.set_expression("happy")
    anim.update(FRAME)
    first = anim.frame().mouth_curve
    assert start < first < target
    run(anim, 1.0)
    assert anim.frame().mouth_curve == pytest.approx(target, abs=0.01)
    assert anim.frame().brow_raise == pytest.approx(EXPRESSIONS["happy"].brow_raise, abs=0.01)


def test_easing_does_not_depend_on_frame_rate():
    fast, slow = animator(), animator()
    fast.set_expression("alarmed")
    slow.set_expression("alarmed")
    run(fast, 0.2, dt=1 / 60)
    run(slow, 0.2, dt=1 / 20)
    assert fast.frame().eye_scale == pytest.approx(slow.frame().eye_scale, abs=1e-6)


def test_blinks_within_the_configured_interval_and_reopens():
    anim = animator()
    frames = run(anim, CONFIG.blink_max_s + CONFIG.blink_duration_s + 1.0, dt=0.01)
    openness = [f.eye_open for f in frames]
    assert min(openness[: round(CONFIG.blink_min_s / 0.01) - 1]) > 0.5  # no blink too early
    assert min(openness) < 0.1 * EXPRESSIONS["idle"].eye_open  # eyes close
    shut = openness.index(min(openness))
    after = openness[shut + round(CONFIG.blink_duration_s / 0.01) + 1]
    assert after == pytest.approx(EXPRESSIONS["idle"].eye_open, abs=0.01)  # and reopen


def test_blink_intervals_vary():
    anim = animator()
    closures = []
    for _ in range(6000):
        anim.update(0.01)
        closures.append(anim.blink_closure > 0)
    starts = [i for i in range(1, len(closures)) if closures[i] and not closures[i - 1]]
    gaps = {starts[i + 1] - starts[i] for i in range(len(starts) - 1)}
    assert len(starts) >= 60.0 / (CONFIG.blink_max_s + CONFIG.blink_duration_s) - 1
    assert len(gaps) > 1


def test_eyes_glance_around_only_when_idle():
    idle = animator()
    gazes = {(round(f.gaze_x, 2), round(f.gaze_y, 2)) for f in run(idle, 20.0)}
    assert len(gazes) > 5
    assert all(abs(x) <= CONFIG.glance_range and abs(y) <= CONFIG.glance_range for x, y in gazes)

    listening = animator()
    listening.set_expression("listening")
    run(listening, 2.0)
    settled = run(listening, 20.0)
    assert all(abs(f.gaze_x) < 0.01 and abs(f.gaze_y) < 0.01 for f in settled)


def test_speech_loudness_opens_the_mouth_and_silence_closes_it():
    anim = animator()
    anim.set_expression("talking")
    run(anim, 1.0)
    quiet = anim.frame().mouth_open
    anim.set_mouth_level(0.8)
    run(anim, 1.0)
    loud = anim.frame().mouth_open
    assert loud == pytest.approx(quiet + 0.8, abs=0.01)
    anim.set_mouth_level(5.0)  # out of range input is clamped
    run(anim, 1.0)
    assert anim.frame().mouth_open == 1.0
    anim.set_mouth_level(0.0)
    run(anim, 1.0)
    assert anim.frame().mouth_open == pytest.approx(quiet, abs=0.01)


def test_a_new_expression_overshoots_a_little_then_settles():
    anim = animator()
    anim.set_expression("alarmed")
    target = EXPRESSIONS["alarmed"].eye_scale
    scales = [f.eye_scale for f in run(anim, 1.5)]
    assert target < max(scales) < target + 0.1  # follow-through past the target
    assert scales[-1] == pytest.approx(target, abs=0.001)


def test_damping_of_one_never_overshoots():
    anim = FaceAnimator(replace(CONFIG, ease_damping=1.0), random.Random(1))
    anim.set_expression("alarmed")
    target = EXPRESSIONS["alarmed"].eye_scale
    scales = [f.eye_scale for f in run(anim, 1.5)]
    assert max(scales) <= target + 1e-9
    assert scales[-1] == pytest.approx(target, abs=0.001)


def test_spring_steps_add_up_whatever_their_size():
    one = spring(0.0, 0.0, 1.0, 10.0, 0.55, 0.3)
    x, v = 0.0, 0.0
    for _ in range(30):
        x, v = spring(x, v, 1.0, 10.0, 0.55, 0.01)
    assert (x, v) == pytest.approx(one, abs=1e-9)


def test_eyes_stretch_while_changing_and_rest_when_still():
    anim = animator()
    assert anim.frame().stretch == 0.0
    anim.set_expression("alarmed")
    stretches = [f.stretch for f in run(anim, 0.3)]
    assert max(stretches) > 0.02  # the eyes stretch tall as they pop open
    assert all(-0.2 <= s <= 0.2 for s in stretches)
    anim.set_expression("listening")  # an expression with no idle glances or early blink
    assert abs(run(anim, 1.5)[-1].stretch) < 0.001


def test_eyes_squash_during_a_blink():
    anim = animator()
    frames = run(anim, CONFIG.blink_max_s + 1.0, dt=0.01)
    shut = min(frames, key=lambda f: f.eye_open)
    assert shut.stretch < -0.05


def test_face_breathes_slowly_within_its_range():
    anim = animator()
    bobs = [f.bob for f in run(anim, 2 * CONFIG.breath_period_s)]
    assert max(bobs) == pytest.approx(CONFIG.breath_amount, abs=0.01)
    assert min(bobs) == pytest.approx(-CONFIG.breath_amount, abs=0.01)
    still = FaceAnimator(replace(CONFIG, breath_amount=0.0), random.Random(1))
    assert all(f.bob == 0.0 for f in run(still, CONFIG.breath_period_s))
