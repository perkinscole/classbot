"""The joke book: jokes come from `data/jokes.toml`, never from the model. SPEC B4."""

from __future__ import annotations

import random
import sys
from dataclasses import dataclass
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


class JokeError(Exception):
    """The joke file is missing or malformed."""


@dataclass(frozen=True)
class Joke:
    setup: str
    punchline: str


def load_jokes(path: Path) -> list[Joke]:
    try:
        with path.open("rb") as f:
            entries = tomllib.load(f).get("joke")
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise JokeError(f"could not read jokes {path}: {exc}") from exc
    if not isinstance(entries, list) or not entries:
        raise JokeError(f"{path}: needs at least one [[joke]]")
    jokes = []
    for entry in entries:
        setup, punchline = entry.get("setup"), entry.get("punchline")
        if not (isinstance(setup, str) and setup.strip()) or not (
            isinstance(punchline, str) and punchline.strip()
        ):
            raise JokeError(f"{path}: every joke needs a setup and a punchline")
        jokes.append(Joke(setup.strip(), punchline.strip()))
    return jokes


class JokeBank:
    """Hands out jokes in random order, with no repeats until every joke has been told."""

    def __init__(self, jokes: list[Joke], rng: random.Random | None = None) -> None:
        if not jokes:
            raise JokeError("the joke book is empty")
        self._jokes = list(jokes)
        self._rng = rng or random.Random()
        self._pile: list[Joke] = []
        self._last: Joke | None = None

    def next(self) -> Joke:
        if not self._pile:
            self._pile = list(self._jokes)
            self._rng.shuffle(self._pile)
            # Do not open a new round with the joke that ended the last one.
            if len(self._pile) > 1 and self._pile[-1] == self._last:
                self._pile[0], self._pile[-1] = self._pile[-1], self._pile[0]
        self._last = self._pile.pop()
        return self._last
