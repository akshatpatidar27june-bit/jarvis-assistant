"""Render the desktop UI with a scripted provider and save screenshots.

Developer tool for visual review: drives the real core + bridge + QML with
fake events (no AI, no microphone) and writes PNGs to the given folder.
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QMetaObject, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuickControls2 import QQuickStyle

from shilex.ai.provider import (
    AudioOut,
    InputTranscript,
    OutputTranscript,
    ToolCallRequested,
    TurnComplete,
)
from shilex.app.core import CoreOptions
from shilex.app.paths import AppPaths
from shilex.app.runtime import CoreRuntime
from shilex.branding import LICENSE_VERSION
from shilex.platform.base import RunningApp
from shilex.ui.app_window import _ui_font, build_engine
from shilex.ui.bridge.core_bridge import CoreBridge

KEY = "AIza-demo-key-for-screenshots-0123456789"


def main(out_dir: str) -> int:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    home = Path(tempfile.mkdtemp(prefix="shilex-ui-"))
    app = QGuiApplication(sys.argv)
    app.setFont(_ui_font())
    QQuickStyle.setStyle("Basic")
    runtime = CoreRuntime(
        CoreOptions(paths=AppPaths.under(home), provider="scripted", memory_vault=True, audio=False)
    )
    # Screens without the first-launch license dialog on top.
    (home / "config").mkdir(parents=True, exist_ok=True)
    (home / "config" / "settings.json").write_text(
        json.dumps({"general": {"license_accepted": LICENSE_VERSION, "setup_done": True}})
    )
    runtime.start()
    bridge = CoreBridge(runtime)
    engine = build_engine(bridge)
    window = engine.rootObjects()[0]
    core = runtime.core
    assert core is not None
    loop = runtime._loop
    assert loop is not None

    def on_core(fn):
        loop.call_soon_threadsafe(fn)

    def shot(name: str) -> None:
        window.grabWindow().save(str(out / f"{name}.png"))
        print("saved", name)

    def page(index: int) -> None:
        window.setProperty("currentPage", index)

    async def fake_running() -> list[RunningApp]:
        return [RunningApp("Adobe Premiere Pro 2026", "com.adobe.PPro", 4242)]

    core.platform.app_control.running = fake_running  # type: ignore[method-assign]

    steps = [
        (600, lambda: shot("00_welcome")),
        (100, lambda: runtime.submit(lambda g: g.setup_finish())),
        (600, lambda: shot("01_setup")),
        (100, lambda: runtime.submit(lambda g: g.connector_connect("gemini", KEY))),
        (
            900,
            lambda: on_core(
                lambda: core.provider.push(
                    InputTranscript("Aaj ki date kya hai aur "),
                    InputTranscript("system kaisa chal raha hai?"),
                    ToolCallRequested("c1", "get_system_status", {}),
                )
            ),
        ),
        (
            700,
            lambda: on_core(
                lambda: core.provider.push(
                    AudioOut(b"\x00\x10" * 400),
                    OutputTranscript("आज मंगलवार, 6 अक्टूबर है। "),
                    OutputTranscript("CPU 12% पर है, सब ठीक चल रहा है।"),
                )
            ),
        ),
        (500, lambda: shot("02_speaking")),
        (200, lambda: on_core(lambda: core.provider.push(TurnComplete()))),
        (100, lambda: page(3)),
        (
            100,
            lambda: bridge.googleAccounts.set_overview(
                {"emails": ["you@gmail.com", "work@studio.in"], "services": {}}
            ),
        ),
        (500, lambda: shot("04c_connections_grouped")),
        (100, lambda: page(0)),
        (
            300,
            lambda: on_core(
                lambda: core.provider.push(
                    InputTranscript("Premiere Pro band kar do"),
                    ToolCallRequested("c2", "quit_application", {"name": "premiere"}),
                )
            ),
        ),
        (900, lambda: shot("03_confirmation")),
        (100, lambda: page(3)),
        (500, lambda: shot("04_connections")),
        (
            100,
            lambda: bridge.googleAccounts.set_overview(
                {
                    "emails": ["you@gmail.com", "work@studio.in"],
                    "services": {
                        "calendar": {"chosen": "work@studio.in", "using": "work@studio.in"}
                    },
                }
            ),
        ),
        (300, lambda: shot("04b_connections_two_accounts")),
        (100, lambda: QMetaObject.invokeMethod(window, "openGoogleDialog")),
        (500, lambda: shot("07_google_dialog")),
        (100, lambda: QMetaObject.invokeMethod(window, "closeGoogleDialog")),
        (100, lambda: page(4)),
        (2500, lambda: shot("05_diagnostics")),
        (100, lambda: page(5)),
        (500, lambda: shot("06_settings")),
        (
            100,
            lambda: runtime.submit(
                lambda g: g.memory_add("Keep spoken replies short", "preference", True)
            ),
        ),
        (
            100,
            lambda: runtime.submit(
                lambda g: g.memory_add("User edits videos in the mornings", "routine", False)
            ),
        ),
        (100, lambda: page(0)),
        (
            100,
            lambda: bridge.dashboard.handle(
                "mail.summary",
                {
                    "connected": True,
                    "unread": 5,
                    "accounts": ["you@gmail.com", "info@yourdomain.com"],
                    "latest": [
                        {
                            "account": "mail",
                            "address": "info@yourdomain.com",
                            "id": "7",
                            "from": "Client",
                            "subject": "Invoice for October",
                            "new": True,
                            "important": False,
                            "ts": 2,
                        },
                        {
                            "account": "gmail",
                            "address": "you@gmail.com",
                            "id": "g1",
                            "from": "Ravi",
                            "subject": "Prototype demo on Friday",
                            "new": False,
                            "important": True,
                            "ts": 1,
                        },
                    ],
                },
            ),
        ),
        (400, lambda: shot("10_mail_card")),
        (
            100,
            lambda: bridge.openMail.set_mail(
                {
                    "ok": True,
                    "account": "gmail",
                    "id": "g1",
                    "address": "you@gmail.com",
                    "from": "Ravi <ravi@example.in>",
                    "to": "you@gmail.com",
                    "date": "Sat, 11 Oct 2026 10:00",
                    "subject": "Prototype demo on Friday",
                    "body": "Hi! We can show the prototype on Friday at 4 pm.\n\nRavi",
                    "link": "https://mail.google.com/",
                }
            ),
        ),
        (400, lambda: shot("11_mail_open")),
        (100, lambda: bridge.closeMail()),
        (300, lambda: page(1)),
        (600, lambda: shot("08_memory")),
        (100, lambda: page(2)),
        (600, lambda: shot("09_contacts")),
        (100, lambda: app.quit()),
    ]
    delay = 0
    for wait, action in steps:
        delay += wait
        QTimer.singleShot(delay, action)
    code = app.exec()
    runtime.stop()
    return code


if __name__ == "__main__":
    asyncio.set_event_loop_policy(None)
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "ui-shots"))
