"""Reproducible `.ankiaddon` build from a git commit (default HEAD): the tracked files under addon/ only.

Same add-on content -> same bytes: members sorted, fixed timestamp (the time of the last commit that touched
addon/, so harness-only and merge commits keep the sha256), fixed permissions, fixed
compression level, no directory entries, no extra fields. Tests, harness, prototype and scratch are never part of
the package because only addon/ is read, and only from git (a dirty tree or __pycache__ cannot leak in).
Usage: uv run python scripts/build_ankiaddon.py [--ref HEAD] [--out dist]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = "addon"


def git(*args: str) -> bytes:
    """Output of a git command run in the repository."""
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True).stdout


def members(ref: str) -> list[str]:
    """Tracked paths under addon/ at `ref`, sorted."""
    out = git("ls-tree", "-r", "--name-only", "-z", ref, "--", SRC).decode()
    return sorted(p for p in out.split("\0") if p)


def build(ref: str, out_dir: Path) -> tuple[Path, str]:
    """Write the package for `ref`; return its path and sha256."""
    commit = git("rev-parse", ref).decode().strip()
    epoch = int(git("log", "-1", "--format=%ct", commit, "--", SRC).decode().strip())
    stamp = max(time.gmtime(epoch)[:6], (1980, 1, 1, 0, 0, 0))
    manifest = json.loads(git("show", f"{commit}:{SRC}/manifest.json"))
    out_dir.mkdir(parents=True, exist_ok=True)
    pkg = out_dir / f"{manifest['package']}-{manifest['human_version']}.ankiaddon"
    with zipfile.ZipFile(pkg, "w") as zf:
        for path in members(commit):
            info = zipfile.ZipInfo(path[len(SRC) + 1 :], date_time=stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            zf.writestr(info, git("show", f"{commit}:{path}"), compresslevel=9)
    digest = hashlib.sha256(pkg.read_bytes()).hexdigest()
    pkg.with_name(pkg.name + ".sha256").write_text(f"{digest}  {pkg.name}\n")
    return pkg, digest


def main(argv: list[str] | None = None) -> int:
    """Build, print the path, the sha256 and the commit."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default="HEAD")
    ap.add_argument("--out", type=Path, default=ROOT / "dist")
    args = ap.parse_args(argv)
    pkg, digest = build(args.ref, args.out)
    print(f"{pkg}\nsha256 {digest}\ncommit {git('rev-parse', args.ref).decode().strip()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
