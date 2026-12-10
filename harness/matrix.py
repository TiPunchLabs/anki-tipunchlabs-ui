"""Visual matrix for the V1-V4 checklist: every screen and each of the six note types, at 1280x800
and 1920x1080, in one theme and one mode.

Walks the Python deck answering with key 3 until every note type has been seen on both sides.
The DOM cannot tell Basic from Basic (and reversed card) card 1, so note types are read after exit
from the revlog order (one review per step), as scenario 2 does, and the screenshots are renamed
with that type. With --write-fixtures (native mode), the first question/answer page of each type is
written to tests/fixtures/pages for the Playwright tests.
Usage: uv run python -m harness.matrix <run> <native|addon> <light|dark> [--write-fixtures]
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

from harness import snapshot
from harness.paths import ADDON_SRC, FIXTURES, PROJECT
from harness.reviewer_driver import click_deck, wait_answer, wait_question
from harness.scenario1 import CAPTURE_JS
from harness.session import Session

SIZES = ((1280, 800), (1920, 1080))
STEPS = 15
SLUG = {
    "Basic": "basic",
    "Basic (and reversed card)": "basicrev",
    "Basic (type in the answer)": "typein",
    "Cloze": "cloze",
    "Image Occlusion": "io",
    "AMU Heavy (AnKing-style)": "heavy",
}


def _both_sizes(s: Session, name: str) -> None:
    for w, h in SIZES:
        s.set_size(w, h)
        time.sleep(1.0)
        s.pointer_home()
        s.shot(f"{name}-{w}")
    s.set_size(*SIZES[0])
    time.sleep(0.6)


def run(run_name: str, mode: str, theme: str, write_fixtures: bool = False, version: str = "26.09.5") -> dict:
    """One session; returns and writes matrix.json (step -> note type, side, screenshots)."""
    addons = {"anki_tipunchlabs_ui": ADDON_SRC} if mode == "addon" else None
    pages: dict[int, dict[str, str]] = {}
    with Session(run_name, FIXTURES / "F" / "collection.anki2", addons=addons, theme=theme, version=version) as s:
        s.start()
        _both_sizes(s, "decks")
        click_deck(s, "Python")
        s.wait_for(lambda: "overview" in s.roles(), 20, "overview")
        time.sleep(1.0)
        _both_sizes(s, "overview")
        x, y = s.element_screen_xy("overview", "#study")
        s.x.click(x, y)
        wait_question(s)
        for i in range(1, STEPS + 1):
            _both_sizes(s, f"step{i:02d}-q")
            if mode == "native":
                pages[i] = {"question": s.eval("reviewer", CAPTURE_JS)}
            s.pointer_home()
            s.x.key("Return")
            wait_answer(s)
            _both_sizes(s, f"step{i:02d}-a")
            if mode == "native":
                pages[i]["answer"] = s.eval("reviewer", CAPTURE_JS)
            s.log("matrix-step", step=i)
            s.pointer_home()
            s.x.key("3")
            if i < STEPS:
                wait_question(s)
        time.sleep(1.0)
        s.pointer_home()
        s.x.key("d")
        s.wait_for(lambda: "deckbrowser" in s.roles(), 20, "deck browser")
        code = s.quit()
        doc = s.snapshot("end")
    fx = json.loads((FIXTURES / "F" / "snapshot-fixture.json").read_text())["state"]
    nid_of = {c["id"]: c["nid"] for c in fx["cards"]}
    mid_of = {n["id"]: n["mid"] for n in fx["notes"]}
    nt_name = {m["id"]: m["name"] for m in fx["notetypes"]}
    tail = doc["state"]["_revlog_tail_informative"][-STEPS:]
    types = [nt_name[mid_of[nid_of[cid]]] for _, cid, _ in tail]
    screens = s.out / "screens"
    steps: list[dict[str, Any]] = []
    for i, nt in enumerate(types, start=1):
        slug = SLUG[nt]
        files = []
        for side in ("q", "a"):
            for w, _h in SIZES:
                src = screens / f"step{i:02d}-{side}-{w}.png"
                dst = screens / f"step{i:02d}-{slug}-{side}-{w}.png"
                src.rename(dst)
                files.append(dst.name)
        steps.append({"step": i, "note_type": nt, "slug": slug, "screens": files})
    first = {}
    for st in steps:
        first.setdefault(st["slug"], st["step"])
    out = {
        "run": run_name,
        "mode": mode,
        "theme": theme,
        "version": version,
        "exit_code": code,
        "sizes": [f"{w}x{h}" for w, h in SIZES],
        "note_types_covered": sorted(first),
        "first_step_per_type": first,
        "steps": steps,
        "net_effect_reviews": snapshot.net_effect(
            json.loads((FIXTURES / "F" / "snapshot-fixture.json").read_text()), doc
        ).get("revlog_rows_delta"),
    }
    if write_fixtures and mode == "native":
        dest = PROJECT / "tests" / "fixtures" / "pages"
        for slug, i in first.items():
            Path(dest / f"{theme}-reviewer-question-{slug}.html").write_text(pages[i]["question"])
            Path(dest / f"{theme}-reviewer-answer-{slug}.html").write_text(pages[i]["answer"])
        out["fixtures_written"] = sorted(first)
    (s.out / "matrix.json").write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    r = run(args[0], args[1], args[2], "--write-fixtures" in sys.argv)
    print(json.dumps({k: v for k, v in r.items() if k != "steps"}, indent=2))
