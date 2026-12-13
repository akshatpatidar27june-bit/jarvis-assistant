"""The running core: every long-lived service, and how it was started."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Literal

from shilex.accounts.local import LocalOnlyAuthService, NoopSyncService
from shilex.ai.provider import RealtimeProvider
from shilex.ai.session import ConversationSession
from shilex.ai.supervisor import ConnectionSupervisor
from shilex.app.assistant_state import AssistantStateMachine
from shilex.app.live_screen import LiveScreen
from shilex.app.media_watch import MediaWatch
from shilex.app.paths import AppPaths
from shilex.audio.devices import SoundDeviceSpeaker
from shilex.audio.engine import VoiceInput
from shilex.audio.route import AudioRoute
from shilex.config.store import SettingsStore
from shilex.core.clock import SystemClock
from shilex.core.events import EventBus
from shilex.credentials.store import CredentialStore
from shilex.diagnostics.runner import DiagnosticsRunner
from shilex.integrations.base import ConnectorRegistry
from shilex.integrations.calendar_router import CalendarRouter
from shilex.integrations.google.accounts import GoogleAccounts
from shilex.integrations.google.contacts_sync import GoogleContactsMirror
from shilex.integrations.google.gmail import GmailClient
from shilex.integrations.mail.accounts import MailAccounts
from shilex.integrations.whatsapp.router import WhatsAppRouter
from shilex.personal.contact_usage import ContactUsage
from shilex.personal.contacts import ContactBook
from shilex.personal.desktop_utilities import DesktopUtilities
from shilex.personal.memory import MemoryStore
from shilex.personal.routines import RoutineStore
from shilex.personal.todos import TodoList
from shilex.platform.base import PlatformServices
from shilex.safety.confirmation import ConfirmationService, Resolver
from shilex.storage.database import Database
from shilex.storage.repositories import TranscriptStore
from shilex.tasks.engine import TaskEngine
from shilex.tools.executor import ToolExecutor
from shilex.tools.registry import ToolRegistry
from shilex.updates.updater import UpdateManager

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class CoreOptions:
    paths: AppPaths
    provider: Literal["gemini", "scripted"] = "gemini"
    memory_vault: bool = False  # tests / CI without a keychain
    audio: bool = True


@dataclass
class Core:
    """Every long-lived service. Owned by the runtime thread."""

    options: CoreOptions
    bus: EventBus
    clock: SystemClock
    settings: SettingsStore
    credentials: CredentialStore
    db: Database
    platform: PlatformServices
    registry: ToolRegistry
    tasks: TaskEngine
    confirmations: ConfirmationService
    executor: ToolExecutor
    provider: RealtimeProvider
    session: ConversationSession
    supervisor: ConnectionSupervisor
    state: AssistantStateMachine
    voice: VoiceInput | None
    speaker: SoundDeviceSpeaker | None
    audio_route: AudioRoute
    connectors: ConnectorRegistry
    diagnostics: DiagnosticsRunner
    auth: LocalOnlyAuthService
    sync: NoopSyncService
    updates: UpdateManager
    transcripts: TranscriptStore
    desktop_resolver: Resolver
    remote_resolver: Resolver
    google: GoogleAccounts
    gmail: GmailClient
    calendar: CalendarRouter
    contacts: ContactBook
    todos: TodoList
    memory: MemoryStore
    whatsapp: WhatsAppRouter
    live_screen: LiveScreen
    media_watch: MediaWatch
    contacts_sync: GoogleContactsMirror
    mail_accounts: MailAccounts
    routines: RoutineStore
    utilities: DesktopUtilities
    contact_usage: ContactUsage
