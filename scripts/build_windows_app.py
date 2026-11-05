"""Build the Windows download: dist/JARVIS-<version>-Windows.zip, holding
JARVIS-Setup-<version>.exe (Inno Setup installer) and "JARVIS Setup Guide.pdf".

    uv run python scripts/build_windows_app.py

Runs on Windows (the GitHub Actions "windows-release" job). Needs Inno Setup 6
(ISCC.exe). The icon and the PDF guide are made with Qt, so they can also be
previewed on a Mac:  uv run python scripts/build_windows_app.py --assets-only
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import make_guide_pdf  # noqa: E402
import pack_qml  # noqa: E402

from shilex.branding import APP_DISPLAY_NAME, PUBLISHER  # noqa: E402
from shilex.version import APP_VERSION  # noqa: E402

PACKAGING = ROOT / "packaging" / "windows"
WORK = ROOT / "build" / "windows"
DIST = ROOT / "dist"
GUIDE_NAME = f"{APP_DISPLAY_NAME} Setup Guide.pdf"


def make_icon(target: Path) -> None:
    """The orb (ring + centre dot) in the app's accent colour on a dark tile."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QImage, QPainter, QPen

    _app = make_guide_pdf.qt_app()
    size = 256
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#0b0e13"))
    painter.drawRoundedRect(QRectF(8, 8, size - 16, size - 16), 52, 52)
    accent = QColor("#5EEAD4")
    painter.setPen(QPen(accent, 18))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    centre = QPointF(size / 2, size / 2)
    painter.drawEllipse(centre, 78, 78)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(accent)
    painter.drawEllipse(centre, 34, 34)
    painter.end()
    if not image.save(str(target), "ICO"):
        raise SystemExit(f"could not write {target}")
    del _app


def version_file(target: Path) -> None:
    """Version resource shown in the .exe's Properties → Details."""
    numbers = ", ".join([*APP_VERSION.split("."), "0"][:4])
    target.write_text(
        f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({numbers}), prodvers=({numbers})),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('CompanyName', '{PUBLISHER}'),
    StringStruct('FileDescription', '{APP_DISPLAY_NAME}'),
    StringStruct('FileVersion', '{APP_VERSION}'),
    StringStruct('ProductName', '{APP_DISPLAY_NAME}'),
    StringStruct('ProductVersion', '{APP_VERSION}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])]
)
""",
        encoding="utf-8",
    )


def ui_automation_wrappers() -> None:
    """Generate comtypes' UI Automation module now, so the app ships it ready-made."""
    import comtypes.client

    comtypes.client.GetModule("UIAutomationCore.dll")


def find_iscc() -> str:
    for candidate in (
        shutil.which("iscc"),
        r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        r"C:\Program Files\Inno Setup 6\ISCC.exe",
    ):
        if candidate and Path(candidate).exists():
            return candidate
    raise SystemExit("Inno Setup 6 (ISCC.exe) not found; install it first.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--assets-only", action="store_true", help="icon and PDF only")
    args = parser.parse_args()

    WORK.mkdir(parents=True, exist_ok=True)
    DIST.mkdir(exist_ok=True)
    icon = WORK / f"{APP_DISPLAY_NAME}.ico"
    guide = WORK / GUIDE_NAME
    make_icon(icon)
    make_guide_pdf.make_pdf(PACKAGING / "setup_guide.html", guide)
    print(f"Made {icon.name} and {guide.name}")
    if args.assets_only:
        return 0

    version_file(WORK / "version_info.txt")
    ui_automation_wrappers()
    pack_qml.pack()
    try:
        subprocess.run(
            [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
             "--distpath", str(WORK / "app"), "--workpath", str(WORK / "pyinstaller"),
             str(PACKAGING / "shilex.spec")],
            check=True,
        )  # fmt: skip
    finally:
        pack_qml.OUTPUT.unlink(missing_ok=True)  # development keeps loading .qml files

    subprocess.run(
        [find_iscc(), f"/DAppVersion={APP_VERSION}",
         f"/DSourceDir={WORK / 'app' / APP_DISPLAY_NAME}", f"/DOutputDir={WORK}",
         f"/DIconFile={icon}", str(PACKAGING / "installer.iss")],
        check=True,
    )  # fmt: skip
    installer = WORK / f"{APP_DISPLAY_NAME}-Setup-{APP_VERSION}.exe"

    archive = DIST / f"{APP_DISPLAY_NAME}-{APP_VERSION}-Windows.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(installer, installer.name)
        zf.write(guide, GUIDE_NAME)
    print(f"\nBuilt {archive} ({archive.stat().st_size / 1e6:.0f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
