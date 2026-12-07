"""S3b offline comparison of the native and add-on reports (AC2, AC3, AC4, R8).

AC3: on every captured card page (six note types, both sides, both themes), the add-on page must equal the
native one: native variables, body colours and classes, html/body inline styles, #qa template output and
#qa styles (hashes). Only the add-on's own script and link lists may differ.
AC2: each driven shortcut must show the same native effect in both runs (same `ok` and the same before/after
state), and every `ok` must be true.
Usage: uv run python -m harness.s3b_compare <native s3b-report.json> <addon s3b-report.json> <out.json>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ADDON_ONLY = ("amuLinks", "amuScripts")


def card_pages(rep: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Captured card-page probes keyed by '<theme>/<note type>/<side>'."""
    out = {}
    for theme in ("light", "dark"):
        for step in rep.get(f"{theme}-walk", {}).get("steps", []):
            if step.get("captured"):
                for side in ("question", "answer"):
                    out[f"{theme}/{step['notetype']}/{side}"] = step[side]["card_page"]
    for side in ("question", "answer"):
        if "reviewer-off" in rep:
            out[f"reviewer-off/{side}"] = rep["reviewer-off"][side]["card_page"]
    return out


def compare_cards(n: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    """AC3: per captured card page, the fields that differ (add-on lists excepted)."""
    cn, ca = card_pages(n), card_pages(a)
    diffs = {}
    for key in sorted(set(cn) | set(ca)):
        if key not in cn or key not in ca:
            diffs[key] = ["missing in one run"]
            continue
        bad = [k for k in sorted(set(cn[key]) | set(ca[key])) if k not in ADDON_ONLY and cn[key].get(k) != ca[key].get(k)]
        if bad:
            diffs[key] = bad
    return {"pages": len(cn), "differences": diffs}


def compare_shortcuts(n: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    """AC2: driven shortcuts, same effect in both runs and the expected native effect observed."""
    sn, sa = n.get("shortcuts", []), a.get("shortcuts", [])
    rows = []
    for i, (x, y) in enumerate(zip(sn, sa, strict=False)):
        same = all(x.get(k) == y.get(k) for k in ("shortcut", "key", "ok", "before", "after", "new_windows", "last_ease"))
        rows.append({"i": i, "shortcut": x["shortcut"], "native_ok": x["ok"], "addon_ok": y["ok"], "same_effect": same})
    return {
        "driven": len(sa),
        "same_count": len(sn) == len(sa),
        "all_ok": bool(rows) and all(r["native_ok"] and r["addon_ok"] and r["same_effect"] for r in rows),
        "rows": rows,
    }


def main(argv: list[str]) -> int:
    n, a = (json.loads(Path(p).read_text()) for p in argv[1:3])
    out = {"ac3_card_pages": compare_cards(n, a), "ac2_shortcuts": compare_shortcuts(n, a)}
    Path(argv[3]).write_text(json.dumps(out, indent=2, ensure_ascii=False))
    c, s = out["ac3_card_pages"], out["ac2_shortcuts"]
    print(f"AC3 card pages compared={c['pages']} differing={len(c['differences'])}")
    print(f"AC2 shortcuts driven={s['driven']} same_count={s['same_count']} all_ok={s['all_ok']}")
    return 0 if not c["differences"] and s["all_ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
