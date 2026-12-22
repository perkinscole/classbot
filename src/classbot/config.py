"""Loads config/default.toml, then a profile file, then environment overrides. SPEC section 9.

Every setting must be present in default.toml. There are no fallback values in code, so a
tunable number is never hidden here. Unknown sections and keys are errors, which catches typos.

Environment overrides are named CLASSBOT_<SECTION>__<KEY>, for example
CLASSBOT_HEARING__STT_MODEL=small.en.
"""

import os
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

ENV_PREFIX = "CLASSBOT_"
ENV_CONFIG_DIR = "CLASSBOT_CONFIG_DIR"


class ConfigError(Exception):
    """The configuration is missing, malformed, or has an unknown or mistyped value."""


def _choice(*choices: str) -> Any:
    return field(metadata={"choices": choices})


@dataclass(frozen=True)
class RobotConfig:
    name: str
    wheel_diameter_m: float
    track_width_m: float
    encoder_counts_per_rev: int
    front_m: float
    rear_m: float
    half_width_m: float


@dataclass(frozen=True)
class DriveConfig:
    port: str
    address: int
    baud: int
    serial_timeout_s: float
    retry_s: float
    odometry_hz: float
    battery_hz: float
    invert_left: bool
    invert_right: bool
    driver: str = _choice("sim", "roboclaw")


@dataclass(frozen=True)
class SafetyConfig:
    max_linear_mps: float
    max_angular_rps: float
    max_accel_mps2: float
    heartbeat_timeout_ms: int
    obstacle_stop_m: float
    battery_low_v: float
    battery_critical_v: float
    battery_hysteresis_v: float
    tick_ms: int
    stop_word: str
    stop_key: str
    clear_key: str


@dataclass(frozen=True)
class RangeConfig:
    period_ms: int
    stale_ms: int
    driver: str = _choice("none", "sim")


@dataclass(frozen=True)
class LidarConfig:
    lower_port: str
    upper_port: str
    baud: int
    turn_s: float
    scan_timeout_s: float
    retry_s: float
    stale_ms: int
    min_m: float
    lower_ahead_m: float
    lower_turned_deg: float
    lower_view_deg: float
    upper_ahead_m: float
    upper_turned_deg: float
    upper_view_deg: float
    driver: str = _choice("none", "sim", "rplidar")


@dataclass(frozen=True)
class SimConfig:
    room_file: str
    battery_v: float
    motor_lag_s: float


@dataclass(frozen=True)
class TeleopConfig:
    period_ms: int
    release_s: float
    linear_mps: float
    angular_rps: float
    stick_deadzone: float


@dataclass(frozen=True)
class VisionConfig:
    recognition_enabled: bool
    camera_index: int
    csi_sensor_id: int
    images_dir: str
    width: int
    height: int
    fps: int
    retry_s: float
    detector_model: str
    score_threshold: float
    nms_threshold: float
    track_min_iou: float
    lost_after_s: float
    face_width_m: float
    horizontal_fov_deg: float
    driver: str = _choice("webcam", "csi", "images")


@dataclass(frozen=True)
class HearingConfig:
    wake_words: str
    wake_distance_m: float
    wake_min_question_words: int
    talk_key: str
    mic_retry_s: float
    mic_device: str
    wav_in: str
    sample_rate: int
    chunk_ms: int
    vad_threshold: float
    vad_start_s: float
    vad_end_silence_s: float
    vad_preroll_s: float
    listen_timeout_s: float
    max_utterance_s: float
    stt_model: str
    stt_language: str
    stt_device: str
    stt_compute_type: str
    wake: str = _choice("word", "key")
    mic_driver: str = _choice("sounddevice", "wav")


@dataclass(frozen=True)
class BrainConfig:
    ollama_url: str
    model: str
    history_turns: int
    reply_timeout_s: float
    warmup_timeout_s: float
    max_sentences: int
    max_sentence_chars: int
    actions: str
    persona_file: str
    canned_lines_file: str
    jokes_file: str
    blocklist_file: str


@dataclass(frozen=True)
class VoiceConfig:
    piper_voice: str
    speaker_device: str
    wav_out: str
    level_interval_ms: int
    level_gain: float
    lead_in_ms: int
    lead_in_idle_s: float
    fade_ms: int
    speaker_driver: str = _choice("sounddevice", "wav")


@dataclass(frozen=True)
class FaceConfig:
    fullscreen: bool
    width: int
    height: int
    fps: int
    ease_rate_per_s: float
    ease_damping: float
    stretch_gain: float
    breath_period_s: float
    breath_amount: float
    tilt_max_deg: float
    supersample: int
    blink_min_s: float
    blink_max_s: float
    blink_duration_s: float
    glance_min_s: float
    glance_max_s: float
    glance_range: float
    follow_gain: float
    status_key: str
    quit_key: str


@dataclass(frozen=True)
class BehaviorConfig:
    wander_enabled: bool
    wander_after_s: float
    wander_period_ms: int
    wander_speed_mps: float
    wander_turn_rps: float
    wander_slow_m: float
    wander_turn_m: float
    wander_clear_m: float
    wander_turn_min_s: float
    wander_turn_max_s: float
    wander_person_m: float
    curve_margin_m: float
    curve_swing_margin_m: float
    curve_stop_m: float
    curve_turn_m: float
    curve_clear_m: float
    curve_memory_s: float
    curve_memory_m: float
    curve_whim_chance: float


