import re
from pathlib import Path

from shilex.version import APP_VERSION

SRC = Path(__file__).resolve().parents[2] / "src" / "shilex"


def test_version_is_semver():
    assert re.fullmatch(r"\d+\.\d+\.\d+(?:[-+][\w.]+)?", APP_VERSION)


def test_version_string_not_duplicated():
    offenders = [
        p
        for p in SRC.rglob("*.py")
        if p.name != "version.py" and f'"{APP_VERSION}"' in p.read_text(encoding="utf-8")
    ]
    assert offenders == []


def test_display_name_only_in_branding():
    offenders = [
        p
        for p in SRC.rglob("*.py")
        if p.name != "branding.py" and '"JARVIS"' in p.read_text(encoding="utf-8")
    ]
    assert offenders == []
