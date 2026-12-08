"""S3c comparator: AC1 dashboard and bands, AC2 figures, AC3 actions, AC4 kill switch and conflict, AC5 timings.

Inputs are the s3c-report.json files of the native, add-on and conflict runs.
Usage: uv run python -m harness.s3c_compare <native.json> <addon.json> <conflict.json> <out.json>
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

MAX_BAND = 0.25  # V8: no empty vertical gap above a quarter of the view (deck screen and, since S3d, overview)
RENDER_BUDGET_MS = 50.0
EXTRAS_BUDGET_MS = 300.0
STUDIED = re.compile(r"Studied (\d+) cards? in ([\d.]+) (minutes|seconds|hours)")


def _studied(text: str | None) -> tuple[int, float] | None:
    """Cards and minutes from Anki's own 'studied today' sentence."""
    m = STUDIED.search(" ".join(re.sub(r"[\u2068\u2069]", "", text or "").split()))
    if not m:
        return None
    unit = {"minutes": 1.0, "seconds": 1 / 60, "hours": 60.0}[m.group(3)]
    return int(m.group(1)), float(m.group(2)) * unit


def _top_sums(dash: dict[str, Any], tops: list[list[Any]]) -> list[int]:
    ids = {str(t[0]) for t in tops}
    rows = [r for r in dash["rows"] if r[0] in ids]
    return [sum(r[2][i] for r in rows) for i in range(3)]


