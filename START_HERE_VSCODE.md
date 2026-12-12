# JARVIS — develop locally in VS Code

This source package contains the humanoid control-centre interface and the existing
assistant. Work on it on your Windows laptop, review each change, and give the
finished source to the client for native builds and release.

You do not need Vercel, a Windows installer, a Mac certificate or the client's
release credentials to launch this source version.

## 1. Open the complete project

Extract the ZIP into a permanent folder, for example Documents/JARVIS-DEV.
Open the extracted jarvis-assistant folder with VS Code: **File → Open Folder**.

The folder you open must directly contain pyproject.toml, uv.lock, src and this
guide. Open the whole folder, rather than copying individual files into new tabs.
The prepared UI work is already included; a fresh copy of the old GitHub main
branch will not contain it until those changes are published there.

Install the recommended **Python** and **Python Debugger** extensions from
Microsoft when VS Code offers them. The recommendations are in .vscode/extensions.json.

## 2. Install uv once

In a PowerShell terminal:

~~~powershell
winget install --id=astral-sh.uv -e
~~~

If uv is already installed, keep it. Close and reopen VS Code after installing it
so that the terminal and tasks receive the updated PATH.

For local Git checkpoints, install Git for Windows if it is not already present.
Git is not required for the initial application launch.

## 3. Create the project environment and launch

Choose **Terminal → New Terminal** in VS Code. In that PowerShell terminal,
with the project folder as the current directory, run these commands in order:

~~~powershell
uv python install 3.12
uv sync --frozen
$env:SHILEX_HOME = "$PWD\.shilex-dev"
uv run --frozen shilex
~~~

The project requires Python 3.12. uv installs its dependencies into .venv.
The application opens in its own desktop window. The first dependency download
needs an internet connection and can take a few minutes.

The SHILEX_HOME setting uses the application's existing development-profile
support. Its settings, database, cache and logs go under .shilex-dev in this
working folder; Git already ignores that folder.

This separates those data files from a normally installed JARVIS. It does not
isolate desktop actions or the operating system credential store: credentials
still use the existing JARVIS keychain service. Fully quit other JARVIS copies
before testing to avoid tray, microphone and shortcut confusion.

## 4. Enable F5 launch

After synchronization:

1. Press **Ctrl+Shift+P**.
2. Choose **Python: Select Interpreter**.
3. Select the interpreter ending in **.venv/Scripts/python.exe** in this project.
   If needed, choose Enter interpreter path and browse to it.
4. Open **Run and Debug** and choose **JARVIS: Desktop (development)**.
5. Press **F5**.

The included launch configuration starts the shilex module with the same local
development profile and synchronizes dependencies first. On later sessions you
can use F5, or **Terminal → Run Task → JARVIS: Run app**.

For an ordinary terminal launch in each new PowerShell terminal:

~~~powershell
$env:SHILEX_HOME = "$PWD\.shilex-dev"
uv run --frozen shilex
~~~

Using uv means you do not need to activate a virtual environment manually.
Use this development entry point throughout the work. The repository's main.py
bootstrap uses a different cached environment and can retain an older installed
copy after source-only changes.

## 5. First launch

The existing first-run terms and setup dialogs may appear. Read the terms and
use **Finish later** in setup if you want to inspect the interface first.

The interface can open without client credentials. Gemini voice and cloud AI
require a configured Gemini key. Use your own development key, entered through
the application's **Connections → Gemini** flow. Keys are kept in the operating
system credential store, not in the project.

The current source disables Google sign-in through its existing branding flag.
That does not prevent the basic UI launch. Account-dependent integrations need
their own configuration and later verification; source access does not supply
the client's connected accounts.

The application still reports version 0.1.0. That is its unchanged release version,
not a way to identify whether this UI source is the newest development checkpoint.

## 6. How we manage each change together

Use this project folder as the single working copy on your laptop.

| Step | Action |
|---|---|
| Agree on one change | Describe the page, behaviour or feature to improve. Include a screenshot when it helps. |
| Establish the current source | Keep the same starting package/checkpoint. If you edit locally, provide those changed files before asking for another patch. |
| Prepare the implementation | The assistant works on the matching source and supplies changed files or a patch, with instructions and the expected starting version. |
| Review locally | Apply the change, fully quit JARVIS, then restart it using F5 or the Run app task. |
| Check behaviour | Check the affected page/action and relevant existing functions. Send the actual result or error text. |
| Save a checkpoint | Commit the reviewed changes locally so we can return to a known working version. |

