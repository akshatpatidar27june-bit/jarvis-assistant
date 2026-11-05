# JARVIS (package `shilex`)

Voice-first desktop assistant. Python 3.12, PySide6/QML UI, Gemini Live voice.
Contributors: start with CONTRIBUTING.md.
Display name lives only in `src/shilex/branding.py`.

## Rules
- Clean-room: never copy code, prompts or assets from older JARVIS prototypes.
- The model must never approve its own actions; risky actions go through the
  confirmation engine (click, or fresh user speech for voice-allowed risk levels).
- No secrets in source, logs or diagnostics; credentials go in the OS keychain.
  Google integrations use OAuth only.
- Never guess a message recipient; ask when several contacts match.
- Not yet: payments, cloud backend, real accounts/auth, plugin marketplace.
- Updates: only Ed25519-signed feed entries install (docs/RELEASING.md); never commit the
  update-signing private key, and never change UPDATE_PUBLIC_KEY casually.

## Commands
```bash
export PATH="$HOME/Library/Python/3.13/bin:$HOME/.local/bin:$PATH"
uv run shilex                      # run the app
set -o pipefail; uv run ruff format . && uv run ruff check . && uv run mypy \
  && QT_QPA_PLATFORM=offscreen uv run pytest -q && uv run python scripts/check_module_size.py
```
Windows (PowerShell), same checks without the PATH line:
```powershell
uv run shilex
uv run ruff format .; uv run ruff check .; uv run mypy; uv run pytest -q; uv run python scripts/check_module_size.py
```
- On Windows, double-click `scripts/windows/JARVIS Test.cmd` (it adds a desktop
  shortcut) to pull, sync, run, and copy the last log lines for Claude.
- Windows code lives in `src/shilex/platform/windows/` and `integrations/whatsapp/desktop_windows.py`;
  the installer in `packaging/windows/` (built by the windows-release GitHub job). Logs:
  `%LOCALAPPDATA%\Shilex\shilex\Logs`. `src/shilex/resources/google_client.json` is private:
  never commit it.

Modules stay under 400 lines. Keep `docs/` (ARCHITECTURE, SECURITY, PROVENANCE, ROADMAP) current.
