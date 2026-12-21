"""The hearing module: listens for one utterance at a time and turns it into text. SPEC 5.4.

The microphone is open in only two situations, and never while the robot is speaking (H1, H4):

- in a conversation (the state is ATTEND): whatever is said becomes a `Transcript`
- waiting for the wake word (the robot is at rest and a person is close and facing it):
  what is said is checked for the wake word and thrown away if it is not there

Sound is held in memory for the one utterance being transcribed and then dropped (H5).
Neither the sound nor the text is logged or written anywhere.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Callable
from pathlib import Path

from classbot.bus import Bus
from classbot.config import HearingConfig
from classbot.events import (
    Event,
    ListenTimeout,
    PersonLost,
    PersonSeen,
    SpeakingFinished,
    SpeakingStarted,
    StateChanged,
    Transcript,
    WakeHeard,
)
from classbot.hearing.capture import open_microphone
from classbot.hearing.interface import Audio, Microphone, MicrophoneError, SttError, Transcriber
from classbot.hearing.stt import WhisperTranscriber
from classbot.hearing.vad import DONE, TIMEOUT, UtteranceDetector
from classbot.hearing.wake import KeyWake, WordWake

__all__ = ["Hearing"]

log = logging.getLogger(__name__)

IDLE, ATTEND, CONVERSE = "IDLE", "ATTEND", "CONVERSE"
AT_REST = (IDLE, "WANDER", "LOW_BATTERY")  # states in which the wake word starts a conversation
CONVERSATION, WAKE = "conversation", "wake"


class Hearing:
    def __init__(
        self,
        bus: Bus,
        config: HearingConfig,
        root: Path,
        microphone_factory: Callable[[], Microphone] | None = None,
        transcriber: Transcriber | None = None,
        stop_word: str = "",
    ) -> None:
        self._bus = bus
        self._stop_word = stop_word.lower()
        self._config = config
        self._open = microphone_factory or (lambda: open_microphone(config, root))
        self._transcriber = transcriber if transcriber is not None else WhisperTranscriber(config)
        self._key_wake = KeyWake(bus, config)
        self._word_wake = WordWake(config) if config.wake == "word" else None
        self._state = IDLE
        self._speaking: int | None = None  # id of the utterance the robot is saying
        self._close_people: set[int] = set()
        self._should_listen = asyncio.Event()
        self._cancel = threading.Event()  # stops the capture that is running now
        self._running: str | None = None  # the mode of the capture that is running now
        self._warned: set[str] = set()
        bus.subscribe(
            (StateChanged, SpeakingStarted, SpeakingFinished, PersonSeen, PersonLost),
            self._on_event,
        )

    async def run(self) -> None:
        """Listen whenever the robot should, until cancelled."""
        try:
            await asyncio.to_thread(self._transcriber.load)
        except SttError as exc:
            self._warn_once("stt", str(exc))
        while True:
            await self._should_listen.wait()
            mode = self._mode()
            if mode is None:
                self._should_listen.clear()
                continue
            cancel = self._cancel = threading.Event()
            self._running = mode
            try:
                text, confidence = await self._hear(cancel, mode == WAKE)
            except (MicrophoneError, SttError) as exc:
                self._warn_once(type(exc).__name__, str(exc))
                if mode == CONVERSATION:
                    self._give_up()
                else:
                    await asyncio.sleep(self._config.mic_retry_s)
                continue
            finally:
                self._running = None
            if cancel.is_set():
                continue
            if text is None:  # nobody spoke in time (conversation only)
                self._give_up()
            elif mode == CONVERSATION:
                if text:
                    self._expect(CONVERSE)
                    self._bus.publish(Transcript(text, confidence))
            else:
                self._heard_while_waiting(text, confidence)

    def close(self) -> None:
        self._cancel.set()

    async def _hear(self, cancel: threading.Event, wait_forever: bool) -> tuple[str | None, float]:
        """One utterance as text. None if nobody spoke in time. "" if there were no words."""
        audio = await asyncio.to_thread(self._capture, cancel, wait_forever)
        if audio is None or cancel.is_set():
            return (None if not cancel.is_set() else ""), 0.0
        text, confidence = await asyncio.to_thread(self._transcriber.transcribe, audio)
        del audio
        return text, confidence

    def _heard_while_waiting(self, text: str, confidence: float) -> None:
        """Act only if the wake word was said. Anything else is dropped here, unlogged."""
        rest = self._word_wake.match(text) if self._word_wake and text else None
        if rest is None:
            return
        self._bus.publish(WakeHeard(asyncio.get_running_loop().time()))
        words = rest.split()
        stop = self._stop_word in (word.strip(".,!?").lower() for word in words)
        if stop or len(words) >= self._config.wake_min_question_words:
            # The question came in the same breath: "Robot, how far is the moon?" So did
            # "Robot, stop!", which must reach `safety` however short it is (S6).
            self._expect(CONVERSE)
            self._bus.publish(Transcript(rest, confidence))
        else:
            self._expect(ATTEND)

    def _capture(self, cancel: threading.Event, wait_forever: bool) -> Audio | None:
        """Runs in a worker thread. Returns one utterance, or None if nobody spoke."""
        microphone = self._open()
        try:
            detector = UtteranceDetector(self._config, wait_forever)
            while not cancel.is_set():
                chunk = microphone.read()
                if chunk is None:
                    raise MicrophoneError("the microphone stopped working")
                status = detector.feed(chunk)
                if status == DONE:
                    return detector.audio()
                if status == TIMEOUT:
                    return None
            return None
        finally:
            microphone.close()

    def _mode(self) -> str | None:
        """What the microphone should be doing right now, if anything."""
        if self._speaking is not None:
            return None
        if self._state == ATTEND:
            return CONVERSATION
        if self._state in AT_REST and self._word_wake is not None and self._close_people:
            return WAKE
        return None

    async def _on_event(self, event: Event) -> None:
        if isinstance(event, StateChanged):
            self._state = event.to_state
        elif isinstance(event, SpeakingStarted):
            self._speaking = event.utterance_id
        elif isinstance(event, SpeakingFinished):
            if event.utterance_id == self._speaking:
                self._speaking = None
        elif isinstance(event, PersonSeen):
            if event.distance_m <= self._config.wake_distance_m:
                self._close_people.add(event.track_id)
            else:
                self._close_people.discard(event.track_id)
        elif isinstance(event, PersonLost):
            self._close_people.discard(event.track_id)
        self._refresh()

    def _refresh(self) -> None:
        """Start, stop or switch listening to match the current situation."""
        mode = self._mode()
        if self._running is not None and mode != self._running:
            self._cancel.set()
        if mode is None:
            self._should_listen.clear()
        else:
            self._should_listen.set()

    def _expect(self, state: str) -> None:
        """Act now as if `behavior` had already moved to `state`. It will confirm shortly."""
        self._state = state
        self._refresh()

    def _give_up(self) -> None:
        self._expect(IDLE)
        self._bus.publish(ListenTimeout())

    def _warn_once(self, key: str, message: str) -> None:
        if key not in self._warned:
            self._warned.add(key)
            log.warning("%s", message)
