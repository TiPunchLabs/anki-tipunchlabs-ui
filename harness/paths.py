"""Fixed locations used by the harness."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
SCRATCH = PROJECT / "scratch"
BASES_ROOT = SCRATCH / "s2-bases"
FIXTURES = SCRATCH / "fixtures"
# Evidence root of the current mission; AMU_EVIDENCE points it elsewhere (e.g. a worktree writing to the
# mission folder of the main checkout). Default: the S2 mission, as before.
EVIDENCE = Path(os.environ.get("AMU_EVIDENCE") or PROJECT / "docs" / "missions" / "2026-12-07-s2-poc" / "evidence")
RUNS_EVIDENCE = EVIDENCE / "runs"
ADDON_SRC = PROJECT / "addon"
DRIVER_SRC = PROJECT / "harness" / "driver_addon"
HOME = Path.home()

DISPLAY = ":72"
XVFB_SCREEN = "1920x1080x24"

ANKI_BINARIES: dict[str, Path] = {
    "26.09.5": Path("/usr/local/share/anki/anki"),
    "26.11b1": SCRATCH / "anki-26.11b1" / "anki",
}
