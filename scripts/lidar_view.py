"""Test a Slamtec RPLIDAR C1 and watch what it sees, live, in a web browser.

    python3 scripts/lidar_view.py            # find the lidar, start it, open the live view
    python3 scripts/lidar_view.py --demo     # the same view with pretend data, no lidar needed
    python3 scripts/lidar_view.py --list     # list the serial ports
    python3 scripts/lidar_view.py --port /dev/ttyUSB0

Works on a Mac, on Linux and on the Jetson. This one file is all it needs. If the small
`pyserial` package is missing, the first run offers to put a copy in ~/.classbot-lidar-view.

The view is served to this computer only (127.0.0.1), and nothing it sees is saved. This is a
bench test. It does not use the robot's own code, and it cannot move the robot.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import random
import subprocess
import sys
import threading
import time
import webbrowser
from collections import Counter, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# From Slamtec's lidar protocol (LR001) and the RPLIDAR C1 datasheet.
BAUD = 460800
STOP, SCAN, INFO, HEALTH = b"\xa5\x25", b"\xa5\x20", b"\xa5\x50", b"\xa5\x52"
INFO_REPLY = bytes.fromhex("a55a1400000004")
HEALTH_REPLY = bytes.fromhex("a55a0300000006")
SCAN_REPLY = bytes.fromhex("a55a0500004081")
SAMPLE = 5  # bytes in one measurement
MIN_M = 0.05  # closer than this is not a real echo
HZ_OK = (8.0, 12.0)  # turns a second
SAMPLES_PER_S = 5000

AGREE = 8  # this many samples in a row must look right before the first is believed
USB_CHIP = 0x10C4  # Silicon Labs, who make the CP210x chip on the C1's USB adapter
ENV_DIR = Path.home() / ".classbot-lidar-view"


class LidarError(Exception):
    """Something the person running the test can act on."""


# --- the lidar ---


def parse_sample(data: bytes) -> tuple[bool, float, float] | None:
    """New turn or not, degrees clockwise, meters (0 for no echo). None if out of step."""
    first, second = data[0], data[1]
    if (first & 1) == (first >> 1 & 1) or not second & 1:
        return None
    degrees = ((second >> 1) | data[2] << 7) / 64
    if degrees > 361:
        return None
    return bool(first & 1), degrees, (data[3] | data[4] << 8) / 4000


def model_name(model: int) -> str:
    """The C1 reports 0x41. Families are numbered as in Slamtec's own SDK."""
    family, sub = model >> 4, model & 0xF
    for letter, base in (("M", 12), ("T", 9), ("S", 6), ("C", 4)):
        if family >= base:
            return f"RPLIDAR {letter}{family - base + 1}M{sub}"
    return f"RPLIDAR A{family}M{sub}"


