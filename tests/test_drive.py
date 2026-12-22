import asyncio
import sys
import types
from dataclasses import replace

import pytest

from classbot.bus import Bus
from classbot.drive import Drive, battery_level
from classbot.drive.interface import DriveError, WheelReading
from classbot.drive.roboclaw import RoboClawMotors
from classbot.drive.sim import SimMotors
from classbot.events import BatteryState, EStop, MotionCommand, MotionIntent, Odometry
from classbot.sim_world import SimWorld
from fakes import FULL, Recorder, wait_until


def room():
    return SimWorld.load(FULL.root / FULL.sim.room_file)


def test_simulated_motors_move_the_robot_as_told():
    now = [0.0]
    world = room()
    x = world.x
    motors = SimMotors(world, FULL.sim, FULL.robot, lambda: now[0])
    motors.set_speeds(0.2, 0.2)
    now[0] = 5.0
    reading = motors.read_wheels()
    assert reading.left_mps == pytest.approx(0.2)
    assert world.x - x == pytest.approx(1.0, abs=0.02)
    assert reading.left_m == pytest.approx(world.x - x)


def test_battery_levels_follow_the_spec_and_do_not_flicker():
    def level(volts, before="ok"):
        return battery_level(volts, before, FULL.safety)

    assert [level(v) for v in (11.0, 10.51, 10.5, 9.91, 9.9)] == [
        "ok",
        "ok",
        "low",
        "low",
        "critical",
    ]
    assert level(10.6, "low") == "low"  # only sagging a little less
    assert level(10.9, "low") == "ok"
    assert level(10.0, "critical") == "critical"
    assert level(10.3, "critical") == "low"


class FakeMotors:
    def __init__(self):
        self.speeds = []
        self.fail = False
        self.closed = False

    def set_speeds(self, left, right):
        if self.fail:
            raise DriveError("unplugged")
        self.speeds.append((left, right))

    def read_wheels(self):
        return WheelReading(0.0, 0.0, 0.0, 0.0)

    def read_volts(self):
        return 10.2

    def close(self):
        self.closed = True


def with_drive(check, config=FULL):
    async def main():
        bus = Bus()
        opened = []

        def open_motors():
            opened.append(FakeMotors())
            return opened[-1]

        drive = Drive(bus, config, motors_factory=open_motors)
        out = Recorder(bus, Odometry, BatteryState, EStop)
        task = asyncio.create_task(drive.run())
        try:
            await wait_until(lambda: opened and opened[0].speeds)
            await check(bus, opened, out)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await bus.stop()
        assert all(motors.closed for motors in opened)

    asyncio.run(main())


def test_d1_obeys_commands_from_safety_and_nothing_else():
    async def check(bus, opened, out):
        bus.publish(MotionIntent(0.3, 0.0, "wander"))
        await asyncio.sleep(0.12)
        assert set(opened[0].speeds) == {(0.0, 0.0)}
        bus.publish(MotionCommand(0.1, 0.0))
        await wait_until(lambda: (0.1, 0.1) in opened[0].speeds)

    with_drive(check)


def test_s3_stops_by_itself_if_safety_goes_quiet():
    async def check(bus, opened, out):
        bus.publish(MotionCommand(0.1, 0.0))
        await wait_until(lambda: (0.1, 0.1) in opened[0].speeds)
        await asyncio.sleep(0.45)
        assert opened[0].speeds[-1] == (0.0, 0.0)

    with_drive(check)


def test_d4_reports_position_and_battery():
    async def check(bus, opened, out):
        await wait_until(lambda: len(out.of(Odometry)) > 2)
        assert out.of(BatteryState)[0] == BatteryState(10.2, "low")

    with_drive(check)


def test_d5_a_lost_controller_stops_the_robot_and_is_tried_again():
    async def check(bus, opened, out):
        opened[0].fail = True
        await wait_until(lambda: len(opened) > 1 and opened[1].speeds)
        assert [(e.reason, e.latched) for e in out.of(EStop)] == [("motor controller lost", True)]

    with_drive(check, replace(FULL, drive=replace(FULL.drive, retry_s=0.05)))


# --- the RoboClaw driver, against a stand-in for the basicmicro package ---


class FakeClaw:
    """Answers the calls the driver makes, with the return shapes basicmicro 2.0 documents."""

    def __init__(self, port, baud):
        self.calls = []
        self.encoders = [100, 2**32 - 50]
        self.ok = True

    def Open(self):
        return True

    def close(self):
        self.calls.append(("close",))

    def SetTimeout(self, address, seconds):
        self.calls.append(("timeout", seconds))
        return True

    def SpeedM1M2(self, address, m1, m2):
        self.calls.append(("speed", m1, m2))
        return self.ok

    def ReadEncM1(self, address):
        return self.ok, self.encoders[0], 0

    def ReadEncM2(self, address):
        return self.ok, self.encoders[1], 0

    def ReadSpeedM1(self, address):
        return self.ok, 0, 0

    ReadSpeedM2 = ReadSpeedM1

    def ReadMainBatteryVoltage(self, address):
        return self.ok, 117


@pytest.fixture
def claw(monkeypatch):
    monkeypatch.setitem(sys.modules, "basicmicro", types.SimpleNamespace(Basicmicro=FakeClaw))
    robot = replace(FULL.robot, encoder_counts_per_rev=6533)
    return RoboClawMotors(replace(FULL.drive, invert_right=True), robot, FULL.safety)


def test_roboclaw_refuses_to_run_uncalibrated():
    with pytest.raises(DriveError, match="encoder_counts_per_rev"):
        RoboClawMotors(FULL.drive, FULL.robot, FULL.safety)


def test_roboclaw_speeds_are_capped_and_signed(claw):
    claw.set_speeds(5.0, 0.1)
    name, left, right = claw._claw.calls[-1]
    per_m = 6533 / (3.14159265 * 0.085)
    assert name == "speed"
    assert left == pytest.approx((0.30 + 1.0 * 0.41 / 2) * per_m, abs=1)  # S1, a second time
    assert right == pytest.approx(-0.1 * per_m, abs=1)


def test_roboclaw_reads_wheels_across_zero_and_volts(claw):
    claw._claw.encoders = [100 + 6533, 2**32 - 50 - 6533]
    reading = claw.read_wheels()
    assert reading.left_m == pytest.approx(0.267, abs=0.001)
    assert reading.right_m == pytest.approx(0.267, abs=0.001)
    assert claw.read_volts() == pytest.approx(11.7)


def test_roboclaw_sets_its_own_timeout_and_reports_a_lost_link(claw):
    assert ("timeout", FULL.drive.serial_timeout_s) in claw._claw.calls
    claw._claw.ok = False
    with pytest.raises(DriveError):
        claw.set_speeds(0.0, 0.0)
