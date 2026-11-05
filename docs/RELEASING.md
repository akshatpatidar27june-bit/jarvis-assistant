# Releasing a new JARVIS version

Installed apps update themselves from **signed entries** in the update feed
(`site/version.json`, served at `https://h4harshill.github.io/jarvis/version.json`).
The files themselves live on **GitHub Releases** of the public `h4harshill/jarvis` repo.
No server of ours is involved.

## How an update reaches users

1. JARVIS reads the feed when it starts (after a minute) and every 6 hours
   (Settings → Updates → Check automatically), or on "Check now".
2. If the channel entry is **newer** and **signed with our Ed25519 key** (the public half
   is `UPDATE_PUBLIC_KEY` in `src/shilex/branding.py`), JARVIS downloads the file for this
   computer in the background: resumable, exact size, SHA-256 from the signed entry.
3. The user sees **"JARVIS Update Available"**: Restart & Update / Later. Nothing installs
   without that click, and not while JARVIS is busy (conversation, approval, task,
   Live Screen).
4. Windows: our Inno Setup installer runs silently for this user (no admin), upgrades in
   place and reopens JARVIS. macOS: the new app must be JARVIS, the exact version, and
   signed by the same certificate as the installed app; it replaces the old one (backup
   restored on failure) and reopens.
5. On the next start JARVIS says whether the update worked.

Unsigned or tampered entries are never installed; at most they're shown with the website
link, which is also how older (0.1.0) apps see updates.

## One-time setup (done)

- Update-signing key created on the publisher's Mac (`scripts/update_signing_key.py
  create`); private key in the macOS Keychain, public key in `branding.py`.
- **Back it up:** `uv run python scripts/update_signing_key.py export ~/Desktop/key.txt`,
  store the text in a password manager, delete the file. Losing it means installed apps
  can't auto-update any more (they'd need a manual reinstall with a new key).

## Steps for each release

1. **Version:** set `APP_VERSION` in `src/shilex/version.py` (semantic versioning:
   `0.1.1` bug fixes, `0.2.0` features; betas like `0.2.0-beta.1`). Commit and push.
2. **Windows build:** GitHub → `shilex` → Actions → **windows-release** → Run workflow.
   It builds, installs, simulates an update, uninstalls (all must pass). Download the
   artifacts **JARVIS-Windows** (zip for people) and **JARVIS-Setup-exe** (for the
   updater); unzip each once.
3. **Mac build** (in a Terminal tab, so codesign can use the "Shilex Dev" certificate):
   ```bash
   uv run python scripts/build_mac_app.py && uv run python scripts/make_dmg.py --zip
   ```
   Always sign with the **same** certificate: the updater refuses an app signed by
   another one (that's what keeps users' macOS permissions, too).
4. **Signed feed entry:**
   ```bash
   uv run python scripts/make_update_manifest.py --channel stable --notes "What's new" \
     --mac dist/JARVIS-<v>-Mac.zip --windows <path>/JARVIS-Setup-<v>.exe
   ```
   This writes the signed entry into `site/version.json` and checks it with the public key.
5. **GitHub release** `v<v>` on `h4harshill/jarvis` (mark beta versions as pre-release),
   attach: `JARVIS-<v>-Mac.zip`, `JARVIS-<v>-Windows.zip`, `JARVIS-Setup-<v>.exe`.
   The file names must match the feed entry exactly.
6. **Only then** publish `site/version.json` (and the website's download links) to the
   `jarvis` repo. Apps start downloading within 6 hours, or at their next start.

Order matters: publishing the feed before the files are uploaded makes downloads fail
(apps retry later; nothing breaks).

## Android

Android installs an update only if it is signed with the **same key** as the installed app,
so that key is the phone app's identity.

- **Key (done once, 2026-11-05):** `uv run python scripts/android_release.py create` made
  `~/Library/Android/shilex-release.jks` (outside the repo; `*.jks` is git-ignored), with a
  random password stored only in the macOS Keychain (service `app.shilex.android.release`).
  **Back up both** (the file and the password from Keychain Access) in a password manager.
  Lose them and every user must uninstall and reinstall; leak them and someone could ship a
  fake JARVIS update.
- **Build:** set `versionCode` (+1 every release) and `versionName` in
  `android/app/build.gradle.kts`, then `uv run python scripts/android_release.py build`.
  It signs, checks the signature with `apksigner` and writes `dist/JARVIS-<v>-Android.apk`
  with its SHA-256. `fingerprint` prints the key's SHA-256 for the install guide.
- Release builds shrink the code; `android/app/proguard-rules.pro` keeps what Vosk (JNA),
  ONNX Runtime and the echo canceller look up by name. The non-commercial wake-word test
  model is debug-only and isn't in the release APK.
- A debug build and a release build have different keys: switching a phone between them
  means uninstalling first (its settings, key and permissions are lost).
- First signed build (0.1.0) checked on the M31 on 2026-11-05: starts, orb, Gemini, tools and
  the echo canceller all work after shrinking.
- Not yet: the in-app update check (a feed entry plus Android's own signature check).

## Channels

- `stable`: everyone by default. A pre-release version can't be signed into it.
- `beta`: users who chose Beta in Settings get the newest of beta and stable.

## Not automated yet (needs credentials)

- Publishing to the public repo from CI needs a fine-grained GitHub token with
  "Contents: write" on `h4harshill/jarvis` as a secret, plus the signing key as
  `UPDATE_SIGNING_KEY`; the Mac build needs the signing certificate on a Mac runner.
  Until then steps 2–6 are run by hand (about 15 minutes).
- **Apple Developer ID + notarization** (paid membership): replaces the "Open Anyway"
  step for first installs. Switching certificates changes the app's designated
  requirement, so the first Developer-ID release must be installed once by hand
  (or the updater taught to accept both certificates for one release).
- **Windows code signing** (certificate): removes browser/SmartScreen warnings for
  downloads from the website. Updates installed by JARVIS itself are already verified
  by our signature.
