import asyncio

import numpy as np
import pytest

from shilex.app.live_screen import LiveScreen, LiveScreenError
from shilex.config.schema import ScreenSettings
from shilex.core.events import EventBus
from shilex.platform.base import ScreenFrame
from shilex.safety.risk import OriginKind
from shilex.tools.builtin.screen import screen_tools
from shilex.tools.executor import Deferred, ToolCall
from shilex.vision.change import FrameGate
from tests.fakes.tools import make_harness


def screen(seed=0, edit=None):
    rng = np.random.default_rng(seed)
    img = rng.integers(40, 200, size=(72, 128), dtype=np.uint8)
    if edit:
        y, x, h, w, value = edit
        img[y : y + h, x : x + w] = value
    return img


def test_gate_ignores_identical_and_catches_edits():
    gate = FrameGate()
    base = screen()
    assert gate.changed(base)
    gate.mark_sent(base)
    assert not gate.changed(base.copy())
    assert gate.changed(screen(edit=(30, 20, 12, 90, 255)))  # a new error line / dialog
    assert gate.changed(screen(seed=1))  # different window


class FakeCapture:
    def __init__(self):
        self.frames = [screen()]
        self.front = "com.apple.Safari"
        self.allowed = True
        self.requested = False

    def permitted(self):
        return self.allowed

    def request_permission(self):
        self.requested = True
        return False

    def frontmost_app(self):
        return self.front

    def capture(self, max_width=1280, quality=0.7):
        return ScreenFrame(jpeg=b"jpg", thumbnail=self.frames[-1], width=128, height=72)


class Sink:
    def __init__(self, connected=True):
        self.sent = 0
        self.connected = connected

    async def send_video_frame(self, jpeg):
        if self.connected:
            self.sent += 1
        return self.connected


@pytest.fixture
def fast(monkeypatch):
    import shilex.app.live_screen as mod

    monkeypatch.setattr(mod, "FAST_INTERVAL_S", 0.01)
    monkeypatch.setattr(mod, "SLOW_INTERVAL_S", 0.01)


def make(capture=None, sink=None, settings=None):
    bus = EventBus()
    states = []
    bus.subscribe(lambda e: states.append(e.payload), types={"screen.state"})
    live = LiveScreen(
        bus, capture or FakeCapture(), sink or Sink(), lambda: settings or ScreenSettings()
    )
    return live, states


async def test_only_changed_frames_are_sent(fast):
    capture, sink = FakeCapture(), Sink()
    live, states = make(capture, sink)
    await live.start()
    await asyncio.sleep(0.1)
    assert sink.sent == 1  # static screen: just the first frame
    capture.frames.append(screen(seed=7))
    await asyncio.sleep(0.1)
    assert sink.sent == 2
    await live.stop()
    assert states[0].active and not states[-1].active


async def test_private_apps_pause_sharing(fast):
    capture, sink = FakeCapture(), Sink()
    live, states = make(capture, sink)
    await live.start()
    await asyncio.sleep(0.05)
    capture.front = "com.1password.1password"
    capture.frames.append(screen(seed=3))  # password manager visible
    await asyncio.sleep(0.1)
    assert sink.sent == 1
    assert any("Private app" in s.paused for s in states)
    await live.stop()
    with pytest.raises(LiveScreenError):
        await live.start()  # refuses to start while a private app is in front


async def test_permission_missing_explains_and_requests():
    capture = FakeCapture()
    capture.allowed = False
    live, _ = make(capture)
    with pytest.raises(LiveScreenError) as err:
        await live.start()
    assert "Screen Recording" in err.value.user_message and capture.requested
    assert not live.active


async def test_auto_off_after_silence(fast):
    live, states = make(settings=ScreenSettings(auto_off_minutes=1))
    await live.start()
    live._last_activity -= 61  # a minute without conversation
    await asyncio.sleep(0.1)
    assert not live.active


async def test_look_once_requires_connection():
    live, _ = make(sink=Sink(connected=False))
    with pytest.raises(LiveScreenError):
        await live.look_once()


async def test_voice_request_needs_approval(fast):
    capture, sink = FakeCapture(), Sink()
    live, _ = make(capture, sink)
    h = make_harness(*screen_tools(live))
    voice = h.confirmations.mint_resolver(OriginKind.VOICE)
    out = await h.executor.execute(ToolCall("screen_share", {"mode": "once"}))
    assert isinstance(out, Deferred) and sink.sent == 0
    assert "Google Gemini" in h.confirmations.pending()[0].preview.warning
    assert voice.approve(out.confirmation_id).ok
    assert (await asyncio.wait_for(out.outcome, 2)).ok and sink.sent == 1


