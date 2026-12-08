"""Judge of the S4b live check (calendar heatmap): figures equal to Anki's Reviews graph, layout in both themes
and sizes, the switch, French strings, the Review Heatmap step-back, the background budget.

Usage: python -m harness.s4b_judge <native.json> <addon.json> <fr.json> <conflict.json> [out.json]
"""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

EXTRAS_BUDGET_MS = 300.0
WEEKS = 53
FR_TITLE = "Révisions · 12 mois"
FR_MONTHS = {"janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."}
EN_MONTHS = {"Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"}


def _days(today: date) -> int:
    return 52 * 7 + today.weekday() + 1


def check_figures(a: dict[str, Any]) -> list[str]:
    """Per-day counts = Anki's Reviews graph; the window ends on Anki's today and starts on a Monday."""
    out: list[str] = []
    h, o = a.get("heat") or {}, a.get("oracle") or {}
    v = h.get("values") or {}
    if h.get("ready") != "1" or h.get("state") != "ok":
        return [f"heatmap not ready: {h.get('ready')}/{h.get('state')}"]
    today = date.fromisoformat(o["today"])
    first = date.fromisoformat(v["first"])
    n = len(v.get("counts") or [])
    if n != _days(today) or first != today - timedelta(days=n - 1) or first.weekday() != 0:
        out.append(f"window: {n} days from {first}, today {today}")
    if v.get("counts") != o.get("counts"):
        diff = [i for i, (x, y) in enumerate(zip(v.get("counts") or [], o.get("counts") or [], strict=False)) if x != y]
        out.append(f"counts differ from the Reviews graph on {len(diff)} days, first {diff[:5]}")
    if not sum(o.get("counts") or []):
        out.append("oracle has no answers: vacuous")
    if h.get("days") != n or h.get("rows") != 7 or h.get("cols") != WEEKS:
        out.append(f"grid: {h.get('days')} cells, {h.get('cols')} x {h.get('rows')}")
    total, active = sum(v["counts"]), sum(1 for c in v["counts"] if c)
    if h.get("summary") != f"{total} reviews · {active} active days":
        out.append(f"summary {h.get('summary')!r}")
    if (h.get("titles") or [None])[-1] != f"{today.isoformat()} · {v['counts'][-1]}":
        out.append(f"last cell title {h.get('titles')}")
    return out


def check_screens(a: dict[str, Any], months: set[str] = EN_MONTHS) -> list[str]:
    """No horizontal overflow, square readable cells, months apart, under the 7-day band, distinct levels."""
    out: list[str] = []
    if not a.get("screens"):
        return ["no screens"]
    bgs = set()
    for name, sc in a["screens"].items():
        h = sc.get("heat")
        if not h:
            out.append(f"{name}: no heatmap")
            continue
        if h["right"] > h["box"][1] or h["scrollW"] > h["vw"]:
            out.append(f"{name}: overflow right {h['right']} box {h['box']} scroll {h['scrollW']}/{h['vw']}")
        if not h["cell"] or h["cell"][0] < 9 or abs(h["cell"][0] - h["cell"][1]) > 1:
            out.append(f"{name}: cell {h['cell']}")
        if h["monthOverlap"] or not set(h["months"]) <= months or len(h["months"]) < 11:
            out.append(f"{name}: months {h['months']} overlap={h['monthOverlap']}")
        if h["belowExtras"] is not True:
            out.append(f"{name}: heatmap not under the 7-day band")
        if len(set(h["levels"])) != 5:
            out.append(f"{name}: levels not distinct {h['levels']}")
        bgs.add((name.split("-")[0], h["bg"]))
        band = (sc.get("dash") or {}).get("band") or {}
        if band.get("max_gap") is not None and band["max_gap"] > 0.25 * band["vh"]:
            out.append(f"{name}: empty band {band['max_gap']} of {band['vh']}")
    if len({bg for _, bg in bgs}) < 2:
        out.append("light and dark heatmap backgrounds are the same")
    return out


