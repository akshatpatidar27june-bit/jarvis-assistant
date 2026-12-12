"""Local audio checks for the latest video in the user's recordings folder."""

from __future__ import annotations

import asyncio
import math
import re
import stat
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import Event
from time import monotonic

import av
import numpy as np
from pydantic import BaseModel, Field

from shilex.core.errors import PlatformError
from shilex.safety.risk import RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec

FORMATS = {
    ".mkv": "matroska",
    ".mp4": "mov",
    ".mov": "mov",
    ".flv": "flv",
    ".ts": "mpegts",
}
RATE = 16_000
SAMPLE_SECONDS = 30
QUIET_DBFS = -50
READ_BUDGET_S = 15
MIC_LABEL = re.compile(r"(?<![a-z])mic(?:rophone)?(?![a-z])|माइक", re.IGNORECASE)


class CheckRecordingArgs(BaseModel):
    open_in_player: bool = Field(
        default=False,
        description="Open the checked file only if the user asked to play or open it.",
    )


class RecordingChangedError(Exception):
    """The file was replaced or changed while being inspected."""


@dataclass
class TrackMeasurement:
    number: int
    label: str
    samples: int = 0
    loudest_rms: float = 0

    def report(self) -> TrackReport:
        dbfs = round(20 * math.log10(self.loudest_rms), 1) if self.loudest_rms else None
        return TrackReport(
            self.number, self.label, round(self.samples / RATE, 2), dbfs,
            self.samples > 0 and dbfs is not None and dbfs >= QUIET_DBFS,
        )  # fmt: skip


@dataclass(frozen=True)
class TrackReport:
    number: int
    label: str
    seconds_checked: float
    loudest_rms_dbfs: float | None
    signal_detected: bool

    @property
    def named_mic(self) -> bool:
        return MIC_LABEL.search(self.label) is not None


def latest_video(folder: Path) -> Path | None:
    candidates = []
    for path in folder.iterdir():
        if path.suffix.lower() not in FORMATS:
            continue
        try:
            info = path.stat(follow_symlinks=False)
        except FileNotFoundError:
            continue
        if stat.S_ISREG(info.st_mode):
            candidates.append((info.st_mtime_ns, path.name, path))
    return max(candidates)[2] if candidates else None


def _stamp(path: Path) -> tuple[int, int, int, int]:
    info = path.stat(follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode):
        raise RecordingChangedError
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def measure_audio(path: Path, stop: Event) -> tuple[list[TrackReport], bool]:
    deadline = monotonic() + READ_BUDGET_S
    sample_limit = SAMPLE_SECONDS * RATE
    with (
        path.open("rb") as source,
        av.open(
            source,
            mode="r",
            format=FORMATS[path.suffix.lower()],
            options={"protocol_whitelist": "file"},
        ) as media,
    ):
        if not media.streams.video:
            raise ValueError("Recording has no video stream")
        audio = list(media.streams.audio)
        if not audio:
            return [], False
        tracks = {
            stream.index: TrackMeasurement(number, stream.metadata.get("title", ""))
            for number, stream in enumerate(audio, 1)
        }
        resamplers = {stream.index: av.AudioResampler(format="fltp", rate=RATE) for stream in audio}
        limited = False
        for packet in media.demux(*audio):
            if stop.is_set() or monotonic() >= deadline:
                limited = True
                break
            stream = packet.stream
            if not isinstance(stream, av.audio.stream.AudioStream):
                continue
            track = tracks[stream.index]
            if track.samples >= sample_limit:
                limited = True
                if all(item.samples >= sample_limit for item in tracks.values()):
                    break
                continue
            for frame in stream.decode(packet):
                for pcm in resamplers[stream.index].resample(frame):
                    samples = pcm.to_ndarray()[:, : sample_limit - track.samples]
                    if not samples.size:
                        continue
                    clipped = np.clip(np.nan_to_num(samples), -1, 1)
                    rms = float(np.sqrt(np.max(np.mean(clipped**2, axis=1))))
                    track.loudest_rms = max(track.loudest_rms, rms)
                    track.samples += samples.shape[1]
        return [track.report() for track in tracks.values()], limited


