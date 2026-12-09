"""The brain module: turns what was heard into a spoken reply. SPEC 5.5.

So far: persona prompt, rolling history, streaming a sentence at a time, and a canned line
when the model fails (B1, B3, B5, B8, B9). The joke bank, the output filter and model-requested
actions (B4, B6, B7) come with the Personality milestone.

Nothing a student says is stored or logged. History lives in memory and is dropped when the
conversation ends.
"""

from __future__ import annotations

import asyncio
import logging
import random
from pathlib import Path

from classbot.brain.llm import LlmClient, LlmError, Message, OllamaClient, sentences
from classbot.brain.persona import load_canned_lines, load_persona
from classbot.bus import Bus
from classbot.config import BrainConfig
from classbot.events import Event, ReplyFinished, Say, StateChanged, Transcript

__all__ = ["Brain"]

log = logging.getLogger(__name__)

CONVERSATION_OVER_STATE = "IDLE"


class Brain:
    def __init__(
        self,
        bus: Bus,
        config: BrainConfig,
        root: Path,
        llm: LlmClient | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self._bus = bus
        self._config = config
        self._rng = rng or random.Random()
        self._persona = load_persona(root / config.persona_file)
        self._canned = load_canned_lines(root / config.canned_lines_file)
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
        elif isinstance(event, StateChanged) and event.to_state == CONVERSATION_OVER_STATE:
            self.history.clear()  # B9

    async def _answer(self, heard: str) -> None:
        said: list[str] = []
        try:
            if self._llm is None:
                raise LlmError("no model is set")
            messages = [
                {"role": "system", "content": self._persona},
                *self.history,
                {"role": "user", "content": heard},
            ]
            stream = sentences(self._llm.stream(messages))
            try:
                while len(said) < self._config.max_sentences:
                    sentence = await asyncio.wait_for(
                        anext(stream, None), self._config.reply_timeout_s
                    )
                    if sentence is None:
                        break
                    said.append(sentence)
                    self._bus.publish(Say(sentence))
            finally:
                await stream.aclose()
            if not said:
                raise LlmError("the model gave an empty reply")
        except (LlmError, asyncio.TimeoutError) as exc:
            # The reason only. Never the words that were heard or said.
            log.warning("no reply from the model: %s", str(exc) or type(exc).__name__)

        ok = bool(said)
        if ok:
            self.history += [
                {"role": "user", "content": heard},
                {"role": "assistant", "content": " ".join(said)},
            ]
            del self.history[: -self._config.history_turns]
        else:
            self._bus.publish(Say(self._rng.choice(self._canned["model_unavailable"])))
        self._bus.publish(ReplyFinished(ok))
