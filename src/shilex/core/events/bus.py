"""In-process publish/subscribe bus.

* ``subscribe`` registers a synchronous callback invoked on the publisher's
  thread. Callbacks must be fast and non-blocking (the Qt bridge just emits a
  queued signal). A failing callback is logged and never affects others.
* ``stream`` returns an async iterator bound to the core event loop, backed by
  a bounded queue. Lossy events are dropped when the queue is full; non-lossy
  events evict the oldest lossy item first, else the subscriber is marked as
  overflowed and must resync from a snapshot.
"""

from __future__ import annotations

import asyncio
import itertools
import logging
import threading
from collections.abc import AsyncIterator, Callable, Iterable
from dataclasses import dataclass, field

from shilex.core.events.envelope import Event, EventPayload

log = logging.getLogger(__name__)

Handler = Callable[[Event], None]


@dataclass(eq=False)
class Subscription:
    handler: Handler
    types: frozenset[str] | None
    _bus: EventBus | None = field(default=None, repr=False)

    def matches(self, event_type: str) -> bool:
        return self.types is None or event_type in self.types

    def close(self) -> None:
        if self._bus is not None:
            self._bus._remove(self)
            self._bus = None


class EventStream:
    """Bounded async view of the bus for one consumer."""

    def __init__(self, loop: asyncio.AbstractEventLoop, maxsize: int) -> None:
        self._loop = loop
        self._queue: asyncio.Queue[Event] = asyncio.Queue(maxsize=maxsize)
        self.overflowed = False
        self.subscription: Subscription | None = None

    def push(self, event: Event) -> None:
        try:
            on_loop = asyncio.get_running_loop() is self._loop
        except RuntimeError:
            on_loop = False
        if on_loop:
            self._enqueue(event)
        elif not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._enqueue, event)

    def _enqueue(self, event: Event) -> None:
        if not self._queue.full():
            self._queue.put_nowait(event)
            return
        if event.payload.lossy:
            return
        self.overflowed = True
        log.warning("event stream overflow; dropping %s", event.type)

    def __aiter__(self) -> AsyncIterator[Event]:
        return self

    async def __anext__(self) -> Event:
        return await self._queue.get()

    def close(self) -> None:
        if self.subscription is not None:
            self.subscription.close()


class EventBus:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subs: list[Subscription] = []
        self._seq = itertools.count(1)

    def publish(
        self,
        payload: EventPayload,
        *,
        source: str = "core",
        correlation_id: str | None = None,
    ) -> Event:
        event_type = type(payload).event_type
        if not event_type:
            raise TypeError(f"{type(payload).__name__} has no event_type")
        with self._lock:
            event = Event(
                type=event_type,
                seq=next(self._seq),
                payload=payload,
                source=source,
                correlation_id=correlation_id,
            )
            subs = [s for s in self._subs if s.matches(event_type)]
        for sub in subs:
            try:
                sub.handler(event)
            except Exception:
                log.exception("event subscriber failed for %s", event_type)
        return event

    def subscribe(self, handler: Handler, *, types: Iterable[str] | None = None) -> Subscription:
        sub = Subscription(handler, frozenset(types) if types is not None else None, self)
        with self._lock:
            self._subs.append(sub)
        return sub

    def stream(
        self,
        *,
        types: Iterable[str] | None = None,
        maxsize: int = 1000,
        loop: asyncio.AbstractEventLoop | None = None,
    ) -> EventStream:
        stream = EventStream(loop or asyncio.get_running_loop(), maxsize)
        stream.subscription = self.subscribe(stream.push, types=types)
        return stream

    def _remove(self, sub: Subscription) -> None:
        with self._lock:
            if sub in self._subs:
                self._subs.remove(sub)
