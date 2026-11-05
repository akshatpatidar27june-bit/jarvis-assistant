"""Windows computer control: portable parts everywhere; real UI Automation on the
Windows CI runner (drives Notepad end to end)."""

import subprocess
import sys
import time

import pytest

from shilex.integrations.whatsapp.desktop_windows import _snippet
from shilex.integrations.whatsapp.router import desktop_driver
from shilex.platform.windows.input import MODIFIERS, VK, parse_combo, utf16_units

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


def test_mac_style_shortcuts_become_ctrl_shortcuts():
    assert parse_combo("cmd+shift+t") == ([MODIFIERS["ctrl"], MODIFIERS["shift"]], VK["t"])
    assert parse_combo("Escape") == ([], VK["escape"])
    with pytest.raises(ValueError):
        parse_combo("cmd+launchrocket")
    with pytest.raises(ValueError):
        parse_combo("hyper+t")


def test_hindi_and_emoji_type_as_utf16_units():
    assert utf16_units("नमस्ते") == [ord(c) for c in "नमस्ते"]
    assert len(utf16_units("👍")) == 2  # one emoji = a surrogate pair


def test_whatsapp_driver_matches_the_system():
    driver = desktop_driver()
    expected = {"darwin": "WhatsAppDesktopMac", "win32": "WhatsAppDesktopWindows"}
    assert type(driver).__name__ == expected.get(sys.platform, "NoneType")
    assert _snippet("  Hi   Mummy,\n kal milte hain ") == "Hi Mummy, kal milte hain"


@windows_only
def test_notepad_is_found_typed_into_and_read_back():
    from shilex.platform.windows.ui_control import WindowsUiControl, uia_for_thread

    notepad = subprocess.Popen(["notepad.exe"])
    try:
        ui = WindowsUiControl()
        app = None
        for _ in range(40):  # Notepad can take a few seconds on a fresh runner
            time.sleep(0.25)
            app = ui.target_app()
            if app is not None and app.bundle_id == "notepad.exe":
                break
        assert app is not None and app.bundle_id == "notepad.exe"
        # Classic Notepad: a text field; Windows 11 Notepad: a document.
        fields = [e for e in ui.elements(app) if e.role in ("textfield", "document")]
        assert fields, [e.role for e in ui.elements(app)]
        ui.focus(fields[0])
        ui.type_text(app, "JARVIS test नमस्ते 👍")
        time.sleep(0.5)
        mod, _ = uia_for_thread()
        value = (
            fields[0].handle.GetCurrentPattern(10002).QueryInterface(mod.IUIAutomationValuePattern)
        )
        assert "JARVIS test नमस्ते 👍" in value.CurrentValue
    finally:
        notepad.kill()
        subprocess.run(["taskkill", "/IM", "notepad.exe", "/F"], capture_output=True, check=False)
