"""The RPLIDAR C1 bench test, against a pretend lidar that speaks its protocol."""

import importlib.util
import json
import threading
import types
import urllib.request
from pathlib import Path

import pytest

PATH = Path(__file__).parent.parent / "scripts" / "lidar_view.py"
spec = importlib.util.spec_from_file_location("lidar_view", PATH)
view = importlib.util.module_from_spec(spec)
spec.loader.exec_module(view)


class ScriptedPort(view.PretendPort):
    """Sends the given bytes once scanning starts."""

    def __init__(self, stream, model=0x41):
        super().__init__()
        self.stream, self.model, self.sent = stream, model, []

    def write(self, data):
        self.sent.append(data)
        if data == view.SCAN:
            self._out += view.SCAN_REPLY + self.stream
        else:
            super().write(data)


def circle(**odd):
    """One turn with an echo at 1 m every 5 degrees, except where told otherwise."""
    return b"".join(view.encode_sample(d, odd.get(f"at{d}", 1.0), d == 0) for d in range(0, 360, 5))


def test_it_reads_what_the_lidar_is_and_one_whole_turn():
    port = ScriptedPort(circle()[-75:] + circle(at90=2.0, at180=0.0) + circle())
    lidar = view.C1(port)
    info = lidar.start()
    assert (info["model"], info["firmware"], info["health"]) == ("RPLIDAR C1M1", "1.01", 0)
    turn = dict(lidar.read_turn(0.3))
    assert len(turn) == 72
    assert (turn[90], turn[180], turn[270]) == (2.0, 0.0, 1.0)
    lidar.close()
    assert port.sent[-1] == view.STOP and port.closed


def test_left_over_bytes_before_an_answer_are_skipped():
    port = ScriptedPort(circle())
    port.reset_input_buffer = lambda: port._out.extend(circle()[:33])
    lidar = view.C1(port)
    assert lidar.start()["model"] == "RPLIDAR C1M1"


@pytest.mark.parametrize("lost", range(50, 60))
def test_a_turn_with_a_lost_byte_is_dropped_and_counted(lost):
    whole = circle()
    damaged = whole[:lost] + whole[lost + 1 :]
    lidar = view.C1(ScriptedPort(whole * 2 + damaged + whole * 3))
    lidar.start()
    turns = [lidar.read_turn(0.3) for _ in range(3)]
    assert all(len(t) == 72 and {m for _, m in t} == {1.0} for t in turns)
    assert lidar.misread == 1


@pytest.mark.parametrize("late", [-3, -1, 1, 3])
def test_the_flag_for_a_new_turn_need_not_fall_on_zero(late):
    turn = b"".join(view.encode_sample(i * 5, 1.0, i == late % 72) for i in range(72))
    lidar = view.C1(ScriptedPort(turn * 4))
    lidar.start()
    assert [len(lidar.read_turn(0.3)) for _ in range(2)] == [72, 72]


def test_data_it_cannot_use_is_described():
    lidar = view.C1(ScriptedPort(bytes(100)))
    lidar.start()
    with pytest.raises(view.LidarError, match="100 bytes, 0 samples, .* data 0000"):
        lidar.read_turn(0.1)


def test_silence_is_explained():
    lidar = view.C1(ScriptedPort(b""))
    lidar.start()
    with pytest.raises(view.LidarError, match="not sending measurements"):
        lidar.read_turn(0.1)


def port(device, vid):
    return types.SimpleNamespace(device=device, vid=vid)


def test_it_only_picks_a_port_it_is_sure_of():
    lidar, motors = port("/dev/ttyUSB0", view.USB_CHIP), port("/dev/ttyACM0", 0x03EB)
    assert view.choose_port([motors, lidar]) == "/dev/ttyUSB0"
    with pytest.raises(view.LidarError, match="No USB serial"):
        view.choose_port([])
    with pytest.raises(view.LidarError, match="--port .*ttyACM0"):
        view.choose_port([motors])
    with pytest.raises(view.LidarError, match="ttyUSB0, /dev/ttyUSB1"):
        view.choose_port([lidar, port("/dev/ttyUSB1", view.USB_CHIP), motors])


def test_nearest_passes_over_a_lone_speck():
    points = [(0, 2.0), (1, 0.2), (2, 2.0), (3, 0.5), (4, 0.51), (5, 2.0)]
    assert view.nearest(points) == (3, 0.5)
    assert view.nearest([]) is None


def states(**changes):
    info = {"model": "RPLIDAR C1M1", "firmware": "1.01", "health": 0, "error": 0}
    info.update({k: changes.pop(k) for k in list(changes) if k in info})
    given = {"hz": 10.0, "samples": 500, "echoes": 450, "turns": 100, "misread": 0} | changes
    return {name: state for name, state, _ in view.judge(info, **given)}


def test_the_checks_flag_what_is_wrong():
    assert set(states().values()) == {"good"}
    assert states(health=2)["Its own health check"] == "bad"
    assert states(model="RPLIDAR A2M8")["Connected"] == "warn"
    assert states(hz=5.0)["Spinning"] == "warn"
    assert states(samples=200, echoes=180)["Measuring"] == "warn"
    assert states(echoes=50)["Echoes"] == "warn"
    assert states(misread=10)["Clean data"] == "warn"


def test_the_page_gets_live_turns_and_the_lidar_is_stopped_at_the_end():
    port = view.PretendPort(real_time=False)
    watcher = view.Watcher(lambda: port, demo=True)
    server = view.make_server(watcher)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    watcher.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        with urllib.request.urlopen(base + "/", timeout=5) as page:
            assert b"/turns" in page.read()
        with urllib.request.urlopen(base + "/turns", timeout=5) as feed:
            while True:
                line = feed.readline()
                if line.startswith(b"data: "):
                    turn = json.loads(line[6:])
                    if turn["state"] == "live":
                        break
        assert 400 < len(turn["points"]) <= 500
    finally:
        watcher.stop()
        server.shutdown()
        server.server_close()
    assert port.closed


def test_a_lidar_that_is_missing_at_first_is_picked_up_later(monkeypatch):
    tries = []

    def opener():
        tries.append(1)
        if len(tries) == 1:
            raise view.LidarError("not there")
        return view.PretendPort(real_time=False)

    watcher = view.Watcher(opener)
    monkeypatch.setattr(watcher._stop, "wait", lambda _: None)
    watcher.start()
    number, seen = 0, set()
    while "live" not in seen:
        number, latest = watcher.after(number, 5)
        seen.add(latest["state"])
    watcher.stop()
    assert len(tries) == 2
