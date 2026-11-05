"""Energy-based voice activity detection with an adaptive noise floor.

Deliberately simple and deterministic: it only decides *when to stream* audio
and provides local evidence that the user spoke. Turn-taking itself is done
by the model's server-side VAD.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

import numpy as np


class VadEvent(StrEnum):
    SPEECH_START = "speech_start"
    SPEECH_END = "speech_end"


@dataclass
class VadConfig:
    frame_ms: int = 20
    start_frames: int = 3  # consecutive loud frames to start (60 ms)
    hangover_ms: int = 900  # quiet time before speech is considered over
    min_rms: float = 0.012  # absolute floor (normalised int16 RMS)
    ratio: float = 3.0  # speech must exceed noise floor by this factor
    floor_adapt: float = 0.05  # EMA weight for noise floor updates


def frame_rms(pcm: bytes) -> float:
    if not pcm:
        return 0.0
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    return float(np.sqrt(np.mean(samples * samples)))


def perceptual_level(rms: float) -> float:
    """Map RMS to 0..1 on a log scale for meters/animations."""
    if rms <= 1e-5:
        return 0.0
    db = 20 * np.log10(rms)
    return float(np.clip((db + 60) / 60, 0.0, 1.0))


class EnergyVad:
    def __init__(self, config: VadConfig | None = None) -> None:
        self.config = config or VadConfig()
        self.noise_floor = self.config.min_rms / 2
        self.speaking = False
        self._loud_run = 0
        self._quiet_ms = 0

    def threshold(self) -> float:
        return max(self.config.min_rms, self.noise_floor * self.config.ratio)

    def process(self, rms: float) -> VadEvent | None:
        cfg = self.config
        loud = rms >= self.threshold()
        if not loud and not self.speaking:
            self.noise_floor += cfg.floor_adapt * (rms - self.noise_floor)
        if not self.speaking:
            self._loud_run = self._loud_run + 1 if loud else 0
            if self._loud_run >= cfg.start_frames:
                self.speaking = True
                self._quiet_ms = 0
                return VadEvent.SPEECH_START
            return None
        if loud:
            self._quiet_ms = 0
            return None
        self._quiet_ms += cfg.frame_ms
        if self._quiet_ms >= cfg.hangover_ms:
            self.speaking = False
            self._loud_run = 0
            return VadEvent.SPEECH_END
        return None

    def reset(self) -> None:
        self.speaking = False
        self._loud_run = 0
        self._quiet_ms = 0
