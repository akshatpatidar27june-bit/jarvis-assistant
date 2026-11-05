"""Entry point: ``python -m shilex`` (desktop) or ``python -m shilex --headless``."""

from __future__ import annotations

import argparse
import logging
import sys

from shilex.app.logging_setup import configure_logging
from shilex.app.paths import AppPaths
from shilex.version import APP_VERSION


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="shilex")
    parser.add_argument("--version", action="version", version=APP_VERSION)
    parser.add_argument("--headless", action="store_true", help="text console instead of UI")
    parser.add_argument(
        "--provider",
        choices=["gemini", "scripted"],
        default="gemini",
        help="'scripted' is a developer stub with no AI",
    )
    parser.add_argument("--no-audio", action="store_true", help="disable mic and speaker")
    parser.add_argument("--debug", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    paths = AppPaths.default()
    from shilex.app import single_instance

    try:
        lock = single_instance.acquire(paths.data_dir)  # noqa: F841 (held until exit)
    except single_instance.AlreadyRunning as running:
        print(single_instance.bring_to_front(running.pid), file=sys.stderr)
        return 0
    configure_logging(paths.log_dir, level=logging.DEBUG if args.debug else logging.INFO)

    from shilex.app.core import CoreOptions
    from shilex.app.runtime import CoreRuntime

    runtime = CoreRuntime(CoreOptions(paths=paths, provider=args.provider, audio=not args.no_audio))
    if args.headless:
        from shilex.app.console import run_console

        return int(run_console(runtime))

    from shilex.ui.app_window import run_desktop

    return int(run_desktop(runtime))


if __name__ == "__main__":
    sys.exit(main())
