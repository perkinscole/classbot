"""The output filter: every sentence is checked before the robot says it. SPEC B6.

A blocklist and a length check. It also tidies text for speaking. On a hit the brain says a
canned deflection instead. The words to block live in `data/blocklist.toml`.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

# Letters often swapped for look-alikes to dodge a word list.
_LOOKALIKES = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "@": "a", "$": "s"})
_NOT_WORD = re.compile(r"[^a-z]+")
_MARKUP = re.compile(r"[*_#`~|<>\\]+")
_SPACES = re.compile(r"\s+")


class FilterError(Exception):
    """The blocklist file is missing or malformed."""


def _normalize(text: str) -> list[str]:
    """Lower-case words with punctuation removed and look-alike characters undone."""
    lowered = text.lower().replace("'", "").replace("’", "")
    return [w for w in _NOT_WORD.split(lowered.translate(_LOOKALIKES)) if w]


class OutputFilter:
    def __init__(self, blocked: list[str], max_chars: int) -> None:
        self._max_chars = max_chars
        self._words: set[str] = set()
        self._prefixes: list[str] = []
        self._phrases: list[str] = []
        for entry in blocked:
            words = _normalize(entry)
            if not words:
                raise FilterError(f"blocklist entry {entry!r} has no letters")
            if len(words) > 1:
                self._phrases.append(" " + " ".join(words) + " ")
            elif entry.strip().endswith("*"):
                self._prefixes.append(words[0])
            else:
                self._words.add(words[0])

    @classmethod
    def load(cls, path: Path, max_chars: int) -> OutputFilter:
        try:
            with path.open("rb") as f:
                blocked = tomllib.load(f).get("words")
        except (OSError, tomllib.TOMLDecodeError) as exc:
            raise FilterError(f"could not read blocklist {path}: {exc}") from exc
        if not isinstance(blocked, list) or not all(isinstance(w, str) for w in blocked):
            raise FilterError(f"{path}: words must be a list of text")
        if not blocked:
            raise FilterError(f"{path}: the blocklist is empty")
        return cls(blocked, max_chars)

    def clean(self, text: str) -> str:
        """Remove formatting marks that would be read out oddly, and extra spaces."""
        return _SPACES.sub(" ", _MARKUP.sub(" ", text)).strip()

    def allows(self, text: str) -> bool:
        """True if the robot may say this."""
        if len(text) > self._max_chars:
            return False
        words = _normalize(text)
        if any(w in self._words or w.startswith(tuple(self._prefixes)) for w in words):
            return False
        joined = " " + " ".join(words) + " "
        return not any(phrase in joined for phrase in self._phrases)
