"""Automatic updates: check → download & verify in the background → the user restarts.

* Reads the update feed (``version.json`` on the website, HTTPS). Only an entry
  signed with the publisher's key (manifest.py) is ever installed; anything else
  is shown with its download page, as the old notify-only updater did.
* Never installs an older or equal version, and stable users never get betas.
* Installing always needs the user's click ("Restart & Update"), and waits while
  JARVIS is busy (a conversation, an approval, a running task, Live Screen).
* Remembers an install it started; on the next launch it reports whether it worked.
* Network problems never affect the rest of JARVIS: the check just reports and
  tries again later.
"""

from __future__ import annotations

import json
import logging
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any, ClassVar

import httpx

from shilex.branding import UPDATE_FEED_URL, UPDATE_PUBLIC_KEY
from shilex.core.errors import ShilexError
from shilex.core.events import EventBus, EventPayload
from shilex.updates import download as dl
from shilex.updates.install import Installation, current_installation, launch_installer
from shilex.updates.manifest import Asset, Release, newer, parse_entry, pick_asset, this_platform
from shilex.updates.service import ReleaseChannel, UpdateInfo, UpdatePhase, UpdateStatus
from shilex.version import APP_VERSION

log = logging.getLogger(__name__)

Launcher = Callable[[Installation, Path, str, Path], None]


class UpdateStatusChanged(EventPayload):
    event_type: ClassVar[str] = "update.status"

    phase: str
    version: str = ""
    progress: int = 0


