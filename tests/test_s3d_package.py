"""S3d: the `.ankiaddon` package is reproducible, holds only the add-on, and its manifest fits Anki and compat.py."""

from __future__ import annotations

import json
import re
import subprocess
import zipfile
from pathlib import Path

from scripts import build_ankiaddon

ROOT = Path(__file__).resolve().parents[1]


def test_two_builds_of_one_commit_are_byte_identical(tmp_path: Path) -> None:
    a, sha_a = build_ankiaddon.build("HEAD", tmp_path / "a")
    b, sha_b = build_ankiaddon.build("HEAD", tmp_path / "b")
    assert sha_a == sha_b and a.read_bytes() == b.read_bytes()
    assert (a.parent / (a.name + ".sha256")).read_text().split()[0] == sha_a


def test_package_holds_exactly_the_tracked_addon_files(tmp_path: Path) -> None:
    pkg, _ = build_ankiaddon.build("HEAD", tmp_path)
    names = zipfile.ZipFile(pkg).namelist()
    tracked = subprocess.run(
        ["git", "-C", str(ROOT), "ls-tree", "-r", "--name-only", "HEAD", "--", "addon"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    assert sorted(names) == sorted(p.removeprefix("addon/") for p in tracked)
    assert "manifest.json" in names and "__init__.py" in names and "config.json" in names
    assert not [n for n in names if n.startswith(("tests/", "harness/", "scratch/", "prototype/")) or "__pycache__" in n]


def test_manifest_matches_anki_schema_and_compat_range() -> None:
    manifest = json.loads((ROOT / "addon" / "manifest.json").read_text())
    assert manifest["package"] == "anki_tipunchlabs_ui" and manifest["name"] == "Anki TiPunchLabs UI"
    assert manifest["min_point_version"] == int(
        re.search(r"^TESTED_MIN = (\d+)", (ROOT / "addon" / "compat.py").read_text(), re.MULTILINE).group(1)
    )
    assert isinstance(manifest["human_version"], str) and manifest["human_version"]
    assert set(manifest) <= {"package", "name", "min_point_version", "max_point_version", "human_version", "homepage"}