class C1:
    """One lidar on an open serial port."""

    def __init__(self, port) -> None:
        self._port = port
        self._buffer = bytearray()
        self._turn: list[tuple[float, float]] | None = None  # None until a turn begins
        self._angle = 0.0
        self._seen: Counter = Counter()
        self._raw = b""
        self.misread = 0  # turns thrown away because bytes were lost

    def start(self) -> dict:
        """Ask what it is and how it feels, then start it turning."""
        self._port.write(STOP)  # it may still be scanning from last time
        time.sleep(0.1)
        self._port.reset_input_buffer()
        info = self._ask(INFO, INFO_REPLY, 20)
        health = self._ask(HEALTH, HEALTH_REPLY, 3)
        self._port.write(SCAN)
        self._find(SCAN_REPLY, 2.0)
        return {
            "model": model_name(info[0]),
            "firmware": f"{info[2]}.{info[1]:02d}",
            "health": health[0],
            "error": health[1] | health[2] << 8,
        }

    def read_turn(self, timeout_s: float) -> list[tuple[float, float]]:
        """One full turn: degrees clockwise from its zero, and meters (0 for no echo).

        A turn ends where the angle passes zero. The lidar also flags the first sample of a
        turn, but the flag need not fall exactly on zero, so it is only counted.
        """
        self._seen = Counter(bytes=len(self._buffer))
        self._raw = bytes(self._buffer[-60:])
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            while len(self._buffer) >= SAMPLE * AGREE:
                ahead = [
                    parse_sample(self._buffer[i : i + SAMPLE])
                    for i in range(0, SAMPLE * AGREE, SAMPLE)
                ]
                if None in ahead:
                    # A byte was lost. Slide along until it fits, and drop this turn.
                    del self._buffer[0]
                    self._seen["skipped"] += 1
                    self.misread += self._turn is not None
                    self._turn = None
                    continue
                del self._buffer[:SAMPLE]
                flagged, angle, meters = ahead[0]
                self._seen["samples"] += 1
                self._seen["flags"] += flagged
                self._seen["echoes"] += meters > 0
                passed_zero = abs(angle - self._angle) > 180
                self._angle = angle
                done = None
                # The angle can waver as it passes zero, so a turn of a few samples is not one.
                if passed_zero and (self._turn is None or len(self._turn) >= 50):
                    done, self._turn = self._turn, []
                if self._turn is not None:
                    self._turn.append((angle % 360, meters))
                if done:
                    return done
            self._fill()
        raise LidarError(self._why_no_turn())

    def _why_no_turn(self) -> str:
        seen = self._seen
        if not seen["bytes"]:
            return (
                "The lidar answered but is not sending measurements. If it is not spinning, it "
                "may not be getting enough power: plug it straight into the computer, not a hub."
            )
        return (
            "The lidar is sending data, but this program could not make a full turn out of it. "
            f"Please send this line to Claude: {seen['bytes']} bytes, {seen['samples']} samples, "
            f"{seen['skipped']} skipped, {seen['flags']} flags, {seen['echoes']} echoes, "
            f"last angle {self._angle:.1f}, data {self._raw.hex()}"
        )

    def close(self) -> None:
        # Without STOP it would keep spinning. An error here means it is already unplugged.
        with contextlib.suppress(Exception):
            self._port.write(STOP)
            self._port.flush()
        with contextlib.suppress(Exception):
            self._port.close()

    def _ask(self, request: bytes, reply: bytes, size: int) -> bytes:
        self._port.write(request)
        self._find(reply, 1.0)
        return self._take(size, 1.0)

    def _find(self, reply: bytes, timeout_s: float) -> None:
        deadline = time.monotonic() + timeout_s
        while (at := self._buffer.find(reply)) < 0:
            if time.monotonic() > deadline:
                raise LidarError(
                    "The port opened, but nothing on it answers like an RPLIDAR C1. Check the "
                    "cable between the lidar and its USB adapter, and that this is its port."
                )
            self._fill()
        del self._buffer[: at + len(reply)]

    def _take(self, count: int, timeout_s: float) -> bytes:
        deadline = time.monotonic() + timeout_s
        while len(self._buffer) < count:
            if time.monotonic() > deadline:
                raise LidarError("The lidar stopped in the middle of an answer. Trying again.")
            self._fill()
        got = bytes(self._buffer[:count])
        del self._buffer[:count]
        return got

    def _fill(self) -> None:
        try:
            got = self._port.read(max(1, self._port.in_waiting))
        except Exception as exc:
            raise LidarError(f"Lost the connection. Was it unplugged? ({exc})") from exc
        self._buffer += got
        self._seen["bytes"] += len(got)
        self._raw = (self._raw + got)[-60:]  # only for explaining a failure


# --- finding and opening it ---


def usb_ports() -> list:
    """USB serial ports, each device once. (A Mac with an extra driver can show one twice.)"""
    from serial.tools import list_ports

    found = {}
    for port in sorted(list_ports.comports(), key=lambda p: p.device):
        if port.vid is not None:
            found.setdefault(port.location or port.device, port)
    return list(found.values())


def choose_port(ports: list) -> str:
    likely = [p for p in ports if p.vid == USB_CHIP]
    if len(likely) == 1:
        return likely[0].device
    if not ports:
        raise LidarError(
            "No USB serial device found. Check that the lidar's USB adapter is plugged in, and "
            "try another USB cable: some only charge and carry no data."
        )
    # Do not guess: another device here could be the robot's motor controller.
    names = ", ".join(p.device for p in likely or ports)
    raise LidarError(
        f"Not sure which port is the lidar. Start again with --port and one of: {names}"
    )


