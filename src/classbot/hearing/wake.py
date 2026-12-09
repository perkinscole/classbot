"""What starts the robot listening: a key in the face window, or a spoken wake word.

The wake word is found with the same speech-to-text the robot already uses, so it needs no
extra model. To keep SPEC H1, the hearing module only listens for it while a person is
close and facing the robot. Whatever starts listening only has to publish `WakeHeard`.
"""

from __future__ import annotations

import asyncio
import re

from classbot.bus import Bus
from classbot.config import HearingConfig
from classbot.events import KeyPressed, WakeHeard

_NOT_WORD = re.compile(r"[^a-z0-9']+")
# Said before or around the wake word without being part of the question.
_FILLER = {"hey", "hi", "hello", "ok", "okay", "yo", "um", "uh", "so", "oh"}


class KeyWake:
    """Push to talk: a key pressed in the face window."""

    def __init__(self, bus: Bus, config: HearingConfig) -> None:
        self._bus = bus
        self._key = config.talk_key
        bus.subscribe(KeyPressed, self._on_key)

    async def _on_key(self, event: KeyPressed) -> None:
        if event.key == self._key:
            self._bus.publish(WakeHeard(asyncio.get_running_loop().time()))


def _words(text: str) -> list[str]:
    return [w for w in _NOT_WORD.split(text.lower()) if w]


class WordWake:
    """Looks for a wake word in what was heard."""

    def __init__(self, config: HearingConfig) -> None:
        self._phrases = [_words(p) for p in config.wake_words.split(",") if _words(p)]
        if not self._phrases:
            raise ValueError("[hearing] wake_words is empty")
        self._phrases.sort(key=len, reverse=True)  # try "class bot" before "bot"

    def match(self, text: str) -> str | None:
        """None if no wake word was said. Otherwise whatever else was said with it.

        "Hey robot" gives "". "Robot, how far is the moon?" gives "how far is the moon".
        """
        words = _words(text)
        for start in range(len(words)):
            for phrase in self._phrases:
                if words[start : start + len(phrase)] == phrase:
                    rest = words[:start] + words[start + len(phrase) :]
                    while rest and rest[0] in _FILLER:
                        rest.pop(0)
                    return " ".join(rest)
        return None
