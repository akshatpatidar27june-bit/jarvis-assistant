"""Show JARVIS's log like the terminal does, for the Mac app too.

    uv run python scripts/logs.py            # last 40 lines
    uv run python scripts/logs.py --follow   # ...and keep showing new ones (Ctrl-C to stop)
    uv run python scripts/logs.py -n 200

Both the Mac app and `uv run shilex` write the same file (secrets redacted).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from shilex.app.paths import AppPaths


def pretty(line: str) -> str:
    try:
        entry = json.loads(line)
    except ValueError:
        return line.rstrip()
    when = datetime.fromisoformat(entry["ts"]).astimezone().strftime("%H:%M:%S")
    text = f"{when} {entry.get('level', ''):7} {entry.get('logger', '')}: {entry.get('msg', '')}"
    if entry.get("exc"):
        text += "\n    " + str(entry["exc"]).strip().splitlines()[-1]
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("-n", type=int, default=40, help="how many recent lines")
    parser.add_argument("-f", "--follow", action="store_true", help="keep showing new lines")
    args = parser.parse_args()
    path = AppPaths.default().log_dir / "shilex.jsonl"
    if not path.exists():
        print(f"No log yet at {path}")
        return 1
    with path.open(encoding="utf-8") as f:
        for line in f.readlines()[-args.n :]:
            print(pretty(line))
        while args.follow:
            line = f.readline()
            if line:
                print(pretty(line), flush=True)
            else:
                time.sleep(0.5)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        pass
