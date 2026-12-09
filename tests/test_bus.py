import asyncio

import pytest

from classbot.bus import Bus
from classbot.events import Expression, PersonLost, StateChanged, WakeHeard


def test_delivers_in_order_to_matching_subscribers_only():
    async def scenario():
        bus = Bus()
        lost, states = [], []

        async def on_lost(event: PersonLost):
            lost.append(event.track_id)

        async def on_state(event: StateChanged):
            states.append(event)

        bus.subscribe(PersonLost, on_lost)
        bus.subscribe(StateChanged, on_state)
        for track_id in (1, 2, 3):
            bus.publish(PersonLost(track_id))
        await bus.drain()
        await bus.stop()
        return lost, states

    lost, states = asyncio.run(scenario())
    assert lost == [1, 2, 3]
    assert states == []


def test_failing_handler_keeps_running_and_does_not_affect_others():
    async def scenario():
        bus = Bus()
        flaky, steady = [], []

        async def flaky_handler(event: PersonLost):
            if event.track_id == 1:
                raise RuntimeError("boom")
            flaky.append(event.track_id)

        async def steady_handler(event: PersonLost):
            steady.append(event.track_id)

        bus.subscribe(PersonLost, flaky_handler)
        bus.subscribe(PersonLost, steady_handler)
        bus.publish(PersonLost(1))
        bus.publish(PersonLost(2))
        await bus.drain()
        await bus.stop()
        return flaky, steady

    flaky, steady = asyncio.run(scenario())
    assert flaky == [2]
    assert steady == [1, 2]


def test_drain_waits_for_events_published_by_handlers():
    async def scenario():
        bus = Bus()
        seen = []

        async def on_state(event: StateChanged):
            await asyncio.sleep(0)
            bus.publish(Expression("idle"))

        async def on_expression(event: Expression):
            seen.append(event.name)

        bus.subscribe(StateChanged, on_state)
        bus.subscribe(Expression, on_expression)
        bus.publish(StateChanged("CONVERSE", "IDLE"))
        await bus.drain()
        await bus.stop()
        return seen

    assert asyncio.run(scenario()) == ["idle"]


def test_slow_handler_does_not_delay_another_subscriber():
    async def scenario():
        bus = Bus()
        release = asyncio.Event()
        fast = asyncio.Event()

        async def slow_handler(event: PersonLost):
            await release.wait()

        async def fast_handler(event: PersonLost):
            fast.set()

        bus.subscribe(PersonLost, slow_handler)
        bus.subscribe(PersonLost, fast_handler)
        bus.publish(PersonLost(1))
        await asyncio.wait_for(fast.wait(), timeout=1)
        release.set()
        await bus.drain()
        await bus.stop()

    asyncio.run(scenario())


def test_rejects_things_that_are_not_events():
    async def scenario():
        bus = Bus()

        async def handler(event):
            pass

        with pytest.raises(TypeError):
            bus.publish("stop")  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            bus.subscribe(str, handler)  # type: ignore[type-var]
        await bus.stop()

    asyncio.run(scenario())


def test_publish_after_stop_is_ignored():
    async def scenario():
        bus = Bus()
        await bus.stop()
        bus.publish(PersonLost(1))
        await bus.drain()

    asyncio.run(scenario())


def test_one_subscription_for_several_types_keeps_publish_order():
    async def scenario():
        bus = Bus()
        seen = []

        async def handler(event):
            await asyncio.sleep(0)
            seen.append(type(event).__name__)

        bus.subscribe((PersonLost, Expression), handler)
        bus.publish(PersonLost(1))
        bus.publish(Expression("idle"))
        bus.publish(WakeHeard(0.0))  # not subscribed
        bus.publish(PersonLost(2))
        await bus.drain()
        await bus.stop()
        return seen

    assert asyncio.run(scenario()) == ["PersonLost", "Expression", "PersonLost"]