def open_port(name: str, baud: int):
    import serial

    port = serial.Serial()
    port.port, port.baudrate, port.timeout = name, baud, 0.05
    port.dtr = False  # as Slamtec's SDK does. On some of their adapters it holds the motor
    try:
        port.open()
    except (OSError, ValueError) as exc:
        hint = ""
        if "ermission" in str(exc):
            hint = " Run: sudo usermod -aG dialout $USER, then log out and in again."
        elif "busy" in str(exc) or "lock" in str(exc):
            hint = " Another program is using it. Close that program."
        raise LidarError(f"Could not open {name}.{hint} ({exc})") from exc
    return port


def need_pyserial() -> None:
    """Make sure pyserial is there. If not, install a private copy and start again with it."""
    try:
        import serial  # noqa: F401
        import serial.tools.list_ports  # noqa: F401

        return
    except ImportError:
        pass
    windows = os.name == "nt"
    python = ENV_DIR / ("Scripts/python.exe" if windows else "bin/python")
    if Path(sys.prefix) == ENV_DIR:
        sys.exit(f"pyserial did not install. Delete {ENV_DIR} and try again.")
    ready = (
        python.exists()
        and not subprocess.run(
            [str(python), "-c", "import serial"], capture_output=True, check=False
        ).returncode
    )
    if not ready:
        print(f"This needs the small pyserial package. It will go in {ENV_DIR}, nowhere else.")
        if sys.stdin.isatty() and input("Install it now? [Y/n] ").strip().lower() in ("n", "no"):
            sys.exit("Not installed. You can also run: pip install pyserial")
        try:
            subprocess.run([sys.executable, "-m", "venv", str(ENV_DIR)], check=True)
            subprocess.run([str(python), "-m", "pip", "install", "-q", "pyserial"], check=True)
        except (OSError, subprocess.CalledProcessError):
            sys.exit(
                "Could not install it. Check the internet connection and try again. On the "
                "Jetson you can run this instead: sudo apt install python3-serial"
            )
    command = [str(python), os.path.abspath(__file__), *sys.argv[1:]]
    if windows:
        sys.exit(subprocess.run(command, check=False).returncode)
    os.execv(command[0], command)


# --- a pretend lidar, for --demo and the tests ---


class PretendPort:
    """Speaks the C1's protocol. It sits in a room with some furniture and a person walking."""

    BOXES = [  # x to the right, y ahead: left, bottom, right, top, in meters
        (-2.6, -1.9, 3.4, 2.7),  # the walls, seen from inside
        (1.2, 0.9, 1.9, 1.5),
        (-1.9, -1.2, -1.3, -0.4),
        (0.6, -1.5, 1.0, -1.1),
    ]

    def __init__(self, real_time: bool = True) -> None:
        self._out = bytearray()
        self._real_time = real_time
        self._scanning = False
        self._began = 0.0
        self._sent = 0
        self.closed = False

    def write(self, data: bytes) -> None:
        self._scanning = data == SCAN
        if data == INFO:
            self._out += INFO_REPLY + bytes([0x41, 1, 1, 18]) + bytes(16)
        elif data == HEALTH:
            self._out += HEALTH_REPLY + bytes(3)
        elif data == SCAN:
            self._out += SCAN_REPLY
            self._began, self._sent = time.monotonic(), 0

    @property
    def in_waiting(self) -> int:
        return len(self._out)

    def read(self, count: int) -> bytes:
        if self._scanning:
            if self._real_time:
                time.sleep(0.02)
                due = int((time.monotonic() - self._began) * SAMPLES_PER_S)
            else:
                due = self._sent + 100
            for i in range(self._sent, due):
                self._out += self._sample(i)
            self._sent = due
            count = len(self._out)
        got = bytes(self._out[:count])
        del self._out[:count]
        return got

    def reset_input_buffer(self) -> None:
        self._out.clear()

    def flush(self) -> None:
        pass

    def close(self) -> None:
        self.closed = True

    def _sample(self, i: int) -> bytes:
        step = i % 500  # 500 samples a turn is ten turns a second
        degrees = step * 0.72
        walk = i / SAMPLES_PER_S * 0.5
        person = (1.1 * math.sin(walk), 1.4 + 0.5 * math.cos(walk * 0.7))
        meters = self.distance(math.radians(degrees), person)
        meters = 0.0 if random.random() < 0.02 else meters + random.gauss(0, 0.006)
        return encode_sample(degrees, meters, step == 0)

    def distance(self, angle: float, person: tuple[float, float]) -> float:
        dx, dy = math.sin(angle), math.cos(angle)
        hits = []
        for left, bottom, right, top in self.BOXES:
            for wall, along, across, low, high in (
                (left, dx, dy, bottom, top),
                (right, dx, dy, bottom, top),
                (bottom, dy, dx, left, right),
                (top, dy, dx, left, right),
            ):
                if abs(along) > 1e-9 and wall / along > 0:
                    if low <= wall / along * across <= high:
                        hits.append(wall / along)
        ahead = person[0] * dx + person[1] * dy
        aside = abs(person[0] * dy - person[1] * dx)
        if ahead > 0 and aside < 0.18:
            hits.append(ahead - math.sqrt(0.18**2 - aside**2))
        return min(hits)


