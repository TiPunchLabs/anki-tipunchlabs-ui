"""Shared fixtures: a small fixture-F collection built once per session in a temp dir."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault(
    "PLAYWRIGHT_BROWSERS_PATH", str(Path(__file__).resolve().parents[1] / "scratch" / "ms-playwright")
)


@pytest.fixture(scope="session")
def fixture_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build fixture F (same seed as the integration runs) into a temp folder."""
    from harness import fixture

    out = tmp_path_factory.mktemp("fixture") / "F"
    fixture.build(out)
    return out
