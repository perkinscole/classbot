"""Top-level state machine: what the robot is doing right now. SPEC section 4.4.

Only the conversation states exist so far:

    IDLE --wake--> ATTEND --transcript--> CONVERSE --reply spoken--> ATTEND
    ATTEND --nobody spoke--> IDLE          CONVERSE --model failed--> IDLE

`hearing` listens only while the state is ATTEND, which is the gate in SPEC H1.
"""

from __future__ import annotations

from classbot.bus import Bus
from classbot.events import (
    ActionRequested,
    Event,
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

IDLE = "IDLE"
ATTEND = "ATTEND"
CONVERSE = "CONVERSE"

_EXPRESSIONS = {IDLE: "idle", ATTEND: "listening", CONVERSE: "thinking"}


class Behavior:
    def __init__(self, bus: Bus) -> None:
        self._bus = bus
        self.state = IDLE
        self._unspoken = 0  # Say events that voice has not finished yet
        self._reply_ok: bool | None = None  # set once brain has finished its reply
        self._end_after_reply = False  # the model asked to go idle
        self._says = 0  # voice numbers utterances in the order of Say events, from 1
        self._hints: dict[int, str] = {}  # expression to show while an utterance plays
        heard = (WakeHeard, Transcript, ListenTimeout)
        spoken = (Say, SpeakingStarted, SpeakingFinished, ReplyFinished, ActionRequested)
        bus.subscribe(heard + spoken, self._on_event)

    async def _on_event(self, event: Event) -> None:
        if isinstance(event, Say):
            self._unspoken += 1
            self._says += 1
            if event.expression is not None:
                self._hints[self._says] = event.expression
        elif isinstance(event, SpeakingFinished):
            self._unspoken = max(0, self._unspoken - 1)
            self._hints.pop(event.utterance_id, None)
            self._finish_reply_if_done()
        elif isinstance(event, SpeakingStarted):
            if self.state == CONVERSE:
                self._bus.publish(Expression(self._hints.get(event.utterance_id, "talking")))
        elif isinstance(event, ActionRequested):
            # go_idle ends the conversation once the reply has been spoken. The moving
            # actions (turn_to_speaker, spin_once) wait for the Drive milestone: they will
            # become MotionIntent here, and safety decides whether the robot moves.
            if event.name == "go_idle" and self.state == CONVERSE:
                self._end_after_reply = True
        elif isinstance(event, WakeHeard):
            if self.state == IDLE:
                self._enter(ATTEND)
        elif isinstance(event, ListenTimeout):
            if self.state == ATTEND:
                self._enter(IDLE)
        elif isinstance(event, Transcript):
            if self.state == ATTEND:
                self._reply_ok = None
                self._end_after_reply = False
                self._enter(CONVERSE)
        elif isinstance(event, ReplyFinished):
            if self.state == CONVERSE:
                self._reply_ok = event.ok
                self._finish_reply_if_done()

    def _finish_reply_if_done(self) -> None:
        """Leave CONVERSE once the reply is complete and all of it has been spoken."""
        if self.state != CONVERSE or self._reply_ok is None or self._unspoken > 0:
            return
        # After a good reply, listen for a follow-up. After a failure, end the conversation.
        self._enter(ATTEND if self._reply_ok and not self._end_after_reply else IDLE)

    def _enter(self, state: str) -> None:
        previous, self.state = self.state, state
        self._bus.publish(StateChanged(previous, state))
        self._bus.publish(Expression(_EXPRESSIONS[state]))
