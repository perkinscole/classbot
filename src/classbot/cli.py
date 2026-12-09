"""Command line entry point: `classbot run`, `classbot teleop`, `classbot doctor`."""

from __future__ import annotations

import argparse
import asyncio
import logging
import signal
import sys
from pathlib import Path

from classbot.behavior import Behavior
from classbot.brain import Brain
from classbot.bus import Bus
from classbot.config import Config, ConfigError, load_config
from classbot.events import ShutdownRequested
from classbot.face import Face
from classbot.hearing import Hearing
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

    run = commands.add_parser("run", parents=[common], help="run the whole app")
    run.add_argument(
        "--duration", type=float, metavar="SECONDS", help="exit after this long (default: run on)"
    )
    run.set_defaults(func=_cmd_run)

    teleop = commands.add_parser("teleop", parents=[common], help="keyboard or gamepad driving")
    teleop.set_defaults(func=_not_yet("teleop", "the Drive milestone"))

    doctor = commands.add_parser("doctor", parents=[common], help="device, memory, network checks")
    doctor.set_defaults(func=_not_yet("doctor", "a later milestone"))
    return parser


def _not_yet(name: str, when: str):
    def command(args: argparse.Namespace) -> int:
        print(f"classbot {name} is not implemented yet. It arrives with {when}.", file=sys.stderr)
        return EXIT_USAGE

    return command


def _cmd_run(args: argparse.Namespace) -> int:
    logging.basicConfig(
        level=args.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    try:
        config = load_config(args.profile, args.config_dir)
    except ConfigError as exc:
        print(f"classbot: config error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    try:
        asyncio.run(_run(config, args.duration))
    except Exception:
        log.exception("stopped by an error")
        return EXIT_FAILED
    return EXIT_OK


async def _run(config: Config, duration: float | None) -> None:
    """Start every module and wait for Ctrl-C, SIGTERM, a shutdown request, or the duration."""
    bus = Bus()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()

    async def on_shutdown(event: ShutdownRequested) -> None:
        log.info("shutdown requested: %s", event.reason)
        stop.set()

    bus.subscribe(ShutdownRequested, on_shutdown)
    Behavior(bus)
    face = Face(bus, config.face)
    vision = Vision(bus, config.vision, config.root)
    hearing = Hearing(bus, config.hearing, config.root)
    brain = Brain(bus, config.brain, config.root, config.robot.name)
    voice = Voice(bus, config.voice, config.root)
    modules = {"face": face, "vision": vision, "hearing": hearing, "brain": brain, "voice": voice}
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
        for module in (hearing, brain, voice):
            module.close()
        await asyncio.to_thread(vision.close)
        face.close()
        await bus.stop()
    log.info("stopped cleanly")