def encode_sample(degrees: float, meters: float, begins: bool) -> bytes:
    angle, distance = round(degrees * 64), max(0, round(meters * 4000))
    first = 15 << 2 | (0b01 if begins else 0b10)
    return bytes([first, (angle & 0x7F) << 1 | 1, angle >> 7, distance & 0xFF, distance >> 8])


# --- what the view shows ---


def nearest(points: list[tuple[float, float]]) -> tuple[float, float] | None:
    """The closest thing, passing over a lone speck that neither neighbor agrees with."""
    best = None
    for i, (degrees, meters) in enumerate(points):
        around = (points[i - 1][1], points[(i + 1) % len(points)][1])
        if min(abs(meters - m) for m in around) < 0.1 and (best is None or meters < best[1]):
            best = (degrees, meters)
    return best


def judge(info: dict, hz: float, samples: int, echoes: int, turns: int, misread: int) -> list:
    """The checks beside the picture: name, "good", "warn" or "bad", and what to know."""
    health = info["health"]
    checks = [
        ["Connected", "good", f"{info['model']}, firmware {info['firmware']}"],
        [
            "Its own health check",
            ("good", "warn", "bad")[min(health, 2)],
            "It reports no problems"
            if health == 0
            else f"It reports a {'warning' if health == 1 else 'fault'} (code {info['error']}). "
            "Unplug it for a few seconds and try again.",
        ],
    ]
    if not info["model"].startswith("RPLIDAR C1"):
        checks[0][1:] = ["warn", f"This is a {info['model']}, not a C1"]
    good = HZ_OK[0] <= hz <= HZ_OK[1]
    note = "" if good else ". Expected 8 to 12. Low power can slow it down."
    checks.append(["Spinning", "good" if good else "warn", f"{hz:.1f} turns a second{note}"])
    rate = samples * hz
    good = rate >= SAMPLES_PER_S * 0.8
    note = "" if good else f". Expected about {SAMPLES_PER_S:,}."
    checks.append(["Measuring", "good" if good else "warn", f"{rate:,.0f} a second{note}"])
    share = echoes / samples if samples else 0
    note = "" if share >= 0.3 else ". Is something covering it, or is the room very open?"
    checks.append(["Echoes", "warn" if note else "good", f"{share:.0%} came back{note}"])
    lost = misread / max(1, turns + misread)
    note = "" if lost < 0.02 else ". Try another USB cable or port."
    checks.append(["Clean data", "warn" if note else "good", f"{lost:.1%} of turns lost{note}"])
    return checks


