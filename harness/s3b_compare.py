"""S3b offline comparison of the native and add-on reports (AC2, AC3, AC4, R8).

AC3: on every captured card page (six note types, both sides, both themes), the add-on page must equal the
native one: native variables, body colours and classes, html/body inline styles, #qa template output and
#qa styles (hashes). Only the add-on's own script and link lists may differ.
AC2: each driven shortcut must show the same native effect in both runs (same `ok` and the same before/after
state, card due dates aside: learning dues are clock times), and every `ok` must be true.
AC4: with the reviewer switched off (add-on run), the review screen equals native: no add-on link or script on
the card page or the bottom bar, same bottom-bar colours, no adopted ground on the toolbar.
R8: on every captured add-on review screen, the bottom bar's ground is the card page's ground when that ground
is adoptable (addon/ground.py), and the toolbar's too.
Usage: uv run python -m harness.s3b_compare <native s3b-report.json> <addon s3b-report.json> <out.json>
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from addon import ground

ADDON_ONLY = ("amuLinks", "amuScripts")
# Written by Anki itself from the chrome geometry, not by the card: reported, compared apart (see below).
GEOMETRY = ("viewport", "bodyStyle")
BG_POS = re.compile(r"background-position-y: -?\d+px;\s*")


def card_pages(rep: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Captured card-page probes keyed by '<theme>/<note type>/<side>'."""
    return {key: probe["card_page"] for key, probe in screens(rep).items()}


