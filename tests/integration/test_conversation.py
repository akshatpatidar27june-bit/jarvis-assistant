import asyncio

from shilex.ai.events import ConnState
from shilex.ai.provider import (
    AudioOut,
    InputTranscript,
    Interrupted,
    OutputTranscript,
    ProviderAuthError,
    ProviderDisconnected,
    ResumeHandleUpdated,
    SessionEnding,
    ToolCallCancelled,
    ToolCallRequested,
    TurnComplete,
)
from shilex.platform.base import RunningApp
from shilex.safety.confirmation import ConfirmationState
from shilex.safety.risk import OriginKind
from tests.fakes.conversation import make_rig, until
from tests.fakes.platform import FakeOS


def conn_states(rig):
    return [e.payload.state for e in rig.h.events if e.type == "connection.state_changed"]


async def start(rig):
    rig.supervisor.start()
    await until(lambda: rig.session.connected)


async def test_connect_and_declares_tools():
    rig = make_rig()
    await start(rig)
    config, handle = rig.provider.connects[0]
    assert handle is None
    assert "get_current_datetime" in {t.name for t in config.tools}
    assert conn_states(rig)[:2] == [ConnState.CONNECTING, ConnState.CONNECTED]
    await rig.supervisor.stop()
    assert conn_states(rig)[-1] is ConnState.STANDBY


async def test_tool_call_round_trip_and_transcripts():
    rig = make_rig()
    await start(rig)
    rig.provider.push(
        InputTranscript("Aaj kya "),
        InputTranscript("date hai?"),
        ToolCallRequested("c1", "get_current_datetime", {}),
    )
    await until(lambda: rig.provider.sent.tool_results)
    call_id, name, result = rig.provider.sent.tool_results[0]
    assert (call_id, name, result["ok"]) == ("c1", "get_current_datetime", True)
    assert result["data"]["weekday"] == "Tuesday"

    rig.provider.push(
        AudioOut(b"\x00\x01"),
        OutputTranscript("Aaj "),
        OutputTranscript("Tuesday hai."),
        TurnComplete(),
    )
    await until(
        lambda: any(
            e.type == "transcript.updated" and e.payload.role == "assistant" and e.payload.final
            for e in rig.h.events
        )
    )
    finals = [
        (e.payload.role, e.payload.text)
        for e in rig.h.events
        if e.type == "transcript.updated" and e.payload.final
    ]
    assert finals == [("user", "Aaj kya date hai?"), ("assistant", "Aaj Tuesday hai.")]
    assert rig.speaker.played == [b"\x00\x01"]
    await rig.supervisor.stop()


async def test_deferred_confirmation_notifies_model_after_desktop_approval():
    os = FakeOS(running_apps=[RunningApp("Safari", "com.apple.Safari", 77)])
    rig = make_rig(os=os)
    desktop = rig.h.confirmations.mint_resolver(OriginKind.DESKTOP)
    await start(rig)
    rig.provider.push(ToolCallRequested("c9", "quit_application", {"name": "safari"}))
    await until(lambda: rig.provider.sent.tool_results)
    interim = rig.provider.sent.tool_results[0][2]
    assert interim["data"]["status"] == "awaiting_user_confirmation"
    assert rig.os.quit_pids == []

    pending = rig.h.confirmations.pending()[0]
    desktop.approve(pending.id)
    await until(lambda: rig.provider.sent.texts)
    assert rig.provider.sent.texts[0].startswith("[App notice]")
    assert rig.os.quit_pids == [77]
    await rig.supervisor.stop()


async def test_model_cancellation_cancels_pending_confirmation():
    os = FakeOS(running_apps=[RunningApp("Safari", "com.apple.Safari", 77)])
    rig = make_rig(os=os)
    await start(rig)
    rig.provider.push(ToolCallRequested("c1", "quit_application", {"name": "safari"}))
    await until(lambda: rig.h.confirmations.pending())
    cfm_id = rig.h.confirmations.pending()[0].id
    rig.provider.push(ToolCallCancelled(("c1",)))
    await until(lambda: not rig.h.confirmations.pending())
    resolved = [e.payload.request for e in rig.h.events if e.type == "confirmation.resolved"]
    assert resolved[0].id == cfm_id and resolved[0].state is ConfirmationState.CANCELLED
    assert rig.os.quit_pids == []
    await rig.supervisor.stop()


