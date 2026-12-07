"""Reviewer and deck-browser actions through real X input, with DevTools observation only."""

from __future__ import annotations

import json
import time
from typing import Any

from harness.session import Session

CARD_KIND_JS = """(() => {
  const qa = document.getElementById('qa'); if (!qa) return null;
  const kind = qa.querySelector('#image-occlusion-container') ? 'IO'
    : qa.querySelector('#kard') ? 'HV'
    : qa.querySelector('#typeans') ? 'TY'
    : qa.querySelector('.cloze') ? 'CL'
    : 'B/BR';
  return {kind, cls: document.body.className, text: qa.innerText.slice(0, 80)};
})()"""

BOTTOM_STATE_JS = """(() => {
  const ans = document.getElementById('ansbut');
  const eases = [...document.querySelectorAll('[data-ease]')].map(b => b.dataset.ease);
  const a = document.activeElement;
  return {question: !!ans, eases, active: a ? (a.dataset.ease || a.id || a.tagName) : null,
          hasFocus: document.hasFocus()};
})()"""


def bottom_state(s: Session) -> dict[str, Any]:
    """Return the reviewer bottom bar state (question/answer, focused element)."""
    return s.eval("bottom", BOTTOM_STATE_JS)


def focus_report(s: Session) -> dict[str, Any]:
    """Which page has DOM focus and which element is active in each (reviewer and bottom bar)."""
    js = "({focus: document.hasFocus(), active: document.activeElement ? (document.activeElement.dataset.ease"
    js += " || document.activeElement.id || document.activeElement.tagName) : null})"
    # data-ease values are '1'..'4'; ids/tags are never purely numeric, so a digit means an answer button.
    return {"reviewer": s.eval("reviewer", js), "bottom": s.eval("bottom", js)}


def wait_question(s: Session, timeout: float = 20) -> dict[str, Any]:
    """Wait until the reviewer shows a question; return the card kind probe."""
    s.wait_for(lambda: bottom_state(s)["question"], timeout, "question side")
    s.wait_for(lambda: s.eval("reviewer", CARD_KIND_JS) is not None, timeout, "card rendered")
    time.sleep(0.4)
    return s.eval("reviewer", CARD_KIND_JS)


def wait_answer(s: Session, timeout: float = 20) -> dict[str, Any]:
    """Wait until the answer buttons are shown."""
    s.wait_for(lambda: len(bottom_state(s)["eases"]) >= 2, timeout, "answer side")
    time.sleep(0.4)
    return bottom_state(s)


def click_deck(s: Session, name: str) -> None:
    """Click a deck name link in the deck browser (real mouse click through XTEST)."""
    r = s.eval(
        "deckbrowser",
        "(() => { const a = [...document.querySelectorAll('a.deck')].find(e => e.textContent.trim() === %s);"
        " if (!a) return null; a.scrollIntoView({block: 'center'}); const b = a.getBoundingClientRect();"
        " return {x: b.left + b.width / 2, y: b.top + b.height / 2}; })()" % json.dumps(name),
    )
    if r is None:
        raise KeyError(f"deck {name} not found")
    ox, oy = s.page_origin("deckbrowser")
    s.x.click(int(ox + r["x"]), int(oy + r["y"]))


def open_deck_and_study(s: Session, name: str) -> dict[str, Any]:
    """Deck browser -> click deck -> overview -> click 'Study Now' -> first question."""
    click_deck(s, name)
    s.wait_for(lambda: "overview" in s.roles(), 20, "overview")
    time.sleep(0.8)
    x, y = s.element_screen_xy("overview", "#study")
    s.x.click(x, y)
    return wait_question(s)
