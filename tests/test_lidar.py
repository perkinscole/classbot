"""The lidars: what they see in the simulated room, the module, and the RPLIDAR C1's protocol."""

import asyncio
import math
import sys
import types
from dataclasses import replace

import pytest

from classbot.bus import Bus
from classbot.events import LidarScan
from classbot.lidar import Lidar, LidarError, mounts
from classbot.lidar.rplidar import HEALTH, HEALTH_REPLY, SCAN, SCAN_REPLY, STOP, RpLidar
from classbot.sim_world import Person, SimWorld
from fakes import FULL, Recorder, wait_until

MOUNTS = mounts(FULL.lidar)


def room(**changes):
    return replace(SimWorld.load(FULL.root / FULL.sim.room_file), lidar_noise_m=0.0, **changes)


def ahead(points):
    return min(points, key=lambda p: abs(p[0]))[1]


def test_only_the_upper_lidar_sees_a_tabletop():
    world = room(people=[])
    desk = next(box for box in world.boxes if box.name == "desk 1")
    world.x, world.y, world.heading = desk.x, desk.y - 1.5, math.pi / 2
    lower, upper = (world.scan(m.ahead_m, m.high, m.view) for m in MOUNTS.values())
    assert ahead(upper) == pytest.approx(1.2 - MOUNTS["upper"].ahead_m, abs=0.01)
    assert ahead(lower) > 1.5


def test_a_scan_shows_people_and_walls_on_the_correct_side():
    world = room(boxes=[], people=[Person([(1.5, 2.2)], 0.2, 0.0, 1.5, 2.2)])
    seen = world.scan(0.0, False, math.radians(100))
    left = min(seen, key=lambda p: abs(p[0] - math.pi / 2))
    right = min(seen, key=lambda p: abs(p[0] + math.pi / 2))
    assert left[1] == pytest.approx(0.8, abs=0.01)  # the person
    assert right[1] == pytest.approx(1.2, abs=0.01)  # the wall


def lidar_run(check, config=FULL.lidar, world=None, opener=None):
    async def main():
        bus = Bus()
        lidar = Lidar(bus, config, world)
        if opener is not None:
            lidar._open = opener
        out = Recorder(bus, LidarScan)
        task = asyncio.create_task(lidar.run())
        try:
            await check(out)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await asyncio.to_thread(lidar.close)
            await bus.stop()

    asyncio.run(main())


def test_both_lidars_publish_scans_in_order_of_angle_and_within_their_view():
    async def check(out):
        await wait_until(lambda: {s.lidar for s in out.events} == {"lower", "upper"})
        for scan in out.events:
            bearings = [b for b, _ in scan.points]
            assert bearings == sorted(bearings)
            assert max(map(abs, bearings)) <= MOUNTS[scan.lidar].view

    lidar_run(check, world=room(scan_s=0.0))


class FakeDevice:
    def __init__(self, turn):
        self.turn = turn

    def read_turn(self):
        if self.turn is None:
            raise LidarError("unplugged")
        return self.turn

    def close(self):
        pass


def test_a_lidar_that_is_mounted_turned_is_straightened_out():
    async def check(out):
        await wait_until(lambda: out.events)
        assert out.events[0].points[0] == pytest.approx((0.0, 2.0))

    config = replace(FULL.lidar, lower_turned_deg=180.0, upper_turned_deg=180.0)
    turn = [(math.pi, 2.0), (0.0, 1.0), (math.pi, 0.01)]  # behind the body, and too close
    lidar_run(check, config, opener=lambda *_: FakeDevice(turn))


def test_one_broken_lidar_does_not_stop_the_other_and_comes_back():
    broken = [True]

    def opener(config, mount, world):
        return FakeDevice(None if mount.high and broken[0] else [(0.0, 1.0)])

    async def check(out):
        await wait_until(lambda: out.events)
        await asyncio.sleep(0.03)
        assert {s.lidar for s in out.events} == {"lower"}
        broken[0] = False
        await wait_until(lambda: {s.lidar for s in out.events} == {"lower", "upper"})

    lidar_run(check, replace(FULL.lidar, retry_s=0.02), opener=opener)


# --- the real driver, against a pretend serial port ---


def sample(degrees, meters, start=False):
    angle, distance = round(degrees * 64), round(meters * 4000)
    first = 0b101 if start else 0b110
    return bytes([first, (angle & 0x7F) << 1 | 1, angle >> 7, distance & 0xFF, distance >> 8])


class FakeSerial:
    health = 0
    stream = b""
    last = None

    def __init__(self, port, baud, timeout):
        self.port, self.baud, self.sent, self.out = port, baud, [], b""
        FakeSerial.last = self

    @property
    def in_waiting(self):
        return min(7, len(self.out))  # arrives in awkward pieces

    def write(self, data):
        self.sent.append(data)
        if data == HEALTH:
            self.out += HEALTH_REPLY + bytes([type(self).health, 0, 0])
        elif data == SCAN:
            self.out += SCAN_REPLY + type(self).stream

    def read(self, count):
        got, self.out = self.out[:count], self.out[count:]
        return got

    def reset_input_buffer(self):
        self.out = b""

    def flush(self):
        pass

    def close(self):
        self.closed = True


@pytest.fixture
def serial(monkeypatch):
    monkeypatch.setitem(sys.modules, "serial", types.SimpleNamespace(Serial=FakeSerial))
    monkeypatch.setattr(FakeSerial, "health", 0)
    monkeypatch.setattr(FakeSerial, "stream", b"")
    return FakeSerial


def circle(**odd):
    """One turn with an echo at 1 m every 5 degrees, except where told otherwise."""
    return b"".join(sample(d, odd.get(f"at{d}", 1.0), start=d == 0) for d in range(0, 360, 5))


def test_rplidar_reads_one_whole_turn_counting_left_as_positive(serial):
    serial.stream = circle()[-15:] + circle(at90=2.0, at180=0.0, at270=3.0) + circle()[:5]
    lidar = RpLidar("/dev/x", 460800, 0.3)
    turn = lidar.read_turn()
    assert len(turn) == 71  # all but the one with no echo
    far = {d: math.degrees(b) for b, d in turn if d > 1}
    assert far == pytest.approx({2.0: -90, 3.0: -270})  # it counts clockwise
    lidar.close()
    assert serial.last.sent[-1] == STOP


@pytest.mark.parametrize("lost", range(50, 60))
def test_rplidar_drops_a_turn_with_a_lost_byte_and_recovers(serial, lost):
    whole = circle()
    serial.stream = whole + whole[:lost] + whole[lost + 1 :] + whole * 2 + whole[:5]
    lidar = RpLidar("/dev/x", 460800, 0.3)
    turns = [lidar.read_turn() for _ in range(3)]
    assert all(len(turn) == 72 and {d for _, d in turn} == {1.0} for turn in turns)


def test_rplidar_says_what_is_wrong(serial):
    with pytest.raises(LidarError, match="port is not set"):
        RpLidar("", 460800, 0.05)
    lidar = RpLidar("/dev/x", 460800, 0.05)
    with pytest.raises(LidarError, match="stopped sending"):
        lidar.read_turn()
    serial.health = 2
    with pytest.raises(LidarError, match="reports a fault"):
        RpLidar("/dev/x", 460800, 0.05)
    assert serial.last.closed
