"""Pure parts of the owner demo: monitor parsing, launch environment, PID guard."""

from __future__ import annotations

import os
from pathlib import Path

from harness import demo

LISTMONITORS = """Monitors: 2
 0: +*eDP-1 1920/340x1080/190+1920+353  eDP-1
 1: +HDMI-1 1920/620x1080/340+0+0  HDMI-1
"""


def test_parse_monitor_finds_laptop_panel() -> None:
    """eDP-1 geometry comes from its own line, not the HDMI one."""
    assert demo.parse_monitor(LISTMONITORS, "eDP-1") == (1920, 353, 1920, 1080)
    assert demo.parse_monitor(LISTMONITORS, "HDMI-1") == (0, 0, 1920, 1080)
    assert demo.parse_monitor(LISTMONITORS, "DP-2") is None


def test_env_forces_software_and_isolation(tmp_path: Path) -> None:
    """Software-rendering flags set, own XDG dirs, no Wayland or D-Bus leakage from the session."""
    base = tmp_path / "demo-x"
    source = {"HOME": "/h", "PATH": "/bin", "WAYLAND_DISPLAY": "wayland-0", "DBUS_SESSION_BUS_ADDRESS": "x"}
    env = demo.build_env(base, "amu-s2-demo-k", ":0", source)
    for k, v in demo.SOFTWARE_ENV.items():
        assert env[k] == v
    assert "--disable-gpu" in env["QTWEBENGINE_CHROMIUM_FLAGS"]
    assert env["QT_QPA_PLATFORM"] == "xcb"
    assert env["ANKI_BASE"] == str(base)
    assert all(env[k].startswith(str(tmp_path / "demo-x.xdg")) for k in ("XDG_CACHE_HOME", "XDG_CONFIG_HOME"))
    assert "WAYLAND_DISPLAY" not in env and "DBUS_SESSION_BUS_ADDRESS" not in env


def test_is_ours_rejects_foreign_pid(tmp_path: Path) -> None:
    """The PID guard never matches a process that was not started on our base."""
    assert not demo.is_ours(os.getpid(), tmp_path / "demo-x")
    assert not demo.is_ours(2**22 + 1, tmp_path / "demo-x")
