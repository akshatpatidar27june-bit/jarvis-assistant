# JARVIS desktop control centre

The December 2026 interface refresh builds on the existing desktop application.
It adds an original humanoid presence and a consistent visual system across all
six pages, while retaining the existing core, voice, integrations and permissions.

## Review the interface

The portrait has defined facial contours, luminous eyes, an articulated neck,
shoulders and a sternum indicator. It reflects idle, listening, thinking,
speaking, executing, approval, success, error and offline states. Speech output
drives its mouth; microphone input drives its audio envelope. The existing hand
gesture event still causes a ripple. This is a visual representation of existing
assistant state, not facial recognition or a new sensor.

The dark graphite surfaces use pale mint, warm amber and state-specific accents.
Navigation gains visible labels on wider windows, and collapses to labelled icon
buttons on smaller windows. The command field, send, microphone, quick actions,
live screen, gestures and Stop remain available across pages.

- **Mission Control:** humanoid presence, conversation cards, scrollable task
  timeline, real CPU/memory/device readings, calendar, mail, connections and
  recent activity. Compact windows can switch between conversation and overview.
- **Memory:** search, pinning, adding, editing and deleting with clearer lists.
- **Contacts:** search, sync, nicknames and contact details retain their actions.
- **Connections:** clearer service groups and connection states; all existing
  account, test, disconnect and API-key controls remain.
- **Diagnostics:** visible result summaries and the existing diagnostic actions.
- **Settings:** all twelve sections remain, with scrollable navigation and
  stacked controls where a narrow window needs more room.

Reduce motion is still under **Settings → Appearance**. It freezes autonomous
portrait and waveform movement while state and audio values stay current. The
portrait and waveform timers pause when their window is hidden or minimized.
The avatar uses cached geometry and static lighting at approximately 29 fps.

## Native previews

These are actual renders of the desktop application, using labelled sample data.

![Mission Control](screenshots/control-centre/desktop-01-mission-control.png)

| View | Preview |
|---|---|
| Compact laptop | [Mission Control](screenshots/control-centre/compact-01-mission-control.png) |
| Memory | [Memory page](screenshots/control-centre/desktop-02-memory.png) |
| Contacts | [Contacts page](screenshots/control-centre/desktop-03-contacts.png) |
| Connections | [Connections page](screenshots/control-centre/desktop-04-connections.png) |
| Diagnostics | [Diagnostics page](screenshots/control-centre/desktop-05-diagnostics.png) |
| Settings | [Settings page](screenshots/control-centre/desktop-06-settings.png) |
| Portrait states | [State gallery](screenshots/control-centre/avatar-states.png) |

## Run this source version

After extracting the source package, open PowerShell or a terminal in the
`jarvis-assistant` folder (the folder containing `pyproject.toml`), then run:

```text
uv sync --frozen
uv run shilex
```

The project uses Python 3.12, which uv can install automatically. If uv is not
installed on Windows, install it with `winget install --id astral-sh.uv -e`,
then reopen PowerShell and run the commands above.

For a Git checkout, once the development branch is published to your remote:

```text
git fetch origin
git switch codex/jarvis-embodied-control-centre
uv sync --frozen
uv run shilex
```

User settings and keys continue to use the existing application data locations.
There are no new runtime dependencies or database migrations. This source package
does not replace an installed executable until you run/build the updated source.

## Reproduce the native previews

On Linux or macOS:

```bash
QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software \
  uv run python scripts/preview_control_centre.py ui-previews --states --settings
```

On Windows PowerShell:

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
$env:QT_QUICK_BACKEND = "software"
uv run python scripts/preview_control_centre.py ui-previews --states --settings
```

The script renders real QML at desktop and compact sizes, visits every page and
setting panel, and records QML warnings. All seeded content is sample data, stored
in a temporary profile. It does not connect a live AI service or use the microphone.

## Verification

Recorded on 2026-12-12 with Python 3.12 and PySide6 6.11.2 on Linux,
using the offscreen software renderer:

- Full automated suite: **545 passed, 17 skipped, 2 deselected**.
- Final affected UI rerun after compact layout adjustments: **4 passed**.
- All 44 native page/settings/state renders completed with **zero QML warnings**.
- Ruff formatting/lint, Windows-target mypy (231 source files), and the module
  size gate passed.
- All 48 original core bridge action methods remain represented in the QML;
  no backend Python or dependency files changed.

[Verification record](screenshots/control-centre/verification-results.json) ·
[44-render report](screenshots/control-centre/preview-report.json).


Run the existing project gates:

```text
uv run ruff format --check .
uv run ruff check .
uv run mypy --platform win32
uv run python scripts/check_module_size.py
```

Run the full automated suite with `QT_QPA_PLATFORM=offscreen` (use the PowerShell
assignment above on Windows), then `uv run pytest -q`.

The added `tests/ui/test_control_centre.py` checks all page routes and Settings
sections, the command bar at compact/medium/desktop sizes, shortcuts, text send,
microphone/screen/gesture/Stop actions, explicit approval/cancel actions, state
and audio bindings, reduced motion, and pausing animation when hidden. These use
the real QML shell and bridge models, with recorded action slots and a scripted
core. Existing unit and integration tests continue to exercise backend behavior.

The Linux host's default mypy invocation has a pre-existing platform-narrowing
error in `audio/route.py` around the platform-specific `default_output` import.
The Windows-target type check passes. This presentation change leaves that
backend source untouched. The test environment also needed `socksio` installed
locally because the execution host configures an HTTP proxy; it is not a new
application dependency and no dependency files were changed.

Real microphone/speaker hardware, Windows/macOS automation, live provider keys,
Google sign-in and messaging services need their normal on-device release smoke
tests. Scripted UI tests do not claim to validate those external services.
