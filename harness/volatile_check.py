"""Unfiltered N vs N comparison: normalize two exited native bases with NO volatile exclusion and list
every differing path, to justify each exclusion of harness.snapshot. Also reports mtime/usn columns.
Usage: uv run python -m harness.volatile_check <profile-dir-a> <profile-dir-b>
"""

from __future__ import annotations

import sqlite3
import sys
import tempfile
from pathlib import Path

from harness import snapshot
from harness.paths import SCRATCH


def raw(profile: Path) -> dict:
    """Normalize a copy with every exclusion disabled; add the mtime/usn columns the normalizer drops."""
    keys, prefixes = snapshot.VOLATILE_CONFIG_KEYS, snapshot.VOLATILE_CONFIG_PREFIXES
    common, data = snapshot.VOLATILE_DECK_COMMON, snapshot.VOLATILE_CARD_DATA_KEYS
    snapshot.VOLATILE_CONFIG_KEYS, snapshot.VOLATILE_CONFIG_PREFIXES = set(), ()
    snapshot.VOLATILE_DECK_COMMON, snapshot.VOLATILE_CARD_DATA_KEYS = set(), set()
    try:
        (SCRATCH / "snap-tmp").mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=SCRATCH / "snap-tmp") as tmp:
            snapshot.copy_collection(profile, Path(tmp))
            db = Path(tmp) / "collection.anki2"
            state = snapshot.normalize(db)
            con = sqlite3.connect(str(db))
            con.create_collation("unicase", lambda x, y: (x.lower() > y.lower()) - (x.lower() < y.lower()))
            state["_mtimes"] = {
                "col.mod": con.execute("select mod from col").fetchone()[0],
                "cards.mod_usn": con.execute("select id, mod, usn from cards order by id").fetchall(),
                "notes.mod_usn": con.execute("select id, mod, usn from notes order by id").fetchall(),
                "revlog.id_time": con.execute("select cid, id, time from revlog order by id").fetchall(),
                "decks.mtime_usn": con.execute("select id, mtime_secs, usn from decks order by id").fetchall(),
                "config.mtime_usn": con.execute("select key, mtime_secs, usn from config order by key").fetchall(),
            }
            con.close()
    finally:
        snapshot.VOLATILE_CONFIG_KEYS, snapshot.VOLATILE_CONFIG_PREFIXES = keys, prefixes
        snapshot.VOLATILE_DECK_COMMON, snapshot.VOLATILE_CARD_DATA_KEYS = common, data
    return state


def main(a: str, b: str) -> int:
    """Print differing paths grouped by prefix."""
    sa, sb = raw(Path(a)), raw(Path(b))
    sa.pop("_revlog_tail_informative", None)
    sb.pop("_revlog_tail_informative", None)
    diffs: list[str] = []
    snapshot._diff(sa, sb, "", diffs, limit=100000)
    groups: dict[str, int] = {}
    for d in diffs:
        key = d.split(":")[0]
        parts = [p.split("[")[0] for p in key.strip(".").split(".")]
        g = ".".join(parts[:2]) if parts[0] != "config" else f"config.{parts[1]}"
        if parts[0] == "decks" and len(parts) > 2:
            g = "decks." + ".".join(parts[1:3]).split("[")[0]
        groups[g] = groups.get(g, 0) + 1
    for g, n in sorted(groups.items()):
        print(f"{n:6d}  {g}")
    for d in diffs:
        if d.startswith((".config", ".decks", ".cards")) and "_mtimes" not in d:
            print("   ", d[:160])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
