"""Long-running housekeeping tasks owned by the runtime."""

from __future__ import annotations

import asyncio
import logging
import sys
from typing import ClassVar

from shilex.ai.events import ConversationActivity, TranscriptUpdated, UserNotice
from shilex.app.audio_watch import AudioWatcher
from shilex.app.core import Core
from shilex.app.mail_watch import MailWatch
from shilex.core.events import Event, EventPayload
from shilex.credentials.store import CredentialKey
from shilex.personal.briefing import MorningBriefing
from shilex.tools.features import disabled_features

log = logging.getLogger(__name__)

METRICS_INTERVAL_S = 2.0


class SystemMetrics(EventPayload):
    event_type: ClassVar[str] = "system.metrics"
    lossy: ClassVar[bool] = True

    cpu_percent: float
    memory_percent: float
    battery_percent: float | None
    on_ac_power: bool | None
    network_up: bool


class CalendarSummaryUpdated(EventPayload):
    event_type: ClassVar[str] = "calendar.summary"

    connected: bool
    events: tuple[dict[str, str], ...] = ()


class TodoSummaryUpdated(EventPayload):
    event_type: ClassVar[str] = "todos.summary"

    today: tuple[dict[str, object], ...] = ()
    inbox: int = 0


MAIL_CHECK_S = 30.0  # cheap change check (one tiny request)
SUMMARY_INTERVAL_S = 300.0  # calendar/tasks refresh


