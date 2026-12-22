"""Top-level state machine: what the robot is doing right now. SPEC section 4.4.

    IDLE --wake--> ATTEND --transcript--> CONVERSE --reply spoken--> ATTEND
    ATTEND --nobody spoke--> IDLE          CONVERSE --model failed--> IDLE
    IDLE --idle for a while, if enabled--> WANDER --wake--> ATTEND
    IDLE, WANDER --a person drives--> TELEOP --controls let go--> IDLE
    IDLE, WANDER --battery low--> LOW_BATTERY
    any --emergency stop--> STOPPED --cleared by a person--> IDLE

`hearing` listens to a conversation only while the state is ATTEND, which is the gate in SPEC H1.
Movement is only ever requested here. `safety` decides what the motors do.
"""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable, Mapping, Sequence

from classbot.bus import Bus
from classbot.config import BehaviorConfig
from classbot.events import (
    ActionRequested,
    BatteryState,
    EStop,
    Event,
    Expression,
    LidarScan,
    ListenTimeout,
    MotionIntent,
    ObstacleState,
    Odometry,
    PersonLost,
    PersonSeen,
    ReplyFinished,
    Say,
    SpeakingFinished,
    SpeakingStarted,
    StateChanged,
    Transcript,
    WakeHeard,
)
from classbot.roaming import CurveWander
from classbot.wander import Wander

IDLE = "IDLE"
ATTEND = "ATTEND"
CONVERSE = "CONVERSE"
WANDER = "WANDER"
TELEOP = "TELEOP"
LOW_BATTERY = "LOW_BATTERY"
STOPPED = "STOPPED"

_EXPRESSIONS = {
    IDLE: "idle",
    ATTEND: "listening",
    CONVERSE: "thinking",
    WANDER: "happy",
    TELEOP: "idle",
    LOW_BATTERY: "sleepy",
    STOPPED: "alarmed",
}
_AT_REST = (IDLE, WANDER, LOW_BATTERY)  # not busy with a person


