"""The whole voice loop with real modules and stand-in devices and models.

Key press or wake word -> listen -> transcript -> model -> speech -> listen again -> quiet -> idle.
"""

import asyncio
import random
from dataclasses import replace

import numpy as np

from classbot.behavior import Behavior
from classbot.brain import Brain
from classbot.bus import Bus
from classbot.events import Expression, KeyPressed, PersonSeen, Say, StateChanged, Transcript
from classbot.hearing import Hearing
from classbot.voice import Voice
from fakes import (
    FULL,
    HEARING,
    FakeLlm,
    FakeMicrophone,
    FakeSpeaker,
    FakeSynthesizer,
    FakeTranscriber,
    Recorder,
    silence,
    tone,
    wait_until,
)

SPEECH = np.concatenate([silence(0.3), tone(0.6), silence(1.5)])


def run_loop(sounds, heard, replies, start=None):
    async def main():
        bus = Bus()
        recorder = Recorder(bus, StateChanged, Expression, Transcript, Say)
        behavior = Behavior(bus)
        synthesizer = FakeSynthesizer()
        hearing = Hearing(
            bus,
            HEARING,
            FULL.root,
            lambda: FakeMicrophone(sounds.pop(0) if sounds else None),
            FakeTranscriber(*heard),
        )
        brain = Brain(
            bus,
            replace(FULL.brain, model="test-model"),
            FULL.root,
            "Testbot",
            FakeLlm(*replies),
            random.Random(1),
        )
        voice = Voice(bus, FULL.voice, FULL.root, synthesizer, FakeSpeaker())
        tasks = [asyncio.create_task(m.run()) for m in (hearing, voice)]
        try:
            bus.publish(start or KeyPressed(HEARING.talk_key))
            await wait_until(
                lambda: [e.to_state for e in recorder.of(StateChanged)][-1:] == ["IDLE"]
            )
            await bus.drain()
        finally:
            hearing.close()
            brain.close()
            voice.close()
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await bus.stop()
        return recorder, synthesizer, behavior

    return asyncio.run(main())


def test_two_exchanges_then_quiet_returns_to_idle():
    recorder, synthesizer, behavior = run_loop(
        sounds=[SPEECH, SPEECH],
        heard=["what is the biggest planet", "how big is it"],
        replies=["Jupiter is the biggest planet.", "It is huge. About eleven Earths wide."],
    )
    assert [(e.from_state, e.to_state) for e in recorder.of(StateChanged)] == [
        ("IDLE", "ATTEND"),
        ("ATTEND", "CONVERSE"),
        ("CONVERSE", "ATTEND"),
        ("ATTEND", "CONVERSE"),
        ("CONVERSE", "ATTEND"),
        ("ATTEND", "IDLE"),
    ]
    assert synthesizer.texts == [
        "Jupiter is the biggest planet.",
        "It is huge.",
        "About eleven Earths wide.",
    ]
    expressions = [e.name for e in recorder.of(Expression)]
    assert expressions[:4] == ["listening", "thinking", "talking", "listening"]
    assert expressions[-1] == "idle"
    assert behavior.state == "IDLE"


def test_model_failure_says_a_canned_line_and_goes_idle():
    recorder, synthesizer, behavior = run_loop(sounds=[SPEECH], heard=["are you awake"], replies=[])
    assert [(e.from_state, e.to_state) for e in recorder.of(StateChanged)] == [
        ("IDLE", "ATTEND"),
        ("ATTEND", "CONVERSE"),
        ("CONVERSE", "IDLE"),
    ]
    assert len(synthesizer.texts) == 1
    assert behavior.state == "IDLE"


def test_the_wake_word_starts_a_conversation_without_a_key():
    recorder, synthesizer, behavior = run_loop(
        sounds=[SPEECH, SPEECH, SPEECH],
        heard=["is it lunch yet", "Hey robot, what is the biggest planet?", "how big is it"],
        replies=["Jupiter is the biggest planet.", "About eleven Earths wide."],
        start=PersonSeen(1, (0.4, 0.3, 0.2, 0.3), 1.0),
    )
    # Talk without the wake word is ignored. Follow-up questions do not need it.
    assert [t.text for t in recorder.of(Transcript)] == [
        "what is the biggest planet",
        "how big is it",
    ]
    assert synthesizer.texts == ["Jupiter is the biggest planet.", "About eleven Earths wide."]
    assert [e.to_state for e in recorder.of(StateChanged)][-1] == "IDLE"
