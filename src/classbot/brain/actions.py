"""Robot actions the model may ask for, and pulling them out of its reply. SPEC B7.

The model asks for an action by writing its name in square brackets, for example
`[tell_joke]` or `[set_expression happy]`. Anything in square brackets is taken out of what
the robot says. A name that is not an enabled action is ignored. There is no action that
carries a speed or a distance: the model can never set motor speeds.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import get_args

from classbot.brain.llm import SentenceSplitter
from classbot.events import ExpressionName

TELL_JOKE = "tell_joke"
SET_EXPRESSION = "set_expression"
TURN_TO_SPEAKER = "turn_to_speaker"
SPIN_ONCE = "spin_once"
GO_IDLE = "go_idle"

# How each action is explained to the model. This is the whole list (SPEC B7).
DESCRIPTIONS = {
    TELL_JOKE: "[tell_joke] tells one joke from your joke book. Never write a joke yourself.",
    SET_EXPRESSION: "[set_expression NAME] changes your face. NAME is one of: {expressions}.",
    TURN_TO_SPEAKER: "[turn_to_speaker] turns you to face the person talking.",
    SPIN_ONCE: "[spin_once] makes you spin around once, for fun.",
    GO_IDLE: "[go_idle] ends the conversation, for when someone says goodbye.",
}

MAX_TAG_CHARS = 40


class ActionError(Exception):
    """The config names an action that does not exist."""


@dataclass(frozen=True)
class Action:
    name: str
    argument: str | None = None


def parse_enabled(setting: str) -> tuple[str, ...]:
    """Read the comma-separated `[brain] actions` setting."""
    names = tuple(name.strip() for name in setting.split(",") if name.strip())
    unknown = [name for name in names if name not in DESCRIPTIONS]
    if unknown:
        raise ActionError(f"[brain] actions: unknown action(s) {', '.join(unknown)}")
    return names


def instructions(enabled: tuple[str, ...]) -> str:
    """The part of the system prompt that tells the model which actions it has."""
    if not enabled:
        return ""
    expressions = ", ".join(get_args(ExpressionName))
    lines = [f"- {DESCRIPTIONS[name].format(expressions=expressions)}" for name in enabled]
    return (
        "Actions:\nYou can do these things by writing the words in square brackets inside "
        "your reply. They are not spoken. Use one only when it fits.\n" + "\n".join(lines)
    )


def parse_action(tag: str, enabled: tuple[str, ...]) -> Action | None:
    """Turn the text between square brackets into an action, or None if it is not one."""
    words = tag.strip().lower().replace(":", " ").split()
    if not words or words[0] not in enabled:
        return None
    name, arguments = words[0], words[1:]
    if name == SET_EXPRESSION:
        if len(arguments) != 1 or arguments[0] not in get_args(ExpressionName):
            return None
        return Action(name, arguments[0])
    return Action(name) if not arguments else None


def _tidy(item: str | Action) -> str | Action:
    """Close up the gap left where a bracket was taken out."""
    return " ".join(item.split()) if isinstance(item, str) else item


class ReplyParser:
    """Splits the model's streamed reply into sentences to say and actions to do, in order."""

    def __init__(self, enabled: tuple[str, ...]) -> None:
        self._enabled = enabled
        self._splitter = SentenceSplitter()
        self._tag: str | None = None  # text since an unclosed "["

    def feed(self, text: str) -> list[str | Action]:
        items: list[str | Action] = []
        plain = ""
        for char in text:
            if self._tag is None:
                if char == "[":
                    items += self._splitter.feed(plain)
                    plain = ""
                    self._tag = ""
                else:
                    plain += char
            elif char == "]":
                action = parse_action(self._tag, self._enabled)
                self._tag = None
                if action is not None:
                    items += self._rest()
                    items.append(action)
            else:
                self._tag += char
                if len(self._tag) > MAX_TAG_CHARS:  # not a tag after all: ordinary text
                    plain, self._tag = self._tag, None
        items += self._splitter.feed(plain)
        return [_tidy(item) for item in items]

    def flush(self) -> list[str | Action]:
        """Whatever is left once the stream has ended. An unclosed bracket is dropped."""
        self._tag = None
        return self._rest()

    def _rest(self) -> list[str | Action]:
        rest = _tidy(self._splitter.flush())
        return [rest] if rest else []


async def reply_items(
    pieces: AsyncIterator[str], enabled: tuple[str, ...]
) -> AsyncIterator[str | Action]:
    """Turn a stream of text pieces into sentences and actions as soon as each is complete."""
    parser = ReplyParser(enabled)
    try:
        async for piece in pieces:
            for item in parser.feed(piece):
                yield item
        for item in parser.flush():
            yield item
    finally:
        close = getattr(pieces, "aclose", None)
        if close is not None:
            await close()
