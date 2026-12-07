"""F2 (S3a review 1): every harness launch carries the shared software-GL environment, as the demo does."""

from __future__ import annotations

from pathlib import Path

from harness import demo, launch
from harness.software_gl import SOFTWARE_ENV


def test_harness_launch_env_pins_software_rendering(tmp_path: Path) -> None:
    env = launch.build_env(str(tmp_path / "base"), "amu-s2-x-k", tmp_path / "xdg", 9372)
    assert {k: env.get(k) for k in SOFTWARE_ENV} == SOFTWARE_ENV
    assert env["QTWEBENGINE_CHROMIUM_FLAGS"] == "--disable-gpu"
    assert env["DISPLAY"] == ":72"


def test_demo_and_harness_share_one_constant() -> None:
    assert demo.SOFTWARE_ENV is SOFTWARE_ENV


def test_devtools_flag_does_not_replace_the_software_pins(tmp_path: Path) -> None:
    env = launch.build_env(str(tmp_path / "base"), "amu-s2-x-k", tmp_path / "xdg", 9372)
    assert env["QTWEBENGINE_REMOTE_DEBUGGING"] == "127.0.0.1:9372"
    assert env["__GLX_VENDOR_LIBRARY_NAME"] == "mesa"
