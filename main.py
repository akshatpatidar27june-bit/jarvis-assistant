"""Start the assistant from its source code: ``python main.py``.

For people who got a copy of the code (no installer, no developer tools). The
first run finds Python 3.12, makes a private ``.app-env`` folder next to this file
and installs what the app needs (a few minutes, needs the internet). Later runs
start straight away. Nothing outside this folder is changed.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
VENV = HERE / ".app-env"  # not .venv: developers use that one with uv
STAMP = VENV / "installed.txt"
WANTED = (3, 12)
DOWNLOAD = "https://www.python.org/downloads/release/python-31210/"


def _venv_python() -> Path:
    if os.name == "nt":
        return VENV / "Scripts" / "python.exe"
    return VENV / "bin" / "python"


def _is_wanted(python: list[str]) -> bool:
    try:
        out = subprocess.run(
            [*python, "-c", "import sys; print(sys.version_info[:2])"],
            capture_output=True, text=True, timeout=20,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return False
    return out.returncode == 0 and out.stdout.strip() == str(WANTED)


def _find_python() -> list[str]:
    if sys.version_info[:2] == WANTED:
        return [sys.executable]
    candidates = [["py", "-3.12"]] if os.name == "nt" else []
    candidates += [[name] for name in ("python3.12", "python3", "python") if shutil.which(name)]
    for python in candidates:
        if _is_wanted(python):
            return python
    sys.exit(
        f"This app needs Python 3.12 (you are running {sys.version.split()[0]}).\n"
        f"Install Python 3.12 from {DOWNLOAD}\n"
        "(on Windows, tick “Add python.exe to PATH”), then run:  python main.py"
    )


def _fingerprint() -> str:
    data = b"".join((HERE / name).read_bytes() for name in ("pyproject.toml", "requirements.txt"))
    return hashlib.sha256(data).hexdigest()


def _install() -> None:
    if STAMP.exists() and STAMP.read_text().strip() == _fingerprint():
        return
    print("First start: setting up (a few minutes, needs the internet)…", flush=True)
    if not _venv_python().exists():
        subprocess.run([*_find_python(), "-m", "venv", str(VENV)], check=True)
    pip = [str(_venv_python()), "-m", "pip", "install", "--disable-pip-version-check"]
    subprocess.run([*pip, "--upgrade", "pip"], check=True)
    # The exact library versions the app was tested with, then the app itself.
    subprocess.run([*pip, "-r", str(HERE / "requirements.txt")], check=True)
    subprocess.run([*pip, "--no-deps", str(HERE)], check=True)
    STAMP.write_text(_fingerprint())
    print("Setup finished.", flush=True)


def main() -> int:
    try:
        _install()
    except subprocess.CalledProcessError:
        print("\nSetup failed. Check the internet connection and run  python main.py  again.")
        return 1
    return subprocess.run([str(_venv_python()), "-m", "shilex", *sys.argv[1:]]).returncode


if __name__ == "__main__":
    sys.exit(main())
