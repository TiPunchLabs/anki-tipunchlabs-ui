"""S4a verdict over the s4a_check reports (native, addon, fr): pure functions, no Anki.

Usage: uv run python -m harness.s4a_judge <native.json> <addon.json> <fr.json> <out.json>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

EXTRAS = ("session_progress", "review_header", "shortcuts_help", "mark_star")
SCREENS = ("light-q", "light-a", "dark-q", "dark-a")
PROGRESS_DELTAS = {
    "open": 0,
    "good-1": 1,
    "good-2": 2,
    "good-3": 3,
    "undo-answer": 2,
    "again": 3,
    "bury": 3,
    "undo-bury": 3,
}
MARKS = (("mark-0", False), ("mark-click", True), ("mark-star-key", False), ("mark-undo", True), ("mark-star-key-2", False))
HELP_ROWS = 40  # 42 keys: Space / Enter and r / F5 share a row
CARD_SCRIPTS = {"ground.js", "probe.js"}  # the reviewer feature's read-only reporters (S3b R8, probe)
VISIBLE = {"review_header": ("deck", "counts"), "session_progress": ("progress",), "mark_star": ("mark",)}
FR = {
    "window": "Anki TiPunchLabs UI : raccourcis",
    "title": "RACCOURCIS",
    "button": "Raccourcis (?)",
    "row": "Afficher la réponse",
    "star": "Marquer la note (*)",
    "detail": "restantes dans cette séance",
}


def _p(rep: dict[str, Any], name: str) -> dict[str, Any]:
    return (rep.get("probes") or {}).get(name) or {}


def geometry(p: dict[str, Any]) -> tuple[Any, Any, Any]:
    """Toolbar and bottom-bar heights and the card viewport of one probe."""
    return (
        p.get("toolbar", {}).get("innerHeight"),
        p.get("bottom", {}).get("innerHeight"),
        p.get("card", {}).get("viewport"),
    )


def check_geometry(a: dict[str, Any]) -> list[str]:
    """The extras leave the bars' heights and the card viewport as they are without them (the themed bars differ
    from native ones already: S3b reservation R2, judged by the S3b comparator)."""
    out = []
    # Same window size, both toolbars drawn after a config save: the startup draw can differ by a pixel from a
    # redraw whatever the extras, so all-off is compared with the restored all-on entry.
    off, on = _p(a, "kill-all-entry"), _p(a, "kill-restored")
    if not off or not on or geometry(off) != geometry(on):
        out.append(f"all extras off: geometry {geometry(off)} != on {geometry(on)}")
    return out


def check_screens(a: dict[str, Any]) -> list[str]:
    """Every extra drawn on question and answer, with Anki's figures; nothing on the card page."""
    out = []
    for name in SCREENS:
        p = _p(a, name)
        t, o, b, c = p.get("toolbar", {}), p.get("oracle", {}), p.get("bottom", {}), p.get("card", {})
        if not p:
            out.append(f"{name}: not probed")
            continue
        if not all((t.get("visible") or {}).values()) or len(t.get("visible") or {}) != 4:
            out.append(f"{name}: toolbar extras not all visible {t.get('visible')}")
        if t.get("deck") != (o.get("deck") or "").replace("::", " / "):
            out.append(f"{name}: deck {t.get('deck')!r} != {o.get('deck')!r}")
        if t.get("counts") != [str(x) for x in o.get("counts") or []]:
            out.append(f"{name}: counts {t.get('counts')} != oracle {o.get('counts')}")
        if name.endswith("-q") and [x for x in b.get("ansCounts") or []] != t.get("counts"):
            out.append(f"{name}: counts {t.get('counts')} != Show answer {b.get('ansCounts')}")
        if t.get("overflowX"):
            out.append(f"{name}: toolbar overflows")
        if not b.get("help"):
            out.append(f"{name}: no help button")
        elif not (b["help"].get("editRow") and b["help"].get("inside")):
            out.append(f"{name}: help button off Edit's row or clipped {b['help']}")
        if c.get("amuLinks") or set(c.get("amuScripts") or []) - CARD_SCRIPTS or c.get("amuNodes"):
            out.append(f"{name}: card page carries add-on content {c}")
    return out


