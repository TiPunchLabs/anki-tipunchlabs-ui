"""Snapshot, normalize and compare the logical state of a disposable collection (S1 report section 12).

Snapshots are taken only after the instance has exited: the collection file and any -wal/-shm are
copied to a temporary folder and only the copy is opened. Byte checksums are informative only.
Usage:
  uv run python -m harness.snapshot take <profile-dir> <out.json>
  uv run python -m harness.snapshot compare <a.json> <b.json>
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path
from typing import Any

from anki import deck_config_pb2, decks_pb2, notetypes_pb2
from google.protobuf.json_format import MessageToDict

from harness.paths import SCRATCH

# Volatile items excluded from comparison (confirmed on native N vs N runs, see report).
VOLATILE_CONFIG_KEYS = {"curDeck", "activeDecks"}
VOLATILE_CONFIG_PREFIXES: tuple[str, ...] = ()
VOLATILE_DECK_COMMON = {"milliseconds_studied"}
VOLATILE_CARD_DATA_KEYS = {"lrt"}
LEARN_DUE_TOLERANCE_S = 300
CARD_COLS = "id, nid, did, ord, type, queue, due, ivl, factor, reps, lapses, left, odue, odid, flags, data"


def _pb(msg_cls: Any, blob: bytes) -> dict[str, Any]:
    msg = msg_cls.FromString(blob)
    return MessageToDict(msg, preserving_proto_field_name=True, always_print_fields_with_no_presence=False)


def copy_collection(profile_dir: Path, dest: Path) -> dict[str, str]:
    """Copy collection.anki2 with its -wal/-shm siblings; return byte sha256 (informative)."""
    hashes = {}
    for suffix in ("", "-wal", "-shm"):
        src = profile_dir / f"collection.anki2{suffix}"
        if src.exists():
            shutil.copy2(src, dest / src.name)
            hashes[src.name] = hashlib.sha256(src.read_bytes()).hexdigest()
    return hashes


def normalize(db_path: Path) -> dict[str, Any]:
    """Export the logical state of a collection copy into a JSON-able dict."""
    con = sqlite3.connect(str(db_path))
    con.create_collation(
        "unicase", lambda x, y: (x.casefold() > y.casefold()) - (x.casefold() < y.casefold())
    )
    con.row_factory = sqlite3.Row
    q = con.execute
    state: dict[str, Any] = {}
    tables = [r[0] for r in q("select name from sqlite_master where type='table' order by name")]
    state["row_counts"] = {t: q(f"select count(*) from {t}").fetchone()[0] for t in tables}
    state["col"] = [dict(r) for r in q("select crt, scm, ver from col")]
    state["notes"] = [dict(r) for r in q("select id, guid, mid, tags, flds, csum from notes order by id")]
    cards = []
    for r in q(f"select {CARD_COLS} from cards order by id"):
        d = dict(r)
        data = json.loads(d["data"]) if d["data"] else {}
        d["data"] = {k: v for k, v in data.items() if k not in VOLATILE_CARD_DATA_KEYS}
        cards.append(d)
    state["cards"] = cards
    revlog: dict[str, list[list[int]]] = {}
    for r in q("select cid, ease, type, ivl, lastIvl, factor from revlog order by id"):
        revlog.setdefault(str(r["cid"]), []).append(
            [r["ease"], r["type"], r["ivl"], r["lastIvl"], r["factor"]]
        )
    state["revlog"] = revlog
    state["_revlog_tail_informative"] = [
        [r[0], r[1], r[2]] for r in q("select id, cid, ease from revlog order by id desc limit 40")
    ][::-1]
    decks = []
    for r in q("select id, name, common, kind from decks order by id"):
        common = _pb(decks_pb2.Deck.Common, r["common"])
        for k in VOLATILE_DECK_COMMON:
            common.pop(k, None)
        decks.append(
            {
                "id": r["id"],
                "name": r["name"],
                "common": common,
                "kind": _pb(decks_pb2.Deck.KindContainer, r["kind"]),
            }
        )
    state["decks"] = decks
    state["deck_config"] = [
        {"id": r["id"], "name": r["name"], "config": _pb(deck_config_pb2.DeckConfig.Config, r["config"])}
        for r in q("select id, name, config from deck_config order by id")
    ]
    state["notetypes"] = [
        {"id": r["id"], "name": r["name"], "config": _pb(notetypes_pb2.Notetype.Config, r["config"])}
        for r in q("select id, name, config from notetypes order by id")
    ]
    state["fields"] = [
        {
            "ntid": r["ntid"],
            "ord": r["ord"],
            "name": r["name"],
            "config": _pb(notetypes_pb2.Notetype.Field.Config, r["config"]),
        }
        for r in q("select ntid, ord, name, config from fields order by ntid, ord")
    ]
    state["templates"] = [
        {
            "ntid": r["ntid"],
            "ord": r["ord"],
            "name": r["name"],
            "config": _pb(notetypes_pb2.Notetype.Template.Config, r["config"]),
        }
        for r in q("select ntid, ord, name, config from templates order by ntid, ord")
    ]
    state["tags"] = [
        dict(r) | {"config": (r["config"] or b"").hex()}
        for r in q("select tag, collapsed, config from tags order by tag")
    ]
    state["graves"] = [dict(r) for r in q("select oid, type from graves order by oid, type")]
    config = {}
    excluded = []
    for r in q("select key, val from config order by key"):
        key = r["key"]
        if key in VOLATILE_CONFIG_KEYS or key.startswith(VOLATILE_CONFIG_PREFIXES):
            excluded.append(key)
            continue
        val = r["val"]
        try:
            config[key] = json.loads(val)
        except (ValueError, UnicodeDecodeError):
            config[key] = bytes(val).hex()
    state["config"] = config
    state["excluded_config_keys"] = excluded
    con.close()
    return state


def canonical_hash(state: dict[str, Any]) -> str:
    """Hash of the normalized state with learning-queue dues coarsened to the tolerance bucket."""
    coarse = json.loads(json.dumps(state))
    coarse.pop("excluded_config_keys", None)
    coarse.pop("_revlog_tail_informative", None)
    for c in coarse["cards"]:
        if c["queue"] in (1, 4):
            c["due"] = "learn"
    return hashlib.sha256(json.dumps(coarse, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def take(profile_dir: Path, out: Path) -> dict[str, Any]:
    """Snapshot a profile folder of an exited instance into `out` (normalized JSON + hashes)."""
    tmp_root = SCRATCH / "snap-tmp"
    tmp_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=tmp_root) as tmp:
        hashes = copy_collection(profile_dir, Path(tmp))
        state = normalize(Path(tmp) / "collection.anki2")
    doc = {"byte_sha256_informative": hashes, "logical_sha256": canonical_hash(state), "state": state}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False))
    return doc


def _diff(a: Any, b: Any, path: str, out: list[str], limit: int = 200) -> None:
    if len(out) >= limit:
        return
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append(f"{path}.{k}: {'missing in A' if k not in a else 'missing in B'}")
            else:
                _diff(a[k], b[k], f"{path}.{k}", out, limit)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append(f"{path}: length {len(a)} != {len(b)}")
        for i, (x, y) in enumerate(zip(a, b, strict=False)):
            _diff(x, y, f"{path}[{i}]", out, limit)
    elif a != b:
        out.append(f"{path}: {a!r} != {b!r}")


def compare(a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    """Return differences between two normalized states (learning dues within tolerance ignored)."""
    sa, sb = json.loads(json.dumps(a["state"])), json.loads(json.dumps(b["state"]))
    for x in (sa, sb):
        x.pop("excluded_config_keys", None)
        x.pop("_revlog_tail_informative", None)
    cards_b = {c["id"]: c for c in sb["cards"]}
    for c in sa["cards"]:
        other = cards_b.get(c["id"])
        if other and c["queue"] in (1, 4) and other["queue"] == c["queue"]:
            if abs(int(c["due"]) - int(other["due"])) <= LEARN_DUE_TOLERANCE_S:
                other["due"] = c["due"]
    out: list[str] = []
    _diff(sa, sb, "", out)
    return out


def net_effect(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Summarize what changed between two snapshots of one run (fixture state -> end state)."""
    b, a = before["state"], after["state"]
    bc = {c["id"]: c for c in b["cards"]}
    changed_cards = [c["id"] for c in a["cards"] if bc.get(c["id"]) != c]
    bn = {n["id"]: n for n in b["notes"]}
    changed_notes = [n["id"] for n in a["notes"] if bn.get(n["id"]) != n]
    bd = {d["id"]: d for d in b["decks"]}
    changed_decks = [d["name"] for d in a["decks"] if bd.get(d["id"]) != d]
    flag_changes = {c["id"]: c["flags"] for c in a["cards"] if bc.get(c["id"], {}).get("flags") != c["flags"]}
    tag_changes = {
        n["id"]: (bn[n["id"]]["tags"], n["tags"])
        for n in a["notes"]
        if n["id"] in bn and bn[n["id"]]["tags"] != n["tags"]
    }
    return {
        "revlog_rows_delta": a["row_counts"]["revlog"] - b["row_counts"]["revlog"],
        "row_count_deltas": {
            t: a["row_counts"][t] - b["row_counts"].get(t, 0)
            for t in a["row_counts"]
            if a["row_counts"][t] != b["row_counts"].get(t, 0)
        },
        "cards_changed": len(changed_cards),
        "changed_card_ids": changed_cards,
        "notes_changed": changed_notes,
        "tag_changes": tag_changes,
        "flag_changes": flag_changes,
        "decks_changed": changed_decks,
        "deck_config_changed": a["deck_config"] != b["deck_config"],
        "notetypes_changed": a["notetypes"] != b["notetypes"]
        or a["templates"] != b["templates"]
        or a["fields"] != b["fields"],
        "config_changed_keys": sorted(
            k for k in set(a["config"]) | set(b["config"]) if a["config"].get(k) != b["config"].get(k)
        ),
    }


def main(argv: list[str]) -> int:
    """CLI entry point."""
    if argv[0] == "take":
        doc = take(Path(argv[1]), Path(argv[2]))
        print(doc["logical_sha256"])
        return 0
    if argv[0] == "compare":
        a = json.loads(Path(argv[1]).read_text())
        b = json.loads(Path(argv[2]).read_text())
        diffs = compare(a, b)
        print("\n".join(diffs) if diffs else "EQUAL")
        return 1 if diffs else 0
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
