"""In-process async publish/subscribe for typed events. SPEC section 4.1.

Each subscription has its own queue and its own task, so a slow or failing handler
never delays another subscriber. Events are delivered to each subscriber in the order
they were published. Dispatch is by exact event type.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import TypeVar

from classbot.events import Event

log = logging.getLogger(__name__)

E = TypeVar("E", bound=Event)


class _Subscription:
    def __init__(self, handler: Callable[[Event], Awaitable[None]]) -> None:
        self.handler = handler
        self.queue: asyncio.Queue[Event] = asyncio.Queue()
        self.task: asyncio.Task[None] | None = None


class Bus:
    def __init__(self) -> None:
        self._subs: dict[type[Event], list[_Subscription]] = {}
        self._pending = 0
        self._idle = asyncio.Event()
        self._idle.set()
        self._stopped = False

    def subscribe(
        self,
        event_type: type[E] | tuple[type[Event], ...],
        handler: Callable[[E], Awaitable[None]],
    ) -> None:
        """Call `handler` for every `event_type` published. Must be called on the event loop.

        Pass a tuple of types to get all of them through one handler, in the order they
        were published. Separate subscriptions do not promise an order between them.
        """
        types = event_type if isinstance(event_type, tuple) else (event_type,)
        for one in types:
            if not (isinstance(one, type) and issubclass(one, Event)):
                raise TypeError(f"not an event type: {one!r}")
        if self._stopped:
            raise RuntimeError("bus is stopped")
        sub = _Subscription(handler)  # type: ignore[arg-type]
        sub.task = asyncio.get_running_loop().create_task(self._deliver(sub))
        for one in types:
            self._subs.setdefault(one, []).append(sub)

    def publish(self, event: Event) -> None:
        """Queue `event` for every subscriber of its type. Never blocks."""
        if not isinstance(event, Event):
            raise TypeError(f"not an event: {type(event).__name__}")
        if self._stopped:
            return
        for sub in self._subs.get(type(event), ()):
            self._pending += 1
            self._idle.clear()
            sub.queue.put_nowait(event)

    async def drain(self) -> None:
        """Wait until every published event has been handled, including follow-on events."""
        await self._idle.wait()

    async def stop(self) -> None:
        """Cancel all subscriber tasks. Undelivered events are dropped."""
        self._stopped = True
        tasks = list({sub.task for subs in self._subs.values() for sub in subs if sub.task})
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._subs.clear()
        self._pending = 0
        self._idle.set()

    async def _deliver(self, sub: _Subscription) -> None:
        while True:
            event = await sub.queue.get()
            try:
                await sub.handler(event)
            except Exception:
                # Log the type only. Payloads can hold names or speech (SPEC section 7).
                log.exception("handler failed for %s", type(event).__name__)
            finally:
                self._pending -= 1
                if self._pending == 0:
                    self._idle.set()