def check_progress(a: dict[str, Any]) -> list[str]:
    """Done = today's answers since the review screen opened (undo counts down), remaining = queue counts."""
    out = []
    d0 = _p(a, "progress-open").get("toolbar", {}).get("done")
    s0 = _p(a, "progress-open").get("skips", 0)
    if d0 is None:
        return ["progress not probed"]
    for step, delta in PROGRESS_DELTAS.items():
        p = _p(a, f"progress-{step}")
        t, o = p.get("toolbar", {}), p.get("oracle", {})
        want_done = (o.get("studied_today") or 0) - (o.get("baseline") or 0)
        # type-in cards skipped with Good on the way are answers too
        expected = d0 + delta + p.get("skips", 0) - s0
        if t.get("done") != want_done or t.get("done") != expected:
            out.append(f"{step}: done {t.get('done')} (oracle {want_done}, expected {expected})")
        if t.get("remaining") != sum(o.get("counts") or []):
            out.append(f"{step}: remaining {t.get('remaining')} != queue {o.get('counts')}")
        if t.get("progress") != f"{t.get('done')} / {(t.get('done') or 0) + (t.get('remaining') or 0)}":
            out.append(f"{step}: label {t.get('progress')!r}")
    return out


def check_mark(n: dict[str, Any], a: dict[str, Any]) -> list[str]:
    """Star = the note's marked tag through click, `*` and undo; Space works after the click. The native run (`*`
    only) gives the same tag sequence, and Anki's own card-page star is the same in both runs (Anki does not redraw
    it after an undo; that stays native)."""
    out = []
    for name, want in MARKS:
        pa, pn = _p(a, name), _p(n, name)
        star = (pa.get("toolbar", {}).get("star") or {}).get("pressed")
        if pa.get("oracle", {}).get("marked") is not want or star != str(want).lower():
            out.append(f"{name}: marked {pa.get('oracle', {}).get('marked')} star {star}, expected {want}")
        if pa.get("card", {}).get("nativeStar") != pn.get("card", {}).get("nativeStar"):
            out.append(f"{name}: card-page star {pa.get('card', {}).get('nativeStar')} != native run")
        if pn.get("oracle", {}).get("marked") is not want:
            out.append(f"{name}: native run marked {pn.get('oracle', {}).get('marked')}, expected {want}")
    if a.get("space_after_star") is not True:
        out.append("Space did not show the answer right after the star click")
    return out


def check_help(n: dict[str, Any], a: dict[str, Any], title: str = "Anki TiPunchLabs UI: shortcuts") -> list[str]:
    """`?` opens the overlay and nothing else; every listed key is bound; Esc and the button work; natively `?`
    does nothing."""
    out = []
    h, hn = a.get("help") or {}, n.get("help") or {}
    new = sorted(set(h.get("windows_after") or []) - set(h.get("windows_before") or []))
    if not h.get("key_opened") or new != [title]:
        out.append(f"`?` opened {new}")
    if not h.get("unchanged"):
        out.append("`?` changed the review state")
    rows = sum(len(s.get("rows") or []) for s in (h.get("page") or {}).get("sections") or [])
    if rows != HELP_ROWS or len((h.get("page") or {}).get("sections") or []) != 4:
        out.append(f"help lists {rows} rows")
    if (h.get("oracle") or {}).get("help_unbound") != []:
        out.append(f"keys listed but not bound: {(h.get('oracle') or {}).get('help_unbound')}")
    for k in ("esc_closed", "space_after_close", "button_opened", "button_esc_closed"):
        if h.get(k) is not True:
            out.append(f"help {k} = {h.get(k)}")
    if (h.get("page") or {}).get("night") is not False or (h.get("page_dark") or {}).get("night") is not True:
        out.append("help page does not follow the theme")
    if hn.get("key_opened") or hn.get("windows_after") != hn.get("windows_before") or not hn.get("unchanged"):
        out.append(f"native `?` was not a no-op: {hn}")
    return out


def check_due_counts(n: dict[str, Any], a: dict[str, Any]) -> list[str]:
    """Show remaining card count off: Anki hides its counters, the header and progress follow; on: back."""
    out = []
    off, on = _p(a, "duecounts-off"), _p(a, "duecounts-on")
    if any(x is not None for x in off.get("bottom", {}).get("ansCounts") or [None]):
        out.append(f"native counters still shown with the preference off: {off.get('bottom', {}).get('ansCounts')}")
    vis = off.get("toolbar", {}).get("visible") or {}
    if vis.get("counts") or vis.get("progress") or not vis.get("deck") or not vis.get("mark"):
        out.append(f"preference off: toolbar {vis}")
    if not all((on.get("toolbar", {}).get("visible") or {}).values()):
        out.append(f"preference on again: toolbar {on.get('toolbar', {}).get('visible')}")
    nb = _p(n, "duecounts-off").get("bottom", {}).get("ansCounts")
    if nb != off.get("bottom", {}).get("ansCounts"):
        out.append(f"native counters {nb} != add-on run {off.get('bottom', {}).get('ansCounts')}")
    return out


def check_typein(n: dict[str, Any], a: dict[str, Any]) -> list[str]:
    out = []
    for label, r in (("addon", a), ("native", n)):
        t = r.get("typein") or {}
        if "?" not in (t.get("value") or "") or t.get("windows_after") != t.get("windows_before"):
            out.append(f"{label}: type-in `?` -> value {t.get('value')!r}, windows {t.get('windows_after')}")
    return out