class Watcher:
    """Reads the lidar in its own thread and keeps the newest turn for the page."""

    WINDOW = 20  # turns that the speed is averaged over

    def __init__(self, opener, demo: bool = False) -> None:
        self._open = opener
        self._demo = demo
        self._stop = threading.Event()
        self._news = threading.Condition()
        self._number = 0
        self._found = ""
        self._latest: dict = {"state": "starting", "demo": demo}
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        """Returns once the lidar has been told to stop spinning."""
        self._stop.set()
        self._thread.join(8)
        with self._news:
            self._news.notify_all()

    @property
    def stopped(self) -> bool:
        return self._stop.is_set()

    def after(self, number: int, timeout_s: float) -> tuple[int, dict]:
        """The newest turn, waiting a while if number is already the newest."""
        with self._news:
            self._news.wait_for(lambda: self._number > number or self.stopped, timeout_s)
            return self._number, self._latest

    def _show(self, **latest) -> None:
        with self._news:
            self._latest = {"demo": self._demo, **latest}
            self._number += 1
            self._news.notify_all()

    def _run(self) -> None:
        said = None
        while not self._stop.is_set():
            try:
                self._watch()
            except LidarError as exc:
                self._show(state="error", message=str(exc))
                kind = str(exc).partition(":")[0]  # the rest can differ every time
                if kind != said:
                    print(f"\n!!  {exc}\n    Trying again every 2 seconds. Ctrl-C to quit.")
                said = kind
                self._stop.wait(2)
            else:
                said = None

    def _watch(self) -> None:
        lidar = C1(self._open())
        try:
            info = lidar.start()
            found = f"Found it: {info['model']}, firmware {info['firmware']}. Starting to spin."
            if found != self._found:  # say it once, not on every try
                print(found)
                self._found = found
            times: deque[float] = deque(maxlen=self.WINDOW + 1)
            turns = 0
            while not self._stop.is_set():
                turn = lidar.read_turn(2.0 if turns else 10.0)  # it takes a moment to spin up
                turns += 1
                times.append(time.monotonic())
                if len(times) < 3:
                    continue
                hz = (len(times) - 1) / (times[-1] - times[0])
                points = [p for p in turn if p[1] >= MIN_M]
                checks = judge(info, hz, len(turn), len(points), turns, lidar.misread)
                if len(times) == self.WINDOW + 1 and turns == self.WINDOW + 1:
                    for name, state, note in checks:
                        print(f"  {'ok  ' if state == 'good' else 'LOOK'}  {name}: {note}")
                self._show(
                    state="live",
                    settled=turns > self.WINDOW,
                    points=[[round(d, 2), round(m, 3)] for d, m in points],
                    nearest=nearest(points),
                    checks=checks,
                )
        finally:
            lidar.close()


# --- the page ---