async def test_barge_in_flushes_and_interrupt_drops_rest_of_turn():
    rig = make_rig()
    await start(rig)
    rig.provider.push(AudioOut(b"a"), Interrupted())
    await until(lambda: rig.speaker.flushes == 1)
    rig.provider.push(AudioOut(b"b"))
    await until(lambda: len(rig.speaker.played) == 2)
    await rig.session.interrupt()  # Stop button while speaking
    rig.provider.push(AudioOut(b"c"), TurnComplete(), AudioOut(b"d"))
    await until(lambda: len(rig.speaker.played) == 3)
    assert rig.speaker.played == [b"a", b"b", b"d"]
    await rig.supervisor.stop()


async def test_go_away_reconnects_with_resume_handle():
    rig = make_rig()
    await start(rig)
    rig.provider.push(ResumeHandleUpdated("h-123"), SessionEnding(5.0))
    await until(lambda: len(rig.provider.connects) == 2)
    assert rig.provider.connects[1][1] == "h-123"
    await rig.supervisor.stop()


async def test_transient_failures_back_off_then_recover():
    rig = make_rig()
    rig.provider.fail_next_connects = [ProviderDisconnected("x"), ProviderDisconnected("y")]
    await start(rig)
    states = conn_states(rig)
    assert states.count(ConnState.BACKOFF) == 2
    assert ConnState.RECOVERED in states and states[-1] is ConnState.CONNECTED
    backoff = next(
        e.payload
        for e in rig.h.events
        if e.type == "connection.state_changed" and e.payload.state is ConnState.BACKOFF
    )
    assert backoff.retry_in_s is not None and "interrupted" in backoff.detail
    await rig.supervisor.stop()


async def test_mid_session_drop_reconnects():
    rig = make_rig()
    await start(rig)
    rig.provider.drop_connection(ProviderDisconnected("boom"))
    await until(lambda: len(rig.provider.connects) == 2)
    assert ConnState.BACKOFF in conn_states(rig)
    await rig.supervisor.stop()


async def test_auth_error_goes_offline_and_waits_for_user():
    rig = make_rig()
    rig.provider.fail_next_connects = [ProviderAuthError("bad", user_message="Bad key")]
    rig.supervisor.start()
    await until(lambda: ConnState.OFFLINE in conn_states(rig))
    offline = [e.payload for e in rig.h.events if e.type == "connection.state_changed"][-1]
    assert offline.needs_user_action and offline.detail == "Bad key"
    await asyncio.sleep(0.1)
    assert rig.provider.connects == []  # no hammering with a bad key
    rig.supervisor.retry_now()
    await until(lambda: rig.session.connected)
    await rig.supervisor.stop()


async def test_send_text_when_offline_is_refused():
    rig = make_rig()
    assert await rig.session.send_text("hello") is False
    await start(rig)
    assert await rig.session.send_text("  Chrome kholo ") is True
    assert rig.provider.sent.texts == ["Chrome kholo"]
    await rig.supervisor.stop()


async def test_tool_registry_change_renews_session():
    from tests.fakes.tools import echo_spec

    rig = make_rig()
    await start(rig)
    rig.h.registry.register(echo_spec())
    rig.provider.push(TurnComplete())
    await until(lambda: len(rig.provider.connects) == 2)
    assert "echo" in {t.name for t in rig.provider.connects[1][0].tools}
    await rig.supervisor.stop()


async def test_audio_spoken_while_connecting_is_delivered():
    rig = make_rig()
    send = asyncio.ensure_future(rig.session.send_audio(b"\x00\x01"))
    await asyncio.sleep(0.05)
    assert rig.provider.sent.audio_chunks == 0
    await start(rig)
    await asyncio.wait_for(send, 1)
    assert rig.provider.sent.audio_chunks == 1
    await rig.supervisor.stop()


async def test_unheard_speech_does_not_force_reconnect(monkeypatch):
    import shilex.ai.session as session_mod

    monkeypatch.setattr(session_mod, "STALLED_AFTER_S", 0.3)
    monkeypatch.setattr(session_mod, "UNHEARD_RESET_S", 0.2)
    rig = make_rig()
    await start(rig)
    rig.session.mark_user_turn_ended()  # local VAD: noise the model never transcribes
    await asyncio.sleep(1.5)
    assert len(rig.provider.connects) == 1  # no forced reconnect
    acts = [e.payload.activity.value for e in rig.h.events if e.type == "conversation.activity"]
    assert acts[-1] == "assistant_done"  # UI left "thinking"

    rig.provider.push(InputTranscript("hello?"))  # heard, but never answered -> real stall
    await until(lambda: len(rig.provider.connects) == 2, 3)
    await rig.supervisor.stop()


