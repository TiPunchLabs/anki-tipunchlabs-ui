"""Build disposable Anki bases under scratch/s2-bases (seeded prefs, fixture copy, add-ons)."""

from __future__ import annotations

import os
import pickle
import random
import secrets
import shutil
import sqlite3
import time
from pathlib import Path

from harness.paths import BASES_ROOT

PROFILE = "test"
THEMES = {"light": 1, "dark": 2}


def new_key(run: str) -> str:
    """Return a fresh single-instance key with the mandatory `amu-s2-` prefix."""
    return f"amu-s2-{run}-{secrets.token_hex(4)}"


def seed_prefs(base: Path, theme: str = "light", lang: str = "en_US") -> None:
    """Write prefs21.db as upstream's e2e launcher does: no first run, no update checks, no sync."""
    meta = {
        "ver": 0,
        "updates": False,
        "created": int(time.time()),
        "id": random.randrange(0, 2**63),
        "lastMsg": 0,
        "suppressUpdate": True,
        "firstRun": False,
        "defaultLang": lang,
        "check_for_updates": False,
        "check_for_addon_updates": False,
        "theme": THEMES[theme],
    }
    profile = {
        "mainWindowGeom": None,
        "mainWindowState": None,
        "numBackups": 50,
        "lastOptimize": int(time.time()),
        "searchHistory": [],
        "syncKey": None,
        "syncMedia": False,
        "autoSync": False,
        "allowHTML": False,
        "importMode": 1,
        "lastColour": "#00f",
        "stripHTML": True,
        "deleteMedia": False,
    }
    conn = sqlite3.connect(str(base / "prefs21.db"))
    conn.execute("create table profiles (name text primary key collate nocase, data blob not null)")
    conn.execute("insert into profiles values ('_global', ?)", (pickle.dumps(meta, protocol=4),))
    conn.execute("insert into profiles values (?, ?)", (PROFILE, pickle.dumps(profile, protocol=4)))
    conn.commit()
    conn.close()


def make_base(
    run: str,
    fixture: Path | None,
    addons: dict[str, Path] | None = None,
    theme: str = "light",
    lang: str = "en_US",
) -> Path:
    """Create `scratch/s2-bases/<run>` with seeded prefs, software GL, fixture copy and add-on copies."""
    base = BASES_ROOT / run
    if base.exists():
        raise FileExistsError(f"base {base} already exists; runs are never reused")
    (base / PROFILE).mkdir(parents=True)
    seed_prefs(base, theme, lang)
    (base / "gldriver6").write_text("software")
    if fixture is not None:
        shutil.copy2(fixture, base / PROFILE / "collection.anki2")
        for sibling in ("collection.media", "collection.media.db2"):
            src = fixture.parent / sibling
            if src.is_dir():
                shutil.copytree(src, base / PROFILE / sibling)
            elif src.is_file():
                shutil.copy2(src, base / PROFILE / sibling)
    addons_dir = base / "addons21"
    addons_dir.mkdir()
    for name, src in (addons or {}).items():
        shutil.copytree(src, addons_dir / name, ignore=shutil.ignore_patterns("__pycache__", "meta.json"))
    return base


def listing(base: Path) -> list[str]:
    """Names and sizes of every entry under the base (no content read), sorted."""
    rows = []
    for root, dirs, files in os.walk(base):
        for d in dirs:
            p = Path(root, d)
            rows.append(f"d - {p.relative_to(base)}")
        for f in files:
            p = Path(root, f)
            rows.append(f"f {p.stat().st_size} {p.relative_to(base)}")
    return sorted(rows, key=lambda r: r.split(" ", 2)[2])
