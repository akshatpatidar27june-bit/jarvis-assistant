"""Package dist/JARVIS.app for download (build the app first).

    uv run python scripts/make_dmg.py --zip      # dist/JARVIS-<version>-Mac.zip (app + PDF guide)
    uv run python scripts/make_dmg.py            # dist/JARVIS-<version>.dmg, signed
    uv run python scripts/make_dmg.py --no-sign

Without a Developer ID, macOS blocks a downloaded .dmg *and* the app inside it
(two "Open Anyway" steps); a .zip only blocks the app (one step), so the beta
ships as a .zip and the steps live on the website's download page.

The disk image holds the app, an Applications shortcut (drag to install) and
"How to open JARVIS.html" (the one-time Open Anyway steps for an app without a
Developer ID). Run it in a Terminal tab so codesign can reach the keychain.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from build_mac_app import signing_identity  # noqa: E402

from shilex.branding import APP_DISPLAY_NAME  # noqa: E402
from shilex.version import APP_VERSION  # noqa: E402

GUIDE = ROOT / "packaging" / "macos" / "how_to_open.html"
PDF_GUIDE = ROOT / "packaging" / "macos" / "setup_guide.html"


def make_zip(app: Path) -> int:
    """dist/JARVIS-<version>-Mac.zip: a folder with the app and the PDF setup guide."""
    import make_guide_pdf

    name = f"{APP_DISPLAY_NAME}-{APP_VERSION}-Mac"
    archive = ROOT / "dist" / f"{name}.zip"
    archive.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / name
        folder.mkdir()
        # ditto keeps the code signature intact (plain copy/zip tools can break it).
        subprocess.run(["ditto", str(app), str(folder / app.name)], check=True)
        make_guide_pdf.make_pdf(PDF_GUIDE, folder / f"{APP_DISPLAY_NAME} Setup Guide.pdf")
        subprocess.run(
            ["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(folder), str(archive)],
            check=True,
        )
    print(f"\nMade {archive} ({archive.stat().st_size / 1e6:.0f} MB)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-sign", action="store_true")
    parser.add_argument("--zip", action="store_true", help="a .zip of the app instead")
    args = parser.parse_args()

    app = ROOT / "dist" / f"{APP_DISPLAY_NAME}.app"
    if not app.exists():
        print(f"{app} not found: run scripts/build_mac_app.py first")
        return 1
    if args.zip:
        return make_zip(app)
    dmg = ROOT / "dist" / f"{APP_DISPLAY_NAME}-{APP_VERSION}.dmg"
    dmg.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / APP_DISPLAY_NAME
        stage.mkdir()
        # ditto keeps the code signature and extended attributes intact.
        subprocess.run(["ditto", str(app), str(stage / app.name)], check=True)
        (stage / "Applications").symlink_to("/Applications")
        shutil.copy(GUIDE, stage / f"How to open {APP_DISPLAY_NAME}.html")
        subprocess.run(
            ["hdiutil", "create", "-volname", f"{APP_DISPLAY_NAME} {APP_VERSION}",
             "-srcfolder", str(stage), "-ov", "-format", "UDZO", str(dmg)],
            check=True,
        )  # fmt: skip
    identity = None if args.no_sign else signing_identity()
    if identity:
        subprocess.run(["codesign", "--force", "--sign", identity, str(dmg)], check=True)
    size_mb = dmg.stat().st_size / 1e6
    print(f"\nMade {dmg} ({size_mb:.0f} MB), signed with {identity or 'nothing'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
