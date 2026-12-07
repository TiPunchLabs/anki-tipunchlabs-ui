"""Launch preflight (S1 report section 12, rule 5): every unsafe start must be rejected."""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from harness.preflight import build_command, run_preflight


@pytest.fixture
def layout(tmp_path: Path) -> dict[str, Path]:
    """A fake home with Anki2, a project bases root and an allowed fake binary."""
    home = tmp_path / "home"
    (home / ".local" / "share" / "Anki2").mkdir(parents=True)
    bases = tmp_path / "project" / "scratch" / "s2-bases"
    (bases / "run1").mkdir(parents=True)
    binary = tmp_path / "anki-bin"
    binary.write_text("#!/bin/sh\n")
    binary.chmod(binary.stat().st_mode | stat.S_IXUSR)
    return {"home": home, "bases": bases, "binary": binary}


def _run(layout: dict[str, Path], env: dict[str, str]) -> tuple[list, list[str] | None]:
    return run_preflight(env, layout["bases"], layout["home"], layout["binary"], {"x": layout["binary"]})


def _ok_env(layout: dict[str, Path]) -> dict[str, str]:
    return {"ANKI_SINGLE_INSTANCE_KEY": "amu-s2-test-1234", "ANKI_BASE": str(layout["bases"] / "run1")}


def test_accepts_valid_key_and_base(layout: dict[str, Path]) -> None:
    checks, cmd = _run(layout, _ok_env(layout))
    assert all(c.ok for c in checks)
    assert cmd == [str(layout["binary"].resolve()), "-b", str((layout["bases"] / "run1").resolve())]


@pytest.mark.parametrize(
    ("key", "reason"),
    [
        (None, "not set"),
        ("", "empty"),
        ("anki3a9f", "anki"),
        ("ANKI-x", "anki"),
        ("amu-s2-", "suffix"),
        ("other-key", "amu-s2-"),
    ],
)
def test_rejects_bad_keys(layout: dict[str, Path], key: str | None, reason: str) -> None:
    env = _ok_env(layout)
    if key is None:
        env.pop("ANKI_SINGLE_INSTANCE_KEY")
    else:
        env["ANKI_SINGLE_INSTANCE_KEY"] = key
    checks, cmd = _run(layout, env)
    assert cmd is None
    bad = [c for c in checks if not c.ok]
    assert bad and bad[0].name == "single_instance_key" and reason in bad[0].detail


def test_rejects_absent_base(layout: dict[str, Path]) -> None:
    env = _ok_env(layout)
    env.pop("ANKI_BASE")
    assert _run(layout, env)[1] is None


def test_rejects_base_outside_directory(layout: dict[str, Path], tmp_path: Path) -> None:
    env = _ok_env(layout) | {"ANKI_BASE": str(tmp_path / "elsewhere")}
    assert _run(layout, env)[1] is None


def test_rejects_bases_root_itself(layout: dict[str, Path]) -> None:
    env = _ok_env(layout) | {"ANKI_BASE": str(layout["bases"])}
    assert _run(layout, env)[1] is None


def test_rejects_owner_anki2(layout: dict[str, Path]) -> None:
    env = _ok_env(layout) | {"ANKI_BASE": str(layout["home"] / ".local" / "share" / "Anki2")}
    checks, cmd = _run(layout, env)
    assert cmd is None
    assert any("Anki2" in c.detail for c in checks if not c.ok)


def test_rejects_symlink_escaping_directory(layout: dict[str, Path]) -> None:
    link = layout["bases"] / "escape"
    os.symlink(layout["home"] / ".local" / "share" / "Anki2", link)
    env = _ok_env(layout) | {"ANKI_BASE": str(link)}
    assert _run(layout, env)[1] is None


def test_rejects_symlink_to_outside(layout: dict[str, Path], tmp_path: Path) -> None:
    (tmp_path / "outside").mkdir()
    link = layout["bases"] / "escape2"
    os.symlink(tmp_path / "outside", link)
    env = _ok_env(layout) | {"ANKI_BASE": str(link)}
    assert _run(layout, env)[1] is None


def test_rejects_dotdot_traversal(layout: dict[str, Path]) -> None:
    env = _ok_env(layout) | {"ANKI_BASE": str(layout["bases"] / "run1" / ".." / ".." / "x")}
    assert _run(layout, env)[1] is None


def test_rejects_unknown_binary(layout: dict[str, Path], tmp_path: Path) -> None:
    other = tmp_path / "other-bin"
    other.write_text("")
    checks, cmd = run_preflight(
        _ok_env(layout), layout["bases"], layout["home"], other, {"x": layout["binary"]}
    )
    assert cmd is None
    assert any(c.name == "binary" and not c.ok for c in checks)


def test_command_has_no_user_arguments(layout: dict[str, Path]) -> None:
    cmd = build_command(layout["binary"], layout["bases"] / "run1")
    assert cmd[1:] == ["-b", str(layout["bases"] / "run1")]
    assert "-p" not in cmd


def test_launcher_writes_log_and_refuses_without_exec(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The real launcher logs every rule and raises before any process is created."""
    import subprocess

    from harness import launch

    monkeypatch.setattr(launch, "RUNS_EVIDENCE", tmp_path)

    def no_popen(*_a: object, **_k: object) -> None:
        raise AssertionError("Popen must not be called when the preflight fails")

    monkeypatch.setattr(subprocess, "Popen", no_popen)
    with pytest.raises(launch.PreflightError):
        launch.start_anki("unit", env_source={"ANKI_SINGLE_INSTANCE_KEY": "anki123", "ANKI_BASE": "/tmp"})
    log = (tmp_path / "unit" / "preflight.log").read_text()
    assert "FAIL single_instance_key" in log and "RESULT FAIL" in log
