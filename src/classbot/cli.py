"""Command line entry point: `classbot run`, `classbot teleop`, `classbot doctor`."""

from __future__ import annotations

import argparse
import asyncio
import logging
import signal
import sys
from pathlib import Path

from classbot.bus import Bus
from classbot.config import Config, ConfigError, load_config

log = logging.getLogger("classbot")

EXIT_OK = 0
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
    teleop.set_defaults(func=_not_yet("teleop", "milestone 1"))

    doctor = commands.add_parser("doctor", parents=[common], help="device, memory, network checks")
    doctor.set_defaults(func=_not_yet("doctor", "the first device module (milestone 1)"))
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
    asyncio.run(_run(config, args.duration))
    return EXIT_OK


async def _run(config: Config, duration: float | None) -> None:
    """Start the bus and wait for Ctrl-C, SIGTERM, or the duration to pass."""
    bus = Bus()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # Windows: Ctrl-C raises KeyboardInterrupt instead
            pass

    log.info("%s started, profile %s", config.robot.name, config.profile)
    try:
        await asyncio.wait_for(stop.wait(), timeout=duration)
    except asyncio.TimeoutError:
        pass
    finally:
        await bus.stop()
        log.info("stopped cleanly")
