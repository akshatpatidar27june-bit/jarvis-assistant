"""Decide which screen frames are worth sending to the model.

Two cheap signals on a small grayscale thumbnail:
* a difference hash (dHash) catches layout changes (new window, dialog,
  scrolled page);
* mean absolute pixel difference catches smaller edits (typed text, a
  changed error line) that a coarse hash can miss.
The mouse cursor isn't in captured frames, so it never triggers a send.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

HASH_W, HASH_H = 32, 18


def dhash(thumbnail: np.ndarray) -> np.ndarray:
    """Boolean array: is each pixel brighter than its right neighbour (on a resized grid)."""
    h, w = thumbnail.shape
    ys = np.linspace(0, h - 1, HASH_H).astype(int)
    xs = np.linspace(0, w - 1, HASH_W + 1).astype(int)
    grid = thumbnail[np.ix_(ys, xs)].astype(np.int16)
    return grid[:, 1:] > grid[:, :-1]


@dataclass
class FrameGate:
    hash_bits: int = 6  # how many hash bits must flip
    pixel_delta: float = 1.2  # or how much the average pixel must move (0..255)
    _last_hash: np.ndarray | None = field(default=None, repr=False)
    _last_thumb: np.ndarray | None = field(default=None, repr=False)

    def changed(self, thumbnail: np.ndarray) -> bool:
        """True if this frame differs enough from the last *sent* frame."""
        current = dhash(thumbnail)
        if self._last_hash is None or self._last_thumb is None:
            return True
        if self._last_thumb.shape != thumbnail.shape:
            return True
        flipped = int(np.count_nonzero(current != self._last_hash))
        delta = float(
            np.mean(np.abs(thumbnail.astype(np.int16) - self._last_thumb.astype(np.int16)))
        )
        return flipped >= self.hash_bits or delta >= self.pixel_delta

    def mark_sent(self, thumbnail: np.ndarray) -> None:
        self._last_hash = dhash(thumbnail)
        self._last_thumb = thumbnail.copy()

    def reset(self) -> None:
        self._last_hash = None
        self._last_thumb = None
