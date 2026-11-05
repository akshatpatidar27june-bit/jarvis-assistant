"""The Android release key and signed release builds. Run on the publisher's Mac.

    uv run python scripts/android_release.py create        # once: new release key
    uv run python scripts/android_release.py build         # signed APK in dist/
    uv run python scripts/android_release.py fingerprint   # the key's SHA-256 (install guide)

The keystore lives outside the repo (~/Library/Android/shilex-release.jks, or SHILEX_KEYSTORE)
and its random password only in the macOS Keychain (service app.shilex.android.release).
Android installs an update only when it is signed with the same key as the installed app, so:
lose the keystore or its password and users must uninstall and reinstall (losing their
settings); leak them and someone could ship a fake JARVIS update. Back both up somewhere
private (e.g. a password manager) and never commit them.
"""

from __future__ import annotations

import hashlib
import os
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

import keyring

SERVICE, ACCOUNT = "app.shilex.android.release", "keystore-password"
REPO = Path(__file__).resolve().parents[1]
ANDROID = REPO / "android"
SDK = Path.home() / "Library/Android"
KEYSTORE = Path(os.environ.get("SHILEX_KEYSTORE", SDK / "shilex-release.jks"))


def java_env() -> dict[str, str]:
    env = dict(os.environ)
    env.setdefault("JAVA_HOME", str(SDK / "jdk/Contents/Home"))
    env.setdefault("ANDROID_HOME", str(SDK / "sdk"))
    return env


def password() -> str:
    value = os.environ.get("SHILEX_KEYSTORE_PASSWORD") or keyring.get_password(SERVICE, ACCOUNT)
    if not value or not KEYSTORE.exists():
        raise SystemExit("No Android release key. Run: scripts/android_release.py create")
    return value


def tool(name: str) -> str:
    if name == "keytool":
        return str(Path(java_env()["JAVA_HOME"]) / "bin/keytool")
    found = sorted((Path(java_env()["ANDROID_HOME"]) / "build-tools").glob(f"*/{name}"))
    if not found:
        raise SystemExit(f"{name} not found in the Android SDK build-tools.")
    return str(found[-1])


def create() -> None:
    if KEYSTORE.exists() or keyring.get_password(SERVICE, ACCOUNT):
        raise SystemExit(
            "A release key already exists; refusing to replace it (installed apps trust it)."
        )
    secret = secrets.token_urlsafe(24)
    env = java_env() | {"SHILEX_KEYSTORE_PASSWORD": secret}
    KEYSTORE.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            tool("keytool"),
            "-genkeypair",
            "-keystore",
            str(KEYSTORE),
            "-storetype",
            "PKCS12",
            "-alias",
            "jarvis",
            "-keyalg",
            "RSA",
            "-keysize",
            "4096",
            "-validity",
            "10000",
            "-dname",
            "CN=JARVIS, O=JARVIS",
            "-storepass:env",
            "SHILEX_KEYSTORE_PASSWORD",
        ],
        env=env,
        check=True,
    )
    keyring.set_password(SERVICE, ACCOUNT, secret)
    print(f"Release key created: {KEYSTORE} (password in the Keychain, never printed).")
    print("Back up both now: the .jks file, and the password from Keychain Access")
    print(f'(search "{SERVICE}"), into a password manager.')


def version() -> str:
    text = (ANDROID / "app/build.gradle.kts").read_text(encoding="utf-8")
    match = re.search(r'versionName = "([^"]+)"', text)
    if not match:
        raise SystemExit("versionName not found in android/app/build.gradle.kts")
    return match.group(1)


def build() -> None:
    env = java_env() | {"SHILEX_KEYSTORE": str(KEYSTORE), "SHILEX_KEYSTORE_PASSWORD": password()}
    subprocess.run(["./gradlew", "-q", ":app:assembleRelease"], cwd=ANDROID, env=env, check=True)
    built = ANDROID / "app/build/outputs/apk/release/app-release.apk"
    subprocess.run([tool("apksigner"), "verify", str(built)], env=java_env(), check=True)
    out = REPO / "dist" / f"JARVIS-{version()}-Android.apk"
    out.parent.mkdir(exist_ok=True)
    shutil.copyfile(built, out)
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    print(f"{out.relative_to(REPO)}  {out.stat().st_size // 1_000_000} MB  sha256 {digest}")
    fingerprint()


def fingerprint() -> None:
    result = subprocess.run(
        [
            tool("keytool"),
            "-list",
            "-v",
            "-keystore",
            str(KEYSTORE),
            "-alias",
            "jarvis",
            "-storepass:env",
            "SHILEX_KEYSTORE_PASSWORD",
        ],
        env=java_env() | {"SHILEX_KEYSTORE_PASSWORD": password()},
        capture_output=True,
        text=True,
        check=True,
    )
    for line in result.stdout.splitlines():
        if "SHA256:" in line or "SHA1:" in line:
            print("Release key " + line.strip())


def main() -> int:
    commands = {"create": create, "build": build, "fingerprint": fingerprint}
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command not in commands:
        print(__doc__)
        return 1
    commands[command]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
