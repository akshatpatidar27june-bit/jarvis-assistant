"""Application update types.

The updater (updates/updater.py) installs only releases signed with the
publisher's Ed25519 key, using the platform's own mechanisms: the Inno Setup
installer on Windows and a verified bundle swap on macOS. See docs/RELEASING.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from shilex.version import APP_VERSION, BUILD_CHANNEL


class ReleaseChannel(StrEnum):
    STABLE = "stable"
    BETA = "beta"


class UpdatePhase(StrEnum):
    DISABLED = "disabled"
    IDLE = "idle"
    CHECKING = "checking"
    AVAILABLE = "available"
    DOWNLOADING = "downloading"
    VERIFYING = "verifying"
    READY_TO_RESTART = "ready_to_restart"
    INSTALLING = "installing"
    FAILED = "failed"


@dataclass(frozen=True)
class UpdateInfo:
    version: str
    channel: ReleaseChannel
    release_notes: str
    download_size: int
    published_at: str
    download_url: str = ""  # a page the user can open to download by hand
    automatic: bool = False  # signed for this computer: JARVIS can install it itself


@dataclass(frozen=True)
class UpdateStatus:
    phase: UpdatePhase
    current_version: str
    channel: str
    detail: str = ""
    available: UpdateInfo | None = None
    progress: int = 0  # download percent while DOWNLOADING


class UpdateService(Protocol):
    def status(self) -> UpdateStatus: ...
    async def check(self, channel: ReleaseChannel) -> UpdateInfo | None: ...
    async def download(self, info: UpdateInfo) -> Path: ...
    async def verify(self, artifact: Path) -> bool: ...
    async def stage_for_restart(self, artifact: Path) -> None: ...
    async def rollback_last(self) -> bool: ...


class DisabledUpdateService:
    def status(self) -> UpdateStatus:
        return UpdateStatus(
            phase=UpdatePhase.DISABLED,
            current_version=APP_VERSION,
            channel=BUILD_CHANNEL,
            detail="Automatic updates arrive with the installable release.",
        )

    async def check(self, channel: ReleaseChannel) -> UpdateInfo | None:
        return None

    async def download(self, info: UpdateInfo) -> Path:
        raise NotImplementedError("updates are not enabled in this build")

    async def verify(self, artifact: Path) -> bool:
        return False

    async def stage_for_restart(self, artifact: Path) -> None:
        raise NotImplementedError("updates are not enabled in this build")

    async def rollback_last(self) -> bool:
        return False