async def test_music_playing_unaddressed_speech_is_ignored():
    from shilex.ai.wake_gate import WakeGate

    rig = make_rig(wake_gate=WakeGate(lambda: True, lambda: 0.0))
    await start(rig)
    rig.provider.push(
        InputTranscript("tum hi ho, ab tum hi ho"),
        AudioOut(b"\x01\x02"),
        OutputTranscript("Kya aap..."),
        ToolCallRequested("c1", "get_current_datetime", {}),
    )
    await until(lambda: rig.provider.sent.tool_results)
    assert rig.provider.sent.tool_results[0][2]["error"] == "not_addressed"
    rig.provider.push(TurnComplete())
    await asyncio.sleep(0.05)
    assert rig.speaker.played == []
    await rig.supervisor.stop()


async def test_music_playing_addressed_speech_is_answered():
    from shilex.ai.wake_gate import WakeGate

    rig = make_rig(wake_gate=WakeGate(lambda: True, lambda: 0.0))
    await start(rig)
    rig.provider.push(
        AudioOut(b"\x01"), InputTranscript("Jarvis, time kya hua?"), AudioOut(b"\x02")
    )
    await until(lambda: len(rig.speaker.played) == 2)
    assert rig.speaker.played == [b"\x01", b"\x02"]  # held audio released in order
    rig.provider.push(ToolCallRequested("c1", "get_current_datetime", {}))
    await until(lambda: rig.provider.sent.tool_results)
    assert rig.provider.sent.tool_results[0][2]["ok"] is True
    await rig.supervisor.stop()


async def test_idle_session_is_kept_alive_with_a_little_silence(monkeypatch):
    # Gemini closes sessions that receive nothing for ~150 s (1008, verified 2026-10-12).
    import shilex.ai.session as session_mod

    monkeypatch.setattr(session_mod, "KEEPALIVE_S", 0.05)
    rig = make_rig()
    await start(rig)
    await until(lambda: rig.provider.sent.audio_chunks >= 1, limit=4.0)
    assert rig.provider.sent.texts == []  # nothing visible to the model besides silence
    await rig.supervisor.stop()


async def test_expired_session_is_not_resumed_again():
    # 2026-10-12 08:23: after an overnight idle disconnect, 7 reconnects failed with
    # "BidiGenerateContent session expired" because the old resume handle was reused.
    rig = make_rig()
    session = rig.session
    session._resume_handle = "stale-handle"
    session._handle_at = asyncio.get_running_loop().time()  # recent, yet Google says expired
    handles = []
    real_connect = rig.provider.connect

    async def connect(config, handle=None):
        handles.append(handle)
        if handle:
            raise ProviderDisconnected("1008 None. BidiGenerateContent session expired")
        await real_connect(config, handle)

    rig.provider.connect = connect
    rig.supervisor.start()
    await until(lambda: session.connected, limit=3.0)
    assert handles[:2] == ["stale-handle", None]
    await rig.supervisor.stop()


async def test_old_resume_handle_is_dropped_before_connecting():
    rig = make_rig()
    rig.session._resume_handle = "from-last-night"
    rig.session._handle_at = asyncio.get_running_loop().time() - 3 * 3600
    await start(rig)
    assert rig.provider.connects[0][1] is None
    await rig.supervisor.stop()


async def test_settings_change_renews_an_idle_session():
    # Changing the voice (or tools) while idle used to wait for the next reply.
    rig = make_rig()
    await start(rig)
    assert len(rig.provider.connects) == 1
    rig.h.registry.set_disabled(frozenset({"music"}))  # bumps the revision
    await until(lambda: len(rig.provider.connects) == 2, limit=4.0)
    await until(lambda: rig.session.connected)
    await rig.supervisor.stop()


async def test_app_notices_wait_until_the_assistant_finishes_speaking():
    """A notice sent mid-sentence made Gemini stop talking (seen 9 times in one run)."""
    rig = make_rig()
    await start(rig)
    rig.provider.push(AudioOut(b"\x00\x01"))
    await until(lambda: rig.session._speaking)
    await rig.session.notify_model("[App notice] The screen task is waiting for approval.")
    assert rig.provider.sent.texts == []  # held: not interrupting the reply
    rig.provider.push(TurnComplete())
    await until(lambda: rig.provider.sent.texts)
    assert "waiting for approval" in rig.provider.sent.texts[0]
    await rig.supervisor.stop()
