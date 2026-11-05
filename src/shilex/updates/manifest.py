"""Signed release entries in the update feed (``version.json`` on the website).

Each channel entry lists a version, notes, a download page and, for automatic
updates, one asset per platform with its size and SHA-256. The whole entry is
signed with the publisher's Ed25519 key (the same scheme Sparkle uses); the app
holds only the public key. An entry that isn't signed by that key is never
installed: at most it is shown with its download page, as before.

Older app versions read only ``version`` / ``download`` / ``notes`` and ignore
the extra fields, so one feed serves both.
"""

from __future__ import annotations

import base64
import json
import re
import sys
from dataclasses import dataclass
from typing import Any

from shilex.branding import UPDATE_LINK_PREFIXES

_SEMVER = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?$")
MAX_ASSET_BYTES = 600_000_000  # a release far bigger than ours is refused outright


@dataclass(frozen=True)
class Version:
    """Semantic version; a pre-release (1.1.0-beta.1) sorts before its release (1.1.0)."""

    major: int
    minor: int
    patch: int
    pre: tuple[tuple[int, int | str], ...] = ()  # () = final release, sorts last

    @classmethod
    def parse(cls, text: str) -> Version | None:
        match = _SEMVER.match(text.strip())
        if not match:
            return None
        major, minor, patch, pre = match.groups()
        parts: list[tuple[int, int | str]] = []
        for part in (pre or "").split(".") if pre else []:
            parts.append((0, int(part)) if part.isdigit() else (1, part))
        return cls(int(major), int(minor), int(patch), tuple(parts))

    @property
    def prerelease(self) -> bool:
        return bool(self.pre)

    def sort_key(self) -> tuple[Any, ...]:
        # Final releases (no pre) sort after any pre-release of the same version.
        return (self.major, self.minor, self.patch, not self.pre, self.pre)


def newer(candidate: str, current: str) -> bool:
    a, b = Version.parse(candidate), Version.parse(current)
    return a is not None and b is not None and a.sort_key() > b.sort_key()


def version_key(version: str) -> tuple[Any, ...]:
    parsed = Version.parse(version)
    return parsed.sort_key() if parsed else (0,)


@dataclass(frozen=True)
class Asset:
    platform: str  # "macos" | "windows"
    arch: str  # "arm64" | "x86_64" | "universal"
    kind: str  # "app-zip" (macOS .app in a zip) | "inno-setup" (Windows installer)
    url: str
    sha256: str
    size: int


@dataclass(frozen=True)
class Release:
    version: str
    channel: str
    notes: str
    published: str
    download_page: str
    assets: tuple[Asset, ...]
    signed: bool  # True only when the publisher's signature checked out


def canonical_bytes(entry: dict[str, Any]) -> bytes:
    """The exact bytes that are signed: the entry minus its signature, keys sorted."""
    unsigned = {k: v for k, v in entry.items() if k != "signature"}
    return json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def signature_ok(entry: dict[str, Any], public_key_b64: str) -> bool:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    signature = entry.get("signature")
    if not public_key_b64 or not isinstance(signature, str):
        return False
    try:
        key = Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key_b64))
        key.verify(base64.b64decode(signature), canonical_bytes(entry))
    except (InvalidSignature, ValueError, TypeError):
        return False
    return True


def sign_entry(entry: dict[str, Any], private_key_raw: bytes) -> dict[str, Any]:
    """Release tooling only: add the publisher's signature to an entry."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    key = Ed25519PrivateKey.from_private_bytes(private_key_raw)
    unsigned = {k: v for k, v in entry.items() if k != "signature"}
    return unsigned | {"signature": base64.b64encode(key.sign(canonical_bytes(unsigned))).decode()}


def _publisher_link(url: object) -> bool:
    return isinstance(url, str) and url.startswith(UPDATE_LINK_PREFIXES)


def _asset(raw: object) -> Asset | None:
    if not isinstance(raw, dict):
        return None
    sha = str(raw.get("sha256", "")).lower()
    size = raw.get("size")
    if (
        not _publisher_link(raw.get("url"))
        or not re.fullmatch(r"[0-9a-f]{64}", sha)
        or not isinstance(size, int)
        or not 0 < size <= MAX_ASSET_BYTES
    ):
        return None
    return Asset(
        str(raw.get("platform", "")), str(raw.get("arch", "")), str(raw.get("kind", "")),
        str(raw["url"]), sha, size,
    )  # fmt: skip


def parse_entry(entry: object, channel: str, public_key_b64: str) -> Release | None:
    """A release from one channel entry, or None if it's malformed or unsafe."""
    if not isinstance(entry, dict) or Version.parse(str(entry.get("version", ""))) is None:
        return None
    page = entry.get("download", "")
    if not _publisher_link(page):
        return None  # only links on the publisher's own sites are offered
    signed = signature_ok(entry, public_key_b64)
    if signed and entry.get("channel", channel) != channel:
        return None  # a signed beta entry copied into the stable slot isn't stable
    raw_assets = entry.get("assets") if signed else None  # unsigned assets are never used
    assets = tuple(a for a in map(_asset, raw_assets or []) if a is not None)
    return Release(
        version=str(entry["version"]).lstrip("v"),
        channel=channel,
        notes=str(entry.get("notes", ""))[:600],
        published=str(entry.get("published", "")),
        download_page=str(page),
        assets=assets,
        signed=signed,
    )


def this_platform() -> tuple[str, str]:
    import platform

    machine = platform.machine().lower()
    arch = "arm64" if machine in ("arm64", "aarch64") else "x86_64"
    if sys.platform == "darwin":
        return "macos", arch
    if sys.platform == "win32":
        return "windows", arch
    return sys.platform, arch


def pick_asset(release: Release, platform: str, arch: str) -> Asset | None:
    """The asset for this computer: exact architecture first, then a universal build."""
    kinds = {"macos": "app-zip", "windows": "inno-setup"}
    matches = [
        a for a in release.assets if a.platform == platform and a.kind == kinds.get(platform)
    ]
    for wanted in (arch, "universal"):
        for asset in matches:
            if asset.arch == wanted:
                return asset
    return None
