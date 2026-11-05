"""Build the Mac app: dist/JARVIS.app (name from branding.py).

    uv run python scripts/build_mac_app.py            # build and sign
    uv run python scripts/build_mac_app.py --install  # ...and move it to ~/Applications

The QML is packed into a compiled Qt resource first (scripts/pack_qml.py), so
the app ships no readable .qml files. Python code ships as PyInstaller bytecode.
(A Nuitka build was tried on 2026-10-13 and crashed at start-up inside Nuitka's
compiled code, so it was dropped.)

Signing: macOS remembers permissions (Microphone, Accessibility, Screen
Recording) by the app's signature. Every build must be signed with the SAME
certificate or the permissions have to be granted again. The build uses the
code-signing identity named in SHILEX_SIGN_IDENTITY, else one called
"Shilex Dev"; without either it signs ad hoc and warns. Run it in a Terminal
tab (not a background shell) so codesign can reach the keychain.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import pack_qml  # noqa: E402

from shilex.branding import APP_DISPLAY_NAME  # noqa: E402

SPEC = ROOT / "packaging" / "macos" / "shilex.spec"
DEFAULT_IDENTITY = "Shilex Dev"


def signing_identity() -> str | None:
    wanted = os.environ.get("SHILEX_SIGN_IDENTITY", DEFAULT_IDENTITY)
    found = subprocess.run(
        ["security", "find-identity", "-p", "codesigning"], capture_output=True, text=True
    ).stdout
    return wanted if f'"{wanted}"' in found else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--install", action="store_true", help="move to ~/Applications")
    parser.add_argument("--no-sign", action="store_true", help="skip signing")
    args = parser.parse_args()

    pack_qml.pack()
    try:
        subprocess.run(
            [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
             "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build"), str(SPEC)],
            check=True,
        )  # fmt: skip
    finally:
        pack_qml.OUTPUT.unlink(missing_ok=True)  # development keeps loading .qml files
    app = ROOT / "dist" / f"{APP_DISPLAY_NAME}.app"

    identity = None if args.no_sign else signing_identity()
    if not args.no_sign:
        if identity is None:
            print(
                "\nWARNING: no 'Shilex Dev' signing certificate found; signing ad hoc.\n"
                "macOS will ask for permissions again after every rebuild.\n"
                "See docs/MAC_APP.md to create the certificate (one time).\n"
            )
        subprocess.run(
            ["codesign", "--force", "--deep", "--sign", identity or "-", str(app)], check=True
        )
        subprocess.run(["codesign", "--verify", "--deep", "--strict", str(app)], check=True)
    size_mb = sum(f.stat().st_size for f in app.rglob("*") if f.is_file()) / 1e6
    print(f"\nBuilt {app} ({size_mb:.0f} MB), signed with {identity or 'nothing/ad hoc'}")

    if args.install:
        target = Path.home() / "Applications" / app.name
        if target.exists():
            shutil.rmtree(target)
        # Move, don't copy: two copies both show up in Spotlight and Launchpad.
        shutil.move(str(app), str(target))
        print(f"Installed to {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
