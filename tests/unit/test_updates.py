"""Automatic updates: signed feed, verified download, install hand-over, recovery.

Uses a throwaway Ed25519 key, never the publisher's.
"""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

from shilex.core.events import EventBus
from shilex.updates.download import DownloadError, download
from shilex.updates.install import Installation, InstallError, windows_command
from shilex.updates.manifest import (
    Asset,
    Version,
    newer,
    parse_entry,
    pick_asset,
    sign_entry,
)
from shilex.updates.service import UpdatePhase
from shilex.updates.updater import UpdateManager

FEED = "https://h4harshill.github.io/jarvis/version.json"
BASE = "https://github.com/h4harshill/jarvis/releases/download"
PAYLOAD = b"JARVIS 0.2.0 installer bytes " * 2000

_KEY = Ed25519PrivateKey.generate()
PRIVATE = _KEY.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
PUBLIC = base64.b64encode(_KEY.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()


def entry(version="0.2.0", channel="stable", payload=PAYLOAD, sign=True, **extra):
    raw = {
        "version": version,
        "channel": channel,
        "download": "https://h4harshill.github.io/jarvis/",
        "notes": "Faster",
        "assets": [
            {
                "platform": "windows", "arch": "x86_64", "kind": "inno-setup",
                "url": f"{BASE}/v{version}/JARVIS-Setup-{version}.exe",
                "sha256": hashlib.sha256(payload).hexdigest(), "size": len(payload),
            },
            {
                "platform": "macos", "arch": "arm64", "kind": "app-zip",
                "url": f"{BASE}/v{version}/JARVIS-{version}-Mac.zip",
                "sha256": hashlib.sha256(payload).hexdigest(), "size": len(payload),
            },
        ],
    } | extra  # fmt: skip
    return sign_entry(raw, PRIVATE) if sign else raw


# -- versions and signatures --------------------------------------------------------------


def test_semantic_versions_order_releases_after_their_betas():
    assert newer("0.10.0", "0.9.9") and newer("1.0.0", "1.0.0-beta.2")
    assert newer("1.0.0-beta.10", "1.0.0-beta.2") and not newer("0.1.0", "0.1.0")
    assert not newer("garbage", "0.1.0") and Version.parse("v1.2.3") is not None


def test_only_entries_signed_by_the_publisher_can_install():
    good = parse_entry(entry(), "stable", PUBLIC)
    assert good is not None and good.signed and len(good.assets) == 2
    tampered = entry()
    tampered["assets"][0]["size"] += 1  # anything changed after signing
    bad = parse_entry(tampered, "stable", PUBLIC)
    assert bad is not None and not bad.signed and bad.assets == ()  # shown, never installed
    other_key = base64.b64encode(
        Ed25519PrivateKey.generate().public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    ).decode()
    assert parse_entry(entry(), "stable", other_key).assets == ()
    assert parse_entry(entry(sign=False), "stable", PUBLIC).assets == ()
    assert parse_entry(entry(channel="beta"), "stable", PUBLIC) is None  # beta in stable slot


def test_assets_must_be_on_the_publishers_sites_and_match_the_platform():
    foreign = entry(sign=False)
    foreign["assets"][0]["url"] = "https://evil.example/x.exe"
    release = parse_entry(sign_entry(foreign, PRIVATE), "stable", PUBLIC)
    assert release is not None and [a.platform for a in release.assets] == ["macos"]
    assert parse_entry(entry(download="https://evil.example/"), "stable", PUBLIC) is None
    full = parse_entry(entry(), "stable", PUBLIC)
    assert pick_asset(full, "windows", "x86_64").kind == "inno-setup"
    assert pick_asset(full, "macos", "arm64").kind == "app-zip"
    assert pick_asset(full, "macos", "x86_64") is None  # no Intel build: never the wrong one


# -- the manager ---------------------------------------------------------------------------


class Server:
    def __init__(self, feed=None, payload=PAYLOAD, fail=False, cut_after=None, ignore_range=False):
        self.feed, self.payload, self.fail = feed, payload, fail
        self.cut_after, self.ignore_range = cut_after, ignore_range
        self.downloads = 0

    def handler(self, request: httpx.Request) -> httpx.Response:
        if self.fail:
            raise httpx.ConnectError("offline")
        if str(request.url) == FEED:
            return httpx.Response(200, json=self.feed or {})
        self.downloads += 1
        body, status = self.payload, 200
        start = request.headers.get("range", "").removeprefix("bytes=").rstrip("-")
        if start and not self.ignore_range:
            body, status = self.payload[int(start) :], 206
        if self.cut_after is not None:
            body, self.cut_after = body[: self.cut_after], None

            async def broken():
                yield body
                raise httpx.ReadError("connection dropped")

            return httpx.Response(status, content=broken())
        return httpx.Response(status, content=body)


def manager(tmp_path, server, installed=True, platform=("windows", "x86_64"), channel="stable"):
    launched: list[tuple[Path, str]] = []
    installation = Installation("windows", tmp_path / "app", True) if installed else None
    bus, seen = EventBus(), []
    bus.subscribe(lambda e: seen.append(e.payload.phase), types={"update.status"})
    m = UpdateManager(
        bus, lambda: channel, lambda: True, tmp_path / "updates", tmp_path,
        http=httpx.AsyncClient(transport=httpx.MockTransport(server.handler)),
        feed_url=FEED, public_key=PUBLIC, installation=lambda: installation,
        platform=platform, launch=lambda inst, art, ver, logs: launched.append((art, ver)),
        current_version="0.1.0",
    )  # fmt: skip
    return m, launched, seen


async def test_signed_update_downloads_verifies_and_waits_for_the_user(tmp_path):
    server = Server({"stable": entry()})
    m, launched, seen = manager(tmp_path, server)
    info = await m.check()
    assert info is not None and info.automatic and m.status().phase is UpdatePhase.READY_TO_RESTART
    assert "downloading" in seen and launched == []  # nothing installs without a click
    artifact = tmp_path / "updates" / "v0.2.0" / "JARVIS-Setup-0.2.0.exe"
    assert artifact.read_bytes() == PAYLOAD
    await m.check()  # repeated checks while ready don't download again
    assert server.downloads == 1
    assert m.install_now() == "" and launched == [(artifact, "0.2.0")]
    assert json.loads((tmp_path / "updates" / "state.json").read_text())["installing"] == "0.2.0"


async def test_no_update_offline_and_older_versions(tmp_path):
    m, _, _ = manager(tmp_path, Server({"stable": entry(version="0.1.0")}))
    assert await m.check() is None and m.status().detail == "You're up to date."
    m, _, _ = manager(tmp_path, Server({"stable": entry(version="0.0.9")}))
    assert await m.check() is None  # never an older version
    m, _, _ = manager(tmp_path, Server(fail=True))
    assert await m.check() is None and m.status().phase is UpdatePhase.FAILED


async def test_stable_users_never_get_betas_and_beta_users_get_the_newest(tmp_path):
    feed = {"stable": entry("0.2.0"), "beta": entry("0.3.0-beta.1", channel="beta")}
    stable, _, _ = manager(tmp_path / "a", Server(feed))
    assert (await stable.check()).version == "0.2.0"
    beta, _, _ = manager(tmp_path / "b", Server(feed), channel="beta")
    assert (await beta.check()).version == "0.3.0-beta.1"
    sneaky = {"stable": entry("0.3.0-beta.1")}  # a pre-release number in the stable slot
    stable2, _, _ = manager(tmp_path / "c", Server(sneaky))
    assert await stable2.check() is None


async def test_unsigned_or_from_source_is_offered_as_a_download_page_only(tmp_path):
    m, launched, _ = manager(tmp_path, Server({"stable": entry(sign=False)}))
    info = await m.check()
    assert info is not None and not info.automatic and m.status().phase is UpdatePhase.AVAILABLE
    source, _, _ = manager(tmp_path / "src", Server({"stable": entry()}), installed=False)
    assert not (await source.check()).automatic
    assert m.install_now() == "No update is ready to install." and launched == []


async def test_interrupted_download_resumes_and_corruption_is_rejected(tmp_path):
    server = Server({"stable": entry()}, cut_after=10_000)
    m, _, _ = manager(tmp_path, server)
    await m.check()
    assert m.status().phase is UpdatePhase.FAILED and "resume" in m.status().detail
    part = tmp_path / "updates" / "v0.2.0" / "JARVIS-Setup-0.2.0.exe.part"
    assert part.stat().st_size == 10_000  # kept for resuming
    await m.check()
    assert m.status().phase is UpdatePhase.READY_TO_RESTART and server.downloads == 2

    evil = Server({"stable": entry()}, payload=b"X" * len(PAYLOAD))  # same size, other bytes
    bad, launched, _ = manager(tmp_path / "evil", evil)
    await bad.check()
    assert bad.status().phase is UpdatePhase.FAILED and "safety check" in bad.status().detail
    assert not list((tmp_path / "evil" / "updates" / "v0.2.0").iterdir())  # nothing left
    assert bad.install_now() and launched == []


async def test_server_ignoring_resume_and_oversized_files(tmp_path):
    asset = Asset("windows", "x86_64", "inno-setup", f"{BASE}/v1/a.exe",
                  hashlib.sha256(PAYLOAD).hexdigest(), len(PAYLOAD))  # fmt: skip
    (tmp_path / "a.exe.part").write_bytes(PAYLOAD[:500])
    server = Server(ignore_range=True)
    http = httpx.AsyncClient(transport=httpx.MockTransport(server.handler))
    assert (await download(asset, tmp_path, http)).read_bytes() == PAYLOAD
    big = Server(payload=PAYLOAD + b"extra")
    http = httpx.AsyncClient(transport=httpx.MockTransport(big.handler))
    with pytest.raises(DownloadError):
        await download(asset, tmp_path / "big", http)
    plain = Asset("windows", "x86_64", "inno-setup", "http://h4harshill.github.io/a.exe",
                  asset.sha256, asset.size)  # fmt: skip
    with pytest.raises(DownloadError):
        await download(plain, tmp_path / "http", http)


async def test_busy_jarvis_and_failed_installer_starts_are_handled(tmp_path):
    m, launched, _ = manager(tmp_path, Server({"stable": entry()}))
    await m.check()
    m.set_busy_check(lambda: "an approval is waiting")
    assert "approval is waiting" in m.install_now() and launched == []
    m.set_busy_check(lambda: "")

    def boom(*_args):
        raise InstallError("codesign", user_message="The update isn't signed like this JARVIS.")

    m._launch = boom
    assert "isn't signed" in m.install_now()
    assert m.status().phase is UpdatePhase.FAILED
    state = json.loads((tmp_path / "updates" / "state.json").read_text())
    assert "installing" not in state  # no false "update failed" report on next launch


def test_startup_report_says_whether_the_update_worked(tmp_path):
    folder = tmp_path / "updates"
    (folder / "v0.2.0").mkdir(parents=True)
    (folder / "v0.3.0").mkdir()
    (folder / "state.json").write_text(json.dumps({"installing": "0.2.0"}))
    ok, _, _ = manager(tmp_path, Server())
    ok._version = "0.2.0"
    assert ok.startup_report() == "JARVIS was updated to version 0.2.0."
    assert not (folder / "v0.2.0").exists() and (folder / "v0.3.0").exists()  # tidy
    assert ok.startup_report() == ""  # reported once
    (folder / "state.json").write_text(json.dumps({"installing": "0.3.0"}))
    assert "didn't finish" in ok.startup_report()


def test_windows_installer_runs_silently_and_reopens_jarvis(tmp_path):
    cmd = windows_command(tmp_path / "JARVIS-Setup-0.2.0.exe", tmp_path / "u.log")
    assert {"/VERYSILENT", "/SUPPRESSMSGBOXES", "/CLOSEAPPLICATIONS", "/RELAUNCH=1"} <= set(cmd)
