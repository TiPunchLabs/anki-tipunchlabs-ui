"""Side-by-side montages (native | add-on) of matching screenshots for the visual checklist V1-V5.
Usage: uv run python -m harness.montage [run-prefix, default final]
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from harness.paths import EVIDENCE, RUNS_EVIDENCE

PAIRS = {
    "s1-26.09.5": ("final-s1-n", "final-s1-a"),
    "s1-restart-26.09.5": ("final-s1-n-restart", "final-s1-a-restart"),
    "s2-light": ("final-s2-n1-light", "final-s2-a-light"),
    "s2-dark": ("final-s2-n-dark", "final-s2-a-dark"),
    "s3": ("final-s3-n", "final-s3-a"),
    "s4": ("final-s4-n", "final-s4-a"),
    "s5": ("final-s5-n", "final-s5-a"),
    "s8-s1-26.11b1": ("final-s8-s1-n", "final-s8-s1-a"),
    "s8-s1-restart-26.11b1": ("final-s8-s1-n-restart", "final-s8-s1-a-restart"),
    "s8-s2-26.11b1": ("final-s8-s2-n", "final-s8-s2-a"),
    "matrix-light": ("final-mx-n-light", "final-mx-a-light"),
    "matrix-dark": ("final-mx-n-dark", "final-mx-a-dark"),
}


def crop_args(name: str) -> list[str]:
    """1920 shots are full screen; all others are the 1280x800 window at the origin."""
    return [] if "1920" in name else ["-crop", "1280x800+0+0", "+repage"]


def build(prefix: str = "final") -> list[Path]:
    """Write one montage per matching screenshot name."""
    out_root = EVIDENCE / f"montages-{prefix}"
    made = []
    for group, (n, a) in PAIRS.items():
        n, a = n.replace("final", prefix, 1), a.replace("final", prefix, 1)
        nd, ad = RUNS_EVIDENCE / n / "screens", RUNS_EVIDENCE / a / "screens"
        if not nd.is_dir() or not ad.is_dir():
            continue
        for shot in sorted(nd.glob("*.png")):
            other = ad / shot.name
            if not other.exists():
                continue
            dest = out_root / group / shot.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [
                    "montage",
                    "-label",
                    "NATIVE",
                    str(shot),
                    "-label",
                    "ADD-ON",
                    str(other),
                    "-tile",
                    "2x1",
                    "-geometry",
                    "+6+6",
                    "-pointsize",
                    "22",
                    *crop_args(shot.name),
                    str(dest),
                ],
                check=True,
            )
            made.append(dest)
    s6 = RUNS_EVIDENCE / f"{prefix}-s6" / "screens"
    if s6.is_dir():
        runs = [
            RUNS_EVIDENCE / f"{prefix}{d}" / "screens"
            for d in ("-s6", "-s6-r1-disabled", "-s6-r2-enabled", "-s6-r3-uninstalled")
        ]
        shots = sorted((p for r in runs if r.is_dir() for p in r.glob("*.png")), key=lambda p: p.name)
        for screen in ("1-decks", "2-overview", "3-answer"):
            items = [p for p in shots if p.stem.endswith(screen)]
            dest = out_root / "s6" / f"{screen}-states.png"
            dest.parent.mkdir(parents=True, exist_ok=True)
            args = []
            for p in items:
                args += ["-label", p.stem.rsplit("-", 2)[0], str(p)]
            subprocess.run(
                [
                    "montage",
                    *args,
                    "-tile",
                    "4x",
                    "-geometry",
                    "+6+6",
                    "-pointsize",
                    "22",
                    "-crop",
                    "1280x800+0+0",
                    "+repage",
                    str(dest),
                ],
                check=True,
            )
            made.append(dest)
    return made


if __name__ == "__main__":
    for p in build(*sys.argv[1:2]):
        print(p.relative_to(EVIDENCE))
