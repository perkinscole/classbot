"""Command line entry point: `classbot run`, `classbot teleop`, `classbot doctor`."""

from __future__ import annotations

import argparse
import asyncio
import logging
import signal
import sys
from collections.abc import Awaitable, Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from classbot.behavior import Behavior
from classbot.brain import Brain
from classbot.brain.persona import load_canned_lines
from classbot.bus import Bus
from classbot.config import Config, ConfigError, load_config
from classbot.drive import Drive
from classbot.events import ShutdownRequested
from classbot.face import Face
from classbot.hearing import Hearing
from classbot.lidar import Lidar, mounts
from classbot.ranging import open_range_sensor
from classbot.roaming import CurveWander
from classbot.safety import Safety
from classbot.sim_world import SimWorld
from classbot.teleop import Teleop
from classbot.vision import Vision
from classbot.voice import Voice

log = logging.getLogger("classbot")

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="classbot", description="Classroom robot software.")
    commands = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--profile", default="sim", help="config profile: sim or robot (default: sim)"
    )
    common.add_argument("--config-dir", type=Path, help="directory holding default.toml")
    common.add_argument("--log-level", default="INFO", help="logging level (default: INFO)")

    common.add_argument(
        "--duration", type=float, metavar="SECONDS", help="exit after this long (default: run on)"
    )
    common.add_argument(
        "--wander", action="store_true", help="let the robot roam by itself when idle"
    )

    run = commands.add_parser("run", parents=[common], help="run the whole app")
    run.set_defaults(func=_command(_run))

    teleop = commands.add_parser(
        "teleop", parents=[common], help="keyboard or gamepad driving, with a map in the simulator"
    )
    teleop.set_defaults(func=_command(_teleop))

    doctor = commands.add_parser("doctor", parents=[common], help="device, memory, network checks")
    doctor.set_defaults(func=_not_yet("doctor", "a later milestone"))
    return parser


def _not_yet(name: str, when: str):
    def command(args: argparse.Namespace) -> int:
        print(f"classbot {name} is not implemented yet. It arrives with {when}.", file=sys.stderr)
        return EXIT_USAGE

    return command


def _command(app: Callable[[Config, float | None], Awaitable[None]]):
    def command(args: argparse.Namespace) -> int:
        logging.basicConfig(
            level=args.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s"
        )
        try:
            config = load_config(args.profile, args.config_dir)
        except ConfigError as exc:
            print(f"classbot: config error: {exc}", file=sys.stderr)
            return EXIT_USAGE
        if args.wander:
            config = replace(config, behavior=replace(config.behavior, wander_enabled=True))
        try:
            asyncio.run(app(config, args.duration))
        except Exception:
            log.exception("stopped by an error")
            return EXIT_FAILED
        return EXIT_OK

    return command


def _body(bus: Bus, config: Config) -> tuple[dict[str, Any], SimWorld | None]:
    """The modules that move the robot, and the pretend room they move in, if any."""
    world = None
    if "sim" in (config.drive.driver, config.range.driver, config.lidar.driver):
        world = SimWorld.load(config.root / config.sim.room_file)
    lines = load_canned_lines(config.root / config.brain.canned_lines_file)
    curves = None
    if config.lidar.driver != "none":
        names = tuple(mounts(config.lidar))
        curves = CurveWander(config.behavior, config.robot, names, config.lidar.stale_ms / 1000)
    modules = {
        "drive": Drive(bus, config, world),
        "safety": Safety(bus, config, open_range_sensor(config.range, world)),
        "lidar": Lidar(bus, config.lidar, world),
        "behavior": Behavior(bus, config.behavior, lines, config.teleop.release_s, curves=curves),
    }
    return modules, world


async def _run(config: Config, duration: float | None) -> None:
    """The whole robot."""
    bus = Bus()
    modules, _ = _body(bus, config)
    modules["face"] = Face(bus, config.face)
    modules["vision"] = Vision(bus, config.vision, config.root)
    modules["hearing"] = Hearing(
        bus, config.hearing, config.root, stop_word=config.safety.stop_word
    )
    modules["brain"] = Brain(bus, config.brain, config.root, config.robot.name)
    modules["voice"] = Voice(bus, config.voice, config.root)
    await _until_stopped(bus, config, modules, duration)


async def _teleop(config: Config, duration: float | None) -> None:
    """Only the parts that move, driven by a person."""
    from classbot.teleop_window import PygamePanel

    bus = Bus()
    modules, world = _body(bus, config)
    lidars = mounts(config.lidar).values() if config.lidar.driver == "sim" else ()
    panel = PygamePanel(config.teleop, config.safety, world, lidars)
    modules["teleop"] = Teleop(bus, config.teleop, panel)
    await _until_stopped(bus, config, modules, duration)


async def _until_stopped(
    bus: Bus, config: Config, modules: dict[str, Any], duration: float | None
) -> None:
    """Start every module and wait for Ctrl-C, SIGTERM, a shutdown request, or the duration."""
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()

    async def on_shutdown(event: ShutdownRequested) -> None:
        log.info("shutdown requested: %s", event.reason)
        stop.set()

    bus.subscribe(ShutdownRequested, on_shutdown)
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # Windows: Ctrl-C raises KeyboardInterrupt instead
            pass

    stopper = asyncio.create_task(stop.wait(), name="stop")
    tasks = [stopper]
    tasks += [asyncio.create_task(m.run(), name=name) for name, m in modules.items()]
    log.info("%s started, profile %s", config.robot.name, config.profile)
    try:
        done, _ = await asyncio.wait(tasks, timeout=duration, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()  # a module that crashed raises here
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for module in modules.values():
            close = getattr(module, "close", None)
            if close is not None:
                await asyncio.to_thread(close) if module in _slow(modules) else close()
        await bus.stop()
    log.info("stopped cleanly")


def _slow(modules: dict[str, Any]) -> list[Any]:
    """Modules whose `close` waits for a worker thread, so it must not block the loop."""
    return [modules[name] for name in ("drive", "lidar", "vision") if name in modules]
