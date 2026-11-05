# PyInstaller recipe for the Mac app. Build with: uv run python scripts/build_mac_app.py
# ruff: noqa
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from shilex.branding import APP_DISPLAY_NAME, ASSISTANT_NAME, BUNDLE_ID  # noqa: E402
from shilex.version import APP_VERSION  # noqa: E402

datas = [
    (str(SRC / "shilex/storage/migrations"), "shilex/storage/migrations"),
    (str(SRC / "shilex/remote/web"), "shilex/remote/web"),
]
# The publisher's Google "Desktop app" OAuth client (kept out of git), so users
# just click "Sign in with Google". Builds without it ask users for their own.
_GOOGLE_CLIENT = SRC / "shilex/resources/google_client.json"
# Release builds pack the QML into shilex/ui/_qml_rc.py (scripts/pack_qml.py), so no
# readable .qml files ship; without it (dev builds) the files are copied as before.
if not (SRC / "shilex/ui/_qml_rc.py").exists():
    datas.append((str(SRC / "shilex/ui/qml"), "shilex/ui/qml"))
if _GOOGLE_CLIENT.exists():
    datas.append((str(_GOOGLE_CLIENT), "shilex/resources"))
hiddenimports = [
    *collect_submodules("shilex"),  # many imports are lazy (platform backends, tools)
    "keyring.backends.macOS",
    "AppKit", "Foundation", "Quartz", "ApplicationServices", "Contacts", "objc",
    "ServiceManagement", "AVFoundation",
    "sounddevice", "_sounddevice_data",
]
excludes = [
    "playwright",  # WhatsApp Web fallback isn't shipped; the desktop app is used
    "tkinter", "pytest", "pytestqt", "mypy", "ruff", "IPython",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
]

a = Analysis(
    [str(Path(SPECPATH) / "entry.py")],
    pathex=[str(SRC)],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name=APP_DISPLAY_NAME,
    console=False,
    target_arch="arm64",
    codesign_identity=None,  # signed afterwards by the build script, one stable identity
)
coll = COLLECT(exe, a.binaries, a.datas, name=APP_DISPLAY_NAME)

why = f"{ASSISTANT_NAME}"
app = BUNDLE(
    coll,
    name=f"{APP_DISPLAY_NAME}.app",
    bundle_identifier=BUNDLE_ID,
    version=APP_VERSION,
    info_plist={
        "CFBundleName": APP_DISPLAY_NAME,
        "CFBundleDisplayName": APP_DISPLAY_NAME,
        "CFBundleShortVersionString": APP_VERSION,
        "CFBundleVersion": APP_VERSION,
        "LSMinimumSystemVersion": "14.0",
        "LSApplicationCategoryType": "public.app-category.productivity",
        "NSHighResolutionCapable": True,
        "NSMicrophoneUsageDescription":
            f"{why} listens when you turn the mic on, so you can talk to it.",
        "NSCameraUsageDescription":
            f"{why} watches for hand gestures when you turn them on. Nothing is recorded.",
        "NSContactsUsageDescription":
            f"{why} looks up people you name, e.g. who to send a WhatsApp message to.",
        "NSAppleEventsUsageDescription":
            f"{why} controls apps you ask it to (WhatsApp, Spotify, Music, volume).",
        "NSCalendarsUsageDescription":
            f"{why} reads and adds events you ask about when Google Calendar isn't connected.",
        "NSCalendarsFullAccessUsageDescription":
            f"{why} reads and adds events you ask about when Google Calendar isn't connected.",
    },
)