def check_kill(a: dict[str, Any]) -> list[str]:
    """Each switch removes its own extra only; all off or reviewer off: nothing of the extras on the review screen."""
    out = []
    for extra in EXTRAS:
        p = _p(a, f"kill-{extra}")
        on, vis, bottom = p.get("oracle", {}).get("on"), p.get("toolbar", {}).get("visible") or {}, p.get("bottom", {})
        if on != sorted(set(EXTRAS) - {extra}):
            out.append(f"{extra} off: running {on}")
        for other, slots in VISIBLE.items():
            for slot in slots:
                if vis.get(slot) is (other == extra):
                    out.append(f"{extra} off: {slot} visible={vis.get(slot)}")
        if extra == "shortcuts_help":
            if bottom.get("help") or any("shortcuts" in w for w in p.get("help_key_windows") or []):
                out.append("help off: button or `?` still active")
        elif not bottom.get("help"):
            out.append(f"{extra} off: help button gone")
    live = _p(a, "kill-all-live")
    if live.get("oracle", {}).get("on") or live.get("toolbar", {}).get("slots") or live.get("bottom", {}).get("help"):
        out.append("all off (live): extras still present")
    if "review_extras.css" in live.get("toolbar", {}).get("amuLinks", []):
        out.append("all off (live): toolbar still loads review_extras.css")
    entry = _p(a, "kill-all-entry").get("bottom", {})
    if any("review_help" in x for x in entry.get("amuLinks", []) + entry.get("amuScripts", [])):
        out.append("all off (new review): bottom bar still loads the help button")
    rev = _p(a, "kill-reviewer-entry")
    if rev.get("oracle", {}).get("on") or rev.get("bottom", {}).get("amuLinks") or rev.get("toolbar", {}).get("slots"):
        out.append("reviewer off: extras or add-on sheets on the review screen")
    if _p(a, "kill-restored").get("oracle", {}).get("on") != sorted(EXTRAS):
        out.append("defaults restored: extras not all back")
    return out


def check_fr(f: dict[str, Any]) -> list[str]:
    """The add-on's own strings in French; the help rows and the star title are Anki's own French."""
    out = []
    h = f.get("help") or {}
    new = sorted(set(h.get("windows_after") or []) - set(h.get("windows_before") or []))
    if new != [FR["window"]]:
        out.append(f"window {new}")
    if (h.get("page") or {}).get("title") != FR["title"]:
        out.append(f"help title {(h.get('page') or {}).get('title')!r}")
    labels = [r[1] for s in (h.get("page") or {}).get("sections") or [] for r in s.get("rows") or []]
    if FR["row"] not in labels:
        out.append("help rows not in Anki's French")
    p = _p(f, "light-q")
    if (p.get("bottom", {}).get("help") or {}).get("title") != FR["button"]:
        out.append(f"button {(p.get('bottom', {}).get('help') or {}).get('title')!r}")
    if (p.get("toolbar", {}).get("star") or {}).get("title") != FR["star"]:
        out.append(f"star title {(p.get('toolbar', {}).get('star') or {}).get('title')!r}")
    if FR["detail"] not in (p.get("toolbar", {}).get("progressDetail") or ""):
        out.append(f"progress detail {p.get('toolbar', {}).get('progressDetail')!r}")
    out += [f"fr {x}" for x in check_screens(f)]
    return out


def judge(n: dict[str, Any], a: dict[str, Any], f: dict[str, Any]) -> dict[str, Any]:
    parts = {
        "geometry": check_geometry(a),
        "geometry_record": {
            "native": {k: geometry(_p(n, k)) for k in SCREENS},
            "addon": {k: geometry(_p(a, k)) for k in SCREENS},
            "addon_all_off": geometry(_p(a, "kill-all-entry")),
            "addon_all_on": geometry(_p(a, "kill-restored")),
        },
        "screens": check_screens(a),
        "progress": check_progress(a),
        "mark": check_mark(n, a),
        "help": check_help(n, a),
        "due_counts": check_due_counts(n, a),
        "typein": check_typein(n, a),
        "kill": check_kill(a),
        "fr": check_fr(f),
    }
    record = parts.pop("geometry_record")
    return {"ok": not any(parts.values()), "problems": parts, "geometry": record}


def main(argv: list[str]) -> int:
    reps = [json.loads(Path(p).read_text()) for p in argv[1:4]]
    res = judge(*reps)
    Path(argv[4]).write_text(json.dumps(res, indent=2, ensure_ascii=False))
    for k, v in res["problems"].items():
        print(f"{k}: {'ok' if not v else v}")
    print(f"S4A_OK={res['ok']}")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
