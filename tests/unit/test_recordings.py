from __future__ import annotations

import os
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import AsyncMock

import av
import numpy as np
import pytest

from shilex.tools.builtin.recordings import (
    RATE,
    CheckRecordingArgs,
    latest_video,
    measure_audio,
    recording_tool,
)
from shilex.tools.executor import Completed, ToolCall
from tests.fakes.tools import make_harness


def write_clip(path: Path, tracks: tuple[tuple[str, int], ...]) -> None:
    with av.open(str(path), "w") as container:
        video = container.add_stream("mpeg4", rate=10)
        video.cctx.width, video.cctx.height, video.cctx.pix_fmt = 64, 64, "yuv420p"
        entries = []
        for name, amplitude in tracks:
            stream = container.add_stream("pcm_s16le", rate=RATE)
            stream.cctx.layout = "mono"
            stream.metadata["title"] = name
            entries.append((stream, amplitude))
        pixels = np.zeros((64, 64, 3), dtype=np.uint8)
        for packet in video.encode(av.VideoFrame.from_ndarray(pixels, format="rgb24")):
            container.mux(packet)
        for stream, amplitude in entries:
            signal = (amplitude * np.sin(np.arange(RATE) * 0.1)).astype(np.int16)
            frame = av.AudioFrame.from_ndarray(signal[None, :], format="s16", layout="mono")
            frame.sample_rate = RATE
            for packet in stream.encode(frame) + stream.encode(None):
                container.mux(packet)
        for packet in video.encode(None):
            container.mux(packet)


def test_latest_video_ignores_other_files_and_directories(tmp_path):
    (tmp_path / "folder.mp4").mkdir()
    (tmp_path / "newer.txt").touch()
    first = tmp_path / "first.mkv"
    first.touch()
    os.utime(first, (1, 1))
    latest = tmp_path / "latest.MP4"
    latest.touch()
    assert latest_video(tmp_path) == latest


def test_measurement_distinguishes_quiet_mic_from_desktop_audio(tmp_path):
    clip = tmp_path / "recording.mkv"
    write_clip(clip, (("Desktop", 8000), ("Mic", 0)))
    tracks, limited = measure_audio(clip, Event())
    desktop, mic = tracks
    assert not limited and desktop.seconds_checked == pytest.approx(1)
    assert desktop.signal_detected and desktop.loudest_rms_dbfs == pytest.approx(-15.2, abs=1)
    assert mic.named_mic and not mic.signal_detected
    assert mic.loudest_rms_dbfs is None


async def test_tool_reports_verified_file_and_opens_only_when_requested(tmp_path):
    clip = tmp_path / "stream-test.mkv"
    write_clip(clip, (("Mic", 7000),))
    open_file = AsyncMock()
    platform = SimpleNamespace(urls=SimpleNamespace(open=open_file))
    harness = make_harness(recording_tool(lambda: str(tmp_path)), platform=platform)

    out = await harness.executor.execute(ToolCall("check_latest_recording", {}))
    assert isinstance(out, Completed)
    assert out.result.ok and out.result.data["file"] == clip.name
    assert out.result.data["tracks"][0]["signal_detected"]
    assert not out.result.data["speech_verified"]
    assert "mic-labeled track has signal" in out.result.message
    open_file.assert_not_called()

    args = CheckRecordingArgs(open_in_player=True).model_dump()
    out = await harness.executor.execute(ToolCall("check_latest_recording", args))
    assert isinstance(out, Completed)
    assert out.result.ok and out.result.data["opened"]
    open_file.assert_awaited_once()
