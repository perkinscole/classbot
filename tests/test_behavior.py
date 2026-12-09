import asyncio

from classbot.behavior import ATTEND, CONVERSE, IDLE, Behavior
from classbot.bus import Bus
from classbot.events import (
    Expression,
    ListenTimeout,
    ReplyFinished,
    Say,
    SpeakingFinished,
    SpeakingStarted,
    StateChanged,
    Transcript,
    WakeHeard,
)
from fakes import Recorder


def play(*events):
    """Publish events one at a time and return the states and expressions that result."""

    async def main():
        bus = Bus()
        behavior = Behavior(bus)
        recorder = Recorder(bus, StateChanged, Expression)
        for event in events:
            bus.publish(event)
            await bus.drain()
        await bus.stop()
        states = [(e.from_state, e.to_state) for e in recorder.of(StateChanged)]
        return behavior.state, states, [e.name for e in recorder.of(Expression)]

    return asyncio.run(main())


WAKE = WakeHeard(0.0)
HEARD = Transcript("why is the sky blue", 0.9)
SPOKEN = [Say("Good question."), SpeakingStarted(1), SpeakingFinished(1)]


def test_starts_idle_and_stays_idle_without_a_wake():
    state, states, _ = play(HEARD, ListenTimeout(), ReplyFinished(True))
    assert state == IDLE and states == []


def test_wake_starts_listening():
    state, states, expressions = play(WAKE)
    assert state == ATTEND
    assert states == [(IDLE, ATTEND)]
    assert expressions == ["listening"]


def test_nobody_speaking_returns_to_idle():
    state, states, expressions = play(WAKE, ListenTimeout())
    assert state == IDLE
    assert states == [(IDLE, ATTEND), (ATTEND, IDLE)]
    assert expressions == ["listening", "idle"]


def test_a_full_exchange_thinks_talks_then_listens_for_a_follow_up():
    state, states, expressions = play(WAKE, HEARD, *SPOKEN, ReplyFinished(True))
    assert state == ATTEND
    assert states == [(IDLE, ATTEND), (ATTEND, CONVERSE), (CONVERSE, ATTEND)]
    assert expressions == ["listening", "thinking", "talking", "listening"]


def test_waits_for_every_sentence_to_be_spoken_before_listening_again():
    events = [WAKE, HEARD, Say("One."), Say("Two."), ReplyFinished(True)]
    assert play(*events)[0] == CONVERSE
    events += [SpeakingStarted(1), SpeakingFinished(1)]
    assert play(*events)[0] == CONVERSE
    events += [SpeakingStarted(2), SpeakingFinished(2)]
    assert play(*events)[0] == ATTEND


def test_does_not_leave_converse_until_the_brain_says_the_reply_is_finished():
    # The first sentence can finish playing before the model has produced the second.
    state, _, _ = play(WAKE, HEARD, *SPOKEN)
    assert state == CONVERSE


def test_a_failed_reply_ends_the_conversation_after_the_canned_line():
    state, states, expressions = play(WAKE, HEARD, *SPOKEN, ReplyFinished(False))
    assert state == IDLE
    assert states[-1] == (CONVERSE, IDLE)
    assert expressions[-1] == "idle"


def test_wake_and_transcripts_are_ignored_while_conversing():
    state, states, _ = play(WAKE, HEARD, WAKE, HEARD, ListenTimeout())
    assert state == CONVERSE
    assert states == [(IDLE, ATTEND), (ATTEND, CONVERSE)]


def test_second_exchange_does_not_reuse_the_first_reply_result():
    state, _, _ = play(WAKE, HEARD, *SPOKEN, ReplyFinished(True), HEARD)
    assert state == CONVERSE
