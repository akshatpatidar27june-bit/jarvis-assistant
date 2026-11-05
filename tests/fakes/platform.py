"""In-memory platform backend for tests and the headless demo."""

from __future__ import annotations

from dataclasses import dataclass, field

from shilex.platform.base import (
    AppInfo,
    PlatformServices,
    RunningApp,
    SystemSnapshot,
    VolumeState,
)
from shilex.safety.risk import Permission


@dataclass
class FakeOS:
    installed: list[AppInfo] = field(default_factory=list)
    running_apps: list[RunningApp] = field(default_factory=list)
    launched: list[str] = field(default_factory=list)
    quit_pids: list[int] = field(default_factory=list)
    opened_urls: list[str] = field(default_factory=list)
    volume: VolumeState = field(default_factory=lambda: VolumeState(50, False))
    refreshes: int = 0

    async def refresh(self) -> None:
        self.refreshes += 1

    async def installed_apps(self) -> list[AppInfo]:
        return list(self.installed)


class _Apps:
    def __init__(self, os: FakeOS) -> None:
        self.os = os

    async def refresh(self) -> None:
        await self.os.refresh()

    async def installed(self) -> list[AppInfo]:
        return list(self.os.installed)

    async def launch(self, app: AppInfo) -> None:
        self.os.launched.append(app.name)

    async def running(self) -> list[RunningApp]:
        return list(self.os.running_apps)

    async def quit(self, app: RunningApp) -> bool:
        self.os.quit_pids.append(app.pid)
        return True


class _Volume:
    def __init__(self, os: FakeOS) -> None:
        self.os = os

    async def get(self) -> VolumeState:
        return self.os.volume

    async def set_level(self, level: int) -> None:
        self.os.volume = VolumeState(level, False if level > 0 else self.os.volume.muted)

    async def set_muted(self, muted: bool) -> None:
        self.os.volume = VolumeState(self.os.volume.level, muted)


class _Misc:
    def __init__(self, os: FakeOS) -> None:
        self.os = os

    async def open(self, url: str, app=None) -> None:
        self.os.opened_urls.append(url if app is None else f"{app.name}: {url}")

    def snapshot(self) -> SystemSnapshot:
        return SystemSnapshot(12.0, 61.0, 84.0, True, True)

    def is_granted(self, permission: Permission) -> bool:
        return True

    def describe(self) -> dict[str, str]:
        return {}


def fake_platform(os: FakeOS | None = None) -> tuple[PlatformServices, FakeOS]:
    os = os or FakeOS()
    apps, misc = _Apps(os), _Misc(os)
    services = PlatformServices(
        os_name="fake",
        apps=apps,
        app_control=apps,
        volume=_Volume(os),
        urls=misc,
        system=misc,
        permissions=misc,
    )
    return services, os
