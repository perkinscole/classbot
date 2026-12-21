"""The real motors, through a RoboClaw 2x7A over USB. SPEC D2, D3.

Written from the `basicmicro` package's own source. It has not run on the robot yet.
M1 is taken to be the left motor. TODO: measure on robot.
"""

from __future__ import annotations

from classbot.config import DriveConfig, RobotConfig, SafetyConfig
from classbot.drive.interface import DriveError, WheelReading
from classbot.drive.kinematics import counts_per_meter, wheel_speeds


class RoboClawMotors:
    def __init__(self, drive: DriveConfig, robot: RobotConfig, safety: SafetyConfig) -> None:
        if robot.encoder_counts_per_rev <= 0:
            raise DriveError("[robot] encoder_counts_per_rev is not set. Calibrate first.")
        try:
            from basicmicro import Basicmicro  # only on the robot
        except ImportError as exc:
            raise DriveError("the basicmicro package is not installed") from exc

        self._address = drive.address
        self._per_m = counts_per_meter(robot.encoder_counts_per_rev, robot.wheel_diameter_m)
        self._signs = (-1 if drive.invert_left else 1, -1 if drive.invert_right else 1)
        # The fastest either wheel may turn while obeying S1. Checked again here, last of all.
        self._cap = wheel_speeds(
            safety.max_linear_mps, safety.max_angular_rps, robot.track_width_m
        )[1]
        self._claw = Basicmicro(drive.port, drive.baud)
        try:
            if not self._claw.Open():
                raise DriveError(f"no RoboClaw on {drive.port}")
            # If the Jetson hangs, the RoboClaw stops the motors by itself (S3).
            self._check(self._claw.SetTimeout(self._address, drive.serial_timeout_s))
            self._zero = self._counts()
        except DriveError:
            self._claw.close()
            raise
        except Exception as exc:
            self._claw.close()
            raise DriveError(f"could not open the RoboClaw on {drive.port}: {exc}") from exc

    def set_speeds(self, left_mps: float, right_mps: float) -> None:
        counts = [
            round(max(-self._cap, min(self._cap, speed)) * self._per_m) * sign
            for speed, sign in zip((left_mps, right_mps), self._signs, strict=True)
        ]
        self._call(self._claw.SpeedM1M2, *counts)

    def read_wheels(self) -> WheelReading:
        now = self._counts()
        rolled = [
            (n - z) / self._per_m * sign
            for n, z, sign in zip(now, self._zero, self._signs, strict=True)
        ]
        speeds = [
            self._call(read)[1] / self._per_m * sign
            for read, sign in zip(
                (self._claw.ReadSpeedM1, self._claw.ReadSpeedM2), self._signs, strict=True
            )
        ]
        return WheelReading(*rolled, *speeds)

    def read_volts(self) -> float:
        return self._call(self._claw.ReadMainBatteryVoltage)[1] / 10.0

    def close(self) -> None:
        try:
            self._claw.SpeedM1M2(self._address, 0, 0)
        except Exception:
            pass  # already gone. Its own timeout stops the motors
        self._claw.close()

    def _counts(self) -> list[int]:
        # Encoder counts are unsigned 32-bit on the wire, so turn them back into signed ones.
        raw = [self._call(read)[1] for read in (self._claw.ReadEncM1, self._claw.ReadEncM2)]
        return [n - 2**32 if n >= 2**31 else n for n in raw]

    def _call(self, method, *args):
        try:
            result = method(self._address, *args)
        except Exception as exc:
            raise DriveError(f"the RoboClaw stopped answering: {exc}") from exc
        self._check(result[0] if isinstance(result, tuple) else result)
        return result

    @staticmethod
    def _check(ok: bool) -> None:
        if not ok:
            raise DriveError("the RoboClaw did not accept a command")
