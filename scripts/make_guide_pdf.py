"""Turn a setup guide (HTML) into a PDF with Qt — no browser or extra tools needed.

    uv run python scripts/make_guide_pdf.py packaging/windows/setup_guide.html out.pdf

{VERSION} in the HTML becomes the app version.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from shilex.version import APP_VERSION  # noqa: E402


def qt_app() -> object:
    """A Qt application that can see the system's fonts.

    On Windows the "offscreen" platform (used by CI) has no font database at all, so
    every letter would come out as a box; use the normal Windows platform there.
    """
    from PySide6.QtGui import QFontDatabase, QGuiApplication

    if sys.platform == "win32" and QGuiApplication.instance() is None:
        os.environ.pop("QT_QPA_PLATFORM", None)
    app = QGuiApplication.instance() or QGuiApplication(["guide"])
    if not QFontDatabase.families():
        raise SystemExit("Qt found no fonts; the PDF would show boxes instead of text.")
    return app


def make_pdf(source: Path, target: Path) -> None:
    from PySide6.QtCore import QMarginsF
    from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument

    _app = qt_app()
    html = source.read_text(encoding="utf-8").replace("{VERSION}", APP_VERSION)
    writer = QPdfWriter(str(target))
    writer.setTitle(f"JARVIS Setup Guide {APP_VERSION}")
    writer.setCreator("h4harshill")
    writer.setPageLayout(
        QPageLayout(
            QPageSize(QPageSize.PageSizeId.A4),
            QPageLayout.Orientation.Portrait,
            QMarginsF(18, 16, 18, 16),
            QPageLayout.Unit.Millimeter,
        )
    )
    document = QTextDocument()
    document.setHtml(html)
    document.print_(writer)  # paginates to A4 and scales fonts to the writer's resolution
    del _app


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    target = Path(sys.argv[2])
    make_pdf(Path(sys.argv[1]), target)
    print(f"Wrote {target} ({target.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
