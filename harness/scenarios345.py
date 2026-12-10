"""Scenarios 3 (mark, flag, edit), 4 (undo) and 5 (deck interactions), native keys and mouse only.

Usage: uv run python -m harness.scenarios345 <3|4|5> <run> <native|addon>
"""

from __future__ import annotations

import json
import sys
import time
from typing import Any

from harness import snapshot
from harness.paths import ADDON_SRC, FIXTURES
from harness.reviewer_driver import CARD_KIND_JS, click_deck, open_deck_and_study, wait_answer, wait_question
from harness.session import Session

INDICATORS_JS = """(() => { const v = id => { const e = document.getElementById(id);
  return e ? getComputedStyle(e).display !== 'none' && getComputedStyle(e).visibility !== 'hidden'
    && e.getBoundingClientRect().width > 0 : null; };
  return {mark: v('_mark'), flag: v('_flag'), flagClass: (document.getElementById('_flag') || {}).className || ''}; })()"""


def back_to_decks(s: Session) -> None:
    """Press 'd' (native shortcut) and wait for the deck list."""
    s.pointer_home()
    s.x.key("d")
    s.wait_for(lambda: "deckbrowser" in s.roles(), 20, "deck browser")
    time.sleep(0.8)


EDITOR = "Edit Current"


def close_editor(s: Session, idx: int, card: dict[str, Any]) -> None:
    """Close the legacy Edit Current window without change by clicking its native Close button.

    26.09.5 opens the legacy EditCurrent (QMainWindow, Svelte editor experiment off): Escape does
    nothing there; the window's only close control is the Close button of its button box, bottom
    right (qt/aqt/editcurrent_legacy.py @26.09.5). :72 has no window manager, so X keyboard focus
    stays on the main window and Ctrl+Return never reaches the editor; a mouse click does.
    Closure is checked on the X window list, not on DevTools targets.
    """
    s.wait_for(lambda: s.window_by_title(EDITOR) is not None, 20, "editor window")
    time.sleep(1.5)
    s.shot(f"s3-{idx}-editor-open")
    x, y, w, h = s.window_rect(s.window_by_title(EDITOR))
    s.log("editor-open", scenario=3, focused=s.x.focused_window_name(), editor_rect=[x, y, w, h])
    s.x.click(x + w - 54, y + h - 25)
    s.wait_for(lambda: s.window_by_title(EDITOR) is None, 20, "editor window closed")
    time.sleep(1.0)
    s.pointer_home()
    hx, hy = s.size[0] - 12, 30
    s.x.click(hx, hy)  # blank toolbar corner: gives X keyboard focus back to the main window
    time.sleep(0.5)
    s.wait_for(lambda: "reviewer" in s.roles(), 20, "reviewer after editor close")
    back = s.eval("reviewer", CARD_KIND_JS)
    s.log("editor-closed", scenario=3, windows_after=s.window_titles(), card_after=back, focused=s.x.focused_window_name())
    if EDITOR in s.window_titles() or back is None or back["text"] != card["text"]:
        raise RuntimeError(f"editor close not verified: {s.window_titles()} {back}")
    s.shot(f"s3-{idx}-editor-closed")


def scenario3(s: Session) -> None:
    """`*` on two cards, Ctrl+1 on one card, `e` then close the editor without change on one card."""
    for idx, (deck, key) in enumerate([("Anatomie", "*"), ("DevOps", "*"), ("Langues", "ctrl+1"), ("Python", "e")], start=1):
        card = open_deck_and_study(s, deck)
        s.pointer_home()
        before = s.eval("reviewer", INDICATORS_JS)
        s.x.key(key)
        time.sleep(1.5)
        if key == "e":
            close_editor(s, idx, card)
        after = s.eval("reviewer", INDICATORS_JS)
        s.shot(f"s3-{idx}-{deck}-after-{key.replace('+', '')}")
        s.log("action", scenario=3, deck=deck, key=key, card=card, indicators_before=before, indicators_after=after)
        back_to_decks(s)


