"""Download one update asset and prove it's the one the publisher signed.

* Written to ``<name>.part`` first; only a fully verified file gets its real name.
* An interrupted download resumes (HTTP Range) on the next try.
* Never more bytes than the signed size; the SHA-256 must match the signed entry,
  otherwise the file is deleted. HTTPS only.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from collections.abc import Callable
from pathlib import Path

import httpx

from shilex.core.errors import ShilexError
from shilex.updates.manifest import Asset

log = logging.getLogger(__name__)


class DownloadError(ShilexError):
    code = "update_download"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def verified_copy(asset: Asset, folder: Path) -> Path | None:
    """The already-downloaded, verified file for this asset, if there is one."""
    target = folder / Path(asset.url).name
    if target.exists() and target.stat().st_size == asset.size and _sha256(target) == asset.sha256:
        return target
    return None


def _prepare(asset: Asset, folder: Path) -> tuple[Path | None, Path, Path, int]:
    """(already verified file, target, .part file, bytes already downloaded)."""
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / Path(asset.url).name
    part = target.with_name(target.name + ".part")
    done = verified_copy(asset, folder)
    have = part.stat().st_size if part.exists() else 0
    if have >= asset.size:  # leftover from a bad attempt: start again
        part.unlink()
        have = 0
    return done, target, part, have


def _finish(asset: Asset, part: Path, target: Path, have: int) -> bool:
    """Rename a fully verified download into place; delete it otherwise."""
    if have != asset.size or _sha256(part) != asset.sha256:
        part.unlink(missing_ok=True)
        return False
    part.replace(target)
    return True


async def download(
    asset: Asset,
    folder: Path,
    http: httpx.AsyncClient,
    progress: Callable[[int, int], None] | None = None,
) -> Path:
    """Disk work (hashing a large file especially) runs off the event loop."""
    if not asset.url.startswith("https://"):
        raise DownloadError("not https", user_message="Update address isn't secure.")
    done, target, part, have = await asyncio.to_thread(_prepare, asset, folder)
    if done is not None:
        return done
    headers = {"Range": f"bytes={have}-"} if have else {}
    try:
        async with http.stream("GET", asset.url, headers=headers) as resp:
            mode = "ab"
            if resp.status_code == 200 and have:  # server ignored Range: start over
                have, mode = 0, "wb"
            elif resp.status_code not in (200, 206):
                raise DownloadError(f"http {resp.status_code}", user_message="Download failed.")
            fh = await asyncio.to_thread(part.open, mode)
            try:
                async for chunk in resp.aiter_bytes():  # as received: a drop loses nothing
                    have += len(chunk)
                    if have > asset.size:
                        raise DownloadError(
                            "too big", user_message="Update file is the wrong size."
                        )
                    await asyncio.to_thread(fh.write, chunk)
                    if progress is not None:
                        progress(have, asset.size)
            finally:
                await asyncio.to_thread(fh.close)
    except httpx.HTTPError as exc:
        # Keep the partial file: the next attempt resumes from here.
        raise DownloadError(
            type(exc).__name__, user_message="Download interrupted; it will resume later."
        ) from None
    except DownloadError:
        await asyncio.to_thread(part.unlink, True)
        raise
    if not await asyncio.to_thread(_finish, asset, part, target, have):
        log.warning("update download failed verification (size %s of %s)", have, asset.size)
        raise DownloadError("checksum", user_message="The update didn't pass its safety check.")
    log.info("update downloaded and verified: %s", target.name)
    return target
