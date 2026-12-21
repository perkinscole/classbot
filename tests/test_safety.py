"""One or more tests for every rule in SPEC 5.2. They protect children: do not loosen them."""

import asyncio
import math
from dataclasses import replace

import pytest

from classbot.bus import Bus
from classbot.events import (
    BatteryState,
    EStop,
    KeyPressed,
    MotionCommand,
    MotionIntent,
    ObstacleState,
    Transcript,
)
from classbot.ranging import NoRange, ScriptedRange
from classbot.safety import Safety, SafetyRules
from fakes import FULL, Recorder, wait_until

SAFETY = FULL.safety
CLEAR = {"left": 3.0, "right": math.inf}
TICK = SAFETY.tick_ms / 1000


class Robot:
    """Steps the rules through time, repeating the same request like a real module would."""

    def __init__(self, ranges=CLEAR):
        self.rules = SafetyRules(SAFETY, FULL.robot, FULL.range.stale_ms / 1000)
        self.ranges = ranges
        self.now = 0.0

    def drive(self, seconds, linear, angular=0.0, source="wander", ask=True):
        """Returns every speed allowed along the way."""
        speeds = []
        for _ in range(round(seconds / TICK)):
            self.now += TICK
            if self.ranges is not None:
                self.rules.on_ranges(self.ranges, self.now)
            if ask:
                self.rules.on_intent(MotionIntent(linear, angular, source), self.now)
            speeds.append(self.rules.step(self.now))
        return speeds


# --- S1: speed cap ---


@pytest.mark.parametrize("source", ["wander", "teleop"])
@pytest.mark.parametrize("sign", [1, -1])
def test_s1_speed_is_capped_for_everyone(source, sign):
    speeds = Robot().drive(5, 9.0 * sign, 9.0 * sign, source)
    assert max(abs(v) for v, _ in speeds) == pytest.approx(0.30)
    assert max(abs(w) for _, w in speeds) == pytest.approx(1.0)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_s1_a_nonsense_speed_means_stand_still(bad):
    assert Robot().drive(1, bad, bad)[-1] == (0.0, 0.0)


# --- S2: acceleration limit ---


def test_s2_speeding_up_and_slowing_down_are_gradual():
    robot = Robot()
    speeds = robot.drive(2, 0.3, 1.0) + robot.drive(2, -0.3, -1.0)
    steps = list(zip(speeds, speeds[1:], strict=False))
    assert max(abs(b[0] - a[0]) for a, b in steps) <= 0.3 * TICK + 1e-9
    turn_limit = 0.3 / (FULL.robot.track_width_m / 2)
    assert max(abs(b[1] - a[1]) for a, b in steps) <= turn_limit * TICK + 1e-9


def test_s2_a_stalled_program_does_not_cause_a_jump():
    robot = Robot()
    robot.drive(0.1, 0.3)
    before = robot.rules.linear
    robot.now += 30
    after = robot.drive(TICK, 0.3)[0][0]
    assert after - before <= 0.3 * SAFETY.heartbeat_timeout_ms / 1000 + 1e-9


# --- S3: heartbeat watchdog ---


@pytest.mark.parametrize("source", ["wander", "teleop"])
def test_s3_stops_when_requests_stop_coming(source):
    robot = Robot()
    assert robot.drive(2, 0.3, 0.0, source)[-1][0] == pytest.approx(0.3)
    quiet = robot.drive(1, 0.0, ask=False)
    stopped_after = next(i for i, speed in enumerate(quiet) if speed == (0.0, 0.0)) * TICK
    assert stopped_after <= 0.3 + TICK
    assert quiet[-1] == (0.0, 0.0)


# --- S4: obstacle stop ---


def test_s4_forward_motion_stops_at_once_when_something_is_close():
    robot = Robot()
    robot.drive(2, 0.3)
    robot.ranges = {"left": 3.0, "right": 0.34}
    assert robot.drive(TICK, 0.3)[0][0] == 0.0


def test_s4_applies_to_a_person_driving_too():
    assert Robot({"left": 0.2}).drive(1, 0.3, 0.0, "teleop")[-1] == (0.0, 0.0)


def test_s4_turning_and_reversing_stay_allowed():
    linear, angular = Robot({"left": 0.2}).drive(2, -0.2, 0.5)[-1]
    assert linear == pytest.approx(-0.2) and angular == pytest.approx(0.5)


def test_s4_just_outside_the_limit_is_allowed():
    assert Robot({"left": 0.36}).drive(2, 0.3)[-1][0] == pytest.approx(0.3)


# --- S5: no autonomous motion without a working range sensor ---


@pytest.mark.parametrize(
    "ranges", [None, {}, {"left": None}, {"left": math.nan}, {"left": -1.0, "right": None}]
)
def test_s5_does_not_move_by_itself_without_a_working_sensor(ranges):
    assert set(Robot(ranges).drive(2, 0.3, 1.0)) == {(0.0, 0.0)}


def test_s5_stops_when_the_sensors_go_quiet():
    robot = Robot()
    robot.drive(2, 0.2)
    robot.ranges = None
    speeds = robot.drive(1, 0.2)
    assert speeds[-1] == (0.0, 0.0)
    assert next(i for i, s in enumerate(speeds) if s == (0.0, 0.0)) * TICK <= 0.2 + TICK


def test_s5_a_person_may_drive_without_sensors_but_still_at_limited_speed():
    assert Robot(None).drive(3, 9.0, 0.0, "teleop")[-1][0] == pytest.approx(0.3)


