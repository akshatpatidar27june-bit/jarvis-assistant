"""Identifier generation.

UUIDv7 is time-ordered, which keeps SQLite indexes compact and makes IDs safe
to merge across devices once sync exists.
"""

from __future__ import annotations

import os
import time
import uuid


def uuid7() -> uuid.UUID:
    ms = time.time_ns() // 1_000_000
    rand_a = int.from_bytes(os.urandom(2), "big") & 0xFFF
    rand_b = int.from_bytes(os.urandom(8), "big") & ((1 << 62) - 1)
    value = (ms & ((1 << 48) - 1)) << 80  # 48-bit unix ms timestamp
    value |= 0x7 << 76  # version 7
    value |= rand_a << 64
    value |= 0b10 << 62  # RFC 4122 variant
    value |= rand_b
    return uuid.UUID(int=value)


def new_id(prefix: str = "") -> str:
    raw = uuid7().hex
    return f"{prefix}_{raw}" if prefix else raw