async def test_consent_window_skips_repeat_approvals(fast, monkeypatch):
    import shilex.app.live_screen as mod

    capture, sink = FakeCapture(), Sink()
    live, _ = make(capture, sink)
    h = make_harness(*screen_tools(live))
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)
    first = await h.executor.execute(ToolCall("screen_share", {"mode": "once"}))
    assert isinstance(first, Deferred)
    desktop.approve(first.confirmation_id)
    await asyncio.wait_for(first.outcome, 2)
    second = await h.executor.execute(ToolCall("screen_share", {"mode": "once"}))
    assert not isinstance(second, Deferred) and second.result.ok and sink.sent == 2
    monkeypatch.setattr(mod, "CONSENT_WINDOW_S", 0.0)
    live.grant_consent()  # window now expires immediately
    await asyncio.sleep(0.01)
    third = await h.executor.execute(ToolCall("screen_share", {"mode": "once"}))
    assert isinstance(third, Deferred)
    h.confirmations.cancel_all("t")
    await third.outcome


async def test_every_snapshot_is_announced():
    capture, sink = FakeCapture(), Sink()
    bus = EventBus()
    seen = []
    bus.subscribe(lambda e: seen.append(e.type), types={"screen.snapshot", "notice"})
    live = LiveScreen(bus, capture, sink, lambda: ScreenSettings())
    await live.look_once()
    assert seen == ["screen.snapshot", "notice"]


class PointUi:
    def __init__(self, label):
        self.label = label
        self.clicks = []

    def element_at(self, x, y):
        return ("button", self.label) if self.label else None

    def click_at(self, x, y):
        self.clicks.append((x, y))

    def target_app(self):
        return None  # no app known: "Always allow" isn't offered


def point_harness(label):
    from tests.fakes.platform import fake_platform

    capture = FakeCapture()
    original = capture.capture
    capture.capture = lambda max_width=1280, quality=0.7: ScreenFrame(
        jpeg=b"j", thumbnail=original().thumbnail, width=128, height=72, bounds=(0, 0, 1440, 900)
    )
    sink = Sink()
    live, _ = make(capture, sink)
    services, _ = fake_platform()
    ui = PointUi(label)
    object.__setattr__(services, "ui", ui)
    live.grant_consent()
    h = make_harness(*screen_tools(live), platform=services)
    return h, live, capture, ui


async def test_click_by_sight_maps_point_and_judges_risk_by_real_control():
    h, live, capture, ui = point_harness("Skip")
    out = await h.executor.execute(
        ToolCall("screen_click", {"x": 500, "y": 500, "what": "Skip ad"})
    )
    assert out.result.error_code == "needs_clarification"  # never looked yet
    await live.look_once()
    out = await h.executor.execute(
        ToolCall("screen_click", {"x": 900, "y": 800, "what": "Skip ad"})
    )
    assert out.result.ok and ui.clicks == [(1296.0, 720.0)]
    assert "fresh snapshot" in out.result.message  # it looked again after clicking

    ui.label = "Buy now"
    out = await h.executor.execute(
        ToolCall("screen_click", {"x": 100, "y": 100, "what": "Skip ad"})
    )
    pending = h.confirmations.pending()[0]
    assert isinstance(out, Deferred) and pending.risk.name == "FINANCIAL"
    h.confirmations.cancel_all("t")
    await out.outcome

    ui.label = ""  # spot can't be identified -> ask (voice allowed)
    out = await h.executor.execute(
        ToolCall("screen_click", {"x": 100, "y": 100, "what": "thumbnail"})
    )
    assert isinstance(out, Deferred)
    assert "couldn't be identified" in h.confirmations.pending()[0].preview.warning
    h.confirmations.cancel_all("t")
    await out.outcome
    assert len(ui.clicks) == 1


async def test_click_by_sight_refuses_when_screen_changed():
    h, live, capture, ui = point_harness("Skip")
    await live.look_once()
    capture.frames.append(screen(seed=9))  # a different window is now in front
    out = await h.executor.execute(ToolCall("screen_click", {"x": 500, "y": 500, "what": "Skip"}))
    assert out.result.error_code == "needs_clarification" and "changed" in out.result.message
    assert ui.clicks == []
