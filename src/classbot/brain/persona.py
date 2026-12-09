"""Loads the persona prompt and the canned lines from their files. SPEC B2, B8.

The words themselves live in `config/persona.md` and `data/canned_lines.toml`, not here.
"""

from __future__ import annotations

import sys
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

REQUIRED_CANNED_LINES = ("model_unavailable", "deflection")


class PersonaError(Exception):
    """The persona or canned-lines file is missing or malformed."""


def load_persona(path: Path, name: str) -> str:
    """Read the persona prompt, putting the robot's name wherever the file says {name}."""
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise PersonaError(f"could not read persona file {path}: {exc}") from exc
    if not text:
        raise PersonaError(f"persona file {path} is empty")
    return text.replace("{name}", name)


def load_canned_lines(path: Path) -> dict[str, list[str]]:
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise PersonaError(f"could not read canned lines {path}: {exc}") from exc
    for key in REQUIRED_CANNED_LINES:
        lines = data.get(key)
        if not isinstance(lines, list) or not lines or not all(isinstance(x, str) for x in lines):
            raise PersonaError(f"{path}: {key} must be a list of at least one line")
    return data
