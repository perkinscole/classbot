"""Stand-ins for hardware and models, shared by the tests. All sound here is generated."""

import asyncio
from dataclasses import replace
from pathlib import Path

import numpy as np

from classbot.brain.llm import LlmError
from classbot.config import load_config

FULL = load_config("sim", Path(__file__).resolve().parents[1] / "config", {})
HEARING = FULL.hearing
RATE = HEARING.sample_rate
CHUNK = RATE * HEARING.chunk_ms // 1000


def tone(seconds, level=0.3):
    t = np.arange(int(seconds * RATE)) / RATE
    return (level * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def silence(seconds):
    return np.zeros(int(seconds * RATE), np.float32)


def chunks(audio):
    return [audio[i : i + CHUNK] for i in range(0, len(audio) - CHUNK + 1, CHUNK)]


async def wait_until(condition, timeout=5.0):
    deadline = asyncio.get_running_loop().time() + timeout
    while not condition():
        if asyncio.get_running_loop().time() > deadline:
            raise AssertionError("timed out waiting for the condition")
        await asyncio.sleep(0.002)


class Recorder:
    """Subscribes to event types and keeps what arrives, in order."""

    def __init__(self, bus, *types):
        self.events = []
        bus.subscribe(types, self._on_event)

    async def _on_event(self, event):
        self.events.append(event)

    def of(self, kind):
        return [e for e in self.events if isinstance(e, kind)]


class FakeMicrophone:
    """Plays the given sound, then silence for ever."""

    opened = 0

    def __init__(self, audio=None, fail=False):
        type(self).opened += 1
        self._chunks = chunks(audio) if audio is not None else []
        self._fail = fail
        self.closed = False

    def read(self):
        if self._fail:
            return None
        return self._chunks.pop(0) if self._chunks else silence(HEARING.chunk_ms / 1000)

    def close(self):
        self.closed = True


class FakeTranscriber:
    def __init__(self, *texts):
        self.texts = list(texts)
        self.heard_seconds = []

    def load(self):
        pass

    def transcribe(self, audio):
        self.heard_seconds.append(len(audio) / RATE)
        return (self.texts.pop(0) if self.texts else ""), 0.9


class FakeLlm:
    """Streams scripted replies. A reply can be a string, an exception, or "hang"."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []
        self.warmed = False

    async def warm_up(self):
        self.warmed = True

    async def stream(self, messages):
        self.requests.append(messages)
        reply = self.replies.pop(0) if self.replies else LlmError("no more replies")
        if isinstance(reply, Exception):
            raise reply
        if reply == "hang":
            await asyncio.Event().wait()
        for word in reply.split(" "):
            await asyncio.sleep(0)
            yield word + " "


class FakeSynthesizer:
    def __init__(self):
        self.texts = []

    def synthesize(self, text):
        self.texts.append(text)
        return tone(0.2), RATE


class FakeSpeaker:
    """Reports levels for each piece without waiting, unless `gate` holds it back."""

    def __init__(self, gate=None):
        self.played = 0
        self.interrupted = 0
        self.gate = gate
        self.closed = False

    def play(self, audio, sample_rate, on_level, stop):
        on_level(0.2)
        if self.gate is not None:
            while not self.gate.is_set() and not stop.is_set():
                stop.wait(0.002)
        if stop.is_set():
            self.interrupted += 1
            return
        self.played += 1

    def close(self):
        self.closed = True


def hearing_config(**changes):
    return replace(HEARING, **changes)
