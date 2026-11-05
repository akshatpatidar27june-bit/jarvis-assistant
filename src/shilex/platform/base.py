"""Operating-system service contracts.

Each backend (macos/, windows/) implements these. Everything above the
platform layer depends only on these protocols.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol

from shilex.safety.risk import Permission


@dataclass(frozen=True)
class AppInfo:
    name: str  # user-facing name, e.g. "Google Chrome"
    identifier: str  # bundle id (macOS), AUMID or shortcut path (Windows)
    path: str | None = None
    version: str | None = None


@dataclass(frozen=True)
class RunningApp:
    name: str
    identifier: str
    pid: int


@dataclass(frozen=True)
class VolumeState:
    level: int  # 0..100
    muted: bool


@dataclass(frozen=True)
class SystemSnapshot:
    cpu_percent: float
    memory_percent: float
    battery_percent: float | None
    on_ac_power: bool | None
    network_up: bool


@dataclass(frozen=True)
class ScreenFrame:
    jpeg: bytes  # downscaled frame for the model
    thumbnail: Any  # small grayscale numpy array for change detection
    width: int
    height: int
    # Display area this frame shows, in global screen points (x, y, width, height).
    bounds: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)


class ScreenCapture(Protocol):
    def permitted(self) -> bool: ...
    def request_permission(self) -> bool: ...
    def frontmost_app(self) -> str: ...
    def capture(self, max_width: int = 1280, quality: float = 0.7) -> ScreenFrame | None: ...


class MediaAction(StrEnum):
    PLAY = "play"
    PAUSE = "pause"
    NEXT = "next"
    PREVIOUS = "previous"


@dataclass(frozen=True)
class MediaPlayer:
    """An app that is playing audio now, or a music app that can be resumed."""

    app_name: str
    bundle_id: str
    pid: int
    playing: bool
    title: str = ""  # track name when the app reports it
    artist: str = ""
    window_title: str = ""  # best hint for apps that don't report tracks (browsers)
    direct: bool = False  # takes commands itself; otherwise the system media keys are used


class MediaControl(Protocol):
    """Synchronous; call from a worker thread."""

    def players(self) -> list[MediaPlayer]: ...
    def command(self, action: MediaAction, player: MediaPlayer | None) -> None: ...
    def anything_playing(self) -> bool: ...


@dataclass(frozen=True)
class PermissionItem:
    """One OS permission as shown on the setup screen."""

    id: str  # "microphone" | "screen" | "accessibility"
    label: str
    why: str
    state: str  # "granted" | "missing" | "denied" (asked before; fix in System Settings)
    note: str = ""


class PermissionGuide(Protocol):
    def items(self) -> list[PermissionItem]: ...
    def request(self, permission_id: str) -> None:
        """Show the system prompt if it can still appear, else open System Settings."""
        ...


@dataclass(frozen=True)
class TargetApp:
    pid: int
    name: str
    bundle_id: str


@dataclass(frozen=True)
class UiElement:
    ref: str  # short id the model uses, e.g. "e12"
    role: str  # button, textfield, link, checkbox, …
    label: str
    enabled: bool
    center: tuple[float, float] | None
    handle: Any = None  # platform object; never serialised


class UiControl(Protocol):
    def remember_frontmost(self) -> None: ...
    def target_app(self) -> TargetApp | None: ...
    def activate(self, app: TargetApp) -> None: ...
    def elements(self, app: TargetApp, query: str = "") -> list[UiElement]: ...
    def press(self, app: TargetApp, element: UiElement) -> str: ...
    def focus(self, element: UiElement) -> None: ...
    def type_text(self, app: TargetApp, text: str) -> None: ...
    def key_combo(self, app: TargetApp, combo: str) -> None: ...
    def scroll(self, app: TargetApp, lines: int) -> None: ...
    def element_at(self, x: float, y: float) -> tuple[str, str] | None:
        """(role, label) of the control at a screen point, if Accessibility knows it."""
        ...

    def click_at(self, x: float, y: float) -> None: ...
    def visible_text(self, app: TargetApp, limit: int = 6000) -> str:
        """The text in the app's window in reading order; the newest (bottom) part if long."""
        ...


class PermissionStatus(Protocol):
    def is_granted(self, permission: Permission) -> bool: ...
    def describe(self) -> dict[str, str]: ...


class AppCatalog(Protocol):
    async def refresh(self) -> None: ...
    async def installed(self) -> list[AppInfo]: ...


class AppControl(Protocol):
    async def launch(self, app: AppInfo) -> None: ...
    async def running(self) -> list[RunningApp]: ...
    async def quit(self, app: RunningApp) -> bool:
        """Politely ask the app to quit (it may prompt to save). Never force-kills."""
        ...


class VolumeControl(Protocol):
    async def get(self) -> VolumeState: ...
    async def set_level(self, level: int) -> None: ...
    async def set_muted(self, muted: bool) -> None: ...


class UrlOpener(Protocol):
    async def open(self, url: str, app: AppInfo | None = None) -> None:
        """Open in the default browser, or in ``app`` (e.g. a web app saved to the Dock)."""
        ...


class SystemInfo(Protocol):
    def snapshot(self) -> SystemSnapshot: ...


@dataclass(frozen=True)
class PlatformServices:
    os_name: str  # "macos" | "windows" | "unsupported"
    apps: AppCatalog
    app_control: AppControl
    volume: VolumeControl
    urls: UrlOpener
    system: SystemInfo
    permissions: PermissionStatus
    screen: ScreenCapture | None = None
    ui: UiControl | None = None
    media: MediaControl | None = None
    guide: PermissionGuide | None = None
