import asyncio

from shilex.platform.base import AppInfo, RunningApp
from shilex.safety.risk import OriginKind
from shilex.tasks.model import TaskState
from shilex.tools.builtin import builtin_tools
from shilex.tools.executor import Completed, Deferred, ToolCall
from tests.fakes.platform import FakeOS, fake_platform
from tests.fakes.tools import make_harness


def harness(os=None, **kw):
    services, os = fake_platform(os)
    return make_harness(*builtin_tools(), platform=services, **kw), os


async def run(h, name, args):
    out = await h.executor.execute(ToolCall(name, args))
    assert isinstance(out, Completed), out
    return out.result


async def test_datetime_uses_clock_and_timezone():
    h, _ = harness()
    result = await run(h, "get_current_datetime", {})
    assert result.data["date"] == "2026-10-06"
    assert result.data["weekday"] == "Tuesday"
    assert result.data["time_12h"] == "8:42 PM"
    assert result.data["utc_offset"] == "+05:30"
    assert result.data["timezone"] == "Asia/Kolkata"
    h.clock.advance(3600 * 5)
    assert (await run(h, "get_current_datetime", {})).data["date"] == "2026-10-07"


async def test_open_application_and_refresh_on_miss():
    os = FakeOS(installed=[AppInfo("Google Chrome", "com.google.Chrome")])
    h, os = harness(os)
    result = await run(h, "open_application", {"name": "Chrome"})
    assert result.ok and os.launched == ["Google Chrome"]
    result = await run(h, "open_application", {"name": "Photoshop"})
    assert result.error_code == "not_found" and os.refreshes == 1
    assert h.tasks.recent()[0].state is TaskState.CANCELLED  # clarification, not failure


async def test_open_application_ambiguous():
    os = FakeOS(installed=[AppInfo("Microsoft Word", "w"), AppInfo("Microsoft Excel", "e")])
    h, _ = harness(os)
    result = await run(h, "open_application", {"name": "microsoft"})
    assert result.error_code == "ambiguous"
    assert set(result.data["candidates"]) == {"Microsoft Word", "Microsoft Excel"}


async def test_volume_actions():
    h, _ = harness()
    assert (await run(h, "control_volume", {"action": "down"})).data["level"] == 40
    assert (await run(h, "control_volume", {"action": "up", "amount": 25})).data["level"] == 65
    assert (await run(h, "control_volume", {"action": "set", "amount": 120})).error_code
    assert (await run(h, "control_volume", {"action": "set", "amount": 0})).data["level"] == 0
    assert (await run(h, "control_volume", {"action": "mute"})).data["muted"] is True
    assert (await run(h, "control_volume", {"action": "set"})).error_code == "needs_clarification"


async def test_open_url_validation():
    h, os = harness()
    assert (await run(h, "open_url", {"url": "youtube.com"})).ok
    assert os.opened_urls == ["https://youtube.com"]
    bad = await run(h, "open_url", {"url": "javascript:alert(1)"})
    assert bad.error_code == "invalid_arguments"
    bad = await run(h, "open_url", {"url": "file:///etc/passwd"})
    assert bad.error_code == "invalid_arguments" and len(os.opened_urls) == 1


async def test_system_status():
    h, _ = harness()
    result = await run(h, "get_system_status", {})
    assert "battery 84%" in result.message


async def test_quit_resolves_before_confirmation_and_voice_can_approve():
    os = FakeOS(running_apps=[RunningApp("Adobe Premiere Pro 2026", "com.adobe.PPro", 4242)])
    h, os = harness(os)
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)
    voice = h.confirmations.mint_resolver(OriginKind.VOICE)

    out = await h.executor.execute(ToolCall("quit_application", {"name": "premiere"}))
    assert isinstance(out, Deferred)
    pending = h.confirmations.pending()[0]
    assert pending.preview.title == "Quit Adobe Premiere Pro 2026"
    assert pending.preview.warning
    # Quitting is polite (the app asks to save), so a spoken yes is enough; it still asks.
    assert OriginKind.VOICE in pending.allowed_origins and out.voice_ok
    assert "saying yes" in out.interim_result().message
    assert h.tasks.active()[0].title == "Quit Adobe Premiere Pro 2026"

    assert os.quit_pids == []  # nothing happens before approval
    assert voice.approve(out.confirmation_id).ok
    result = await asyncio.wait_for(out.outcome, 1)
    assert result.ok and os.quit_pids == [4242]
    assert desktop  # a click works as well, as for every request


async def test_quit_not_running_never_asks():
    h, _ = harness()
    result = await run(h, "quit_application", {"name": "Slack"})
    assert result.error_code == "not_found"
    assert h.confirmations.pending() == []


def test_all_builtin_tools_register():
    from shilex.tools.registry import ToolRegistry

    reg = ToolRegistry()
    for spec in builtin_tools():
        reg.register(spec)
    names = {d.name for d in reg.model_declarations()}
    assert names == {
        "get_current_datetime",
        "open_application",
        "quit_application",
        "control_volume",
        "open_url",
        "get_system_status",
        "media_control",
        "clipboard_read",
        "clipboard_copy",
    }


async def test_open_url_accepts_host_port_and_rejects_schemes():
    h, os = harness()
    assert (await run(h, "open_url", {"url": "localhost:3000/app"})).ok
    for bad in ("data:text/html,hi", "mailto:a@b.c", "ftp://x.org", "https://"):
        assert (await run(h, "open_url", {"url": bad})).error_code == "invalid_arguments"
    assert os.opened_urls == ["https://localhost:3000/app"]
