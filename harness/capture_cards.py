"""Capture native reviewer pages (question and answer) for each note type, for the Playwright V3 fixtures.
Answers with key 3 to advance; a disposable base, native only.
Usage: uv run python -m harness.capture_cards <run> <light|dark>
"""

from __future__ import annotations

import sys
from pathlib import Path

from harness.paths import FIXTURES, PROJECT
from harness.reviewer_driver import open_deck_and_study, wait_answer, wait_question
from harness.scenario1 import CAPTURE_JS
from harness.session import Session

KINDS = {"B": "basic", "B/BR": "basic", "BR": "basic", "CL": "cloze", "TY": "typein", "IO": "io", "HV": "heavy"}


def main(run: str, theme: str) -> None:
    """Walk the Python queue until every note type has been captured on both sides."""
    dest = PROJECT / "tests" / "fixtures" / "pages"
    seen: set[str] = set()
    with Session(run, FIXTURES / "F" / "collection.anki2", theme=theme) as s:
        s.start()
        card = open_deck_and_study(s, "Python")
        for _ in range(20):
            kind = KINDS.get(card["kind"], card["kind"].lower().replace("/", ""))
            s.pointer_home()
            if kind not in seen:
                q = s.eval("reviewer", CAPTURE_JS)
            s.x.key("Return")
            wait_answer(s)
            if kind not in seen:
                a = s.eval("reviewer", CAPTURE_JS)
                Path(dest / f"{theme}-reviewer-question-{kind}.html").write_text(q)
                Path(dest / f"{theme}-reviewer-answer-{kind}.html").write_text(a)
                seen.add(kind)
                print("captured", kind)
            s.x.key("3")
            card = wait_question(s)
        s.quit()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