class UpdateManager:
    def __init__(
        self,
        bus: EventBus,
        channel: Callable[[], str],
        auto_download: Callable[[], bool],
        folder: Path,
        log_dir: Path,
        busy: Callable[[], str] = lambda: "",
        http: httpx.AsyncClient | None = None,
        feed_url: str = UPDATE_FEED_URL,
        public_key: str = UPDATE_PUBLIC_KEY,
        installation: Callable[[], Installation | None] = current_installation,
        platform: tuple[str, str] | None = None,
        launch: Launcher = launch_installer,
        current_version: str = APP_VERSION,
    ) -> None:
        self._bus = bus
        self._channel = channel
        self._auto_download = auto_download
        self._folder = folder
        self._log_dir = log_dir
        self._busy = busy
        self._http = http or httpx.AsyncClient(
            timeout=httpx.Timeout(20, read=60), follow_redirects=True
        )
        self._feed = feed_url
        self._key = public_key
        self._installation = installation
        self._platform = platform or this_platform()
        self._launch = launch
        self._version = current_version
        self._release: Release | None = None
        self._asset: Asset | None = None
        self._artifact: Path | None = None
        self._downloading = False
        self._status = UpdateStatus(UpdatePhase.IDLE, current_version, channel(), "")

    def set_busy_check(self, busy: Callable[[], str]) -> None:
        """Why JARVIS mustn't restart now ("" = free), wired once the core exists."""
        self._busy = busy

    # -- state -------------------------------------------------------------------------

    def status(self) -> UpdateStatus:
        return self._status

    def _set(self, phase: UpdatePhase, detail: str, progress: int = 0) -> None:
        release, asset = self._release, self._asset
        info = (
            UpdateInfo(
                version=release.version,
                channel=ReleaseChannel(release.channel),
                release_notes=release.notes,
                download_size=asset.size if asset else 0,
                published_at=release.published,
                download_url=release.download_page,
                automatic=asset is not None,
            )
            if release is not None
            else None
        )
        self._status = UpdateStatus(phase, self._version, self._channel(), detail, info, progress)
        self._bus.publish(
            UpdateStatusChanged(
                phase=phase.value, version=info.version if info else "", progress=progress
            )
        )

    @property
    def _state_file(self) -> Path:
        return self._folder / "state.json"

    def _read_state(self) -> dict[str, Any]:
        try:
            data = json.loads(self._state_file.read_text())
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write_state(self, data: dict[str, Any]) -> None:
        self._folder.mkdir(parents=True, exist_ok=True)
        self._state_file.write_text(json.dumps(data))

    # -- start-up ----------------------------------------------------------------------

    def startup_report(self) -> str:
        """After a restart: did the update we started succeed? Also tidies old downloads."""
        state = self._read_state()
        pending = str(state.pop("installing", ""))
        message = ""
        if pending and pending == self._version:
            message = f"JARVIS was updated to version {pending}."
            log.info("update to %s succeeded", pending)
        elif pending:
            message = f"The update to {pending} didn't finish; JARVIS is still on {self._version}."
            log.warning("update to %s did not complete (still %s)", pending, self._version)
        if pending:
            self._write_state(state)
        self._tidy()
        return message

    def _tidy(self) -> None:
        """Remove downloads for versions that are now installed (or older)."""
        if not self._folder.is_dir():
            return
        for child in self._folder.iterdir():
            version = child.name.removeprefix("v")
            if child.is_dir() and not newer(version, self._version):
                shutil.rmtree(child, ignore_errors=True)

    # -- checking ----------------------------------------------------------------------

    async def check(
        self, channel: ReleaseChannel | None = None, manual: bool = False
    ) -> UpdateInfo | None:
        if self._downloading or self._status.phase in (
            UpdatePhase.READY_TO_RESTART, UpdatePhase.INSTALLING,
        ):  # fmt: skip
            return self._status.available  # don't restart work that's already done
        wanted = str(channel or self._channel())
        self._set(UpdatePhase.CHECKING, "Checking…")
        try:
            resp = await self._http.get(self._feed)
            feed = resp.json() if resp.status_code == 200 else None
        except (httpx.HTTPError, ValueError) as exc:
            log.info("update check failed: %s", type(exc).__name__)
            self._release = self._asset = None
            self._set(UpdatePhase.FAILED, "Couldn't check for updates right now.")
            return None
        release = self._newest(feed, wanted)
        if release is None:
            self._release = self._asset = None
            self._set(UpdatePhase.IDLE, "You're up to date.")
            return None
        self._release = release
        self._asset = pick_asset(release, *self._platform) if release.signed else None
        installation = self._installation()
        if self._asset is not None and (installation is None or not installation.can_install):
            reason = installation.reason if installation else "Running from source."
            self._asset = None
            self._set(UpdatePhase.AVAILABLE, f"Version {release.version} is available. {reason}")
        elif self._asset is None:
            self._set(UpdatePhase.AVAILABLE, f"Version {release.version} is available to download.")
        else:
            self._set(UpdatePhase.AVAILABLE, f"Version {release.version} is available.")
            if manual or self._auto_download():
                await self.download()
        return self._status.available

    def _newest(self, feed: object, channel: str) -> Release | None:
        if not isinstance(feed, dict):
            return None
        # Beta users also get stable releases; stable users never get betas.
        channels = ["stable", "beta"] if channel == "beta" else ["stable"]
        found = [parse_entry(feed.get(c), c, self._key) for c in channels]
        candidates = [r for r in found if r is not None and newer(r.version, self._version)]
        if channel != "beta":  # a pre-release version number in the stable slot isn't stable
            candidates = [r for r in candidates if "-" not in r.version]
        best: Release | None = None
        for release in candidates:
            if best is None or newer(release.version, best.version):
                best = release
        return best

    # -- downloading -------------------------------------------------------------------

    async def download(self) -> Path | None:
        release, asset = self._release, self._asset
        if release is None or asset is None or self._downloading:
            return None
        self._downloading = True
        folder = self._folder / f"v{release.version}"
        last = -1

        def progress(done: int, total: int) -> None:
            nonlocal last
            percent = int(done * 100 / max(total, 1))
            if percent >= last + 5:  # a status event every 5 %
                last = percent
                self._set(UpdatePhase.DOWNLOADING, f"Downloading {release.version}…", percent)

        try:
            self._set(UpdatePhase.DOWNLOADING, f"Downloading {release.version}…", 0)
            self._artifact = await dl.download(asset, folder, self._http, progress)
        except ShilexError as exc:
            self._set(UpdatePhase.FAILED, exc.user_message)
            return None
        finally:
            self._downloading = False
        self._set(UpdatePhase.READY_TO_RESTART, f"Version {release.version} is ready to install.")
        return self._artifact

    def later(self) -> None:
        if self._status.phase is UpdatePhase.READY_TO_RESTART and self._release is not None:
            self._set(
                UpdatePhase.READY_TO_RESTART,
                f"Version {self._release.version} will install when you choose Restart & Update.",
            )

    # -- installing --------------------------------------------------------------------

    def install_now(self) -> str:
        """Start installing. Returns "" when JARVIS should now quit, else why not."""
        release, artifact = self._release, self._artifact
        if self._status.phase is not UpdatePhase.READY_TO_RESTART or not release or not artifact:
            return "No update is ready to install."
        busy = self._busy()
        if busy:
            return f"Not now: {busy}. Try again when that's finished."
        installation = self._installation()
        if installation is None or not installation.can_install:
            return installation.reason if installation else "Running from source: no install."
        if self._asset is None or dl.verified_copy(self._asset, artifact.parent) is None:
            return "The downloaded update changed on disk; check for updates again."
        self._set(UpdatePhase.INSTALLING, f"Installing {release.version}…")
        self._write_state(self._read_state() | {"installing": release.version})
        try:
            self._launch(installation, artifact, release.version, self._log_dir)
        except (ShilexError, OSError) as exc:
            log.warning("update install could not start: %s", exc)
            state = self._read_state()
            state.pop("installing", None)
            self._write_state(state)
            message = getattr(exc, "user_message", "Couldn't start the installer.")
            self._set(UpdatePhase.FAILED, message)
            return message
        log.info("update %s: installer started; quitting", release.version)
        return ""
