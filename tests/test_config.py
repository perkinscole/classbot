import shutil
from pathlib import Path

import pytest

from classbot.config import ConfigError, load_config

CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"


@pytest.fixture
def config_dir(tmp_path):
    """A scratch copy of the real config directory that a test can edit."""
    target = tmp_path / "config"
    shutil.copytree(CONFIG_DIR, target)
    return target


def load(profile, directory=CONFIG_DIR, env=None):
    return load_config(profile, directory, env or {})


def test_safety_defaults_match_spec_in_every_profile():
    for profile in ("sim", "robot"):
        safety = load(profile).safety
        assert safety.max_linear_mps == 0.30
        assert safety.max_angular_rps == 1.0
        assert safety.max_accel_mps2 == 0.3
        assert safety.heartbeat_timeout_ms == 300
        assert safety.obstacle_stop_m == 0.35
        assert safety.battery_low_v == 10.5
        assert safety.battery_critical_v == 9.9


def test_recognition_and_wander_are_off_in_every_profile():
    for profile in ("sim", "robot"):
        config = load(profile)
        assert config.vision.recognition_enabled is False
        assert config.behavior.wander_enabled is False


def test_ollama_is_on_localhost():
    assert load("sim").brain.ollama_url.startswith("http://127.0.0.1:")


def test_profiles_override_only_what_differs():
    sim, robot = load("sim"), load("robot")
    assert (sim.profile, sim.drive.driver, sim.face.fullscreen) == ("sim", "sim", False)
    assert (robot.profile, robot.drive.driver, robot.face.fullscreen) == ("robot", "roboclaw", True)
    assert robot.vision.driver == "csi"
    assert sim.robot == robot.robot
    assert sim.safety == robot.safety


def test_environment_overrides_one_value_with_the_right_type():
    env = {
        "CLASSBOT_HEARING__STT_MODEL": "small.en",
        "CLASSBOT_FACE__FULLSCREEN": "true",
        "CLASSBOT_BRAIN__HISTORY_TURNS": "4",
        "CLASSBOT_BRAIN__REPLY_TIMEOUT_S": "6.5",
        "CLASSBOT_CONFIG_DIR": "ignored-because-a-directory-is-passed",
        "UNRELATED": "x",
    }
    config = load("sim", env=env)
    assert config.hearing.stt_model == "small.en"
    assert config.face.fullscreen is True
    assert config.brain.history_turns == 4
    assert config.brain.reply_timeout_s == 6.5


@pytest.mark.parametrize(
    "env",
    [
        {"CLASSBOT_SAFETY__MAX_SPEED": "1"},
        {"CLASSBOT_NOPE__KEY": "1"},
        {"CLASSBOT_BRAIN__HISTORY_TURNS": "six"},
        {"CLASSBOT_FACE__FULLSCREEN": "maybe"},
        {"CLASSBOT_DRIVE__DRIVER": "warp"},
    ],
)
def test_bad_environment_override_is_an_error(env):
    with pytest.raises(ConfigError):
        load("sim", env=env)


def test_config_dir_comes_from_environment_when_not_passed(config_dir):
    (config_dir / "sim.toml").write_text('[robot]\nname = "Testbot"\n')
    config = load_config("sim", None, {"CLASSBOT_CONFIG_DIR": str(config_dir)})
    assert config.robot.name == "Testbot"


@pytest.mark.parametrize("profile", ["nope", "default", "../sim", ""])
def test_unknown_or_invalid_profile_is_an_error(profile):
    with pytest.raises(ConfigError):
        load(profile)


@pytest.mark.parametrize(
    "override",
    [
        "[safety]\nmax_speed = 1.0\n",  # unknown key
        "[warp]\nfactor = 9\n",  # unknown section
        '[safety]\nmax_linear_mps = "fast"\n',  # wrong type
        "[face]\nwidth = 800.5\n",  # float where an int is needed
        "[face]\nfullscreen = 1\n",  # int where a bool is needed
        '[vision]\ndriver = "telescope"\n',  # not an allowed choice
        "top = 1\n",  # not in a section
        "[safety\n",  # not valid TOML
    ],
)
def test_bad_profile_file_is_an_error(config_dir, override):
    (config_dir / "sim.toml").write_text(override)
    with pytest.raises(ConfigError):
        load("sim", config_dir)


def test_missing_key_in_default_is_an_error(config_dir):
    default = config_dir / "default.toml"
    default.write_text(default.read_text().replace("heartbeat_timeout_ms = 300\n", ""))
    with pytest.raises(ConfigError, match="heartbeat_timeout_ms"):
        load("sim", config_dir)


def test_missing_config_directory_is_an_error(tmp_path):
    with pytest.raises(ConfigError):
        load("sim", tmp_path)
