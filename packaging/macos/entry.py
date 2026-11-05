"""Entry point for the packaged Mac app (same as `uv run shilex`)."""

import sys

from shilex.__main__ import main

# Finder may add a process-serial-number argument; it isn't ours.
raise SystemExit(main([a for a in sys.argv[1:] if not a.startswith("-psn")]))
