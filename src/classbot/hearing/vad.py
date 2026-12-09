"""Voice activity detection: finds where one utterance starts and ends. SPEC H2.

A simple loudness test. Time is counted in samples, not by the clock, so it behaves the
same with a live microphone and with a file.
"""

from __future__ import annotations

from collections import deque

import numpy as np

from classbot.config import HearingConfig
from classbot.hearing.interface import Audio

WAITING = "waiting"
SPEAKING = "speaking"
DONE = "done"
TIMEOUT = "timeout"


class UtteranceDetector:
    def __init__(self, config: HearingConfig, wait_forever: bool = False) -> None:
        self._config = config
        self._wait_forever = wait_forever  # no timeout while waiting for speech to start
        self.status = WAITING
        self._preroll: deque[Audio] = deque()
        self._preroll_s = 0.0
        self._kept: list[Audio] = []
        self._waited_s = 0.0
        self._loud_run_s = 0.0
        self._quiet_run_s = 0.0
        self._spoken_s = 0.0

    def feed(self, chunk: Audio) -> str:
        """Take the next chunk of sound and return the status after it."""
        if self.status in (DONE, TIMEOUT):
            return self.status
        config = self._config
        seconds = len(chunk) / config.sample_rate
        loud = float(np.sqrt(np.mean(np.square(chunk, dtype=np.float64)))) >= config.vad_threshold

        if self.status == WAITING:
            self._preroll.append(chunk)
            self._preroll_s += seconds
            self._waited_s += seconds
            self._loud_run_s = self._loud_run_s + seconds if loud else 0.0
            if self._loud_run_s >= config.vad_start_s:
                self.status = SPEAKING
                self._kept = list(self._preroll)
                self._spoken_s = self._preroll_s
                self._preroll.clear()
            elif not self._wait_forever and self._waited_s >= config.listen_timeout_s:
                self.status = TIMEOUT
                self._preroll.clear()
            else:
                limit = config.vad_preroll_s + config.vad_start_s
                while self._preroll_s - len(self._preroll[0]) / config.sample_rate >= limit:
                    self._preroll_s -= len(self._preroll.popleft()) / config.sample_rate
            return self.status

        self._kept.append(chunk)
        self._spoken_s += seconds
        self._quiet_run_s = 0.0 if loud else self._quiet_run_s + seconds
        if self._quiet_run_s >= config.vad_end_silence_s:
            self.status = DONE
        elif self._spoken_s >= config.max_utterance_s:
            self.status = DONE
        return self.status

    def audio(self) -> Audio:
        """The utterance, once the status is DONE. Calling this hands the audio over."""
        kept, self._kept = self._kept, []
        return np.concatenate(kept) if kept else np.zeros(0, np.float32)
