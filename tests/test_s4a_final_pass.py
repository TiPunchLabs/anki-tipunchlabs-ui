"""S3d review F1: harness/final_pass.sh exits non-zero when a required step fails, and still stops Xvfb and takes
the owner snapshot after. Run on a throwaway copy with stub `uv`, `journalctl` and owner snapshot (no Anki)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SNAP = ("anki-ps", "mcp-ps", "install-listing", "install-treehash", "addons21-sha256", "anki2-listing",
        "cache-anki-listing")  # fmt: skip
FAKE_UV = """#!/usr/bin/env bash
echo "uv $*" >> "$FAKE_LOG"
case "$*" in *build_ankiaddon.py*) out="${@: -1}"; mkdir -p "$out"; printf 'pkg' > "$out/amu-0.ankiaddon";; esac
for f in $FAKE_FAIL; do case "$*" in *"$f"*) exit 3;; esac; done
exit 0
"""
FAKE_SNAPSHOT = f"""#!/usr/bin/env bash
mkdir -p "$1"
for f in {" ".join(SNAP)}; do echo same > "$1/$2-$f.txt"; done
"""


def _repo(tmp: Path) -> Path:
    repo = tmp / "repo"
    (repo / "harness").mkdir(parents=True)
    shutil.copy(ROOT / "harness" / "final_pass.sh", repo / "harness" / "final_pass.sh")
    (repo / "harness" / "owner_snapshot.sh").write_text(FAKE_SNAPSHOT)
    (repo / ".gitignore").write_text("scratch/\nev/\n")
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t"}  # fmt: skip
    (repo / "addon").mkdir()
    (repo / "addon" / "x").write_text("x")
    for cmd in (["git", "init", "-q"], ["git", "add", "-A"], ["git", "commit", "-qm", "t"]):
        subprocess.run(cmd, cwd=repo, check=True, env=env, capture_output=True)
    bin_ = tmp / "bin"
    bin_.mkdir()
    for name, body in (("uv", FAKE_UV), ("journalctl", "#!/usr/bin/env bash\nexit 0\n")):
        (bin_ / name).write_text(body)
        (bin_ / name).chmod(0o755)
    return repo


def _run(tmp: Path, fail: str = "") -> tuple[int, str]:
    repo = _repo(tmp)
    env = {**os.environ, "PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "FAKE_LOG": str(tmp / "uv.log"),
           "FAKE_FAIL": fail}  # fmt: skip
    res = subprocess.run(
        ["bash", "harness/final_pass.sh", "t", str(repo / "ev")], cwd=repo, env=env, timeout=120, check=False
    )
    return res.returncode, (repo / "ev" / "t-pass.log").read_text()


def test_all_steps_ok_exits_zero(tmp_path: Path) -> None:
    code, log = _run(tmp_path)
    assert code == 0 and "FAILED" not in log and "end failed=0" in log
    assert "owner snapshot after: 7/7 identical" in log


@pytest.mark.parametrize(
    "fail,step",
    [
        ("harness.final_summary", "FAILED summary"),
        ("harness.s4a_check", "FAILED run s4a-n"),
        ("harness.s3c_compare", "FAILED s3c comparator"),
        ("scripts/build_ankiaddon.py", "FAILED package build"),
        ("harness.fixture", "FAILED fixture build"),
    ],
)
def test_a_failing_step_fails_the_pass_and_cleanup_still_runs(tmp_path: Path, fail: str, step: str) -> None:
    code, log = _run(tmp_path, fail)
    assert code == 1 and step in log and "end failed=1 exit=1" in log
    assert "xvfb stopped by recorded PID" in log and "owner snapshot after: 7/7 identical" in log
    uv = (tmp_path / "uv.log").read_text()
    assert "harness.final_summary" in uv  # later steps still ran


def test_s3b_comparator_exit_is_recorded_not_required(tmp_path: Path) -> None:
    code, log = _run(tmp_path, "harness.s3b_compare")
    assert code == 0 and "s3b comparator exit=3 (judged by final_summary)" in log


def test_dirty_tree_is_refused_before_any_step(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    (repo / "addon" / "x").write_text("changed")
    env = {**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", "FAKE_LOG": str(tmp_path / "uv.log")}
    res = subprocess.run(
        ["bash", "harness/final_pass.sh", "t", str(repo / "ev")], cwd=repo, env=env, timeout=60, check=False
    )
    assert res.returncode == 2 and not (tmp_path / "uv.log").exists()
