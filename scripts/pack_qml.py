"""Pack every QML file into a compiled Qt resource module for release builds.

    uv run python scripts/pack_qml.py          # writes src/shilex/ui/_qml_rc.py
    uv run python scripts/pack_qml.py --clean  # removes it again (development uses files)

The app loads qrc:/qml/Main.qml when the module exists (see ui/app_window.py),
so the shipped app contains no readable .qml files.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
QML_DIR = ROOT / "src" / "shilex" / "ui" / "qml"
OUTPUT = ROOT / "src" / "shilex" / "ui" / "_qml_rc.py"


def pack() -> Path:
    files = sorted(p for p in QML_DIR.rglob("*") if p.is_file() and p.suffix in ("", ".qml"))
    entries = "\n".join(
        f'    <file alias="qml/{escape(p.relative_to(QML_DIR).as_posix())}">{escape(str(p))}</file>'
        for p in files
        if p.name == "qmldir" or p.suffix == ".qml"
    )
    qrc = (
        '<!DOCTYPE RCC>\n<RCC version="1.0">\n  <qresource prefix="/">\n'
        f"{entries}\n  </qresource>\n</RCC>\n"
    )
    with tempfile.TemporaryDirectory() as tmp:
        qrc_file = Path(tmp) / "qml.qrc"
        qrc_file.write_text(qrc, encoding="utf-8")
        rcc = Path(sys.executable).with_name("pyside6-rcc")
        subprocess.run(
            [str(rcc), "--compress-algo", "zlib", "-o", str(OUTPUT), str(qrc_file)], check=True
        )
    return OUTPUT


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--clean", action="store_true", help="remove the packed module")
    args = parser.parse_args()
    if args.clean:
        OUTPUT.unlink(missing_ok=True)
        print("removed", OUTPUT.relative_to(ROOT))
        return 0
    out = pack()
    print(f"packed QML into {out.relative_to(ROOT)} ({out.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