class BackgroundServices:
    def __init__(self, core: Core) -> None:
        self._core = core
        self._tasks: list[asyncio.Task[None]] = []
        self._last_activity = 0.0
        self._writes: set[asyncio.Task[None]] = set()

    def start(self) -> None:
        loop = asyncio.get_running_loop()
        core = self._core
        self._last_activity = loop.time()
        core.bus.subscribe(
            self._on_activity,
            types={ConversationActivity.event_type, TranscriptUpdated.event_type, "task.updated"},
        )
        self._apply_log_level()
        core.bus.subscribe(self._on_confirmation, types={"confirmation.requested"})
        core.bus.subscribe(self._on_settings_changed, types={"settings.changed"})
        self._briefing = MorningBriefing(
            core.bus, lambda: core.settings.current.general.morning_briefing,
            core.session.notify_model, core.options.paths.data_dir / "briefing.json",
            core.clock.now,
        )  # fmt: skip
        self._audio = AudioWatcher(core)
        self._audio.start()
        self._tasks = [
            loop.create_task(self._metrics_loop(), name="metrics"),
            loop.create_task(self._track_front_app(), name="front-app"),
            loop.create_task(self._idle_loop(), name="idle-disconnect"),
            loop.create_task(self._prune_transcripts(), name="transcript-prune"),
            loop.create_task(self._update_loop(), name="update-check"),
            loop.create_task(self._audio.run(), name="audio-route"),
        ]
        self._tasks.append(loop.create_task(self._load_google_identity(), name="google-id"))
        self._tasks.append(loop.create_task(core.media_watch.run(), name="media-watch"))
        self._tasks.append(loop.create_task(core.contacts_sync.run(), name="contacts-sync"))
        core.bus.subscribe(
            lambda _e: core.contacts_sync.request_sync(), types={"connector.changed"}
        )
        self._mail_wake = asyncio.Event()
        core.bus.subscribe(lambda _e: self._mail_wake.set(), types={"connector.changed"})
        core.bus.subscribe(lambda _e: self._apply_tool_groups(), types={"connector.changed"})
        self._tasks.append(loop.create_task(self._mail_loop(), name="mail-summary"))
        core.bus.subscribe(lambda _e: self._schedule_todo_summary(), types={"todos.changed"})
        self._schedule_todo_summary()
        if getattr(core.credentials, "access_refused", False):
            core.bus.publish(
                UserNotice(
                    level="warning",
                    message="macOS didn't let me read my saved keys. Quit and reopen me, and "
                    "click “Always Allow” when macOS asks about the keychain.",
                    code="keychain_refused",
                )
            )
        if core.settings.current.ai.connect_on_startup and core.credentials.exists(
            CredentialKey.GEMINI_API_KEY
        ):
            core.supervisor.start()

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    def _on_confirmation(self, event: Event) -> None:
        """Turn the mic on so a spoken 'confirm' is heard even if listening had timed out."""
        core = self._core
        request = getattr(event.payload, "request", None)
        voice_ok = request is not None and "voice" in [o.value for o in request.allowed_origins]
        if (
            voice_ok
            and core.voice is not None
            and not core.voice.listening
            and core.settings.current.voice.voice_confirmation
        ):
            core.voice.start_listening()

    def _on_settings_changed(self, event: Event) -> None:
        sections = getattr(event.payload, "sections", ())
        if "features" in sections or "ai" in sections:
            self._apply_features()
        if "general" in sections:
            self._apply_login_item()
        if "google" in sections:
            self._core.contacts_sync.request_sync()  # re-syncs from the chosen account
            self._mail_wake.set()
        if "advanced" in sections:
            self._apply_log_level()
        if "voice" in sections:
            self._audio.settings_changed()

    def _apply_features(self) -> None:
        """A switch was flipped: stop what's now off and refresh what's shown."""
        core = self._core
        features = core.settings.current.features
        self._apply_tool_groups()
        if not features.screen and core.live_screen.active:
            stop = asyncio.get_running_loop().create_task(
                core.live_screen.stop("turned off in Settings")
            )
            self._writes.add(stop)
            stop.add_done_callback(self._writes.discard)
        core.contacts_sync.request_sync()  # syncs, or deletes the copy when off
        self._mail_wake.set()

    def _apply_tool_groups(self) -> None:
        """Which tools the assistant gets; the live session re-declares them on a change."""
        current = self._core.settings.current
        self._core.registry.set_disabled(
            disabled_features(
                current.features,
                current.ai.search,
                self._core.gmail.can_read,
                self._core.calendar.has_source(),
            )
        )

    def _apply_login_item(self) -> None:
        from shilex.platform.macos import login_item as mac_login
        from shilex.platform.windows import login_item as windows_login

        # Both import anywhere; each is supported only in its own installed app.
        login_item = mac_login if sys.platform == "darwin" else windows_login
        if not login_item.supported():
            return
        wanted = self._core.settings.current.general.open_at_login
        problem = login_item.set_enabled(wanted)
        if problem:
            self._core.bus.publish(UserNotice(level="warning", message=problem))

    def _apply_log_level(self) -> None:
        level = self._core.settings.current.advanced.log_level
        logging.getLogger().setLevel(getattr(logging, level, logging.INFO))

    def _on_activity(self, event: Event) -> None:
        self._last_activity = asyncio.get_running_loop().time()
        payload = event.payload
        keep = self._core.settings.current.privacy.transcript_retention_days > 0
        if isinstance(payload, TranscriptUpdated) and payload.final and keep:
            if payload.role == "notice":
                return
            write = asyncio.get_running_loop().create_task(
                self._core.transcripts.add(payload.role, payload.text, self._core.clock.now())
            )
            self._writes.add(write)
            write.add_done_callback(self._writes.discard)

    async def _load_google_identity(self) -> None:
        core = self._core
        if core.google.any_connected():
            await core.google.load_emails()
            core.connectors.notify_changed("google")

    async def _mail_loop(self) -> None:
        loop = asyncio.get_running_loop()
        watch = MailWatch(self._core)
        next_summary = 0.0
        while True:
            forced = self._mail_wake.is_set()
            self._mail_wake.clear()
            await watch.check(loop.time(), forced)
            if forced or loop.time() >= next_summary:
                await self._calendar_summary()
                await self._todo_summary()  # also refreshes "today" after midnight
                next_summary = loop.time() + SUMMARY_INTERVAL_S
            try:
                await asyncio.wait_for(self._mail_wake.wait(), MAIL_CHECK_S)
            except TimeoutError:
                pass

    def _schedule_todo_summary(self) -> None:
        write = asyncio.get_running_loop().create_task(self._todo_summary())
        self._writes.add(write)
        write.add_done_callback(self._writes.discard)

    async def _todo_summary(self) -> None:
        from shilex.personal.todos import View

        todos = self._core.todos
        today = todos.today()
        due = await todos.in_view(View.TODAY, limit=6)
        inbox = await todos.in_view(View.INBOX)
        self._core.bus.publish(
            TodoSummaryUpdated(
                today=tuple(
                    {"title": t.title, "overdue": bool(t.due and t.due < today)} for t in due
                ),
                inbox=len(inbox),
            )
        )

    async def _calendar_summary(self) -> None:
        from datetime import datetime, time, timedelta

        from shilex.integrations.google.calendar_time import describe

        core = self._core
        if not (core.settings.current.features.calendar and core.calendar.available()):
            core.bus.publish(CalendarSummaryUpdated(connected=False))
            return
        now = core.clock.now()
        until = datetime.combine(now.date() + timedelta(days=2), time.min, tzinfo=now.tzinfo)
        try:
            events = await core.calendar.list_events(now, until, limit=5)
        except Exception as exc:
            log.warning("calendar summary failed: %s", type(exc).__name__)
            return
        core.bus.publish(
            CalendarSummaryUpdated(
                connected=True,
                events=tuple({"title": e.title, "when": describe(e.start, e.end)} for e in events),
            )
        )

    async def _track_front_app(self) -> None:
        """Remember the app the user works in, so 'close this window' targets it, not JARVIS."""
        ui = self._core.platform.ui
        if ui is None:
            return
        while True:
            try:
                await asyncio.to_thread(ui.remember_frontmost)
            except Exception:
                log.debug("front app tracking failed")
            await asyncio.sleep(1.0)

    async def _metrics_loop(self) -> None:
        system = self._core.platform.system
        while True:
            try:
                snap = await asyncio.to_thread(system.snapshot)
                self._core.bus.publish(
                    SystemMetrics(
                        cpu_percent=snap.cpu_percent,
                        memory_percent=snap.memory_percent,
                        battery_percent=snap.battery_percent,
                        on_ac_power=snap.on_ac_power,
                        network_up=snap.network_up,
                    )
                )
            except Exception:
                log.exception("metrics failed")
            await asyncio.sleep(METRICS_INTERVAL_S)

    async def _idle_loop(self) -> None:
        """Disconnect the live session after inactivity to save cost."""
        core = self._core
        loop = asyncio.get_running_loop()
        while True:
            await asyncio.sleep(15)
            limit = core.settings.current.ai.idle_disconnect_minutes * 60
            busy = (
                (core.voice is not None and core.voice.listening)
                or core.tasks.active()
                or core.confirmations.pending()
            )
            if busy:
                self._last_activity = loop.time()
                continue
            if core.supervisor.running and loop.time() - self._last_activity > limit:
                log.info("idle for %ss; disconnecting live session", limit)
                await core.supervisor.stop("Standby — idle")

    def _update_busy(self) -> str:
        """Why an update mustn't restart JARVIS right now ("" when it may)."""
        core = self._core
        if core.confirmations.pending():
            return "an approval is waiting"
        if core.tasks.active():
            return "a task is still running"
        if core.live_screen.active:
            return "Live Screen is on"
        if core.state.state.value in ("thinking", "speaking", "executing"):
            return "JARVIS is answering you"
        return ""

    async def _update_loop(self) -> None:
        """Report a finished update, then check a minute after start and every 6 hours.

        Downloads happen in the background; installing always waits for the user's
        "Restart & Update". A ready update is mentioned again every 6 hours, not more.
        """
        core = self._core
        core.updates.set_busy_check(self._update_busy)
        report = core.updates.startup_report()
        if report:
            core.bus.publish(UserNotice(level="info", message=report, code="update"))
        await asyncio.sleep(60)
        while True:
            if core.settings.current.updates.check_automatically:
                info = await core.updates.check()
                phase = core.updates.status().phase.value
                if info is not None:
                    ready = phase == "ready_to_restart"
                    message = (
                        f"JARVIS {info.version} is ready to install: Settings → Updates → "
                        "Restart & Update."
                        if ready
                        else f"Version {info.version} is available: Settings → Updates."
                    )
                    core.bus.publish(UserNotice(level="info", message=message, code="update"))
            await asyncio.sleep(6 * 3600)

    async def _prune_transcripts(self) -> None:
        core = self._core
        while True:
            try:
                days = core.settings.current.privacy.transcript_retention_days
                await core.transcripts.prune(days, core.clock.now())
            except Exception:
                log.exception("transcript prune failed")
            await asyncio.sleep(3600)