def check_kill(a: dict[str, Any]) -> list[str]:
    """Switch off: no heatmap, the deck screen's other blocks and native rows unchanged; on again: back, ready."""
    k = a.get("kill") or {}
    out: list[str] = []
    before, off = k.get("before") or {}, (k.get("off") or {}).get("dash") or {}
    if (k.get("off") or {}).get("heat") is not None:
        out.append("switch off: heatmap still drawn")
    for f in ("head", "caption", "tiles", "rows", "studiedToday", "bodyClass", "bodyBg"):
        if before.get(f) != off.get(f):
            out.append(f"switch off: {f} changed")
    if (off.get("extras") or {}).get("ready") != "1":
        out.append("switch off: the 7-day band went too")
    on = k.get("on") or {}
    if on.get("ready") != "1" or on.get("state") != "ok":
        out.append(f"switch on: heatmap {on.get('ready')}/{on.get('state')}")
    return out


def check_budget(a: dict[str, Any]) -> list[str]:
    t = ((a.get("controller") or {}).get("timings") or {}).get("extras_ms") or {}
    if "heatmap" not in t or t.get("total") is None or t["total"] > EXTRAS_BUDGET_MS:
        return [f"background op timings {t}"]
    return []


def check_native(n: dict[str, Any]) -> list[str]:
    d = n.get("dashboard") or {}
    out = [] if n.get("heat") is None else ["native run shows a heatmap"]
    if d.get("amuLinks") or d.get("head"):
        out.append("native run has add-on traces")
    return out


def check_fr(f: dict[str, Any]) -> list[str]:
    """French: own title, summary, legend and month names (textContent: CSS may uppercase the title)."""
    out: list[str] = []
    h = f.get("heat") or {}
    if h.get("title") != FR_TITLE:
        out.append(f"title {h.get('title')!r}")
    v = h.get("values") or {}
    total, active = sum(v.get("counts") or []), sum(1 for c in v.get("counts") or [] if c)
    if h.get("summary") != f"{total} révisions · {active} jours actifs":
        out.append(f"summary {h.get('summary')!r}")
    if h.get("legend") != ["Moins", "Plus"]:
        out.append(f"legend {h.get('legend')}")
    out += [p for p in check_screens(f, FR_MONTHS) if "light and dark" not in p]
    return out


def check_conflict(c: dict[str, Any]) -> list[str]:
    ctl = c.get("controller") or {}
    out: list[str] = []
    if "Review Heatmap" not in ctl.get("conflicts", []) or ctl.get("stepped_back") != ["heatmap"]:
        out.append(f"conflict {ctl.get('conflicts')} stepped_back {ctl.get('stepped_back')}")
    if "deck_screen" not in ctl.get("active", []):
        out.append("the deck screen stepped back too")
    if c.get("heat") is not None:
        out.append("heatmap drawn next to Review Heatmap")
    d = c.get("dashboard") or {}
    if not d.get("head") or (d.get("extras") or {}).get("ready") != "1":
        out.append("rest of the deck screen missing")
    return out


def judge(n: dict[str, Any], a: dict[str, Any], f: dict[str, Any], c: dict[str, Any]) -> dict[str, Any]:
    problems = {
        "native": check_native(n),
        "figures": check_figures(a),
        "screens": check_screens(a),
        "kill": check_kill(a),
        "budget": check_budget(a),
        "fr": check_fr(f) + [p for p in check_figures(f) if not p.startswith("summary")],
        "conflict": check_conflict(c),
        "oracle_native": []
        if (n.get("oracle") or {}).get("counts") == (a.get("oracle") or {}).get("counts")
        else ["native and add-on runs see different Reviews graphs"],
    }
    timings = ((a.get("controller") or {}).get("timings") or {}).get("extras_ms")
    return {"ok": not any(problems.values()), "problems": problems, "timings": timings}


def main(argv: list[str]) -> int:
    docs = [json.loads(Path(p).read_text()) for p in argv[:4]]
    res = judge(*docs)
    for k, v in res["problems"].items():
        print(f"{k}: {'ok' if not v else v}")
    print(f"S4B_OK={res['ok']}")
    if len(argv) > 4:
        Path(argv[4]).write_text(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
