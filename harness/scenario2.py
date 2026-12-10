"""Scenario 2 (review only): answer exactly 20 cards with native keys.

8 with keys 1-4 (two each), 6 with Space after Show answer, 3 with Tab then Enter, 3 after a mouse
click on the card area outside the answer buttons then Space. Show answer uses Enter on the question
side for every card (Space would type into a type-in answer box).
Usage: uv run python -m harness.scenario2 <run> <native|addon> [deck]
"""

from __future__ import annotations

import json
import sys
import time

from harness import snapshot
from harness.paths import ADDON_SRC, FIXTURES
from harness.reviewer_driver import (
    CARD_KIND_JS,
    focus_report,
    open_deck_and_study,
    wait_answer,
    wait_question,
)
from harness.session import Session

PLAN: list[tuple[str, str]] = (
    [("key", k) for k in "12341234"]
    + [("space", "")] * 6
    + [("tab-enter", "4"), ("tab-enter", "2"), ("tab-enter", "1")]
    + [("click-space", "")] * 3
)


def run(run_name: str, mode: str, theme: str = "light", version: str = "26.09.5", deck: str = "Python") -> dict:
    """Execute scenario 2 on a fresh fixture copy; return the run summary."""
    addons = {"anki_tipunchlabs_ui": ADDON_SRC} if mode == "addon" else None
    with Session(run_name, FIXTURES / "F" / "collection.anki2", addons=addons, theme=theme, version=version) as s:
        return _drive(s, run_name, mode, deck)


def _drive(s: Session, run_name: str, mode: str, deck: str) -> dict:
    """Drive scenario 2 inside an open session."""
    s.start()
    s.shot("00-deckbrowser")
    first = open_deck_and_study(s, deck)
    s.log("first-question", card=first)
    for i, (action, key) in enumerate(PLAN, start=1):
        card = s.eval("reviewer", CARD_KIND_JS) if i > 1 else first
        s.pointer_home()
        s.shot(f"step{i:02d}-{card['kind'].replace('/', '')}-q")
        s.x.key("Return")
        wait_answer(s)
        s.shot(f"step{i:02d}-{card['kind'].replace('/', '')}-a")
        observed_focus = focus_report(s)
        if action == "key":
            s.x.key(key)
            expected = int(key)
        elif action == "space":
            observed_focus = focus_report(s)
            s.x.key("space")
            expected = None
        elif action == "tab-enter":
            presses = 0
            while presses < 14:
                s.x.key("Tab")
                presses += 1
                time.sleep(0.35)
                observed_focus = focus_report(s)
                if observed_focus["bottom"]["active"] == key:
                    break
            observed_focus["tab_presses"] = presses
            s.shot(f"step{i:02d}-tab-focus-ease{key}")
            s.x.key("Return")
            expected = int(key) if observed_focus["bottom"]["active"] == key else None
        else:
            ox, oy = s.page_origin("reviewer")
            s.x.click(ox + 12, oy + 12)
            time.sleep(0.4)
            observed_focus = focus_report(s)
            s.pointer_home()
            s.x.key("space")
            expected = None
        s.log(
            "answered",
            step=i,
            action=action,
            key=key,
            card=card,
            focus_before_key=observed_focus,
            expected_ease=expected,
        )
        if i < len(PLAN):
            wait_question(s)
    time.sleep(1.0)
    s.shot("99-after")
    code = s.quit()
    doc = s.snapshot("end")
    base_doc = json.loads((FIXTURES / "F" / "snapshot-fixture.json").read_text())
    effect = snapshot.net_effect(base_doc, doc)
    tail = doc["state"]["_revlog_tail_informative"][-len(PLAN) :]
    summary_eases = [e for _, _, e in tail]
    fx = base_doc["state"]
    nid_of = {c["id"]: c["nid"] for c in fx["cards"]}
    mid_of = {n["id"]: n["mid"] for n in fx["notes"]}
    nt_name = {m["id"]: m["name"] for m in fx["notetypes"]}
    step_types = [nt_name[mid_of[nid_of[cid]]] for _, cid, _ in tail]
    summary = {
        "eases_in_order": summary_eases,
        "note_types_in_order": step_types,
        "plan": PLAN,
        "run": run_name,
        "theme": s.theme,
        "mode": mode,
        "deck": deck,
        "exit_code": code,
        "logical_sha256": doc["logical_sha256"],
        "net_effect": effect,
    }
    (s.out / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    out = run(sys.argv[1], sys.argv[2], *sys.argv[3:5])
    print(json.dumps({k: v for k, v in out.items() if k != "net_effect"}, indent=2))
    print(json.dumps({k: v for k, v in out["net_effect"].items() if not k.startswith("changed_card")}, indent=2))