def scenario4(s: Session) -> None:
    """Answer five cards, then press `u` twice."""
    keys = ["3", "3", "4", "2", "3"]
    card = open_deck_and_study(s, "DevOps")
    for i, key in enumerate(keys, start=1):
        s.pointer_home()
        s.x.key("Return")
        wait_answer(s)
        s.x.key(key)
        s.log("answered", scenario=4, step=i, key=key, card=card)
        card = wait_question(s)
    for j in (1, 2):
        s.pointer_home()
        s.x.key("u")
        time.sleep(1.5)
        card = wait_question(s)
        s.shot(f"s4-after-undo-{j}")
        s.log("undo", scenario=4, n=j, card=card)
    back_to_decks(s)


def _row_xy(s: Session, deck_name: str, selector: str) -> tuple[int, int]:
    r = s.eval(
        "deckbrowser",
        "(() => { const a = [...document.querySelectorAll('a.deck')].find(e => e.textContent.trim() === %s);"
        " if (!a) return null; const tr = a.closest('tr'); const e = %s ? tr.querySelector(%s) : a;"
        " if (!e) return null; const b = e.getBoundingClientRect();"
        " return {x: b.left + b.width / 2, y: b.top + b.height / 2}; })()"
        % (json.dumps(deck_name), json.dumps(bool(selector)), json.dumps(selector or "a")),
    )
    if r is None:
        raise KeyError(f"{deck_name} {selector} not found")
    ox, oy = s.page_origin("deckbrowser")
    return int(ox + r["x"]), int(oy + r["y"])


def _rows(s: Session) -> list[dict[str, Any]]:
    return s.eval(
        "deckbrowser",
        "[...document.querySelectorAll('tr.deck')].map(tr => ({name: tr.querySelector('a.deck').textContent.trim(),"
        " collapse: (tr.querySelector('a.collapse') || {}).textContent || ''}))",
    )


def scenario5(s: Session) -> None:
    """Expand and collapse a parent, open/close a gear menu, drag a sub-deck onto another parent, click to study."""
    s.log("rows", scenario=5, at="start", rows=_rows(s))
    s.x.click(*_row_xy(s, "Langues", "a.collapse"))
    time.sleep(1.5)
    s.log("rows", scenario=5, at="after-toggle-1", rows=_rows(s))
    s.shot("s5-1-langues-toggled")
    s.x.click(*_row_xy(s, "Python", ".gears"))
    time.sleep(1.2)
    s.shot("s5-2-gear-menu-open")
    s.x.key("Escape")
    time.sleep(0.8)
    s.shot("s5-3-gear-menu-closed")
    src = _row_xy(s, "Créole", "")
    dst = _row_xy(s, "DevOps", "")
    s.x.drag(src[0], src[1], dst[0], dst[1])
    time.sleep(2.0)
    s.log("rows", scenario=5, at="after-drag", rows=_rows(s))
    s.shot("s5-4-after-drag")
    s.x.click(*_row_xy(s, "Langues", "a.collapse"))
    time.sleep(1.5)
    s.log("rows", scenario=5, at="after-toggle-2", rows=_rows(s))
    s.shot("s5-5-langues-toggled-back")
    click_deck(s, "Anatomie")
    s.wait_for(lambda: "overview" in s.roles(), 20, "overview")
    time.sleep(1.0)
    s.shot("s5-6-overview")
    back_to_decks(s)


SCENARIOS = {"3": scenario3, "4": scenario4, "5": scenario5}


def run(which: str, run_name: str, mode: str) -> dict[str, Any]:
    """Run one scenario on a fresh fixture copy and summarize the net effect."""
    addons = {"anki_tipunchlabs_ui": ADDON_SRC} if mode == "addon" else None
    with Session(run_name, FIXTURES / "F" / "collection.anki2", addons=addons) as s:
        s.start()
        s.shot("00-start")
        SCENARIOS[which](s)
        s.shot("99-end")
        code = s.quit()
        doc = s.snapshot("end")
    fixture_doc = json.loads((FIXTURES / "F" / "snapshot-fixture.json").read_text())
    effect = snapshot.net_effect(fixture_doc, doc)
    summary = {
        "scenario": which,
        "run": run_name,
        "mode": mode,
        "exit_code": code,
        "logical_sha256": doc["logical_sha256"],
        "net_effect": effect,
    }
    (s.out / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    out = run(sys.argv[1], sys.argv[2], sys.argv[3])
    eff = {k: v for k, v in out["net_effect"].items() if k != "changed_card_ids"}
    print(json.dumps({**{k: v for k, v in out.items() if k != "net_effect"}, "net_effect": eff}, indent=2))
