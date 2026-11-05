# Contributing to JARVIS

Welcome, and thanks for helping. JARVIS is a voice-first desktop assistant for Mac and
Windows (Python 3.12, PySide6/QML, Gemini Live), open source under GPL-3.0-only. By sending
a pull request you agree that your contribution is licensed the same way. The website and
downloads live in a separate repo (`h4harshill/jarvis`).

## 1. Set up (once)

**Mac** (Terminal):
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh     # installs uv (Python + packages)
git clone https://github.com/h4harshill/jarvis-assistant.git && cd jarvis-assistant
uv sync
uv run shilex
```

**Windows** (PowerShell):
```powershell
winget install --id Git.Git -e
winget install --id astral-sh.uv -e
# close and reopen PowerShell, then:
cd $HOME\Documents; git clone https://github.com/h4harshill/jarvis-assistant.git
cd jarvis-assistant; uv sync; uv run shilex
```
On Windows you can also double-click `scripts\windows\JARVIS Test.cmd`: it updates,
runs, and copies the log when you close JARVIS.

On first start, use **your own** free Gemini API key (aistudio.google.com/apikey) and your
own Google account. Never share keys in issues or pull requests.

**Google sign-in:** the publisher's Google client (`src/shilex/resources/google_client.json`)
is private and not in the repo. Without it, the app asks you to set up your own Google
client, which is fine for development. Never commit that file.

## 2. Before you push: run the checks

Mac:
```bash
uv run ruff format . && uv run ruff check . && uv run mypy \
  && QT_QPA_PLATFORM=offscreen uv run pytest -q && uv run python scripts/check_module_size.py
```
Windows:
```powershell
uv run ruff format .; uv run ruff check .; uv run mypy; uv run pytest -q; uv run python scripts/check_module_size.py
```
All must pass. GitHub also runs them on a Windows machine for every push (Actions tab).

## 3. How we work together

- **One project for both systems.** Mac and Windows must get the same features; OS-specific
  code goes only in `src/shilex/platform/macos/` or `src/shilex/platform/windows/`.
- **Pull first, small changes, push often.** `git pull` before you start.
- **Fork, branch and open a pull request:** `git switch -c your-name/short-topic` → commit →
  push to your fork → open a pull request. The maintainer reviews and merges.
- For bigger changes, open an issue first so we can agree on the approach.

## 4. Rules that are never broken

These come from `CLAUDE.md` (Claude Code reads it automatically):

- **Clean-room:** never use code, prompts or assets from older JARVIS prototypes.
- **The AI never approves its own actions.** Anything that sends, changes or deletes goes
  through the confirmation engine (a click, or fresh speech from the user).
- **No secrets** in code, logs, screenshots, issues or chat. Keys go in the OS keychain /
  Windows Credential Manager. Google uses OAuth only; never ask for passwords.
- **Never guess a message recipient;** ask when several contacts match.
- Modules stay under 400 lines. Update `docs/` (ARCHITECTURE, SECURITY, ROADMAP) when you
  change how something works.
- Not yet: payments, a cloud backend, user accounts, plugins.
- Releases and updates: see `docs/RELEASING.md`. Never commit the update-signing key.

## 5. Where things are

| What | Where |
|---|---|
| App start-up and wiring | `src/shilex/app/` |
| AI, voice, instructions | `src/shilex/ai/`, `src/shilex/audio/` |
| Tools the AI can use | `src/shilex/tools/` (see `docs/ADDING_TOOLS.md`) |
| Gmail, Calendar, WhatsApp, other AIs | `src/shilex/integrations/` (see `docs/ADDING_INTEGRATIONS.md`) |
| Mac / Windows specifics | `src/shilex/platform/macos/`, `src/shilex/platform/windows/` |
| Interface (QML) | `src/shilex/ui/` |
| Tests | `tests/` |
| Installers | `packaging/`, `scripts/build_*`, `.github/workflows/windows-release.yml` |
| Plan and design | `docs/ROADMAP.md`, `docs/ARCHITECTURE.md`, `docs/SECURITY.md` |

Logs: Mac `~/Library/Logs/shilex`, Windows `%LOCALAPPDATA%\Shilex\shilex\Logs`.
Logs never contain keys; still, check before sharing them.

## 6. Using Claude Code

Sign in with your own Claude account and open this folder. Claude reads `CLAUDE.md` and
follows the same rules. Tell it what you're working on, and have it run the checks above
before you push.

## Changing dependencies
After `uv add` / `uv remove` (or editing `pyproject.toml` dependencies), refresh the pinned
list that `python main.py` installs for people running from a source copy:
```bash
uv export --no-dev --no-hashes --no-emit-project --frozen -q -o requirements.txt
```
