import math

import pytest

from classbot.drive.kinematics import Pose, body_speeds, counts_per_meter, wheel_speeds

TRACK = 0.41


def test_straight_ahead_turns_both_wheels_alike():
    assert wheel_speeds(0.2, 0.0, TRACK) == (0.2, 0.2)


def test_a_left_turn_on_the_spot_runs_the_wheels_opposite_ways():
    left, right = wheel_speeds(0.0, 1.0, TRACK)
    assert left == pytest.approx(-0.205) and right == pytest.approx(0.205)


def test_body_speeds_undo_wheel_speeds():
    assert body_speeds(*wheel_speeds(0.17, -0.6, TRACK), TRACK) == pytest.approx((0.17, -0.6))


def test_counts_per_meter():
    assert counts_per_meter(6533, 0.085) == pytest.approx(6533 / (math.pi * 0.085))


def test_driving_a_square_comes_back_to_the_start():
    pose = Pose()
    quarter = math.pi / 2 * TRACK / 2
    for _ in range(4):
        pose.move(1.0, 1.0, TRACK)
        pose.move(-quarter, quarter, TRACK)
    assert (pose.x, pose.y) == pytest.approx((0.0, 0.0), abs=1e-9)
    assert math.cos(pose.heading) == pytest.approx(1.0)


def test_half_a_circle_ends_one_diameter_to_the_left():
    pose = Pose()
    for _ in range(1000):
        pose.move((1 - TRACK / 2) * math.pi / 1000, (1 + TRACK / 2) * math.pi / 1000, TRACK)
    assert (pose.x, pose.y) == pytest.approx((0.0, 2.0), abs=1e-4)