def test_a_person_driving_overrides_the_robot():
    robot = Robot()
    robot.drive(1, 0.2)
    robot.rules.on_intent(MotionIntent(-0.2, 0.0, "teleop"), robot.now)
    assert robot.drive(0.2, 0.2)[-1][0] < 0.2
    assert robot.rules.linear < 0.2


# --- S6: emergency stop ---


def test_s6_stops_at_once_and_stays_stopped():
    robot = Robot()
    robot.drive(2, 0.3)
    robot.rules.emergency_stop()
    assert set(robot.drive(5, 0.3)) == {(0.0, 0.0)}
    assert set(robot.drive(5, 0.3, 0.0, "teleop")) == {(0.0, 0.0)}


def test_s6_clearing_does_not_bring_back_an_old_request():
    robot = Robot()
    robot.drive(1, 0.3)
    robot.rules.emergency_stop()
    robot.rules.clear()
    assert set(robot.drive(0.2, 0.0, ask=False)) == {(0.0, 0.0)}
    assert robot.drive(2, 0.3)[-1][0] == pytest.approx(0.3)


# --- S7: battery ---


def test_s7_a_low_battery_stops_wandering_but_not_a_person_driving():
    robot = Robot()
    robot.drive(1, 0.2)
    robot.rules.on_battery("low")
    assert robot.drive(1, 0.2)[-1] == (0.0, 0.0)
    assert robot.drive(2, 0.2, 0.0, "teleop")[-1][0] == pytest.approx(0.2)


def test_s7_an_empty_battery_stops_everything_until_a_restart():
    robot = Robot()
    robot.drive(1, 0.2, 0.0, "teleop")
    robot.rules.on_battery("critical")
    assert set(robot.drive(1, 0.2, 0.0, "teleop")) == {(0.0, 0.0)}
    robot.rules.on_battery("ok")
    assert set(robot.drive(1, 0.2, 0.0, "teleop")) == {(0.0, 0.0)}


# --- the module on the bus ---


def with_safety(check, sensor=None, config=FULL):
    async def main():
        bus = Bus()
        safety = Safety(bus, config, sensor or ScriptedRange(CLEAR))
        out = Recorder(bus, MotionCommand, EStop, ObstacleState)
        task = asyncio.create_task(safety.run())
        asking = True

        async def ask():
            while asking:
                bus.publish(MotionIntent(0.3, 0.0, "wander"))
                await asyncio.sleep(0.02)

        asker = asyncio.create_task(ask())
        try:
            await check(bus, safety, out)
        finally:
            asker.cancel()
            task.cancel()
            await asyncio.gather(asker, task, return_exceptions=True)
            await bus.stop()

    asyncio.run(main())


def moving(out):
    commands = out.of(MotionCommand)
    return bool(commands) and commands[-1].linear_mps > 0.01


@pytest.mark.parametrize(
    "event",
    [
        KeyPressed(SAFETY.stop_key),
        Transcript("please Stop!", 0.9),
        EStop("teleop", latched=True),
        EStop("motor controller lost", latched=True),
        BatteryState(9.5, "critical"),
    ],
)
def test_every_kind_of_stop_reaches_the_motors(event):
    async def check(bus, safety, out):
        await wait_until(lambda: moving(out))
        bus.publish(event)
        await wait_until(lambda: not moving(out))
        await asyncio.sleep(0.1)
        assert not moving(out)

    with_safety(check)


def test_s6_only_the_clear_key_lets_it_move_again():
    async def check(bus, safety, out):
        bus.publish(Transcript("stop", 0.9))
        await wait_until(lambda: safety.rules.stopped)
        bus.publish(Transcript("go on then", 0.9))
        bus.publish(KeyPressed("space"))
        await asyncio.sleep(0.1)
        assert safety.rules.stopped
        bus.publish(KeyPressed(SAFETY.clear_key))
        await wait_until(lambda: moving(out))
        assert [e.latched for e in out.of(EStop)] == [True, False]

    with_safety(check)


def test_words_that_only_contain_stop_do_not_count():
    async def check(bus, safety, out):
        bus.publish(Transcript("what is a stopwatch", 0.9))
        await wait_until(lambda: moving(out))
        assert not safety.rules.stopped

    with_safety(check)


def test_an_obstacle_stops_the_robot_within_the_target_time():
    class Sensor:
        reading = dict(CLEAR)

        def read(self):
            return self.reading

        def close(self):
            pass

    sensor = Sensor()

    async def check(bus, safety, out):
        loop = asyncio.get_running_loop()
        await wait_until(lambda: moving(out))
        sensor.reading = {"left": 0.1, "right": 3.0}
        started = loop.time()
        await wait_until(lambda: not moving(out))
        assert loop.time() - started < 0.2  # SPEC section 6
        assert out.of(ObstacleState)[-1].blocked

    with_safety(check, sensor)


def test_a_sensor_that_raises_counts_as_broken():
    class Broken(NoRange):
        def read(self):
            raise OSError("unplugged")

    async def check(bus, safety, out):
        await asyncio.sleep(0.15)
        assert not moving(out)
        assert out.of(ObstacleState)[-1] == ObstacleState({}, False)

    with_safety(check, Broken())


def test_the_robot_profile_has_no_range_sensors_so_it_cannot_roam():
    from classbot.config import load_config
    from classbot.ranging import open_range_sensor

    config = load_config("robot", FULL.root / "config", {})
    assert open_range_sensor(config.range, None).read() == {}
    assert replace(config.safety) == FULL.safety
