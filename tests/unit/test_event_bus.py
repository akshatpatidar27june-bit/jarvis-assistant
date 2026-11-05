import asyncio
import threading
from typing import ClassVar

import pytest

from shilex.core.events import EventBus, EventPayload


class Ping(EventPayload):
    event_type: ClassVar[str] = "test.ping"
    n: int


class Level(EventPayload):
    event_type: ClassVar[str] = "test.level"
    lossy: ClassVar[bool] = True
    v: float


class Untyped(EventPayload):
    pass


def test_publish_orders_and_filters():
    bus = EventBus()
    got: list[int] = []
    levels: list[float] = []
    bus.subscribe(lambda e: got.append(e.payload.n), types={"test.ping"})
    bus.subscribe(lambda e: levels.append(e.payload.v), types={"test.level"})
    for i in range(5):
        bus.publish(Ping(n=i))
    bus.publish(Level(v=0.5))
    assert got == [0, 1, 2, 3, 4]
    assert levels == [0.5]


def test_sequence_monotonic_and_json():
    bus = EventBus()
    a = bus.publish(Ping(n=1), correlation_id="turn_1")
    b = bus.publish(Ping(n=2))
    assert b.seq == a.seq + 1
    data = a.to_json_dict()
    assert data["type"] == "test.ping" and data["payload"] == {"n": 1}
    assert data["correlation_id"] == "turn_1"


def test_failing_subscriber_is_isolated():
    bus = EventBus()
    got = []

    def boom(_):
        raise RuntimeError("x")

    bus.subscribe(boom)
    bus.subscribe(lambda e: got.append(e))
    bus.publish(Ping(n=1))
    assert len(got) == 1


def test_unsubscribe():
    bus = EventBus()
    got = []
    sub = bus.subscribe(got.append)
    sub.close()
    bus.publish(Ping(n=1))
    assert got == []


def test_payload_without_type_rejected():
    with pytest.raises(TypeError):
        EventBus().publish(Untyped())


async def test_stream_receives_from_other_thread():
    bus = EventBus()
    stream = bus.stream(types={"test.ping"})
    t = threading.Thread(target=lambda: bus.publish(Ping(n=7)))
    t.start()
    t.join()
    event = await asyncio.wait_for(stream.__anext__(), 1)
    assert event.payload.n == 7
    stream.close()


async def test_stream_drops_lossy_when_full_and_flags_overflow():
    bus = EventBus()
    stream = bus.stream(maxsize=2)
    bus.publish(Ping(n=1))
    bus.publish(Ping(n=2))
    bus.publish(Level(v=1.0))
    assert not stream.overflowed
    bus.publish(Ping(n=3))
    assert stream.overflowed
