"""Investigate how keyboard focus reaches the answer buttons (native or add-on), without answering."""

from __future__ import annotations

import json
import sys
import time

from harness.paths import ADDON_SRC, FIXTURES
from harness.reviewer_driver import open_deck_and_study, wait_answer
from harness.session import Session

JS = (
    "({focus: document.hasFocus(), active: document.activeElement ? (document.activeElement.dataset.ease"
    " ? 'ease' + document.activeElement.dataset.ease : document.activeElement.id || document.activeElement.tagName)"
    " : null})"
)


def probe(s: Session) -> dict:
    """Focus state of toolbar, reviewer and bottom bar pages."""
    return {r: s.eval(r, JS) for r in ("toolbar", "reviewer", "bottom")}


def main(run: str, mode: str) -> None:
    """Show answer, then Tab x6 and Shift+Tab x6, recording focus after each press."""
    addons = {"anki_tipunchlabs_ui": ADDON_SRC} if mode == "addon" else None
    with Session(run, FIXTURES / "F" / "collection.anki2", addons=addons) as s:
        s.start()
        open_deck_and_study(s, "Python")
        s.pointer_home()
        s.x.key("Return")
        wait_answer(s)
        rows = [("start", probe(s))]
        for i in range(6):
            s.x.key("Tab")
            time.sleep(0.4)
            rows.append((f"tab{i + 1}", probe(s)))
        for i in range(6):
            s.x.key("shift+Tab")
            time.sleep(0.4)
            rows.append((f"shift-tab{i + 1}", probe(s)))
        (s.out / "tab-probe.json").write_text(json.dumps(rows, indent=1))
        for name, r in rows:
            print(name, json.dumps(r))
        s.x.key("Escape")
        s.quit()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
