"""Composition root: the only place that knows how every service is wired."""

from __future__ import annotations

import asyncio
import dataclasses
import logging
import sys
from collections.abc import Callable
from datetime import timedelta

from shilex.accounts.local import LocalOnlyAuthService, NoopSyncService, load_device_identity
from shilex.agent.computer import agent_tools
from shilex.agent.routing import ScreenRouter
from shilex.ai.instructions import build_instructions
from shilex.ai.provider import RealtimeProvider, SessionConfig
from shilex.ai.session import ConversationSession
from shilex.ai.supervisor import ConnectionSupervisor
from shilex.ai.wake_gate import WakeGate
from shilex.app.assistant_state import AssistantStateMachine
from shilex.app.core import Core, CoreOptions
from shilex.app.live_screen import LiveScreen
from shilex.app.media_watch import MediaWatch
from shilex.app.volume_hud import AnnouncingVolume
from shilex.audio.devices import SoundDeviceMic, SoundDeviceSpeaker
from shilex.audio.engine import SpeechEvidence, VoiceInput
from shilex.audio.route import AudioRoute
from shilex.branding import ASSISTANT_SPOKEN_NAME, GOOGLE_SIGN_IN
from shilex.config.store import SettingsStore
from shilex.core.clock import SystemClock
from shilex.core.events import EventBus
from shilex.credentials.keyring_store import KeyringCredentialStore
from shilex.credentials.store import CredentialKey, CredentialStore, MemoryCredentialStore
from shilex.diagnostics import checks
from shilex.diagnostics.runner import DiagnosticsRunner
from shilex.integrations.base import ConnectorRegistry
from shilex.integrations.brave.search import BraveSearch
from shilex.integrations.brave.tools import BraveConnector, search_tools
from shilex.integrations.calendar_link import calendar_link_tools
from shilex.integrations.calendar_router import calendar_router
from shilex.integrations.calls.tools import call_tools
from shilex.integrations.compose import compose_tools
from shilex.integrations.feedback import feedback_tools
from shilex.integrations.gemini.connector import GeminiConnector
from shilex.integrations.google.accounts import GoogleAccounts, ServiceAuth
from shilex.integrations.google.calendar_tools import calendar_tools
from shilex.integrations.google.connectors import google_connectors
from shilex.integrations.google.contacts import GoogleContactsSource
from shilex.integrations.google.contacts_sync import GoogleContactsMirror
from shilex.integrations.google.gmail import GmailClient
from shilex.integrations.google.gmail_tools import gmail_tools
from shilex.integrations.google.youtube import YouTubeSearch
from shilex.integrations.google.youtube_tools import youtube_tools
from shilex.integrations.mail.accounts import MailAccounts
from shilex.integrations.mail.tools import MailConnector, mail_tools
from shilex.integrations.other_ai.tools import other_ai_setup
from shilex.integrations.whatsapp.connector import LINKED_KEY, WhatsAppConnector
from shilex.integrations.whatsapp.router import WhatsAppRouter, desktop_driver
from shilex.integrations.whatsapp.tools import whatsapp_tools
from shilex.integrations.whatsapp.web import WhatsAppWeb
from shilex.personal.briefing import daily_tools_from
from shilex.personal.contact_sources import SwitchableSource, address_books
from shilex.personal.contact_tools import contact_tools
from shilex.personal.contact_usage import ContactUsage
from shilex.personal.contacts import ContactBook
from shilex.personal.desktop_utilities import DesktopUtilities
from shilex.personal.history_tools import history_tools
from shilex.personal.memory import MemoryStore
from shilex.personal.memory_tools import memory_tools
from shilex.personal.routine_tools import routine_tools
from shilex.personal.routines import RoutineStore
from shilex.personal.todo_tools import todo_tools
from shilex.personal.todos import TodoList
from shilex.personal.utility_tools import desktop_utility_tools
from shilex.platform.factory import create_platform_services
from shilex.safety.confirmation import ConfirmationService
from shilex.safety.policy import PolicyEngine
from shilex.safety.risk import OriginKind
from shilex.safety.voice_confirm import VoiceConfirmationListener
from shilex.storage.database import Database
from shilex.storage.repositories import MetaStore, SqliteAudit, SqliteTaskSink, TranscriptStore
from shilex.tasks.engine import TaskEngine
from shilex.tools.builtin import builtin_tools
from shilex.tools.builtin.app_control import app_tools
from shilex.tools.builtin.screen import screen_tools
from shilex.tools.builtin.ui_control import ui_tools
from shilex.tools.context import ToolContext
from shilex.tools.executor import ToolExecutor
from shilex.tools.features import disabled_features
from shilex.tools.registry import ToolRegistry
from shilex.updates.updater import UpdateManager

