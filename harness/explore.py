"""Load check (S2b): start with the add-on, visit deck list, overview, reviewer; screenshots + logs."""

from __future__ import annotations

import json
import sys
import time

from harness.paths import ADDON_SRC, FIXTURES
from harness.reviewer_driver import click_deck, wait_answer, wait_question
from harness.session import Session

CSS_PROBE = """(() => ({
  links: [...document.querySelectorAll('link[rel=stylesheet]')].map(l => l.getAttribute('href')),
  font: getComputedStyle(document.body).fontFamily,
  amu: !!document.querySelector('[class*=amu], [id^=amu]'),
  fontsLoaded: [...document.fonts].filter(f => f.status === 'loaded').map(f => f.family + ' ' + f.weight),
}))()"""


def main(run: str, mode: str, theme: str) -> None:
    """Visit the main screens and record CSS links, fonts and screenshots."""
    addons = {"anki_tipunchlabs_ui": ADDON_SRC} if mode == "addon" else None
    with Session(run, FIXTURES / "F" / "collection.anki2", addons=addons, theme=theme) as s:
        s.start()
        time.sleep(1)
        report = {"deckbrowser": s.eval("deckbrowser", CSS_PROBE), "toolbar": s.eval("toolbar", CSS_PROBE)}
        s.shot("01-deckbrowser")
        click_deck(s, "Python")
        s.wait_for(lambda: "overview" in s.roles(), 20, "overview")
        time.sleep(1)
        report["overview"] = s.eval("overview", CSS_PROBE)
        s.shot("02-overview")
        x, y = s.element_screen_xy("overview", "#study")
        s.x.click(x, y)
        wait_question(s)
        report["reviewer"] = s.eval("reviewer", CSS_PROBE)
        report["bottom"] = s.eval("bottom", CSS_PROBE)
        s.shot("03-question")
        s.pointer_home()
        s.x.key("Return")
        wait_answer(s)
        s.shot("04-answer")
        (s.out / "css-report.json").write_text(json.dumps(report, indent=2))
        s.x.key("Escape")
        time.sleep(1)
        print(s.quit())


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "light")
