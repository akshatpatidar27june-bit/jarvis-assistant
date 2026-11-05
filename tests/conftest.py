from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def shilex_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("SHILEX_HOME", str(tmp_path))
    return tmp_path


@pytest.fixture(autouse=True)
def no_built_in_google_client(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests behave the same whether or not this checkout has the release client file."""
    monkeypatch.setattr("shilex.integrations.google.auth.built_in_client", lambda: None)
