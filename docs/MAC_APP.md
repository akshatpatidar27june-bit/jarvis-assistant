# The Mac app

Development runs from source (`uv run shilex`). The Mac app is built from the
same code:

```bash
uv run python scripts/build_mac_app.py            # dist/JARVIS.app
uv run python scripts/build_mac_app.py --install  # ...and move it to ~/Applications
```

PyInstaller recipe: `packaging/macos/shilex.spec` (Apple Silicon, ~450 MB).
Before building, `scripts/pack_qml.py` packs every QML file into a compiled Qt
resource (`shilex/ui/_qml_rc.py`, generated for the build and deleted after),
so the app ships no readable .qml files. Python ships as bytecode, which can be
decompiled; the first-launch license (`LicenseDialog.qml`) forbids copying and
reverse-engineering, and strong tamper protection needs a Developer ID +
notarization. A Nuitka (native code) build was tried on 2026-10-13 and dropped:
it crashed at start-up inside Nuitka's compiled code. The WhatsApp Web fallback
(Playwright) is not included; the WhatsApp desktop app is used.

macOS ties Accessibility (and other) permissions to the app's code signature.
After installing a new build, an old "JARVIS" entry in Privacy & Security may
look on but not apply: remove it with − and allow the new app.

## Signing (one-time setup, required)

macOS remembers Microphone, Screen Recording, Accessibility and Contacts
permissions by the app's signature. Every build must be signed with the same
certificate, otherwise permissions must be granted again after each update.

Create a free personal certificate once:

1. Open **Keychain Access** → menu **Keychain Access → Certificate Assistant →
   Create a Certificate…**
2. Name: `Shilex Dev` · Identity Type: **Self-Signed Root** · Certificate Type:
   **Code Signing** → **Create**.

The build script finds it automatically (or set `SHILEX_SIGN_IDENTITY`).
Without it the app is signed ad hoc and the build prints a warning.

## First launch

- macOS asks once per saved item: “JARVIS wants to use … in your keychain” →
  **Always Allow** (Gemini key, Google sign-in). If you click Deny, JARVIS
  still opens and tells you how to fix it.
- Grant Microphone, Screen Recording and Accessibility to **JARVIS** (System
  Settings → Privacy & Security). The Terminal entries can be removed later.

## Sharing with others (later)

Other Macs block self-signed apps. Distribution needs an Apple Developer ID
($99/year), the hardened runtime with entitlements, and notarization. The Mac
App Store is not an option: its sandbox forbids controlling other apps.

## Google sign-in for users

Put the publisher's Google OAuth client (type "Desktop app", downloaded JSON)
at `src/shilex/resources/google_client.json` before building. The file is
git-ignored and bundled into the app, so users just click "Sign in with
Google". Without it, users are asked for their own client. While the Google
app is in Testing, add each user's Gmail under Google Auth Platform →
Audience → Test users (max 100).
