"""The brain module: turns what was heard into a spoken reply. SPEC 5.5.

Persona prompt, rolling history, streaming a sentence at a time, jokes from the joke book,
an output filter on every sentence, a short list of actions the model may ask for, and a
canned line when the model fails (B1 to B9).

Nothing a student says is stored or logged. History lives in memory and is dropped when the
conversation ends.
"""

from __future__ import annotations

import asyncio
import logging
import random
from pathlib import Path

from classbot.brain import actions
from classbot.brain.filter import OutputFilter
from classbot.brain.jokes import JokeBank, load_jokes
from classbot.brain.llm import LlmClient, LlmError, Message, OllamaClient
from classbot.brain.persona import load_canned_lines, load_persona
from classbot.bus import Bus
from classbot.config import BrainConfig
from classbot.events import ActionRequested, Event, ReplyFinished, Say, StateChanged, Transcript

__all__ = ["Brain"]

log = logging.getLogger(__name__)

CONVERSATION_STATES = ("ATTEND", "CONVERSE")
STOPPED = "STOPPED"


class Brain:
    def __init__(
        self,
        bus: Bus,
        config: BrainConfig,
        root: Path,
        name: str,
        llm: LlmClient | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self._bus = bus
        self._config = config
        self._rng = rng or random.Random()
        self._actions = actions.parse_enabled(config.actions)
        persona = load_persona(root / config.persona_file, name)
        self.system_prompt = "\n\n".join(
            part for part in (persona, actions.instructions(self._actions)) if part
        )
        self._canned = load_canned_lines(root / config.canned_lines_file)
        self._jokes = JokeBank(load_jokes(root / config.jokes_file), self._rng)
        self._filter = OutputFilter.load(root / config.blocklist_file, config.max_sentence_chars)
        if llm is None and config.model:
            llm = OllamaClient(config)
        self._llm = llm
        self.history: list[Message] = []
        self._reply: asyncio.Task[None] | None = None
        bus.subscribe((Transcript, StateChanged), self._on_event)

    async def run(self) -> None:
        """Load the model in the background, then wait. Replies are driven by events."""
        if self._llm is None:
            log.warning("[brain] model is not set, so the robot will only say canned lines")
        else:
            try:
                await self._llm.warm_up()
                log.info("language model %s is ready", self._config.model)
            except LlmError as exc:
                log.warning("language model is not ready: %s", exc)
        await asyncio.Event().wait()

    def close(self) -> None:
        if self._reply is not None:
            self._reply.cancel()
        close = getattr(self._llm, "close", None)
        if close is not None:
            close()

    async def _on_event(self, event: Event) -> None:
        if isinstance(event, Transcript):
            if self._reply is not None:
                self._reply.cancel()
            self._reply = asyncio.create_task(self._answer(event.text))
        elif isinstance(event, StateChanged) and event.to_state not in CONVERSATION_STATES:
            if event.to_state == STOPPED and self._reply is not None:
                self._reply.cancel()  # after an emergency stop, do not carry on talking
            self.history.clear()  # B9

    async def _answer(self, heard: str) -> None:
        said: list[str] = []  # everything spoken in this reply, for the history
        blocked = False
        try:
            if self._llm is None:
                raise LlmError("no model is set")
            messages = [
                {"role": "system", "content": self.system_prompt},
                *self.history,
                {"role": "user", "content": heard},
            ]
            stream = actions.reply_items(self._llm.stream(messages), self._actions)
            try:
                blocked = await self._speak(stream, said)
            finally:
                await stream.aclose()
            if not said and not blocked:
                raise LlmError("the model gave an empty reply")
        except (LlmError, asyncio.TimeoutError) as exc:
            # The reason only. Never the words that were heard or said.
            log.warning("no reply from the model: %s", str(exc) or type(exc).__name__)

        ok = bool(said) or blocked
        if blocked:
            log.warning("the output filter stopped a reply")
            self._bus.publish(Say(self._rng.choice(self._canned["deflection"])))
        elif said:
            self.history += [
                {"role": "user", "content": heard},
                {"role": "assistant", "content": " ".join(said)},
            ]
            del self.history[: -self._config.history_turns]
        else:
            self._bus.publish(Say(self._rng.choice(self._canned["model_unavailable"])))
        self._bus.publish(ReplyFinished(ok))

    async def _speak(self, stream, said: list[str]) -> bool:
        """Say the reply as it arrives. Returns True if the output filter stopped it."""
        sentences = 0
        joke_told = False
        expression = None
        while True:
            item = await asyncio.wait_for(anext(stream, None), self._config.reply_timeout_s)
            if item is None:
                return False
            if isinstance(item, actions.Action):
                if item.name == actions.SET_EXPRESSION:
                    expression = item.argument
                elif item.name != actions.TELL_JOKE:
                    self._bus.publish(ActionRequested(item.name))
                elif not joke_told:
                    joke_told = True
                    joke = self._jokes.next()  # the words come from the joke book (B4)
                    self._bus.publish(Say(joke.setup, expression))
                    self._bus.publish(Say(joke.punchline, "happy"))
                    said += [joke.setup, joke.punchline]
                continue
            if sentences >= self._config.max_sentences:
                return False
            sentence = self._filter.clean(item)
            if not sentence:
                continue
            if not self._filter.allows(sentence):
                return True
            sentences += 1
            said.append(sentence)
            self._bus.publish(Say(sentence, expression))
