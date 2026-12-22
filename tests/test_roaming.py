"""Roaming in curves with the lidars, and long runs in the simulated classroom."""

import math
import random

import pytest

from classbot.drive.kinematics import Pose, wheel_speeds
from classbot.drive.sim import SimMotors
from classbot.events import LidarScan, MotionIntent, Odometry
from classbot.lidar import mounts
from classbot.roaming import CurveWander, Surroundings
from classbot.safety import SafetyRules
from classbot.sim_world import Person, SimWorld
from fakes import FULL

CONFIG = FULL.behavior
MOUNTS = mounts(FULL.lidar)
STALE = FULL.lidar.stale_ms / 1000


def view(world, name, now):
    m = MOUNTS[name]
    return LidarScan(name, now, m.ahead_m, tuple(world.scan(m.ahead_m, m.high, m.view)))


def flat(points):
    """A scan from the middle of the robot that shows these points, in meters ahead and left."""
    return tuple(sorted((math.atan2(b, a), math.hypot(a, b)) for a, b in points))


def curves(points=(), seed=1):
    """A planner standing still that has seen these points."""
    mind = CurveWander(CONFIG, FULL.robot, ("lower",), STALE, random.Random(seed))
    mind.on_odometry(Odometry(0, 0, 0, 0, 0), 0.0)
    mind.on_scan(LidarScan("lower", 0.0, 0.0, flat(points)))
    return mind


def line(ahead, low, high):
    return [(ahead, low + i * 0.05) for i in range(round((high - low) / 0.05) + 1)]


def side(left, low, high):
    return [(low + i * 0.05, left) for i in range(round((high - low) / 0.05) + 1)]


def test_goes_straight_at_full_speed_in_the_open():
    linear, angular = curves().step(math.inf)
    assert linear == CONFIG.wander_speed_mps
    assert abs(angular) < 0.06


@pytest.mark.parametrize("sign", [1, -1])
def test_curves_around_something_without_stopping(sign):
    block = [(ahead, left * -sign) for ahead, left in line(0.9, -0.1, 0.4)]
    linear, angular = curves(block).step(math.inf)
    assert linear > 0.05
    assert angular * sign > 0


def test_turns_on_the_spot_when_every_curve_is_blocked():
    linear, angular = curves(line(0.6, -1.5, 1.5)).step(math.inf)
    assert linear == 0.0
    assert angular != 0.0


def test_stands_still_when_a_corner_would_swing_into_something():
    around = line(0.40, -0.35, 0.35) + side(0.34, -0.3, 0.3) + side(-0.34, -0.3, 0.3)
    assert curves(around).step(math.inf) == (0.0, 0.0)


def test_a_range_sensor_ends_a_curve_at_once():
    mind = curves()
    assert mind.step(math.inf)[0] > 0
    assert mind.step(CONFIG.curve_stop_m - 0.01) == (0.0, 0.0)
    mind.on_scan(LidarScan("lower", 0.1, 0.0, ()))
    assert mind.step(CONFIG.curve_stop_m - 0.01)[0] == 0.0


def test_ends_a_curve_before_safety_has_to_stop_it():
    assert CONFIG.curve_stop_m > FULL.safety.obstacle_stop_m


def test_needs_every_lidar_and_the_wheel_sensors():
    mind = CurveWander(CONFIG, FULL.robot, ("lower", "upper"), STALE)
    mind.on_odometry(Odometry(0, 0, 0, 0, 0), 1.0)
    mind.on_scan(LidarScan("lower", 1.0, 0.0, ()))
    assert not mind.ready(1.0)
    mind.on_scan(LidarScan("upper", 1.0, 0.0, ()))
    assert mind.ready(1.0)
    assert not mind.ready(1.0 + STALE)


