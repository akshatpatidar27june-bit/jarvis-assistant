"""macOS update install with the real tools (sh, ditto, codesign) on fake JARVIS bundles."""

from __future__ import annotations

import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from shilex.branding import BUNDLE_ID
from shilex.updates import install
from shilex.updates.install import InstallError

pytestmark = [pytest.mark.macos, pytest.mark.skipif(sys.platform != "darwin", reason="macOS only")]


def fake_app(folder: Path, version: str, bundle_id: str = BUNDLE_ID, sign: bool = True) -> Path:
    app = folder / "JARVIS.app"
    (app / "Contents" / "MacOS").mkdir(parents=True)
    shutil.copy("/usr/bin/true", app / "Contents" / "MacOS" / "JARVIS")
    (app / "Contents" / "Info.plist").write_bytes(
        plistlib.dumps(
            {
                "CFBundleIdentifier": bundle_id,
                "CFBundleShortVersionString": version,
                "CFBundleExecutable": "JARVIS",
                "CFBundlePackageType": "APPL",
            }
        )
    )
    if sign:  # ad-hoc: real signature, no certificate
        subprocess.run(
            ["codesign", "-s", "-", "--force", str(app)], check=True, capture_output=True
        )
    return app


def zipped(app: Path, target: Path) -> Path:
    # Same layout as the published zip: a folder holding JARVIS.app (and the guide).
    folder = target.parent / "JARVIS-0.2.0-Mac"
    folder.mkdir(parents=True)
    subprocess.run(["ditto", str(app), str(folder / "JARVIS.app")], check=True)
    subprocess.run(["ditto", "-c", "-k", "--keepParent", str(folder), str(target)], check=True)
    return target


def finished_pid() -> int:
    proc = subprocess.Popen(["true"])
    proc.wait()
    return proc.pid


def run_swap(tmp_path: Path, verify: str) -> tuple[Path, int]:
    installed = fake_app(tmp_path / "Applications", "0.1.0", sign=False)
    staged = fake_app(tmp_path / "staging", "0.2.0", sign=False)
    script = tmp_path / "swap.sh"
    script.write_text(
        install.mac_swap_script(
            installed, staged, finished_pid(), tmp_path / "u.log", relaunch="true", verify=verify
        )
    )
    code = subprocess.run(["/bin/sh", str(script)], timeout=30).returncode
    return installed, code


def version_of(app: Path) -> str:
    return plistlib.loads((app / "Contents" / "Info.plist").read_bytes())[
        "CFBundleShortVersionString"
    ]


def test_swap_installs_the_new_app_and_removes_the_backup(tmp_path):
    installed, code = run_swap(tmp_path, verify="true")
    assert code == 0 and version_of(installed) == "0.2.0"
    assert not (tmp_path / "Applications" / "JARVIS.previous.app").exists()
    assert "installed" in (tmp_path / "u.log").read_text()


def test_failed_install_puts_the_previous_version_back(tmp_path):
    installed, code = run_swap(tmp_path, verify="false")  # e.g. the copy came out broken
    assert code == 1 and version_of(installed) == "0.1.0"
    assert "restoring the previous version" in (tmp_path / "u.log").read_text()


def test_stage_accepts_jarvis_signed_like_the_installed_one(tmp_path):
    installed = fake_app(tmp_path / "Applications", "0.1.0")
    archive = zipped(fake_app(tmp_path / "build", "0.2.0"), tmp_path / "dl" / "u.zip")
    staged = install.stage_mac(archive, "0.2.0", installed)
    assert staged.name == "JARVIS.app" and version_of(staged) == "0.2.0"


@pytest.mark.parametrize(
    ("bundle_id", "version", "sign", "problem"),
    [
        ("com.example.other", "0.2.0", True, "bundle id"),  # not JARVIS
        (BUNDLE_ID, "0.3.0", True, "version"),  # not the version that was signed
        (BUNDLE_ID, "0.2.0", False, "codesign"),  # unsigned
    ],
)
def test_stage_rejects_wrong_or_unsigned_bundles(tmp_path, bundle_id, version, sign, problem):
    installed = fake_app(tmp_path / "Applications", "0.1.0")
    built = fake_app(tmp_path / "build", version, bundle_id=bundle_id, sign=sign)
    archive = zipped(built, tmp_path / "dl" / "u.zip")
    with pytest.raises(InstallError) as info:
        install.stage_mac(archive, "0.2.0", installed)
    assert str(info.value) == problem


def test_a_different_signing_certificate_is_refused(tmp_path):
    built = fake_app(tmp_path / "build", "0.2.0")  # ad-hoc, not the publisher's certificate
    publisher = f'identifier "{BUNDLE_ID}" and certificate leaf = H"{"0" * 40}"'
    with pytest.raises(InstallError):
        install._check_mac_bundle(built, "0.2.0", publisher)