def figures(n: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    """AC2: tiles and 7-day indicators against Anki's own figures in the same instance."""
    o, d = a["oracle"], a["dashboard"]
    problems: list[str] = []
    today = d.get("today") or {}
    tiles = [int(today.get(k, -1)) for k in ("new", "learn", "review")]
    if tiles != o["due"]:
        problems.append(f"due tiles {tiles} != Anki {o['due']}")
    if _top_sums(d, o["top_decks"]) != o["due"]:
        problems.append("tiles != sum of the native top-level rows")
    native_today = _studied(o["studied_today"])
    if native_today is None or native_today[0] == 0:
        problems.append(f"studied today missing or zero: {o['studied_today']!r} (vacuous check)")
    elif int(today.get("cards", -1)) != native_today[0] or abs(float(today["seconds"]) / 60 - native_today[1]) > 0.06:
        problems.append(f"studied tile {today} != Anki {o['studied_today']!r}")
    ex = d.get("extras") or {}
    v = ex.get("values") or {}
    if ex.get("ready") != "1" or ex.get("state") != "ok":
        problems.append(f"extras not ready: {ex.get('ready')}/{ex.get('state')}")
    if v.get("activity") != o["activity"]:
        problems.append(f"activity {v.get('activity')} != Reviews graph {o['activity']}")
    if v.get("activity") and v["activity"][-1] != (native_today or (0,))[0]:
        problems.append("today's bar != studied today")
    if v.get("retention") != o["retention"]:
        problems.append(f"retention {v.get('retention')} != True retention week {o['retention']}")
    if v.get("mature") != o["mature"]:
        problems.append(f"mature {v.get('mature')} != deck searches {o['mature']}")
    spc = v.get("secs_per_card")
    if spc is None or v.get("estimate") != round(sum(o["due"]) * spc / 60):
        problems.append(f"estimate {v.get('estimate')} != due x pace")
    if n.get("oracle") != o:
        problems.append("Anki's own figures differ between the native and add-on runs")
    return {"ok": not problems, "problems": problems, "oracle": o, "tiles": d.get("tiles"), "extras": v}


def screens(n: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    """AC1: dashboard blocks on every deck-screen capture; empty bands, add-on against native."""
    rows, problems = [], []
    for key, p in a.get("screens", {}).items():
        if key.startswith("decks/"):
            gap = p["band"]["max_gap"]
            ok = bool(p["head"] and p["caption"] and len(p["tiles"]) == 4 and (p["extras"] or {}).get("ready") == "1")
            band_ok = gap is not None and gap <= MAX_BAND * p["band"]["vh"]
            nat = n.get("screens", {}).get(key, {}).get("band", {})
            rows.append(
                {
                    "screen": key,
                    "blocks": ok,
                    "max_gap": gap,
                    "vh": p["band"]["vh"],
                    "band_ok": band_ok,
                    "native_max_gap": nat.get("max_gap"),
                    "bg": p["bodyBg"],
                }
            )
            if not (ok and band_ok):
                problems.append(key)
        else:
            nat = n.get("screens", {}).get(key, {})
            gap = p.get("max_gap")
            band_ok = gap is not None and gap <= MAX_BAND * p["vh"]
            rows.append(
                {
                    "screen": key,
                    "top": p["top"],
                    "below": p["below"],
                    "max_gap": gap,
                    "vh": p["vh"],
                    "band_ok": band_ok,
                    "native_top": nat.get("top"),
                    "native_below": nat.get("below"),
                    "native_max_gap": nat.get("max_gap"),
                }
            )
            if not band_ok:
                problems.append(key)
    return {"ok": bool(rows) and not problems, "problems": problems, "rows": rows}


def _effect(row: dict[str, Any]) -> dict[str, Any]:
    a = row.get("after") or {}
    return {
        "state": a.get("state"),
        "current": a.get("current"),
        "collapsed": a.get("collapsed"),
        "new_windows": row.get("new_windows"),
        "popup": a.get("popup"),
    }


def actions(n: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    """AC3: each native action shows its expected effect in both runs, and the same effect."""
    na = {r["action"]: r for r in n.get("actions", [])}
    rows = []
    for r in a.get("actions", []):
        if r["action"] == "about (Tools menu)":
            rows.append({"action": r["action"], "addon_ok": r["ok"], "native_ok": None, "same_effect": None})
            continue
        x = na.get(r["action"], {})
        rows.append(
            {
                "action": r["action"],
                "native_ok": x.get("ok"),
                "addon_ok": r.get("ok"),
                "same_effect": _effect(x) == _effect(r),
                "effect": _effect(r),
            }
        )
    ok = bool(rows) and all(
        r["addon_ok"] and (r["native_ok"] is None or (r["native_ok"] and r["same_effect"])) for r in rows
    )
    return {"ok": ok, "rows": rows, "not_driven": a.get("not_driven"), "about": a.get("about")}


def kill_and_conflict(n: dict[str, Any], a: dict[str, Any], c: dict[str, Any]) -> dict[str, Any]:
    """AC4: deck_screen off -> the native deck screen; Modern Stats Dashboard enabled -> deck screen steps back."""
    problems: list[str] = []
    k, nk = a.get("after_kill") or {}, n.get("after_kill") or {}
    if k.get("amuLinks") or k.get("head") or k.get("today") or k.get("extras") or k.get("caption"):
        problems.append("kill: add-on traces left on the deck screen")
    for f in ("rows", "studiedToday", "bodyClass", "bodyBg"):
        if k.get(f) != nk.get(f):
            problems.append(f"kill: {f} differs from native")
    if not a.get("after_kill_toolbar"):
        problems.append("kill: the theme (still on) lost the toolbar")
    ctl, d = c.get("controller") or {}, c.get("dashboard") or {}
    if "Modern Stats Dashboard" not in ctl.get("conflicts", []) or ctl.get("stepped_back") != ["deck_screen"]:
        problems.append(f"conflict: not detected or no step-back {ctl}")
    if "deck_screen" in ctl.get("active", []) or d.get("amuLinks") or d.get("head"):
        problems.append("conflict: the deck screen is still the add-on's")
    if not c.get("toolbar_links") or "theme" not in ctl.get("active", []):
        problems.append("conflict: the theme stepped back too")
    if "Modern Stats Dashboard" not in ctl.get("notices_shown", []):
        problems.append("conflict: notice not recorded as shown")
    return {"ok": not problems, "problems": problems, "conflict_controller": ctl}


def timings(a: dict[str, Any]) -> dict[str, Any]:
    """AC5: main-thread render work and the background query, against their budgets."""
    t = (a.get("controller") or {}).get("timings", {})
    main = t.get("render_main_ms")
    extras = (t.get("extras_ms") or {}).get("total")
    ok = main is not None and extras is not None and main <= RENDER_BUDGET_MS and extras <= EXTRAS_BUDGET_MS
    return {
        "ok": ok,
        "render_main_ms": main,
        "budget_main_ms": RENDER_BUDGET_MS,
        "extras_ms": t.get("extras_ms"),
        "budget_extras_ms": EXTRAS_BUDGET_MS,
    }


def main(argv: list[str]) -> int:
    n, a, c = (json.loads(Path(p).read_text()) for p in argv[1:4])
    out = {
        "ac1_screens": screens(n, a),
        "ac2_figures": figures(n, a),
        "ac3_actions": actions(n, a),
        "ac4_kill_conflict": kill_and_conflict(n, a, c),
        "ac5_timings": timings(a),
    }
    Path(argv[4]).write_text(json.dumps(out, indent=2, ensure_ascii=False))
    for key, val in out.items():
        print(f"{key} ok={val['ok']} {val.get('problems', '')}")
    return 0 if all(v["ok"] for v in out.values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
