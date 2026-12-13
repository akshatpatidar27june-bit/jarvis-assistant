# JARVIS — a voice assistant for your computer

Talk to your Mac or Windows PC in **English, Hindi or Hinglish**. JARVIS opens apps,
types, clicks, scrolls, writes emails, adds calendar events, sends WhatsApp messages,
asks ChatGPT for you and much more — and **always asks before anything risky**.

Free and open source (GPL-3.0-only). Your data stays on your computer: keys go in the
system keychain, history in a local database. No account needed.

![JARVIS — native control-centre preview using sample data](docs/screenshots/control-centre/desktop-01-mission-control.png)

Interface previews, the humanoid portrait states and developer validation:
[Desktop control-centre guide](docs/CONTROL_CENTRE.md).

> JARVIS is a hobby project by h4harshill. It is not affiliated with or endorsed by
> Marvel, Disney or any AI company named here.

## Get it (no coding needed)

1. Download the app for **Mac** or **Windows** from the website:
   **https://h4harshill.github.io/jarvis/** (beta).
2. Open it and paste a free **Gemini API key** (get one at
   [aistudio.google.com/apikey](https://aistudio.google.com/apikey) with any Google account).
3. Press the mic (⌘⇧Space on Mac, Ctrl+Shift+Space on Windows) and talk.

Step-by-step guides with pictures: [Mac](site/setup-guide-mac.pdf) ·
[Windows](site/setup-guide-windows.pdf).

**Without any AI:** under Settings → AI → *Simple commands*, choose *Local* and JARVIS
handles simple commands right on your computer — "open Notes", "Chrome kholo",
"scroll down", "new tab", "type hello" — with no internet and no AI service at all.
*Hybrid* runs those locally and sends everything else to Gemini.

## What it can do

**Connections → Google** works on Windows and macOS with your own Google Cloud
**Desktop app** OAuth client. Enable the Gmail, Calendar, People and YouTube APIs
in that project, add your Google account as a test user if the project is in
Testing, and import the downloaded OAuth JSON in JARVIS. Finish signing in
in your browser. Under Gmail, choose **Open inbox** to read mail, see key sentences
selected on-device, or edit and save a reply to Gmail Drafts.

**Mission Control → Tools** opens Highlight, Clipboard, and Timers. On Windows,
select text in a supported app and press **Ctrl+Shift+F8** to preview it before
asking Gemini to explain it or fix its grammar. Turn on Clipboard History to
keep up to 20 recent text copies in memory for this session. Use Timers to set
and cancel reminders, or type “Remind me in 25 minutes to take a break.” Keep
JARVIS running for on-time reminders. A pending timer that expires while the app
is closed appears in Timers when you relaunch.

Use **Companion** in the top bar to keep a floating JARVIS window on your desktop.
Its Talk, mic-off, and Stop controls use the same voice session as Mission Control.

To check an OBS recording, open **Companion → Tasks → Folder** and choose the folder
where OBS saves recordings. Click **Check audio** or **Check & open**. With Gemini
connected, you can also ask JARVIS to check the latest recording by voice. JARVIS
measures up to the first 30 seconds of each audio track locally and reports signal
levels. A track labeled “Mic” helps identify the source. Audio energy alone cannot
confirm speech in a mixed track.

- **Voice:** natural conversation through Gemini Live; interrupt it any time.
- **Your computer:** open and switch apps, type, click, scroll, shortcuts; multi-step
  screen tasks ("open ChatGPT and ask…") run in the background.
- **Messages and mail:** WhatsApp (asks which contact if several match), email drafts.
- **Calendar and contacts:** Mac Calendar, or a ready-filled Google Calendar page.
- **Memory:** remembers what you ask it to, editable in the app.
- **Other AIs:** can ask ChatGPT, Claude or Gemini with your own keys.

## Safety

- The AI can **never approve its own actions**. Sending, deleting, quitting apps and
  similar steps need your click, or your own voice saying yes.
- "Always allow" is per app and can be removed in Settings → Permissions.
- No passwords are ever typed or stored by JARVIS. Google uses its official sign-in only.
- Read more: [docs/SECURITY.md](docs/SECURITY.md). Found a problem? See [SECURITY.md](SECURITY.md).

## Run from source (developers)

Requirements: [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 for you).

For the prepared source archive and VS Code development workflow, start with
[START_HERE_VSCODE.md](START_HERE_VSCODE.md). It covers F5 launch, a local development
profile, checkpoints and the final source handoff to the client.

```bash
git clone https://github.com/h4harshill/jarvis-assistant.git && cd jarvis-assistant
uv sync
uv run shilex
```

Checks (all must pass before a pull request):

```bash
uv run ruff format . && uv run ruff check . && uv run mypy \
  && QT_QPA_PLATFORM=offscreen uv run pytest -q && uv run python scripts/check_module_size.py
```

The code's internal name is `shilex`. Start with [CONTRIBUTING.md](CONTRIBUTING.md),
[Architecture](docs/ARCHITECTURE.md), [Adding tools](docs/ADDING_TOOLS.md) and
[Adding integrations](docs/ADDING_INTEGRATIONS.md).

## Licence

GNU General Public License v3.0 only (`GPL-3.0-only`) — see [LICENSE](LICENSE) and
[NOTICE](NOTICE). You may use, change and share JARVIS, but if you share a changed version
you must publish its source under the same licence. Third-party parts keep their own
licences: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

This repository holds the **Mac and Windows** app. The Android app is published separately.
