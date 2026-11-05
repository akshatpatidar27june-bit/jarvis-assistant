"""Select the platform backend once, at startup."""

from __future__ import annotations

import sys

from shilex.core.errors import PlatformError
from shilex.platform.base import AppInfo, PlatformServices, RunningApp, VolumeState
from shilex.platform.system_info import PsutilSystemInfo
from shilex.safety.risk import Permission


def create_platform_services() -> PlatformServices:
    if sys.platform == "darwin":
        from shilex.platform.macos.apps import MacAppCatalog, MacAppControl
        from shilex.platform.macos.media import MacMediaControl
        from shilex.platform.macos.permission_guide import MacPermissionGuide
        from shilex.platform.macos.screen import MacScreenCapture
        from shilex.platform.macos.system import MacPermissions, MacUrlOpener, MacVolumeControl
        from shilex.platform.macos.ui_control import MacUiControl

        return PlatformServices(
            os_name="macos",
            apps=MacAppCatalog(),
            app_control=MacAppControl(),
            volume=MacVolumeControl(),
            urls=MacUrlOpener(),
            system=PsutilSystemInfo(),
            permissions=MacPermissions(),
            screen=MacScreenCapture(),
            ui=MacUiControl(),
            media=MacMediaControl(),
            guide=MacPermissionGuide(),
        )
    if sys.platform == "win32":
        from shilex.platform.windows.apps import WindowsAppCatalog, WindowsAppControl
        from shilex.platform.windows.media import WindowsMediaControl
        from shilex.platform.windows.permission_guide import WindowsPermissionGuide
        from shilex.platform.windows.screen import WindowsScreenCapture
        from shilex.platform.windows.system import (
            WindowsPermissions,
            WindowsUrlOpener,
            WindowsVolumeControl,
        )
        from shilex.platform.windows.ui_control import WindowsUiControl

        return PlatformServices(
            os_name="windows",
            apps=WindowsAppCatalog(),
            app_control=WindowsAppControl(),
            volume=WindowsVolumeControl(),
            urls=WindowsUrlOpener(),
            system=PsutilSystemInfo(),
            permissions=WindowsPermissions(),
            screen=WindowsScreenCapture(),
            ui=WindowsUiControl(),
            media=WindowsMediaControl(),
            guide=WindowsPermissionGuide(),
        )
    if sys.platform.startswith("linux"):
        from shilex.platform.linux.apps import LinuxAppCatalog, LinuxAppControl
        from shilex.platform.linux.system import (
            LinuxPermissions,
            LinuxUrlOpener,
            LinuxVolumeControl,
        )

        return PlatformServices(
            os_name="linux",
            apps=LinuxAppCatalog(),
            app_control=LinuxAppControl(),
            volume=LinuxVolumeControl(),
            urls=LinuxUrlOpener(),
            system=PsutilSystemInfo(),
            permissions=LinuxPermissions(),
        )
    return unsupported_platform()


class _Unsupported:
    def _fail(self) -> PlatformError:
        return PlatformError(
            f"unsupported platform {sys.platform}",
            user_message="That isn't supported on this operating system yet.",
        )

    async def refresh(self) -> None:
        return None

    async def installed(self) -> list[AppInfo]:
        return []

    async def launch(self, app: AppInfo) -> None:
        raise self._fail()

    async def running(self) -> list[RunningApp]:
        return []

    async def quit(self, app: RunningApp) -> bool:
        raise self._fail()

    async def get(self) -> VolumeState:
        raise self._fail()

    async def set_level(self, level: int) -> None:
        raise self._fail()

    async def set_muted(self, muted: bool) -> None:
        raise self._fail()

    async def open(self, url: str, app: AppInfo | None = None) -> None:
        raise self._fail()

    def is_granted(self, permission: Permission) -> bool:
        return False

    def describe(self) -> dict[str, str]:
        return {}


def unsupported_platform() -> PlatformServices:
    stub = _Unsupported()
    return PlatformServices(
        os_name="unsupported",
        apps=stub,
        app_control=stub,
        volume=stub,
        urls=stub,
        system=PsutilSystemInfo(),
        permissions=stub,
    )