def test_remembers_what_is_out_of_view_and_forgets_what_has_gone():
    around = Surroundings(keep_s=20, reach_m=3.5)
    around.on_pose(0, 0, 0, 0.0)
    around.on_scan(LidarScan("lower", 0.0, 0.0, ((0.0, 1.0),)))
    around.on_pose(1.5, 0, 0, 5.0)  # now it is behind
    around.on_scan(LidarScan("lower", 5.0, 0.0, ((0.0, 2.0),)))
    behind = around.nearby()
    assert any(a == pytest.approx(-0.5) for a, _ in behind)
    around.on_scan(LidarScan("lower", 5.1, 0.0, ((0.0, 3.0),)))  # sees past the one ahead
    assert not any(a == pytest.approx(2.0) for a, _ in around.nearby())
    around.on_scan(LidarScan("lower", 21.0, 0.0, ((0.0, 3.0),)))
    assert all(a > 0 for a, _ in around.nearby())


def test_no_echo_does_not_mean_nothing_is_there():
    around = Surroundings(keep_s=20, reach_m=3.5)
    around.on_pose(0, 0, 0, 0.0)
    around.on_scan(LidarScan("lower", 0.0, 0.0, ((0.0, 1.0),)))
    around.on_scan(LidarScan("lower", 0.1, 0.0, ((1.0, 1.0),)))
    assert len(around.nearby()) == 2


def test_a_scan_is_placed_where_the_robot_was_when_it_was_taken():
    around = Surroundings(keep_s=20, reach_m=3.5)
    around.on_pose(0, 0, 0, 0.0)
    around.on_pose(0, 0, 0.2, 0.2)
    around.on_scan(LidarScan("lower", 0.1, 0.0, ((0.0, 1.0),)))
    ahead, left = around.nearby()[0]
    assert math.atan2(left, ahead) == pytest.approx(-0.1)


def roam(seed, seconds, world):
    """Roam at 50 steps a second of pretend time. Returns squares visited and full stops."""
    now = [0.0]
    motors = SimMotors(world, FULL.sim, FULL.robot, lambda: now[0])
    rules = SafetyRules(FULL.safety, FULL.robot, FULL.range.stale_ms / 1000)
    mind = CurveWander(CONFIG, FULL.robot, tuple(MOUNTS), STALE, random.Random(seed))
    track, pose, before = FULL.robot.track_width_m, Pose(), motors.read_wheels()
    visited, stops, rolling = set(), 0, False
    for i in range(int(seconds * 50)):
        t = now[0] = i * 0.02
        if i % 3 == 0:
            rules.on_ranges(world.ranges(), t)
            wheels = motors.read_wheels()
            pose.move(wheels.left_m - before.left_m, wheels.right_m - before.right_m, track)
            before = wheels
            mind.on_odometry(Odometry(pose.x, pose.y, pose.heading, 0, 0), t)
        if i % 5 == 0:
            for name in MOUNTS:
                mind.on_scan(view(world, name, t))
        if i % 3 == 1:
            assert mind.ready(t)
            speeds = mind.step(min(rules.ranges(t).values()))
            rules.on_intent(MotionIntent(*speeds, "wander"), t)
        linear, angular = rules.step(t)
        if i % 3 == 2:
            motors.set_speeds(*wheel_speeds(linear, angular, track))
        stops += rolling and linear == 0
        rolling = linear > 0.05 or (rolling and linear > 0)
        visited.add((int(world.x * 2), int(world.y * 2)))
    return visited, stops


@pytest.mark.parametrize("busy", [False, True])
def test_roaming_in_curves_touches_nothing_and_rarely_stops(busy):
    world = SimWorld.load(FULL.root / FULL.sim.room_file)
    if busy:
        world.people += [
            Person([(4.2, 1.0), (4.2, 5.2)], 0.2, 0.6, 4.2, 1.0, 1),
            Person([(6.8, 1.4), (1.4, 1.2)], 0.2, 0.8, 6.8, 1.4, 1),
        ]
    visited, stops = roam(3, 300, world)
    assert world.contacts == []
    assert len(visited) > 40  # it really went places
    assert stops <= (15 if busy else 8)
