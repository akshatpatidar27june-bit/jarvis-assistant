"""Fail if any source module grows beyond the agreed size budget."""

from __future__ import annotations

import sys
from pathlib import Path

LIMIT = 400
REPO = Path(__file__).resolve().parents[1]
# Desktop sources plus the Android app's Kotlin.
ROOTS = (REPO / "src", REPO / "android" / "app" / "src")
SUFFIXES = {".py", ".qml", ".kt"}


def main() -> int:
    offenders = []
    for root in ROOTS:
        for path in sorted(root.rglob("*")):
            if path.suffix not in SUFFIXES:
                continue
            lines = sum(1 for _ in path.open(encoding="utf-8"))
            if lines > LIMIT:
                offenders.append(f"{path.relative_to(REPO)}: {lines} lines (limit {LIMIT})")
    for line in offenders:
        print(line)
    return 1 if offenders else 0


if __name__ == "__main__":
    sys.exit(main())