def make_server(watcher: Watcher, port: int = 0) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/":
                self._start("text/html; charset=utf-8")
                self.wfile.write(PAGE.encode())
            elif self.path == "/turns":
                self._start("text/event-stream")
                with contextlib.suppress(OSError):  # the page was closed
                    self._send_turns()
            else:
                self.send_error(404)

        def _start(self, kind: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

        def _send_turns(self) -> None:
            number = -1
            while not watcher.stopped:
                number, latest = watcher.after(number, 1.0)
                self.wfile.write(f"data: {json.dumps(latest)}\n\n".encode())
                self.wfile.flush()

        def log_message(self, *args) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    return server


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Lidar live view</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="data:,">
<style>
:root { color-scheme: light dark; --page:#f5f5f5; --surface:#fff; --ink:#191919; --soft:#666;
  --grid:#e7e7e7; --line:rgba(11,11,11,.1); --dot:#257de0;
  --good:#0aac23; --warn:#fbb315; --bad:#dc3c3d; }
@media (prefers-color-scheme: dark) { :root { --page:#101010; --surface:#191919; --ink:#efefef;
  --soft:#9c9c9c; --grid:#303030; --line:rgba(255,255,255,.1); --dot:#338ced; } }
* { box-sizing:border-box; }
body { margin:0; height:100vh; display:grid; grid-template-columns:minmax(0,1fr) 340px;
  background:var(--page); color:var(--ink); font:15px/1.4 system-ui,sans-serif; }
#stage { position:relative; min-height:0; background:var(--surface);
  border-right:1px solid var(--line); }
canvas { position:absolute; inset:0; width:100%; height:100%; }
#tip { position:absolute; pointer-events:none; padding:4px 8px; border-radius:6px;
  white-space:nowrap; background:var(--ink); color:var(--surface); font-size:13px; }
#banner { position:absolute; left:50%; top:50%; transform:translate(-50%,-50%);
  width:min(440px,86%); padding:18px 20px; border-radius:10px;
  background:var(--surface); border:1px solid var(--line);
  box-shadow:0 6px 30px rgba(0,0,0,.15); }
[hidden] { display:none !important; }
aside { padding:20px; overflow:auto; }
h1 { font-size:18px; margin:0 0 2px; } h2 { font-size:13px; color:var(--soft); margin:22px 0 6px;
  font-weight:600; }
p { margin:0; } .soft { color:var(--soft); font-size:13px; }
#near { font-size:34px; font-weight:650; line-height:1.15; font-variant-numeric:tabular-nums; }
ul { list-style:none; margin:0; padding:0; }
li { display:grid; grid-template-columns:22px 1fr; padding:5px 0; }
.mark { width:16px; height:16px; border-radius:50%; margin-top:3px; font:700 11px/16px system-ui;
  text-align:center; color:#fff; } .good { background:var(--good); } .bad { background:var(--bad); }
.warn { background:var(--warn); color:#0b0b0b; }
table { width:100%; border-collapse:collapse; font-variant-numeric:tabular-nums; }
td { padding:3px 0; border-bottom:1px solid var(--line); } td:last-child { text-align:right; }
.row { display:flex; flex-wrap:wrap; gap:8px; margin-top:14px; }
button, select { font:inherit; font-size:14px; padding:6px 10px; border-radius:7px; cursor:pointer;
  border:1px solid var(--line); background:var(--surface); color:var(--ink); }
button[aria-pressed=true] { background:var(--ink); color:var(--surface); }
@media (max-width:760px) { body { display:block; height:auto; } #stage { height:100vw; } }
</style></head><body>
<div id="stage"><canvas id="view" role="img"
 aria-label="Top-down map of what the lidar sees. The table lists distances by direction."></canvas>
 <div id="tip" hidden></div>
 <div id="banner" role="status"><b id="btitle">Starting the lidar</b>
 <p id="btext" class="soft">It takes a few seconds to spin up.</p></div></div>
<aside>
 <h1 id="title">Lidar live view</h1>
 <p class="soft" id="sub">Looking down from above, with the lidar in the middle.</p>
 <div class="row"><button id="pause" aria-pressed="false">Pause</button>
  <button id="trail" aria-pressed="false">Show last second</button>
  <select id="zoom" aria-label="How far the map reaches"><option value="0">Zoom: auto</option>
  <option value="1">1 m</option><option value="2">2 m</option><option value="4">4 m</option>
  <option value="8">8 m</option><option value="12">12 m</option></select>
  <button id="units">Use feet</button></div>
 <h2>Nearest thing</h2><p id="near">&ndash;</p><p class="soft" id="where">&nbsp;</p>
 <h2>Checks</h2><ul id="checks"></ul>
 <h2>Nearest by direction</h2><table><tbody id="table"></tbody></table>
 <h2>Try this</h2><p class="soft">Hold your hand about 30 cm (1 ft) from the lidar and move it
  around. The ring should follow your hand. The side of the lidar where the angle reads 0&deg; is
  its front, which you need to know before mounting it.</p>
 <h2>To stop</h2><p class="soft">Press Ctrl-C in the terminal window. Closing this page leaves the
  lidar spinning.</p>
</aside>
<script>
"use strict";
const $ = id => document.getElementById(id);
const canvas = $("view"), g = canvas.getContext("2d");
const STEPS = [1, 2, 3, 4, 6, 8, 12, 16];
const SIDES = ["Front (0\u00b0)", "Front right (45\u00b0)", "Right (90\u00b0)",
  "Back right (135\u00b0)", "Back (180\u00b0)", "Back left (225\u00b0)", "Left (270\u00b0)",
  "Front left (315\u00b0)"];
let latest = null, past = [], paused = false, trail = false, feet = false;
let reach = 4, smallerSince = 0, mouse = null, drawing = false;

const show = m => feet ? (m / 0.3048).toFixed(1) + " ft" : m.toFixed(2) + " m";
const color = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

function autoReach(points) {
  if (+$("zoom").value) return void (reach = +$("zoom").value);
  if (!points.length) return;
  const far = points.map(p => p[1]).sort((a, b) => a - b)[Math.floor(points.length * 0.97)];
  const want = STEPS.find(s => s >= far * 1.05) || 16;
  // Zoom out at once, but in only after two calm seconds, so the map does not flicker.
  if (want >= reach) { reach = want; smallerSince = 0; }
  else if (!smallerSince) smallerSince = performance.now();
  else if (performance.now() - smallerSince > 2000) { reach = want; smallerSince = 0; }
}

function draw() {
  drawing = false;
  const w = canvas.clientWidth, h = canvas.clientHeight, r = devicePixelRatio || 1;
  if (canvas.width !== Math.round(w * r) || canvas.height !== Math.round(h * r)) {
    canvas.width = Math.round(w * r); canvas.height = Math.round(h * r);
  }
  g.setTransform(r, 0, 0, r, 0, 0);
  g.clearRect(0, 0, w, h);
  const cx = w / 2, cy = h / 2, scale = (Math.min(w, h) / 2 - 34) / reach;
  const at = ([deg, m]) => [cx + Math.sin(deg * Math.PI / 180) * m * scale,
                            cy - Math.cos(deg * Math.PI / 180) * m * scale];
  // Rings at round distances in the unit being shown.
  const unit = feet ? 0.3048 : 1, limit = reach / unit;
  const step = [0.25, 0.5, 1, 2, 5, 10].find(s => limit / s <= 5) || 10;
  g.lineWidth = 1; g.strokeStyle = color("--grid"); g.fillStyle = color("--soft");
  g.font = "12px system-ui, sans-serif"; g.textAlign = "left"; g.textBaseline = "middle";
  const labels = [];
  for (let d = step; d <= limit + 1e-6; d += step) {
    g.beginPath(); g.arc(cx, cy, d * unit * scale, 0, 7); g.stroke();
    labels.push([+d.toFixed(2) + (feet ? " ft" : " m"), d * unit * scale]);
  }
  const edge = reach * scale;
  g.beginPath(); g.moveTo(cx - edge, cy); g.lineTo(cx + edge, cy);
  g.moveTo(cx, cy - edge); g.lineTo(cx, cy + edge); g.stroke();
  g.textAlign = "center";
  g.fillText("0\u00b0 front", cx, cy - edge - 16); g.fillText("180\u00b0", cx, cy + edge + 16);
  g.save(); g.translate(cx + edge + 16, cy); g.rotate(Math.PI / 2); g.fillText("90\u00b0", 0, 0);
  g.restore();
  g.save(); g.translate(cx - edge - 16, cy); g.rotate(-Math.PI / 2); g.fillText("270\u00b0", 0, 0);
  g.restore();

  g.save(); g.beginPath(); g.rect(0, 0, w, h); g.clip();
  g.fillStyle = color("--dot");
  const turns = trail ? past : past.slice(-1);
  turns.forEach((points, i) => {
    const newest = i === turns.length - 1, size = newest ? 2.2 : 1.4;
    g.globalAlpha = newest ? 1 : 0.12 + 0.2 * i / turns.length;
    for (const p of points) {
      const [x, y] = at(p);
      g.beginPath(); g.arc(x, y, size, 0, 7); g.fill();
    }
  });
  g.restore(); g.globalAlpha = 1;

  // Ring labels go over the dots, on a patch of background, so they stay readable.
  g.textAlign = "center";
  for (const [text, radius] of labels) {
    const x = cx + radius * Math.SQRT1_2, y = cy + radius * Math.SQRT1_2;
    const wide = g.measureText(text).width + 6;
    g.globalAlpha = 0.85; g.fillStyle = color("--surface");
    g.fillRect(x - wide / 2, y - 8, wide, 16);
    g.globalAlpha = 1; g.fillStyle = color("--soft"); g.fillText(text, x, y);
  }
  // The lidar itself, with a pointer toward its zero.
  g.fillStyle = color("--ink");
  g.beginPath(); g.arc(cx, cy, 6, 0, 7); g.fill();
  g.beginPath(); g.moveTo(cx, cy - 15);
  g.lineTo(cx - 5, cy - 7); g.lineTo(cx + 5, cy - 7); g.fill();

  const near = latest && latest.nearest;
  if (near) {
    const [x, y] = at(near);
    g.strokeStyle = color("--ink"); g.lineWidth = 2;
    g.beginPath(); g.arc(x, y, 10, 0, 7); g.stroke();
  }
  hover(at);
}

function hover(at) {
  let best = null, gap = 16;
  if (mouse && past.length) for (const p of past[past.length - 1]) {
    const [x, y] = at(p), d = Math.hypot(x - mouse[0], y - mouse[1]);
    if (d < gap) { gap = d; best = [p, x, y]; }
  }
  $("tip").hidden = !best;
  if (!best) return;
  const [p, x, y] = best;
  $("tip").textContent = `${show(p[1])} at ${p[0].toFixed(0) % 360}\u00b0`;
  $("tip").style.left = Math.min(x + 12, canvas.clientWidth - 130) + "px";
  $("tip").style.top = Math.max(y - 34, 4) + "px";
  g.fillStyle = color("--ink"); g.beginPath(); g.arc(x, y, 4, 0, 7); g.fill();
}

function redraw() { if (!drawing) { drawing = true; requestAnimationFrame(draw); } }

function side(deg) { return Math.round(deg / 45) % 8; }

function panel() {
  if (!latest || !latest.checks) return;
  const near = latest.nearest;
  $("near").textContent = near ? show(near[1]) : "Nothing";
  $("where").textContent = near
    ? `at ${near[0].toFixed(0) % 360}\u00b0, ${SIDES[side(near[0])].split(" (")[0].toLowerCase()}`
    : "No echoes nearby";
  $("checks").replaceChildren(...latest.checks.map(([name, state, note]) => {
    const li = document.createElement("li"), mark = document.createElement("span");
    const settling = !latest.settled && state !== "good";
    mark.className = "mark " + (settling ? "" : state);
    mark.textContent = settling ? "" : { good: "\u2713", warn: "!", bad: "\u00d7" }[state];
    const text = document.createElement("div"), small = document.createElement("div");
    text.textContent = name; small.className = "soft";
    small.textContent = settling ? "Checking" : note;
    text.append(small); li.append(mark, text); return li;
  }));
  const least = Array(8).fill(Infinity);
  for (const [deg, m] of latest.points) least[side(deg)] = Math.min(least[side(deg)], m);
  $("table").replaceChildren(...SIDES.map((name, i) => {
    const tr = document.createElement("tr");
    tr.insertCell().textContent = name;
    tr.insertCell().textContent = least[i] < Infinity ? show(least[i]) : "nothing";
    return tr;
  }));
}

function banner(title, text) {
  $("banner").hidden = !title;
  if (title) { $("btitle").textContent = title; $("btext").textContent = text; }
}

const feed = new EventSource("/turns");
feed.onmessage = event => {
  const turn = JSON.parse(event.data);
  if (turn.demo) {
    $("title").textContent = "Lidar live view (demo)";
    $("sub").textContent = "Pretend data. No lidar is being read.";
  }
  if (turn.state === "error") {
    past = []; latest = null; banner("Problem with the lidar", turn.message);
  }
  if (turn.state === "starting") banner("Starting the lidar", "It takes a few seconds to spin up.");
  if (turn.state === "live") {
    banner("");
    if (paused) return;
    latest = turn; past.push(turn.points); past = past.slice(-10);
    autoReach(turn.points); panel();
  }
  redraw();
};
feed.onerror = () => banner("The test program has stopped",
  "Start it again in the terminal, then use the page it opens.");

const flip = (id, on) => $(id).setAttribute("aria-pressed", on);
$("pause").onclick = () => { paused = !paused; flip("pause", paused); };
$("trail").onclick = () => { trail = !trail; flip("trail", trail); redraw(); };
$("units").onclick = () => { feet = !feet;
  $("units").textContent = feet ? "Use meters" : "Use feet";
  panel(); redraw(); };
$("zoom").onchange = () => { autoReach(latest ? latest.points : []); redraw(); };
canvas.onmousemove = e => { mouse = [e.offsetX, e.offsetY]; redraw(); };
canvas.onmouseleave = () => { mouse = null; redraw(); };
addEventListener("resize", redraw);
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", redraw);
redraw();
</script></body></html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", help="the lidar's serial port, if it is not found by itself")
    parser.add_argument("--baud", type=int, default=BAUD, help=f"default {BAUD}, right for a C1")
    parser.add_argument("--list", action="store_true", help="list the serial ports and stop")
    parser.add_argument("--demo", action="store_true", help="pretend data, no lidar needed")
    parser.add_argument("--no-browser", action="store_true", help="only print the address")
    parser.add_argument("--web-port", type=int, default=0, help="default: any free one")
    args = parser.parse_args()

    if not args.demo:
        need_pyserial()
    if args.list:
        for port in usb_ports():
            note = "   <- probably the lidar" if port.vid == USB_CHIP else ""
            print(f"{port.device}   {port.description}{note}")
        if not usb_ports():
            print("No USB serial devices found.")
        return

    def opener():
        if args.demo:
            return PretendPort()
        name = args.port or choose_port(usb_ports())
        return open_port(name, args.baud)

    watcher = Watcher(opener, args.demo)
    server = make_server(watcher, args.web_port)
    address = f"http://127.0.0.1:{server.server_port}/"
    print(f"Live view: {address}\nPress Ctrl-C here to stop the lidar and quit.")
    watcher.start()
    if not args.no_browser:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        print("\nStopping the lidar.")
        watcher.stop()
        server.server_close()


if __name__ == "__main__":
    main()