Opening VS Code on your laptop does not expose its files to this chat. We exchange
the changed files or patches here unless a shared repository/workspace is connected.
Keep local changes synchronized before a replacement is prepared.

The app does not have automatic QML/Python hot reload. Saving a source file is
followed by a full quit and restart. uv installs this project in editable mode,
so a normal source edit does not require rebuilding a Windows installer.

### Local Git checkpoints

A source ZIP has no Git history. If this is a fresh extraction, create a local
history after installing Git:

~~~powershell
git init -b main
git add .
git commit -m "Baseline: JARVIS control centre and VS Code setup"
git switch -c dev/local-jarvis
~~~

If Git asks for your identity, configure your own name/email for this repository,
then retry the commit. If you already have a Git clone, retain its history and
create a development branch instead of initializing another repository.

After each reviewed update:

~~~powershell
git status
git diff
git add .
git diff --cached --stat
git commit -m "Checkpoint: describe the completed change"
~~~

Review the listed files before committing. Local commits do not publish anything
to GitHub. Development data, virtual environments and build outputs are ignored.

For a supplied patch, use git apply --check against its actual path before git
apply. If the check reports conflicts, keep the working files and share that
output so we can reconcile the correct source versions.

## 7. What we verify

First establish that the existing app works on this laptop. Then validate each
improvement in a manageable group.

- Appearance and navigation across Mission Control, Memory, Contacts, Connections,
  Diagnostics and Settings.
- Layout at the laptop's normal window size and a smaller window.
- Text input, microphone/voice where configured, Stop and approval interactions.
- Settings and relevant saved data after restart.
- The specific existing actions/integrations affected by each later change.

Windows testing covers this Windows machine and shared UI. Mac-specific permissions,
automation and packaging need a Mac before the client publishes a Mac release.
A rendered sample preview is a design check, not proof that live services work.

For sample screenshots without AI credentials, use **Terminal → Run Task →
JARVIS: Render UI previews**. It writes PNGs and a report to ui-previews and uses
temporary sample data. It does not test real Gemini, contacts or mail accounts.

## 8. Troubleshooting

| Symptom | Next step |
|---|---|
| uv is not recognised | Reopen VS Code after installing uv; check uv --version in a new terminal. |
| pyproject.toml cannot be found | Open the extracted inner jarvis-assistant folder as the VS Code project. |
| F5 cannot import shilex or PySide6 | Run uv sync --frozen and reselect this project's .venv interpreter. |
| The old app appears | Quit existing JARVIS instances and launch the correct source folder. |
| Edited QML still looks old after a release build | Run uv run python scripts/pack_qml.py --clean, then restart. This removes generated packed QML. |
| Voice is unavailable but the interface opens | Check the selected microphone and Connections → Gemini configuration. |
| No window appears after using headless test settings | Normal launches should not use QT_QPA_PLATFORM=offscreen; keep that setting scoped to the preview task. |

For an error report, send the exact command, terminal error text, what you expected,
and a screenshot if relevant. Development logs are under .shilex-dev/logs. Remove
credentials or personal information before sharing logs.

## 9. Final client delivery

When the agreed work is complete:

1. Save the approved source as a final local commit.
2. Include a change summary, screenshots, test results and any known limitations.
3. Include the existing dependency lockfile and build/release instructions.
4. Have the client build and test Windows/Mac packages, choose the release version,
   and sign/publish through the channel their installed users already trust.

Create a source-only archive from the final committed files:

~~~powershell
git archive --format=zip --prefix=jarvis-assistant/ --output=../JARVIS_CLIENT_FINAL_SOURCE.zip HEAD
~~~

The archive includes committed source; uncommitted edits are not included. It does
not include the .venv or ignored development profile. Keep project licence and
notice files in the handoff. The client handles the installer/update publication.

## References

Project guidance: [Control centre](docs/CONTROL_CENTRE.md),
[Contributing](CONTRIBUTING.md), [Release process](docs/RELEASING.md).

Primary tool documentation:

- https://docs.astral.sh/uv/getting-started/installation/
- https://docs.astral.sh/uv/concepts/projects/sync/
- https://code.visualstudio.com/docs/python/environments
- https://code.visualstudio.com/docs/python/debugging
- https://code.visualstudio.com/docs/python/settings-reference