class Behavior:
    def __init__(
        self,
        bus: Bus,
        config: BehaviorConfig | None = None,
        lines: Mapping[str, Sequence[str]] | None = None,
        teleop_release_s: float = 0.0,
        rng: random.Random | None = None,
        clock: Callable[[], float] | None = None,
        curves: CurveWander | None = None,
    ) -> None:
        """Without a `config` it only holds conversations and never asks to move. `curves` is
        for a robot with lidars: it takes over from straight lines while they all work."""
        self._bus = bus
        self._config = config
        self._lines = lines or {}
        self._teleop_release_s = teleop_release_s
        self._rng = rng or random.Random()
        self._clock = clock or asyncio.get_running_loop().time
        self._wander = Wander(config, self._rng) if config else None
        self._curves = curves
        self._curving = False
        self.state = IDLE
        self._since = self._clock()  # when the state last changed
        self._driven_at = float("-inf")  # when a person last steered
        self._nearest: dict[str, float] = {}
        self._people: dict[int, float] = {}  # distance by track id
        self._battery = "ok"
        self._unspoken = 0  # Say events that voice has not finished yet
        self._reply_ok: bool | None = None  # set once brain has finished its reply
        self._end_after_reply = False  # the model asked to go idle
        self._says = 0  # voice numbers utterances in the order of Say events, from 1
        self._hints: dict[int, str] = {}  # expression to show while an utterance plays
        heard = (WakeHeard, Transcript, ListenTimeout)
        spoken = (Say, SpeakingStarted, SpeakingFinished, ReplyFinished, ActionRequested)
        body = (BatteryState, EStop, MotionIntent, ObstacleState, PersonSeen, PersonLost)
        bus.subscribe(heard + spoken + body, self._on_event)
        if curves is not None:
            bus.subscribe((LidarScan, Odometry), self._on_surroundings)

    async def run(self) -> None:
        """Roam when there is nothing else to do, until cancelled."""
        if self._config is None:
            return
        while True:
            self.tick()
            await asyncio.sleep(self._config.wander_period_ms / 1000)

    def tick(self) -> None:
        """Do what depends on time passing: let go of teleop, start roaming, keep roaming."""
        now = self._clock()
        if self.state == TELEOP and now - self._driven_at > self._teleop_release_s:
            self._enter(self._rest())
        elif (
            self.state == IDLE
            and self._may_wander()
            and (now - self._since >= self._config.wander_after_s)
        ):
            self._wander.reset()
            self._curving = False
            self._enter(WANDER)
        elif self.state == WANDER and not self._nearest:
            self._enter(IDLE)  # the range sensors went quiet (S5)
        if self.state == WANDER:
            close = any(m <= self._config.wander_person_m for m in self._people.values())
            linear, angular = (0.0, 0.0) if close else self._roam(now)
            self._bus.publish(MotionIntent(linear, angular, "wander"))

    def _roam(self, now: float) -> tuple[float, float]:
        """Curves while every lidar works, otherwise straight lines and turns on the spot."""
        curving = self._curves is not None and self._curves.ready(now)
        if curving != self._curving:
            self._curving = curving
            (self._curves if curving else self._wander).reset()
        if curving:
            return self._curves.step(min(self._nearest.values()))
        return self._wander.step(self._nearest, now)

    def _may_wander(self) -> bool:
        return bool(self._config and self._config.wander_enabled and self._nearest)

    def _rest(self) -> str:
        """The state to go back to when nothing else is happening."""
        return IDLE if self._battery == "ok" else LOW_BATTERY

    async def _on_surroundings(self, event: LidarScan | Odometry) -> None:
        if isinstance(event, LidarScan):
            self._curves.on_scan(event)
        else:
            self._curves.on_odometry(event, self._clock())

    async def _on_event(self, event: Event) -> None:
        if isinstance(event, (BatteryState, EStop, MotionIntent, ObstacleState)):
            self._on_body(event)
        elif isinstance(event, PersonSeen):
            self._people[event.track_id] = event.distance_m
        elif isinstance(event, PersonLost):
            self._people.pop(event.track_id, None)
        elif isinstance(event, Say):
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
            # actions (turn_to_speaker, spin_once) are not built yet: they will become
            # MotionIntent here, and safety decides whether the robot moves.
            if event.name == "go_idle" and self.state == CONVERSE:
                self._end_after_reply = True
        elif isinstance(event, WakeHeard):
            if self.state in _AT_REST:
                self._enter(ATTEND)
        elif isinstance(event, ListenTimeout):
            if self.state == ATTEND:
                self._enter(self._rest())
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
        self._enter(ATTEND if self._reply_ok and not self._end_after_reply else self._rest())

    def _on_body(self, event: BatteryState | EStop | MotionIntent | ObstacleState) -> None:
        if isinstance(event, ObstacleState):
            self._nearest = event.nearest_m
        elif isinstance(event, MotionIntent):
            if event.source == "teleop":
                self._driven_at = self._clock()
                if self.state in _AT_REST:
                    self._enter(TELEOP)
        elif isinstance(event, EStop):
            if event.latched and self.state != STOPPED:
                self._enter(STOPPED)
            elif not event.latched and self.state == STOPPED:
                self._enter(self._rest())
        elif event.level != self._battery:  # S7
            worse = event.level == "critical" or self._battery == "ok"
            self._battery = event.level
            if worse and self._lines.get(f"battery_{event.level}"):
                self._bus.publish(Say(self._rng.choice(self._lines[f"battery_{event.level}"])))
            if self.state in _AT_REST and self.state != self._rest():
                self._enter(self._rest())

    def _enter(self, state: str) -> None:
        self._since = self._clock()
        previous, self.state = self.state, state
        self._bus.publish(StateChanged(previous, state))
        self._bus.publish(Expression(_EXPRESSIONS[state]))
