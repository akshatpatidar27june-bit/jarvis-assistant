"""Install a verified update for the copy of JARVIS that is running now.

Windows: the publisher's own Inno Setup installer runs silently for this user
(no admin), upgrades the existing install in place (same AppId; data lives
elsewhere and is never touched) and reopens JARVIS.

macOS: the new app is unpacked next to the update, checked (bundle id, exact
version, and a code signature that satisfies the *installed* app's designated
requirement, i.e. the same signing certificate), then a small script waits for
this process to quit, swaps the bundles with a backup, and reopens JARVIS. If
the swap fails, the old app is put back.

Running from source never installs anything (there's no installed app).
"""

from __future__ import annotations

import logging
import os
import plistlib
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from shilex.branding import BUNDLE_ID
from shilex.core.errors import ShilexError

log = logging.getLogger(__name__)


class InstallError(ShilexError):
    code = "update_install"


@dataclass(frozen=True)
class Installation:
    platform: str  # "macos" | "windows"
    path: Path  # macOS: the .app bundle; Windows: the install folder
    can_install: bool
    reason: str = ""  # why not, in plain words


def current_installation() -> Installation | None:
    """The installed app this process runs from, or None when running from source."""
    if not getattr(sys, "frozen", False):
        return None
    exe = Path(sys.executable).resolve()
    if sys.platform == "darwin":
        app = next((p for p in exe.parents if p.suffix == ".app"), None)
        if app is None:
            return None
        if "AppTranslocation" in str(app):
            return Installation("macos", app, False, "Move JARVIS to Applications first.")
        if not os.access(app.parent, os.W_OK):
            return Installation("macos", app, False, f"JARVIS can't write to {app.parent}.")
        return Installation("macos", app, True)
    if sys.platform == "win32":
        return Installation("windows", exe.parent, True)
    return None


# -- macOS -------------------------------------------------------------------------


def _designated_requirement(app: Path) -> str | None:
    """The installed app's code requirement, e.g. 'identifier ... and certificate leaf = H"…"'."""
    done = subprocess.run(
        ["codesign", "-d", "-r-", str(app)], capture_output=True, text=True, timeout=30, check=False
    )
    for line in (done.stdout + done.stderr).splitlines():
        if line.startswith("designated =>"):
            requirement = line.split("=>", 1)[1].strip()
            # Ad-hoc builds pin their own hash, which no newer build can match; they're
            # never published, and the signed release entry still protects them.
            return None if requirement.startswith("cdhash") else requirement
    return None


def _check_mac_bundle(app: Path, version: str, requirement: str | None) -> None:
    info = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    if info.get("CFBundleIdentifier") != BUNDLE_ID:
        raise InstallError("bundle id", user_message="That update isn't JARVIS.")
    if info.get("CFBundleShortVersionString") != version:
        raise InstallError("version", user_message="The update has the wrong version inside.")
    cmd = ["codesign", "--verify", "--deep", "--strict", str(app)]
    if requirement:  # same signer as the installed app (keeps macOS permissions, too)
        cmd[2:2] = [f"-R={requirement}"]
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
    if done.returncode != 0:
        log.warning("update signature check failed: %s", done.stderr.strip()[:300])
        raise InstallError("codesign", user_message="The update isn't signed like this JARVIS.")


def stage_mac(archive: Path, version: str, installed: Path) -> Path:
    """Unpack and check the new app; returns the staged .app."""
    staging = archive.with_name(f"staged-{version}")
    subprocess.run(["rm", "-rf", str(staging)], check=False)
    done = subprocess.run(
        ["ditto", "-x", "-k", str(archive), str(staging)], capture_output=True, timeout=600
    )
    if done.returncode != 0:
        raise InstallError("unzip", user_message="Couldn't unpack the update.")
    apps = list(staging.glob("*.app")) + list(staging.glob("*/*.app"))
    if len(apps) != 1:
        raise InstallError("no app", user_message="The update doesn't contain JARVIS.")
    _check_mac_bundle(apps[0], version, _designated_requirement(installed))
    return apps[0]


def mac_swap_script(
    installed: Path,
    staged: Path,
    pid: int,
    log_file: Path,
    relaunch: str = "open",
    verify: str = "codesign --verify --deep --strict",
) -> str:
    """POSIX sh: wait for JARVIS to quit, swap with a backup, reopen; restore on failure."""
    app, new, backup = (shlex.quote(str(p)) for p in (installed, staged, installed.with_name(
        installed.stem + ".previous.app")))  # fmt: skip
    return f"""#!/bin/sh
exec >>{shlex.quote(str(log_file))} 2>&1
echo "$(date) update: waiting for pid {pid}"
i=0
while kill -0 {pid} 2>/dev/null; do
  i=$((i+1)); [ $i -gt 600 ] && echo "JARVIS didn't quit; update cancelled" && exit 1
  sleep 0.1
done
rm -rf {backup}
if ! mv {app} {backup}; then
  echo "couldn't move the old app; nothing changed"; {relaunch} {app}; exit 1
fi
if ditto {new} {app} && {verify} {app}; then
  xattr -dr com.apple.quarantine {app} 2>/dev/null
  echo "$(date) update: installed"
  rm -rf {backup} {new}
  {relaunch} {app}
  exit 0
fi
echo "$(date) update: install failed; restoring the previous version"
rm -rf {app}
mv {backup} {app}
{relaunch} {app}
exit 1
"""


# -- Windows -----------------------------------------------------------------------


def windows_command(installer: Path, log_file: Path) -> list[str]:
    """Silent per-user upgrade; RELAUNCH=1 makes the installer reopen JARVIS afterwards."""
    return [
        str(installer),
        "/VERYSILENT",
        "/SUPPRESSMSGBOXES",
        "/NORESTART",
        "/CLOSEAPPLICATIONS",
        "/FORCECLOSEAPPLICATIONS",  # if JARVIS is slow to quit, don't fail on files in use
        "/RELAUNCH=1",
        f"/LOG={log_file}",
    ]


# -- hand-over ---------------------------------------------------------------------


def launch_installer(
    installation: Installation, artifact: Path, version: str, log_dir: Path
) -> None:
    """Start the platform installer, detached. The caller then quits JARVIS."""
    log_file = log_dir / "update-install.log"
    if installation.platform == "windows":
        flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        subprocess.Popen(windows_command(artifact, log_file), creationflags=flags, close_fds=True)
        return
    staged = stage_mac(artifact, version, installation.path)
    script = artifact.with_name("install-update.sh")
    script.write_text(mac_swap_script(installation.path, staged, os.getpid(), log_file))
    script.chmod(0o700)
    subprocess.Popen(["/bin/sh", str(script)], start_new_session=True, close_fds=True)
