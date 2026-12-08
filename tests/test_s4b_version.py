"""S4a review-1 F1: the project metadata names the same release as the add-on's manifest.

The add-on's `human_version` is free text shown in Anki ("0.2.0-s4b.1": increment s4b, first build). Python
packaging (PEP 440) has no such form, so pyproject.toml carries a deterministic, one-to-one image of it:
  <base>-s4<x>.<n>  ->  <base>a<k>            for n = 1   (k = 1 for s4a, 2 for s4b, 3 for s4c)
                    ->  <base>a<k>.post<n-1>  for n > 1   (a rebuild of the same increment with other content)
  <base>            ->  <base>                (the final release)
The image keeps the order of the builds (0.2.0a1 < 0.2.0a2 < 0.2.0a2.post1 < 0.2.0a3 < 0.2.0), and two
different add-on versions never share one, so a suffix is never reused for different content.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

import pytest
from packaging.version import Version

ROOT = Path(__file__).resolve().parents[1]
ADDON_FORM = re.compile(r"^(\d+\.\d+\.\d+)(?:-s4([a-z])\.([1-9]\d*))?$")


def pep440(human: str) -> str:
    m = ADDON_FORM.match(human)
    if not m:
        raise ValueError(f"not an add-on version: {human!r}")
    base, letter, n = m.groups()
    if letter is None:
        return base
    k = ord(letter) - ord("a") + 1
    return f"{base}a{k}" + (f".post{int(n) - 1}" if int(n) > 1 else "")


@pytest.mark.parametrize(
    ("human", "expected"),
    [
        ("0.2.0-s4a.1", "0.2.0a1"),
        ("0.2.0-s4b.1", "0.2.0a2"),
        ("0.2.0-s4b.2", "0.2.0a2.post1"),
        ("0.2.0-s4c.1", "0.2.0a3"),
        ("0.2.0", "0.2.0"),
    ],
)
def test_mapping(human: str, expected: str) -> None:
    assert pep440(human) == expected and str(Version(expected)) == expected


def test_mapping_keeps_the_build_order() -> None:
    builds = ["0.2.0-s4a.1", "0.2.0-s4b.1", "0.2.0-s4b.2", "0.2.0-s4c.1", "0.2.0"]
    versions = [Version(pep440(b)) for b in builds]
    assert versions == sorted(versions) and len(set(versions)) == len(versions)


def test_pyproject_names_the_manifest_release() -> None:
    manifest = json.loads((ROOT / "addon" / "manifest.json").read_text())
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert project["version"] == pep440(manifest["human_version"])


def test_lock_file_follows_pyproject() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    own = next(p for p in lock["package"] if p["name"] == project["name"])
    assert own["version"] == project["version"]
