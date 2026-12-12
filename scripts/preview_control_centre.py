"""Render native QML previews with temporary, explicitly synthetic sample data.

Run: QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software \
    uv run python scripts/preview_control_centre.py /path/to/screenshots

No microphone, account, keychain, live AI, or network diagnostics are used.
Screenshots exercise the real desktop shell; the sample view-model data is not
saved to the user's profile. A JSON report records QML warnings and image sizes.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QSize, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickItem
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

from shilex.app.core import CoreOptions
from shilex.app.paths import AppPaths
from shilex.app.runtime import CoreRuntime
from shilex.branding import APP_DISPLAY_NAME, LICENSE_VERSION
from shilex.ui.app_window import _ui_font, build_engine
from shilex.ui.bridge.core_bridge import CoreBridge

PAGES = ("mission-control", "memory", "contacts", "connections", "diagnostics", "settings")
STATES = (
    "idle",
    "listening",
    "thinking",
    "speaking",
    "executing",
    "awaiting_confirmation",
    "error",
    "offline",
)


def sample_data(bridge: CoreBridge) -> None:
    """Presentation-only data; no tool or connector is called."""
    bridge.status.set_model("UI PREVIEW · SAMPLE DATA")
    bridge.status.set_needs_setup(False)
    bridge.transcript.handle(
        "transcript.updated",
        {
            "role": "user",
            "turn_id": "sample-u",
            "text": "Let's get ready for the day.",
            "final": True,
        },
    )
    bridge.transcript.handle(
        "transcript.updated",
        {
            "role": "assistant",
            "turn_id": "sample-a",
            "final": True,
            "text": "I'm ready when you are. Your workspace, conversations "
            "and personal context are all here.",
        },
    )
    bridge.memory.set_items(
        "",
        [
            {
                "id": "sample-pref",
                "category": "preference",
                "pinned": True,
                "use_count": 4,
                "content": "Keep spoken replies clear and concise.",
            },
            {
                "id": "sample-routine",
                "category": "routine",
                "pinned": False,
                "use_count": 2,
                "content": "Set aside the morning for creative work.",
            },
        ],
    )
    bridge.contacts.set_overview(
        "",
        {
            "enabled": True,
            "google_total": 0,
            "synced_at": "",
            "problem": "",
            "google_connected": False,
            "items": [
                {
                    "id": "sample-contact",
                    "name": "Sample contact",
                    "source": "own",
                    "frequent": True,
                    "nicknames": ["Studio"],
                    "phones": [],
                    "emails": ["preview@example.com"],
                }
            ],
        },
    )
    bridge.diagnostics.set_report(
        [
            {
                "id": "preview-ui",
                "label": "Interface",
                "status": "ok",
                "duration_ms": 0,
                "detail": "Native QML preview loaded. These rows are sample data.",
                "fix": "",
            },
            {
                "id": "preview-voice",
                "label": "Voice devices",
                "status": "skipped",
                "duration_ms": 0,
                "detail": "Microphone and speaker are disabled for this preview.",
                "fix": "",
            },
            {
                "id": "preview-ai",
                "label": "AI service",
                "status": "skipped",
                "duration_ms": 0,
                "detail": "No live AI connection or credentials are used.",
                "fix": "",
            },
        ],
        "UI preview; sample data only.",
        "ok",
        "preview session",
    )


def set_state(bridge: CoreBridge, state: str) -> None:
    bridge.status.handle("assistant.state_changed", {"state": state, "detail": "Visual preview"})
    bridge.status.handle(
        "audio.level", {"source": "mic", "level": 0.52 if state == "listening" else 0}
    )
    bridge.status.handle(
        "audio.level", {"source": "speaker", "level": 0.66 if state == "speaking" else 0}
    )
    bridge.status.handle(
        "conversation.activity",
        {
            "activity": "listening_on" if state == "listening" else "listening_off",
        },
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--states", action="store_true", help="Also render each avatar state")
    parser.add_argument("--settings", action="store_true", help="Also render each settings section")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    warnings: list[str] = []

    def message_handler(_kind: Any, context: Any, message: str) -> None:
        source = getattr(context, "file", "") or ""
        if ".qml" in source or ".qml" in message or "QQml" in message or "QML" in message:
            warnings.append(message)
            print(message, file=sys.stderr)

    previous_handler = qInstallMessageHandler(message_handler)
    app = QGuiApplication([sys.argv[0]])
    app.setFont(_ui_font())
    QQuickStyle.setStyle("Basic")
    images: list[dict[str, object]] = []
    with tempfile.TemporaryDirectory(prefix="jarvis-ui-preview-") as temporary:
        home = Path(temporary)
        (home / "config").mkdir()
        (home / "config" / "settings.json").write_text(
            json.dumps(
                {
                    "general": {"license_accepted": LICENSE_VERSION, "setup_done": True},
                    "ai": {"connect_on_startup": False},
                    "updates": {"check_automatically": False, "download_automatically": False},
                    "appearance": {"reduce_motion": True},
                }
            ),
            encoding="utf-8",
        )
        runtime = CoreRuntime(
            CoreOptions(
                paths=AppPaths.under(home),
                provider="scripted",
                memory_vault=True,
                audio=False,
            )
        )
        runtime.start()
        bridge = CoreBridge(runtime)
        QTest.qWait(200)
        sample_data(bridge)
        engine = build_engine(bridge)
        if not engine.rootObjects():
            runtime.stop()
            return 1
        window = engine.rootObjects()[0]
        window.setMinimumSize(QSize(1, 1))
        window.setTitle(f"{APP_DISPLAY_NAME} — visual preview (sample data)")

        def capture(name: str) -> None:
            QTest.qWait(240)
            # Page creation can schedule a real read of the empty temporary
            # profile. Apply presentation samples after those reads settle.
            sample_data(bridge)
            QTest.qWait(40)
            image = window.grabWindow()
            path = args.output / f"{name}.png"
            if image.isNull() or not image.save(str(path)):
                raise RuntimeError(f"Could not render {path}")
            images.append({"file": path.name, "width": image.width(), "height": image.height()})
            print(f"Saved {path.name} ({image.width()} × {image.height()})")

        try:
            for size, label in ((QSize(1460, 900), "desktop"), (QSize(760, 540), "compact")):
                window.resize(size)
                set_state(bridge, "idle")
                for index, page in enumerate(PAGES):
                    window.setProperty("currentPage", index)
                    if index == 5:
                        bridge.navigate.emit(5, "General")
                    capture(f"{label}-{index + 1:02d}-{page}")
                if args.settings:
                    settings = next(
                        item
                        for item in window.findChildren(QQuickItem)
                        if item.property("sections")
                    )
                    for section in settings.property("sections").toVariant():
                        bridge.navigate.emit(5, section)
                        capture(f"{label}-settings-{section.lower().replace(' ', '-')}")
            if args.states:
                window.resize(QSize(1460, 900))
                window.setProperty("currentPage", 0)
                for state in STATES:
                    set_state(bridge, state)
                    capture(f"state-{state}")
        finally:
            window.close()
            engine.deleteLater()
            app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            runtime.stop()
            qInstallMessageHandler(previous_handler)
    (args.output / "preview-report.json").write_text(
        json.dumps(
            {
                "sample_data": True,
                "live_services_used": False,
                "images": images,
                "qml_warnings": list(dict.fromkeys(warnings)),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return int(bool(warnings))


if __name__ == "__main__":
    raise SystemExit(main())