def _summary(filename: str, tracks: list[TrackReport], limited: bool) -> str:
    if not tracks:
        return f"{filename} has no audio tracks."
    found = sum(track.signal_detected for track in tracks)
    checked = sum(track.seconds_checked > 0 for track in tracks)
    if not checked:
        return (
            f"{filename} has {len(tracks)} audio track(s), but no audio samples could be checked."
        )
    label = "Sampled" if limited else "Checked"
    summary = f"{filename} · {label} {checked}/{len(tracks)} audio tracks. Signal on {found}."
    mic_tracks = [track for track in tracks if track.named_mic and track.seconds_checked > 0]
    if not mic_tracks:
        return summary + " No measured track was labeled as a mic."
    mic_signal = any(track.signal_detected for track in mic_tracks)
    return summary + (
        " A mic-labeled track has signal." if mic_signal else " Mic-labeled tracks are quiet."
    )


def _verify(path: Path, stop: Event) -> tuple[list[TrackReport], bool, tuple[int, int, int, int]]:
    before = _stamp(path)
    tracks, limited = measure_audio(path, stop)
    if before != _stamp(path):
        raise RecordingChangedError
    return tracks, limited, before


def recording_tool(folder: Callable[[], str]) -> ToolSpec:
    async def check(args: CheckRecordingArgs, ctx: ToolContext) -> ToolResult:
        configured = folder()
        if not configured:
            return ToolResult.failure(
                "needs_clarification", "Choose your OBS recording folder in the Desktop Companion."
            )
        try:
            with ctx.reporter.step("Find the latest recording"):
                path = await asyncio.to_thread(latest_video, Path(configured))
                if path is None:
                    return ToolResult.failure("not_found", "No supported videos in that folder.")
                ctx.reporter.note(path.name)
        except OSError:
            return ToolResult.failure(
                "not_found",
                "The recording folder is unavailable. Choose it again in the companion.",
            )
        stop = Event()
        try:
            with ctx.reporter.step("Measure recorded audio"):
                tracks, limited, stamp = await asyncio.to_thread(_verify, path, stop)
                message = _summary(path.name, tracks, limited)
                ctx.reporter.note(message)
        except (RecordingChangedError, FileNotFoundError):
            return ToolResult.failure(
                "recording_changed",
                "The recording changed. Stop recording in OBS, then check again.",
            )
        except (av.FFmpegError, OSError, ValueError):
            return ToolResult.failure(
                "unreadable_recording",
                "I couldn't read the video. Finish recording, then check again.",
            )
        finally:
            stop.set()

        data = {
            "file": path.name,
            "tracks": [asdict(track) for track in tracks],
            "sample_limited": limited,
            "threshold_dbfs": QUIET_DBFS,
            "speech_verified": False,
            "opened": False,
        }
        if args.open_in_player:
            try:
                with ctx.reporter.step("Open the verified file"):
                    if stamp != await asyncio.to_thread(_stamp, path):
                        raise RecordingChangedError
                    target = str(path) if sys.platform == "win32" else path.as_uri()
                    await ctx.platform.urls.open(target)
                    data["opened"] = True
            except (RecordingChangedError, OSError, PlatformError):
                return ToolResult.failure(
                    "player_unavailable", message + " I couldn't open it.", **data
                )
        return ToolResult.success(message, **data)

    return ToolSpec(
        id="recordings.check",
        model_name="check_latest_recording",
        display_name="Check latest recording",
        description=(
            "Check the latest OBS or video recording in the user's chosen folder when asked. "
            "Measure audio tracks locally and report signal or silence. A mic label can identify "
            "a track, but signal does not prove speech or the source of a mixed track. "
            "Report the measurement honestly. Open the file only when requested."
        ),
        input_model=CheckRecordingArgs,
        handler=check,
        risk=RiskLevel.READ_ONLY,
        risk_for=lambda args: (
            RiskLevel.LOCAL_CHANGE if args.open_in_player else RiskLevel.READ_ONLY
        ),
        timeout_s=25,
        planned_steps=("Find the latest recording", "Measure recorded audio"),
    )
