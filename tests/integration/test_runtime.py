"""Boot the real composition root (scripted provider, memory vault, no audio)."""

import threading
import time

import pytest

from shilex.ai.provider import ToolCallRequested
from shilex.app.core import CoreOptions
from shilex.app.paths import AppPaths
from shilex.app.runtime import CoreRuntime
from shilex.branding import GOOGLE_SIGN_IN

KEY = "AIza-test-key-0123456789-abcdefghijklmnop"


@pytest.fixture
def runtime(tmp_path):
    rt = CoreRuntime(
        CoreOptions(
            paths=AppPaths.under(tmp_path), provider="scripted", memory_vault=True, audio=False
        )
    )
    rt.start()
    yield rt
    rt.stop()


def wait_for(predicate, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError("condition not met")


def test_boot_snapshot_and_files(runtime, tmp_path):
    snap = runtime.submit(lambda g: g.snapshot()).result(5)
    assert snap["assistant_state"] == "idle"
    assert snap["connection_state"] == "standby"
    google = {"google", "gmail", "google_calendar", "google_contacts", "youtube"}
    assert {c["id"] for c in snap["connectors"]} == (google if GOOGLE_SIGN_IN else set()) | {
        "gemini",
        "whatsapp",
        "brave_search",
        "mail",
        "anthropic",
        "openai",
    }
    # Lists reach QML; tuples are silently dropped (the Add account button vanished).
    assert all(isinstance(c["accounts"], list) for c in snap["connectors"])
    assert not any(
        spec.name.startswith("gmail_") for spec in runtime.core.registry.model_declarations()
    )
    assert snap["profile"]["local_id"].startswith("usr_")
    assert (tmp_path / "config" / "settings.json").exists()
    assert (tmp_path / "data" / "shilex.db").exists()


def test_connect_key_then_tool_call_from_model(runtime):
    events = []
    lock = threading.Lock()

    def collect(e):
        with lock:
            events.append(e.to_json_dict())

    runtime.subscribe(collect)
    outcome = runtime.submit(lambda g: g.connector_connect("gemini", KEY)).result(5)
    assert outcome.ok
    core = runtime.core
    wait_for(lambda: core.session.connected)
    loop = runtime._loop
    loop.call_soon_threadsafe(core.provider.push, ToolCallRequested("c1", "get_system_status", {}))
    wait_for(lambda: core.provider.sent.tool_results)
    assert core.provider.sent.tool_results[0][2]["ok"] is True
    with lock:
        types = [e["type"] for e in events]
    assert "task.updated" in types and "connection.state_changed" in types


def test_bad_key_rejected_and_not_stored(runtime):
    outcome = runtime.submit(lambda g: g.connector_connect("gemini", "short")).result(5)
    assert not outcome.ok
    from shilex.credentials.store import CredentialKey

    assert not runtime.core.credentials.exists(CredentialKey.GEMINI_API_KEY)


def test_quick_action_works_without_ai(runtime):
    notices = []
    runtime.subscribe(lambda e: e.type == "notice" and notices.append(e.payload.message))
    runtime.submit(lambda g: g.run_quick_action("time")).result(5)
    wait_for(lambda: notices)
    assert any(ch.isdigit() for ch in notices[0])


def test_diagnostics_report_has_no_secrets(runtime):
    runtime.submit(lambda g: g.connector_connect("gemini", KEY)).result(5)
    report = runtime.submit(lambda g: g.run_diagnostics()).result(30)
    text = report.to_text()
    assert KEY not in text
    labels = {r.label for r in report.results}
    assert {"Gemini", "Microphone", "Credential store", "Tools"} <= labels
    assert ("Gmail" in labels) == GOOGLE_SIGN_IN  # no Google check while sign-in is off


def test_settings_update_validation(runtime):
    err = runtime.submit(lambda g: g.update_settings("appearance", {"reduce_motion": True})).result(
        5
    )
    assert err is None and runtime.core.settings.current.appearance.reduce_motion
    err = runtime.submit(lambda g: g.update_settings("ai", {"idle_disconnect_minutes": 0})).result(
        5
    )
    assert err is not None


def test_first_run_setup_shows_until_finished(runtime):
    overview = runtime.submit(lambda g: g.setup_overview()).result(5)
    assert overview["needed"] is True and overview["gemini"] is False
    if runtime.core.platform.guide is not None:
        ids = [p["id"] for p in overview["permissions"]]
        expected = {"macos": ["microphone", "screen", "accessibility"], "windows": ["microphone"]}
        assert ids == expected[runtime.core.platform.os_name]
        assert {p["state"] for p in overview["permissions"]} <= {"granted", "missing", "denied"}
    runtime.submit(lambda g: g.setup_finish()).result(5)
    assert runtime.submit(lambda g: g.setup_overview()).result(5)["needed"] is False
