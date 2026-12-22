"""The real lidar: a Slamtec RPLIDAR C1 on its USB adapter.

Written from Slamtec's published protocol (LR001) and the C1 datasheet. It has not run on a
real C1 yet. TODO: measure on robot: that the C1 answers the plain SCAN request and starts its
own motor.
"""

from __future__ import annotations

import math
import time

from classbot.lidar.interface import LidarError

STOP, RESET, SCAN, HEALTH = b"\xa5\x25", b"\xa5\x40", b"\xa5\x20", b"\xa5\x52"
HEALTH_REPLY = bytes.fromhex("a55a0300000006")
SCAN_REPLY = bytes.fromhex("a55a0500004081")
SAMPLE = 5  # bytes
HEALTH_ERROR = 2
_JUMP_DEG = 20  # neighboring samples are under a degree apart, so more is a misread


def parse_sample(data: bytes) -> tuple[bool, float, float] | None:
    """New turn or not, degrees clockwise, meters (0 for no echo). None if out of step."""
    first, second = data[0], data[1]
    start, not_start = first & 1, first >> 1 & 1
    if start == not_start or not second & 1:
        return None
    degrees = ((second >> 1) | data[2] << 7) / 64  # clockwise, seen from above
    meters = (data[3] | data[4] << 8) / 4000
    if degrees > 361:
        return None
    return bool(start), degrees, meters


class RpLidar:
    def __init__(self, port: str, baud: int, timeout_s: float) -> None:
        if not port:
            raise LidarError("its port is not set in [lidar]")
        try:
            import serial  # pyserial, which comes with basicmicro
        except ImportError as exc:
            raise LidarError("the pyserial package is not installed") from exc
        self._timeout_s = timeout_s
        self._buffer = bytearray()
        self._turn: list[tuple[float, float]] | None = None  # None until a turn begins
        self._angle = 0.0
        try:
            self._serial = serial.Serial(port, baud, timeout=0.05)
        except (OSError, ValueError) as exc:
            raise LidarError(f"could not open {port}: {exc}") from exc
        try:
            self._start()
        except Exception as exc:
            self.close()
            if isinstance(exc, LidarError):
                raise
            raise LidarError(f"{port}: {exc}") from exc

    def read_turn(self) -> list[tuple[float, float]]:
        deadline = time.monotonic() + self._timeout_s
        while time.monotonic() < deadline:
            while len(self._buffer) >= SAMPLE:
                sample = parse_sample(self._buffer[:SAMPLE])
                if sample is None or not self._follows(*sample[:2]):
                    # A byte was lost. Slide along until it fits, and drop this turn, because
                    # a wrong distance is worse than a missing one.
                    del self._buffer[0]
                    self._turn = None
                    continue
                del self._buffer[:SAMPLE]
                begins, self._angle, meters = sample
                done = self._turn if begins else None
                if begins:
                    self._turn = []
                if self._turn is not None and meters > 0:
                    self._turn.append((-math.radians(self._angle), meters))
                if done:
                    return done
            self._fill()
        raise LidarError("it stopped sending")

    def close(self) -> None:
        try:
            self._serial.write(STOP)  # it stops turning when it is not scanning
            self._serial.flush()
        except Exception:
            pass  # already unplugged
        self._serial.close()

    def _follows(self, begins: bool, angle: float) -> bool:
        """Whether this sample can come right after the one before it."""
        if self._turn is None:
            return True
        step = angle - self._angle + (360 if begins else 0)
        return -_JUMP_DEG < step < _JUMP_DEG

    def _start(self) -> None:
        self._serial.write(STOP)
        time.sleep(0.1)
        self._serial.reset_input_buffer()
        self._serial.write(HEALTH)
        self._expect(HEALTH_REPLY)
        if self._take(3)[0] == HEALTH_ERROR:
            self._serial.write(RESET)
            raise LidarError("it reports a fault, so it was restarted")
        self._serial.write(SCAN)
        self._expect(SCAN_REPLY)

    def _expect(self, reply: bytes) -> None:
        got = self._take(len(reply))
        if got != reply:
            raise LidarError(f"unexpected answer {got.hex()}")

    def _take(self, count: int) -> bytes:
        deadline = time.monotonic() + self._timeout_s
        while len(self._buffer) < count:
            if time.monotonic() > deadline:
                raise LidarError("no answer")
            self._fill()
        got = bytes(self._buffer[:count])
        del self._buffer[:count]
        return got

    def _fill(self) -> None:
        try:
            self._buffer += self._serial.read(max(1, self._serial.in_waiting))
        except Exception as exc:
            raise LidarError(f"connection lost: {exc}") from exc
