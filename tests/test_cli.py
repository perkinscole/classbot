import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from classbot.cli import main

CONFIG_DIR = str(Path(__file__).resolve().parents[1] / "config")


def test_run_sim_starts_and_exits_cleanly(caplog):
    with caplog.at_level("INFO", logger="classbot"):
        code = main(["run", "--profile", "sim", "--config-dir", CONFIG_DIR, "--duration", "0.05"])
    assert code == 0
    assert "stopped cleanly" in caplog.text


def test_run_with_unknown_profile_fails_with_a_message(capsys):
    assert main(["run", "--profile", "nope", "--config-dir", CONFIG_DIR]) == 2
    assert "unknown profile" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["run", "teleop"])
def test_the_robot_can_be_let_roam(command, caplog):
    args = [command, "--config-dir", CONFIG_DIR, "--wander", "--duration", "0.3"]
    with caplog.at_level("INFO", logger="classbot"):
        assert main(args) == 0
    assert "stopped cleanly" in caplog.text


def test_later_commands_say_they_are_not_implemented(capsys):
    assert main(["doctor", "--profile", "sim"]) == 2
    assert "not implemented yet" in capsys.readouterr().err


def test_no_command_is_a_usage_error():
    with pytest.raises(SystemExit) as exc:
        main([])
    assert exc.value.code == 2


@pytest.mark.skipif(os.name == "nt", reason="POSIX signals")
def test_run_exits_cleanly_on_sigterm():
    process = subprocess.Popen(
        [sys.executable, "-m", "classbot", "run", "--profile", "sim", "--config-dir", CONFIG_DIR],
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.monotonic() + 10
        line = ""
        while "started" not in line and time.monotonic() < deadline:
            line = process.stderr.readline()
        process.send_signal(signal.SIGTERM)
        _, rest = process.communicate(timeout=10)
    finally:
        process.kill()
    assert process.returncode == 0
    assert "stopped cleanly" in rest