log = logging.getLogger(__name__)


def _make_provider(options: CoreOptions, credentials: CredentialStore) -> RealtimeProvider:
    if options.provider == "scripted":
        from shilex.ai.providers.fake.provider import ScriptedProvider

        return ScriptedProvider()
    from shilex.ai.providers.gemini_live.provider import GeminiLiveProvider

    return GeminiLiveProvider(lambda: credentials.get(CredentialKey.GEMINI_API_KEY))


async def build_core(options: CoreOptions) -> Core:
    loop = asyncio.get_running_loop()
    options.paths.ensure()
    bus = EventBus()
    clock = SystemClock()
    settings = SettingsStore(options.paths.settings_file, bus)
    credentials: CredentialStore = (
        MemoryCredentialStore() if options.memory_vault else KeyringCredentialStore()
    )
    db = Database(options.paths.database_file)
    await asyncio.to_thread(db.open)
    meta = MetaStore(db)
    utilities = DesktopUtilities(
        clock, bus, meta, lambda: settings.current.privacy.clipboard_history
    )
    auth = LocalOnlyAuthService(meta, lambda: settings.current.general.user_display_name)
    device = load_device_identity(meta)
    log.info("device %s", device.device_id)
    platform = create_platform_services()
    platform = dataclasses.replace(platform, volume=AnnouncingVolume(platform.volume, bus))
    choice = lambda svc: str(getattr(settings.current.google, svc))  # noqa: E731
    google = GoogleAccounts(credentials, choice, enabled=GOOGLE_SIGN_IN)
    gmail = GmailClient(ServiceAuth(google, "gmail"))
    calendar = calendar_router(ServiceAuth(google, "calendar"))
    registry = ToolRegistry()
    owner_id = auth.current_session().profile.local_id
    brave = BraveSearch(credentials)
    mail = MailAccounts(credentials)
    contact_usage = ContactUsage(db, owner_id, clock)

    def feature(name: str) -> Callable[[], bool]:
        return lambda: bool(getattr(settings.current.features, name))

    contacts_sync = GoogleContactsMirror(
        ServiceAuth(google, "contacts"),
        db,
        meta,
        owner_id,
        clock,
        bus,
        live=GoogleContactsSource(ServiceAuth(google, "contacts")),
        enabled=feature("contacts"),
    )
    contacts = ContactBook(
        db,
        owner_id,
        clock,
        external=SwitchableSource(address_books(contacts_sync), feature("contacts")),
        usage=contact_usage,
        on_miss=contacts_sync.sync_on_miss,
    )
    todos = TodoList(db, owner_id, clock, bus)
    memory = MemoryStore(db, owner_id, clock, bus)
    routines = RoutineStore(db, owner_id, clock, bus)
    await routines.seed_defaults(meta)
    whatsapp = WhatsAppRouter(
        WhatsAppWeb(options.paths.data_dir / "whatsapp-profile"),
        desktop_driver(),
        web_linked=lambda: meta.get_sync(LINKED_KEY) == "1",
    )
    transcripts = TranscriptStore(db, owner_id)
    started = clock.now()
    ai_tools, ai_cards, ai_router = other_ai_setup(
        credentials, settings, bus, options.paths.data_dir / "model_guide.json"
    )

    async def diagnostics_text() -> str:  # redacted; for feedback the user chose to share
        return (await diagnostics.run_all()).to_text()

    for spec in [
        *builtin_tools(recordings_folder=lambda: settings.current.recordings.folder),
        *desktop_utility_tools(utilities, settings),
        *gmail_tools(gmail, contacts),
        *compose_tools(platform.urls.open, contacts),
        *calendar_tools(calendar, contacts),
        *calendar_link_tools(platform.urls.open),
        *contact_tools(contacts, synced=contacts_sync.describe),
        *todo_tools(todos),
        *(ui_tools() if platform.ui is not None else []),
        *memory_tools(memory),
        *whatsapp_tools(whatsapp, contacts, lambda: settings.current.general.default_country_code),
        *(
            call_tools(
                platform.urls.open, contacts, lambda: settings.current.general.default_country_code
            )
            if sys.platform == "darwin"
            else []
        ),
        *youtube_tools(YouTubeSearch(ServiceAuth(google, "youtube"))),
        *search_tools(brave),
        *ai_tools,
        *app_tools(bus, lambda: settings.current, settings.update),
        *mail_tools(mail, contacts, lambda: settings.current.mail.signature),
        *routine_tools(routines),
        *history_tools(transcripts, clock.now),
        *feedback_tools(
            gmail,
            lambda: mail.first,
            use_gmail=lambda: settings.current.features.gmail,
            use_mail=lambda: settings.current.features.mail,
            report=diagnostics_text,
            open_url=platform.urls.open,
        ),
        *daily_tools_from(settings, clock.now, calendar, gmail, mail, todos),
    ]:
        registry.register(spec)
    s = settings.current  # tool groups; background re-applies them on changes
    groups = disabled_features(s.features, s.ai.search, gmail.can_read, calendar.has_source())
    registry.set_disabled(groups)
    audit = SqliteAudit(db)
    tasks = TaskEngine(bus, clock, SqliteTaskSink(db))
    confirmations = ConfirmationService(bus, clock, audit)
    desktop_resolver = confirmations.mint_resolver(OriginKind.DESKTOP)
    voice_resolver = confirmations.mint_resolver(OriginKind.VOICE)
    remote_resolver = confirmations.mint_resolver(OriginKind.REMOTE)
    policy = PolicyEngine(
        platform.permissions,
        stricter_tools=lambda: settings.current.permissions.stricter_tools,
        hands_free=lambda: settings.current.permissions.hands_free,
        always_allow=lambda: settings.current.permissions.always_allow,
    )
    executor = ToolExecutor(
        registry=registry,
        policy=policy,
        confirmations=confirmations,
        tasks=tasks,
        audit=audit,
        clock=clock,
        context_factory=lambda task, call: ToolContext(
            reporter=task, clock=clock, platform=platform, correlation_id=call.correlation_id,
            run_tool=executor.execute,  # tools that operate others go through policy too
        ),
        confirmation_timeout_s=lambda: float(settings.current.permissions.confirmation_timeout_s),
    )  # fmt: skip
    speaker = SoundDeviceSpeaker() if options.audio else None
    audio_route = AudioRoute(settings)
    provider = _make_provider(options, credentials)

    def history() -> str:
        privacy = settings.current.privacy
        if not privacy.remember_conversations or privacy.transcript_retention_days == 0:
            return ""
        since = clock.now() - timedelta(days=privacy.remember_days)
        return transcripts.recent_brief_sync(since, started)

    def session_config() -> SessionConfig:
        current = settings.current
        return SessionConfig(
            model=current.ai.model,
            system_instruction=build_instructions(
                current,
                platform.os_name,
                memory.pinned_brief_sync(),
                routines.brief_sync(),
                history(),
            ),
            tools=registry.model_declarations(),
            voice=current.voice.assistant_voice,
            web_search=current.ai.search == "google",
            languages=tuple(current.ai.speech_languages),
            vocabulary=(ASSISTANT_SPOKEN_NAME,),
        )

    media_watch = MediaWatch(bus, platform.media)
    wake_gate = WakeGate(lambda: (  # only matters when the mic can pick up the music
        options.audio and settings.current.voice.wake_word_during_media and media_watch.playing
    ), loop.time)  # fmt: skip
    router = ScreenRouter(executor, bus, tasks.cancel_all, need_name=lambda: wake_gate.active)
    session = ConversationSession(
        provider=provider,
        executor=router,  # screen goals → computer_task; a spoken stop stops everything
        confirmations=confirmations,
        bus=bus,
        build_config=session_config,
        audio_out=speaker,
        tools_revision=lambda: hash((registry.revision, settings.current.voice.assistant_voice)),
        wake_gate=wake_gate,
    )
    router.session = session
    supervisor = ConnectionSupervisor(session.run_once, bus)
    live_screen = LiveScreen(bus, platform.screen, session, lambda: settings.current.screen)
    for spec in [*screen_tools(live_screen), *agent_tools(ai_router, live_screen)]:
        registry.register(spec)
    state = AssistantStateMachine(bus, loop)

    evidence = SpeechEvidence()
    voice = None
    if options.audio:
        assert speaker is not None
        voice = VoiceInput(
            bus=bus,
            sink=session,
            mic=SoundDeviceMic(),
            speaker_busy=lambda: speaker.is_playing,
            options=audio_route.voice_options,
            evidence=evidence,
            on_listen_start=supervisor.start,
            keep_alive=lambda: bool(confirmations.pending()) or router.working,
        )
    VoiceConfirmationListener(
        bus, voice_resolver, now=loop.time, spoke_after=evidence.spoke_after, rules=settings,
        enabled=lambda: settings.current.voice.voice_confirmation, accepts=wake_gate.accepts_answer,
    )  # fmt: skip

    connectors = ConnectorRegistry(bus)

    pending_stops: set[asyncio.Task[None]] = set()

    def key_changed() -> None:
        connectors.notify_changed("gemini")
        if credentials.exists(CredentialKey.GEMINI_API_KEY):
            supervisor.start()
        else:
            stop = loop.create_task(supervisor.stop("API key removed"))
            pending_stops.add(stop)
            stop.add_done_callback(pending_stops.discard)

    connectors.register(
        GeminiConnector(
            credentials,
            health_check=lambda: provider.health_check(settings.current.ai.model),
            connection_state=lambda: supervisor.state,
            on_key_changed=key_changed,
        )
    )
    for connector in google_connectors(google) if GOOGLE_SIGN_IN else []:
        connectors.register(connector)
    connectors.register(WhatsAppConnector(whatsapp, meta))
    connectors.register(BraveConnector(credentials, brave))
    for card in ai_cards:
        connectors.register(card)
    connectors.register(MailConnector(mail))

    diagnostics = DiagnosticsRunner(bus, clock)
    for check in (
        checks.gemini_check(lambda: provider.health_check(settings.current.ai.model)),
        checks.internet_check(),
        checks.microphone_check(),
        checks.speaker_check(),
        *checks.permission_checks(platform),
        *checks.connectors_check(connectors),
        checks.browser_automation_check(),
        checks.tools_check(registry),
        checks.contacts_access_check(contacts.external),
        checks.credential_store_check(credentials),
    ):
        diagnostics.add(check)
    return Core(
        options=options,
        bus=bus,
        clock=clock,
        settings=settings,
        credentials=credentials,
        db=db,
        platform=platform,
        registry=registry,
        tasks=tasks,
        confirmations=confirmations,
        executor=executor,
        provider=provider,
        session=session,
        supervisor=supervisor,
        state=state,
        voice=voice,
        speaker=speaker,
        audio_route=audio_route,
        connectors=connectors,
        diagnostics=diagnostics,
        auth=auth,
        sync=NoopSyncService(),
        updates=UpdateManager(
            bus,
            lambda: settings.current.updates.channel,
            lambda: settings.current.updates.download_automatically,
            options.paths.data_dir / "updates",
            options.paths.log_dir,
        ),
        transcripts=transcripts,
        desktop_resolver=desktop_resolver,
        remote_resolver=remote_resolver,
        google=google,
        gmail=gmail,
        calendar=calendar,
        contacts=contacts,
        todos=todos,
        memory=memory,
        whatsapp=whatsapp,
        live_screen=live_screen,
        media_watch=media_watch,
        contacts_sync=contacts_sync,
        mail_accounts=mail,
        routines=routines,
        utilities=utilities,
        contact_usage=contact_usage,
    )