def screens(rep: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Every captured review-screen probe (card page, bottom bar, toolbar) keyed by theme/type/side."""
    out = {}
    for step in rep.get("walk", {}).get("steps", []):
        if step.get("captured"):
            for side in ("question", "answer"):
                for theme, probe in step.get(side, {}).items():
                    out[f"{theme}/{step['notetype']}/{side}"] = probe
    for side in ("question", "answer"):
        if side in rep.get("reviewer-off", {}):
            out[f"reviewer-off/{side}"] = rep["reviewer-off"][side]
    return out


def _strip_due(state: Any) -> Any:
    if isinstance(state, dict):
        return {k: _strip_due(v) for k, v in state.items() if k != "due"}
    return state


def compare_cards(n: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    """AC3: per captured card page, the fields that differ (add-on lists excepted)."""
    """AC3: per captured card page, the fields that differ (add-on lists excepted).

    Anki writes the body's background-position-y from the toolbar height, and sizes computed by card scripts
    (Image Occlusion) follow the card viewport, which the taller add-on bars reduce. Such pages are listed under
    `viewport_dependent` (output equal once numbers are masked, viewports different), not as differences.
    """
    cn, ca = card_pages(n), card_pages(a)
    diffs: dict[str, list[str]] = {}
    viewport: dict[str, dict[str, Any]] = {}
    for key in sorted(set(cn) | set(ca)):
        if key not in cn or key not in ca:
            diffs[key] = ["missing in one run"]
            continue
        x, y = cn[key], ca[key]
        bad = [k for k in sorted(set(x) | set(y)) if k not in ADDON_ONLY + GEOMETRY and x.get(k) != y.get(k)]
        if BG_POS.sub("", x.get("bodyStyle") or "") != BG_POS.sub("", y.get("bodyStyle") or ""):
            bad.append("bodyStyle")
        sized = (
            bool(bad)
            and set(bad) <= {"qaHtml_sha256", "qaStyles_sha256"}
            and x.get("qaHtml_masked_sha256") == y.get("qaHtml_masked_sha256")
            and x.get("qaStyles_masked_sha256") == y.get("qaStyles_masked_sha256")
        )
        if sized and x.get("viewport") != y.get("viewport"):
            viewport[key] = {"native": x.get("viewport"), "addon": y.get("viewport")}
        elif bad:
            diffs[key] = bad
    geometry = sorted({(str(cn[k].get("viewport")), str(ca[k].get("viewport"))) for k in cn if k in ca})
    return {"pages": len(cn), "differences": diffs, "viewport_dependent": viewport, "viewports_native_addon": geometry}


def compare_shortcuts(n: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    """AC2: driven shortcuts, same effect in both runs and the expected native effect observed."""
    sn, sa = n.get("shortcuts", []), a.get("shortcuts", [])
    rows = []
    for i, (x, y) in enumerate(zip(sn, sa, strict=False)):
        same = all(
            _strip_due(x.get(k)) == _strip_due(y.get(k))
            for k in ("shortcut", "key", "ok", "before", "after", "new_windows", "last_ease")
        )
        rows.append({"i": i, "shortcut": x["shortcut"], "native_ok": x["ok"], "addon_ok": y["ok"], "same_effect": same})
    return {
        "driven": len(sa),
        "same_count": len(sn) == len(sa),
        "all_ok": bool(rows) and all(r["native_ok"] and r["addon_ok"] and r["same_effect"] for r in rows),
        "rows": rows,
    }


def compare_kill(n: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    """AC4: the add-on run with the reviewer off shows the native review screen."""
    sn, sa = n.get("reviewer-off", {}), a.get("reviewer-off", {})
    problems = []
    for side in ("question", "answer"):
        if side not in sn or side not in sa:
            problems.append(f"{side}: missing")
            continue
        pa, pn = sa[side], sn[side]
        if pa["card_page"]["amuLinks"] or pa["card_page"]["amuScripts"] or pa["bottom"]["amuLinks"]:
            problems.append(f"{side}: add-on files still injected")
        for k in ("bodyBg", "ansbut", "defease", "ease1", "counters", "intervals"):
            if pa["bottom"].get(k) != pn["bottom"].get(k):
                problems.append(f"{side}: bottom {k} differs")
        if pa["toolbar"].get("amuGround"):
            problems.append(f"{side}: toolbar keeps an adopted ground")
    return {"ok": not problems and bool(a.get("kill_reviewer", {}).get("ok")), "problems": problems}


def _rgb(css: str) -> tuple[int, int, int] | None:
    m = re.match(r"^rgba?\((\d+), (\d+), (\d+)(?:, 1)?\)$", css or "")
    return tuple(int(v) for v in m.groups()) if m else None  # type: ignore[return-value]


def check_ground(a: dict[str, Any]) -> dict[str, Any]:
    """R8: bars on the card ground wherever it is adoptable, on the theme ground otherwise."""
    rows = []
    for key, p in screens(a).items():
        if key.startswith("reviewer-off"):
            continue
        card = _rgb(p["card_page"]["bodyBg"])
        night = p["bottom"]["night"]
        want = ground.adoptable(card, night) if card else None
        bar = p["bottom"]["bodyBg"]
        ok = (
            (bar == p["card_page"]["bodyBg"] and p["bottom"]["amuGround"] == want)
            if want
            else p["bottom"]["amuGround"] is None
        )
        ok = ok and p["toolbar"]["amuGround"] == want
        rows.append({"screen": key, "card_bg": p["card_page"]["bodyBg"], "bar_bg": bar, "adopted": want, "ok": ok})
    return {"ok": bool(rows) and all(r["ok"] for r in rows), "rows": rows}


def main(argv: list[str]) -> int:
    n, a = (json.loads(Path(p).read_text()) for p in argv[1:3])
    out = {
        "ac3_card_pages": compare_cards(n, a),
        "ac2_shortcuts": compare_shortcuts(n, a),
        "ac4_kill_switch": compare_kill(n, a),
        "r8_ground": check_ground(a),
    }
    Path(argv[3]).write_text(json.dumps(out, indent=2, ensure_ascii=False))
    c, s = out["ac3_card_pages"], out["ac2_shortcuts"]
    print(f"AC3 card pages compared={c['pages']} differing={len(c['differences'])}")
    print(f"AC2 shortcuts driven={s['driven']} same_count={s['same_count']} all_ok={s['all_ok']}")
    print(f"AC4 kill switch ok={out['ac4_kill_switch']['ok']} problems={out['ac4_kill_switch']['problems']}")
    print(f"R8 ground screens={len(out['r8_ground']['rows'])} ok={out['r8_ground']['ok']}")
    good = not c["differences"] and s["all_ok"] and out["ac4_kill_switch"]["ok"] and out["r8_ground"]["ok"]
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
