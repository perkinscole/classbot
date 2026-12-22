"""Roaming decisions, and long runs in the simulated classroom with the real safety rules."""

import math
import random
from dataclasses import replace

import pytest

from classbot.drive.kinematics import wheel_speeds
from classbot.drive.sim import SimMotors
from classbot.events import MotionIntent
from classbot.safety import SafetyRules
from classbot.sim_world import Person, SimWorld
from classbot.wander import Wander
from fakes import FULL

CONFIG = FULL.behavior


def wander(seed=1):
    return Wander(CONFIG, random.Random(seed))


def test_drives_straight_when_the_way_is_clear():
    assert wander().step({"left": 3.0, "right": 3.0}, 0.0) == (CONFIG.wander_speed_mps, 0.0)


def test_slows_down_near_things():
    assert 0 < wander().step({"left": 0.8, "right": 3.0}, 0.0)[0] < CONFIG.wander_speed_mps


@pytest.mark.parametrize("near, sign", [("left", -1), ("right", 1)])
def test_turns_on_the_spot_toward_the_open_side(near, sign):
    readings = {"left": 2.0, "right": 2.0, near: 0.5}
    linear, angular = wander().step(readings, 0.0)
    assert linear == 0.0 and angular * sign > 0


def test_keeps_turning_the_same_way_until_there_is_room():
    w = wander()
    first = w.step({"left": 0.5, "right": 2.0}, 0.0)
    assert w.step({"left": 2.0, "right": 0.5}, 60.0) == first
    assert w.step({"left": 2.0, "right": 2.0}, 61.0)[0] > 0


def test_stands_still_without_sensors():
    assert wander().step({}, 0.0) == (0.0, 0.0)


def roam(seed, seconds, world):
    """Roam at 50 steps a second of pretend time. Returns the half-meter squares visited."""
    now = [0.0]
    motors = SimMotors(world, FULL.sim, FULL.robot, lambda: now[0])
    rules = SafetyRules(FULL.safety, FULL.robot, FULL.range.stale_ms / 1000)
    mind = wander(seed)
    visited = set()
    for i in range(int(seconds * 50)):
        t = now[0] = i * 0.02
        if i % 3 == 0:
            rules.on_ranges(world.ranges(), t)
        elif i % 3 == 1:
            rules.on_intent(MotionIntent(*mind.step(rules.ranges(t), t), "wander"), t)
        speeds = rules.step(t)
        if i % 3 == 2:
            motors.set_speeds(*wheel_speeds(*speeds, FULL.robot.track_width_m))
        visited.add((int(world.x * 2), int(world.y * 2)))
    return visited


def room():
    return SimWorld.load(FULL.root / FULL.sim.room_file)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_ten_minutes_of_roaming_touches_nothing(seed):
    world = room()
    visited = roam(seed, 600, world)
    assert world.contacts == []
    assert len(visited) > 40  # it really went places


def test_stops_for_someone_who_steps_in_front_every_time():
    for i in range(20):  # SPEC section 11, milestone 6: every time in twenty tries
        world = replace(room(), boxes=[], people=[])
        world.people = [Person([(world.x + 0.8 + i * 0.05, world.y)], 0.1, 0.0)]
        world.people[0].x, world.people[0].y = world.people[0].path[0]
        roam(i, 15, world)
        assert world.contacts == []


def test_the_room_notices_contacts():
    world = room()
    for _ in range(200):
        world.advance(0.1, 0.3, 0.0)
    assert "bookshelf" in world.contacts


def facing_a_desk():
    world = replace(room(), people=[])
    desk = next(box for box in world.boxes if box.name == "desk 1")
    world.x, world.y, world.heading = desk.x, desk.y - 1.2, math.pi / 2
    return world


def test_only_sensors_at_tabletop_height_see_a_tabletop():
    seen = facing_a_desk().ranges()
    assert seen["left"] > 1.5 and seen["right"] > 1.5
    assert seen["left_table"] == pytest.approx(1.2 - 0.3 - 0.227, abs=0.02)


def test_the_body_hits_a_tabletop_that_the_base_fits_under():
    world = facing_a_desk()
    for _ in range(100):
        world.advance(0.1, 0.2, 0.0)
    assert world.contacts == ["desk 1"]


def test_keeps_rolling_between_turns():
    """On a straight run it must not creep or pause, however close the wall gets."""
    w = wander()
    speeds = [
        w.step({"left": 3 - i * 0.01, "right": 3 - i * 0.01}, i * 0.05)[0] for i in range(240)
    ]
    assert min(speeds) > 0.05
