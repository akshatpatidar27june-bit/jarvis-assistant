"""Add a signed release to the update feed (site/version.json). Run on the publisher's Mac.

    uv run python scripts/make_update_manifest.py --channel stable \\
        --notes "Faster replies; Windows fixes" \\
        --mac dist/JARVIS-0.1.1-Mac.zip --windows ~/Downloads/JARVIS-Setup-0.1.1.exe

The version comes from src/shilex/version.py. Each file's size and SHA-256 go into the
channel's entry together with its GitHub release download address, and the entry is
signed with the update-signing key (Keychain, or UPDATE_SIGNING_KEY in CI). The script
then verifies the result with the public key that installed apps have.

Publish in this order: (1) upload the files to the GitHub release v<version>, (2) only
then publish site/version.json; apps start downloading as soon as they see it.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from update_signing_key import load_private_key  # noqa: E402

from shilex.branding import UPDATE_PUBLIC_KEY, WEBSITE_URL  # noqa: E402
from shilex.updates.manifest import Version, newer, parse_entry, sign_entry  # noqa: E402
from shilex.version import APP_VERSION  # noqa: E402

FEED = ROOT / "site" / "version.json"
RELEASES = "https://github.com/h4harshill/jarvis/releases/download"


def asset(path: Path, platform: str, arch: str, kind: str, tag: str) -> dict[str, object]:
    if not path.is_file():
        raise SystemExit(f"{path} not found")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return {
        "platform": platform, "arch": arch, "kind": kind,
        "url": f"{RELEASES}/{tag}/{path.name}", "sha256": digest, "size": path.stat().st_size,
    }  # fmt: skip


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--channel", choices=["stable", "beta"], required=True)
    parser.add_argument("--notes", default="")
    parser.add_argument("--mac", type=Path, help="JARVIS-<v>-Mac.zip (Apple silicon)")
    parser.add_argument("--windows", type=Path, help="JARVIS-Setup-<v>.exe")
    args = parser.parse_args()

    version = Version.parse(APP_VERSION)
    if version is None:
        raise SystemExit(f"APP_VERSION {APP_VERSION!r} isn't a semantic version")
    if version.prerelease and args.channel == "stable":
        raise SystemExit("A pre-release version can't go to the stable channel.")
    tag = f"v{APP_VERSION}"
    assets = []
    if args.mac:
        if APP_VERSION not in args.mac.name:
            raise SystemExit(f"{args.mac.name} isn't version {APP_VERSION}")
        assets.append(asset(args.mac.expanduser(), "macos", "arm64", "app-zip", tag))
    if args.windows:
        if APP_VERSION not in args.windows.name:
            raise SystemExit(f"{args.windows.name} isn't version {APP_VERSION}")
        assets.append(asset(args.windows.expanduser(), "windows", "x86_64", "inno-setup", tag))
    if not assets:
        raise SystemExit("Give --mac and/or --windows.")

    entry = {
        "version": APP_VERSION,
        "channel": args.channel,
        "published": dt.date.today().isoformat(),
        "notes": args.notes,
        "download": WEBSITE_URL,  # older apps (notify-only) open the website from here
        "assets": assets,
    }
    signed = sign_entry(entry, load_private_key())
    check = parse_entry(signed, args.channel, UPDATE_PUBLIC_KEY)
    if check is None or not check.signed or len(check.assets) != len(assets):
        raise SystemExit("Signature check failed: is the key the one in branding.py?")

    feed = json.loads(FEED.read_text()) if FEED.exists() else {}
    feed[args.channel] = signed
    beta = feed.get("beta") if isinstance(feed.get("beta"), dict) else {}
    if args.channel == "stable" and newer(APP_VERSION, str(beta.get("version", "0.0.0"))):
        # Older apps on the beta channel read only the beta slot; newer apps also read
        # the stable slot (and ignore a stable-signed entry sitting in the beta slot).
        feed["beta"] = signed
    FEED.write_text(json.dumps(feed, indent=2, ensure_ascii=False) + "\n")
    print(f"Signed {args.channel} {APP_VERSION} with {len(assets)} file(s) into {FEED}.")
    print("Next: upload the files to the GitHub release", tag, "then publish site/version.json.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