@dataclass(frozen=True)
class Config:
    profile: str
    root: Path
    """The folder that holds config/. Relative paths in the config are resolved against it."""
    robot: RobotConfig
    drive: DriveConfig
    safety: SafetyConfig
    range: RangeConfig
    lidar: LidarConfig
    sim: SimConfig
    teleop: TeleopConfig
    vision: VisionConfig
    hearing: HearingConfig
    brain: BrainConfig
    voice: VoiceConfig
    face: FaceConfig
    behavior: BehaviorConfig


_SECTIONS: dict[str, type] = {
    f.name: f.type for f in fields(Config) if f.name not in ("profile", "root")
}


def find_config_dir(explicit: Path | None = None, env: Mapping[str, str] | None = None) -> Path:
    """Return the config directory: explicit, $CLASSBOT_CONFIG_DIR, ./config, or the checkout's."""
    env = os.environ if env is None else env
    if explicit is not None:
        candidates = [Path(explicit)]
    elif env.get(ENV_CONFIG_DIR):
        candidates = [Path(env[ENV_CONFIG_DIR])]
    else:
        candidates = [Path.cwd() / "config", Path(__file__).resolve().parents[2] / "config"]
    for candidate in candidates:
        if (candidate / "default.toml").is_file():
            return candidate
    tried = ", ".join(str(c) for c in candidates)
    raise ConfigError(f"no default.toml found (looked in: {tried})")


def load_config(
    profile: str,
    config_dir: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> Config:
    env = os.environ if env is None else env
    if not re.fullmatch(r"[a-z][a-z0-9_]*", profile) or profile == "default":
        raise ConfigError(f"invalid profile name: {profile!r}")
    directory = find_config_dir(config_dir, env)
    profile_path = directory / f"{profile}.toml"
    if not profile_path.is_file():
        raise ConfigError(f"unknown profile {profile!r}: {profile_path} does not exist")

    merged = _read(directory / "default.toml")
    for section, values in _read(profile_path).items():
        merged.setdefault(section, {}).update(values)
    _apply_env(merged, env)

    unknown = sorted(set(merged) - set(_SECTIONS))
    if unknown:
        raise ConfigError(f"unknown config section(s): {', '.join(unknown)}")
    missing = sorted(set(_SECTIONS) - set(merged))
    if missing:
        raise ConfigError(f"missing config section(s): {', '.join(missing)}")
    sections = {name: _build(cls, name, merged[name]) for name, cls in _SECTIONS.items()}
    return Config(profile=profile, root=directory.resolve().parent, **sections)


def _read(path: Path) -> dict[str, dict[str, Any]]:
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{path}: {exc}") from exc
    for section, values in data.items():
        if not isinstance(values, dict):
            raise ConfigError(f"{path}: top-level key {section!r} must be a [section]")
    return data


def _apply_env(merged: dict[str, dict[str, Any]], env: Mapping[str, str]) -> None:
    for var, text in env.items():
        if not var.startswith(ENV_PREFIX) or "__" not in var:
            continue
        section, _, key = var[len(ENV_PREFIX) :].lower().partition("__")
        cls = _SECTIONS.get(section)
        types = {f.name: f.type for f in fields(cls)} if cls else {}
        if key not in types:
            raise ConfigError(f"{var}: no such setting [{section}] {key}")
        merged.setdefault(section, {})[key] = _parse_env(var, text, types[key])


def _parse_env(var: str, text: str, typ: type) -> Any:
    try:
        if typ is bool:
            return {"true": True, "false": False}[text.strip().lower()]
        if typ is int:
            return int(text)
        if typ is float:
            return float(text)
    except (KeyError, ValueError):
        raise ConfigError(f"{var}: {text!r} is not a valid {typ.__name__}") from None
    return text


def _build(cls: type, section: str, raw: dict[str, Any]) -> Any:
    known = {f.name: f for f in fields(cls)}
    unknown = sorted(set(raw) - set(known))
    if unknown:
        raise ConfigError(f"[{section}] unknown key(s): {', '.join(unknown)}")
    missing = sorted(set(known) - set(raw))
    if missing:
        raise ConfigError(f"[{section}] missing key(s): {', '.join(missing)}")
    values = {}
    for name, f in known.items():
        value = _coerce(f"[{section}] {name}", raw[name], f.type)
        choices = f.metadata.get("choices")
        if choices and value not in choices:
            raise ConfigError(f"[{section}] {name} must be one of {', '.join(choices)}")
        values[name] = value
    return cls(**values)


def _coerce(where: str, value: Any, typ: type) -> Any:
    is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
    if typ is float and is_number:
        return float(value)
    if typ is int and is_number and isinstance(value, int):
        return value
    if typ in (bool, str) and isinstance(value, typ):
        return value
    raise ConfigError(f"{where} must be {typ.__name__}, got {type(value).__name__}")
