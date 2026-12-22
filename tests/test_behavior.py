import asyncio
from dataclasses import replace

from classbot.behavior import (
    ATTEND,
    CONVERSE,
    IDLE,
    LOW_BATTERY,
    STOPPED,
    TELEOP,
    WANDER,
    Behavior,
)
from classbot.bus import Bus
from classbot.events import (
    BatteryState,
    EStop,
    Expression,
    LidarScan,
    ListenTimeout,
    MotionIntent,
    ObstacleState,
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
from fakes import FULL, Recorder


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


# --- moving, batteries and stopping ---

NEAR = {"left": 3.0, "right": 3.0}


class Mover:
    """A behavior with a hand-turned clock and roaming switched on."""

    def __init__(self, bus, curves=None, **changes):
        self.now = 0.0
        self.config = replace(FULL.behavior, wander_enabled=True, **changes)
        lines = {"battery_low": ["Low."], "battery_critical": ["Empty."]}
        self.behavior = Behavior(
            bus, self.config, lines, 1.5, clock=lambda: self.now, curves=curves
        )
        self.out = Recorder(bus, StateChanged, MotionIntent, Say)
        self.bus = bus

    async def tell(self, *events):
        for event in events:
            self.bus.publish(event)
            await self.bus.drain()

    async def after(self, seconds):
        self.now += seconds
        self.behavior.tick()
        await self.bus.drain()
        return self.behavior.state


def moving(check, **changes):
    async def main():
        bus = Bus()
        await check(Mover(bus, **changes))
        await bus.stop()

    asyncio.run(main())


def test_roams_after_being_idle_and_the_wake_word_ends_it():
    async def check(m):
        await m.tell(ObstacleState(NEAR, False))
        assert await m.after(1) == IDLE
        assert await m.after(5) == WANDER
        assert m.out.of(MotionIntent)[-1].source == "wander"
        assert m.out.of(MotionIntent)[-1].linear_mps > 0
        await m.tell(WAKE)
        assert m.behavior.state == ATTEND
        asked = len(m.out.of(MotionIntent))
        await m.after(1)
        assert len(m.out.of(MotionIntent)) == asked

    moving(check)


def test_does_not_roam_when_switched_off_or_without_sensors():
    async def off(m):
        m.config = m.behavior._config = replace(m.config, wander_enabled=False)
        await m.tell(ObstacleState(NEAR, False))
        assert await m.after(60) == IDLE

    async def blind(m):
        assert await m.after(60) == IDLE
        await m.tell(ObstacleState(NEAR, False))
        assert await m.after(1) == WANDER
        await m.tell(ObstacleState({}, False))
        assert await m.after(0.05) == IDLE

    moving(off)
    moving(blind)


def test_stands_still_while_someone_is_close():
    async def check(m):
        await m.tell(ObstacleState(NEAR, False), PersonSeen(1, (0.4, 0.4, 0.2, 0.2), 1.0))
        await m.after(6)
        assert m.out.of(MotionIntent)[-1] == MotionIntent(0.0, 0.0, "wander")
        await m.tell(PersonLost(1))
        await m.after(0.05)
        assert m.out.of(MotionIntent)[-1].linear_mps > 0

    moving(check)


def test_a_person_driving_takes_over_and_gives_back():
    async def check(m):
        await m.tell(ObstacleState(NEAR, False))
        await m.after(6)
        await m.tell(MotionIntent(0.1, 0.0, "teleop"))
        assert m.behavior.state == TELEOP
        assert await m.after(1) == TELEOP
        assert await m.after(1) == IDLE

    moving(check)


def test_s7_low_battery_ends_roaming_and_is_said_once():
    async def check(m):
        await m.tell(ObstacleState(NEAR, False))
        await m.after(6)
        await m.tell(BatteryState(10.4, "low"), BatteryState(10.3, "low"))
        assert await m.after(60) == LOW_BATTERY
        await m.tell(BatteryState(9.8, "critical"))
        assert [s.text for s in m.out.of(Say)] == ["Low.", "Empty."]
        await m.tell(BatteryState(12.0, "ok"))
        assert m.behavior.state == IDLE

    moving(check)


def test_s6_emergency_stop_ends_everything_until_cleared():
    async def check(m):
        await m.tell(ObstacleState(NEAR, False), WAKE, HEARD, EStop("key", True))
        assert m.behavior.state == STOPPED
        await m.tell(WAKE, HEARD, ReplyFinished(True), MotionIntent(0.1, 0.0, "teleop"))
        assert await m.after(60) == STOPPED
        await m.tell(EStop("cleared", False))
        assert m.behavior.state == IDLE

    moving(check)


class FakeCurves:
    def __init__(self):
        self.is_ready = False
        self.scans = 0

    def on_scan(self, event):
        self.scans += 1

    def on_odometry(self, event, now):
        pass

    def ready(self, now):
        return self.is_ready

    def reset(self):
        pass

    def step(self, ahead_m):
        return 0.1, 0.05


def test_roams_in_curves_only_while_the_lidars_work():
    async def check(m):
        curves = m.behavior._curves
        await m.tell(ObstacleState(NEAR, False), LidarScan("lower", 0.0, 0.0, ()))
        assert curves.scans == 1
        await m.after(6)
        assert m.out.of(MotionIntent)[-1].angular_rps == 0.0  # straight
        curves.is_ready = True
        await m.after(0.05)
        assert m.out.of(MotionIntent)[-1] == MotionIntent(0.1, 0.05, "wander")
        curves.is_ready = False
        await m.after(0.05)
        assert m.out.of(MotionIntent)[-1].angular_rps == 0.0

    async def main():
        bus = Bus()
        await check(Mover(bus, curves=FakeCurves()))
        await bus.stop()

    asyncio.run(main())
