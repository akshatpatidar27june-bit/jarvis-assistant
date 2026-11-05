"""Entry point for the packaged Windows app (same as `uv run shilex`)."""

import sys

from shilex.__main__ import main

raise SystemExit(main(sys.argv[1:]))
