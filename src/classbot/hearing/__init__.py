"""The hearing module: listens for one utterance at a time and turns it into text. SPEC 5.4.

The microphone is open only while the robot is attending to someone and is not speaking
(H1, H4). Sound is held in memory for the one utterance being transcribed and then dropped
(H5). Neither the sound nor the text is logged or written anywhere.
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
    SpeakingFinished,
    SpeakingStarted,
    StateChanged,
    Transcript,
)
from classbot.hearing.capture import open_microphone
from classbot.hearing.interface import Audio, Microphone, MicrophoneError, SttError, Transcriber
from classbot.hearing.stt import WhisperTranscriber
from classbot.hearing.vad import DONE, TIMEOUT, UtteranceDetector
from classbot.hearing.wake import KeyWake

__all__ = ["Hearing"]

log = logging.getLogger(__name__)

LISTENING_STATE = "ATTEND"


class Hearing:
    def __init__(
        self,
        bus: Bus,
        config: HearingConfig,
        root: Path,
        microphone_factory: Callable[[], Microphone] | None = None,
        transcriber: Transcriber | None = None,
    ) -> None:
        self._bus = bus
        self._config = config
        self._open = microphone_factory or (lambda: open_microphone(config, root))
        self._transcriber = transcriber if transcriber is not None else WhisperTranscriber(config)
        self._wake = KeyWake(bus, config)
        self._attending = False
        self._speaking: int | None = None  # id of the utterance the robot is saying
        self._should_listen = asyncio.Event()
        self._cancel = threading.Event()  # stops the capture that is running now
        self._warned: set[str] = set()
        bus.subscribe((StateChanged, SpeakingStarted, SpeakingFinished), self._on_event)

    async def run(self) -> None:
        """Listen whenever the robot is attending, until cancelled."""
        try:
            await asyncio.to_thread(self._transcriber.load)
        except SttError as exc:
            self._warn_once("stt", str(exc))
        while True:
            await self._should_listen.wait()
            cancel = self._cancel = threading.Event()
            if not self._should_listen.is_set():  # changed while we were starting
                continue
            try:
                audio = await asyncio.to_thread(self._capture, cancel)
                if cancel.is_set():
                    continue
                if audio is None:
                    self._give_up()
                    continue
                text, confidence = await asyncio.to_thread(self._transcriber.transcribe, audio)
                del audio
            except (MicrophoneError, SttError) as exc:
                self._warn_once(type(exc).__name__, str(exc))
                self._give_up()
                continue
            if cancel.is_set() or not text:
                continue  # nothing usable: listen again if still attending
            self._stop_listening()
            self._bus.publish(Transcript(text, confidence))

    def close(self) -> None:
        self._cancel.set()

    def _capture(self, cancel: threading.Event) -> Audio | None:
        """Runs in a worker thread. Returns one utterance, or None if nobody spoke."""
        microphone = self._open()
        try:
            detector = UtteranceDetector(self._config)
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

    async def _on_event(self, event: Event) -> None:
        if isinstance(event, StateChanged):
            self._attending = event.to_state == LISTENING_STATE
        elif isinstance(event, SpeakingStarted):
            self._speaking = event.utterance_id
        elif isinstance(event, SpeakingFinished):
            if event.utterance_id == self._speaking:
                self._speaking = None
        if self._attending and self._speaking is None:
            self._should_listen.set()
        else:
            self._pause()

    def _pause(self) -> None:
        self._should_listen.clear()
        self._cancel.set()

    def _stop_listening(self) -> None:
        self._attending = False
        self._pause()

    def _give_up(self) -> None:
        self._stop_listening()
        self._bus.publish(ListenTimeout())

    def _warn_once(self, key: str, message: str) -> None:
        if key not in self._warned:
            self._warned.add(key)
            log.warning("%s", message)
