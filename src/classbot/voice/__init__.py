"""The voice module: speaks each `Say` in turn. SPEC 5.6.

Every `Say` ends with exactly one `SpeakingFinished`, whether it was spoken, interrupted,
dropped or failed, so other modules can count on it. What is said is never logged.

Each sentence starts being turned into sound as soon as it arrives, while the one before it
is still playing, so sentences follow each other without a pause.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from classbot.bus import Bus
from classbot.config import VoiceConfig
from classbot.events import Say, SpeakingFinished, SpeakingStarted, SpeechLevel
from classbot.voice.interface import Speaker, Synthesizer, VoiceError
from classbot.voice.piper import PiperSynthesizer
from classbot.voice.playback import open_speaker

__all__ = ["Voice"]

log = logging.getLogger(__name__)


class Voice:
    def __init__(
        self,
        bus: Bus,
        config: VoiceConfig,
        root: Path,
        synthesizer: Synthesizer | None = None,
        speaker: Speaker | None = None,
    ) -> None:
        self._bus = bus
        self._config = config
        if synthesizer is None and config.piper_voice:
            synthesizer = PiperSynthesizer(config, root)
        self._synthesizer = synthesizer
        self._speaker = speaker if speaker is not None else open_speaker(config, root)
        self._queue: asyncio.Queue[tuple[int, asyncio.Future | None]] = asyncio.Queue()
        # One worker: sentences are made one at a time, in order.
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="voice-synth")
        self._next_id = 0
        self._stop: threading.Event | None = None  # stops the utterance in progress
        bus.subscribe(Say, self._on_say)

    async def run(self) -> None:
        """Speak queued utterances until cancelled."""
        if self._synthesizer is None:
            log.warning("[voice] piper_voice is not set, so the robot cannot speak yet")
        loop = asyncio.get_running_loop()

        def on_level(level: float) -> None:  # called from the playback thread
            scaled = min(1.0, level * self._config.level_gain)
            loop.call_soon_threadsafe(self._bus.publish, SpeechLevel(scaled))

        while True:
            utterance_id, synthesis = await self._queue.get()
            if synthesis is None:
                self._bus.publish(SpeakingFinished(utterance_id))
                continue
            stop = self._stop = threading.Event()
            started = False
            try:
                audio, rate = await synthesis
                if not stop.is_set():
                    started = True
                    self._bus.publish(SpeakingStarted(utterance_id))
                    await asyncio.to_thread(self._speaker.play, audio, rate, on_level, stop)
            except VoiceError as exc:
                log.warning("could not speak: %s", exc)
            finally:
                stop.set()
                self._stop = None
                if started:
                    # Queued behind any level readings still on their way from the thread.
                    loop.call_soon_threadsafe(self._bus.publish, SpeechLevel(0.0))
                self._bus.publish(SpeakingFinished(utterance_id))

    def close(self) -> None:
        if self._stop is not None:
            self._stop.set()
        self._worker.shutdown(wait=False, cancel_futures=True)
        self._speaker.close()

    async def _on_say(self, say: Say) -> None:
        self._next_id += 1
        if say.urgent:  # VO3: drop what is waiting and cut off what is playing
            while not self._queue.empty():
                dropped_id, dropped = self._queue.get_nowait()
                if dropped is not None:
                    dropped.cancel()
                self._bus.publish(SpeakingFinished(dropped_id))
            if self._stop is not None:
                self._stop.set()
        synthesis = None
        if self._synthesizer is not None:
            synthesis = asyncio.get_running_loop().run_in_executor(
                self._worker, self._synthesizer.synthesize, say.text
            )
            # A dropped utterance is never awaited. Collect its result so nothing is reported.
            synthesis.add_done_callback(lambda task: task.cancelled() or task.exception())
        self._queue.put_nowait((self._next_id, synthesis))
