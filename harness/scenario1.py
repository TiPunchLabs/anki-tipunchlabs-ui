"""Scenario 1 (render and theme): visit every screen in light, switch to dark at runtime through the
Preferences dialog (driver add-on), revisit, restart in dark. Screenshots of every screen and state.

Native runs also capture self-contained page HTML (for the Playwright fixture tests) and the deck-list
figures from the DOM (for H-S2-6). Usage: uv run python -m harness.scenario1 <run> <native|addon> [version]
"""

from __future__ import annotations

import json
import sys
import time
from typing import Any

from harness.paths import ADDON_SRC, FIXTURES
from harness.reviewer_driver import click_deck, wait_answer, wait_question
from harness.session import Session

CAPTURE_JS = """(() => {
  const css = [...document.styleSheets].map(s => { try { return [...s.cssRules].map(r => r.cssText).join('\\n'); }
    catch (e) { return '/* unreadable ' + s.href + ' */'; } }).join('\\n');
  const clone = document.documentElement.cloneNode(true);
  clone.querySelectorAll('script, link[rel=stylesheet], style').forEach(e => e.remove());
  const st = document.createElement('style'); st.setAttribute('data-native', '1'); st.textContent = css;
  clone.querySelector('head').prepend(st);
  return '<!DOCTYPE html>' + clone.outerHTML;
})()"""

PAGE_PROBE_JS = """(() => {
  const cs = e => e ? getComputedStyle(e) : null;
  const h = document.querySelector('h1, h2, h3, .hitem, th, #study, button');
  return {
    bodyFont: cs(document.body).fontFamily,
    headingFont: h ? cs(h).fontFamily : null,
    headingSel: h ? h.tagName + (h.id ? '#' + h.id : '') + (h.className ? '.' + h.className : '') : null,
    nightMode: document.documentElement.classList.contains('night-mode'),
    amuLinks: [...document.querySelectorAll('link[href*="anki_tipunchlabs_ui"]')].length,
    amuElements: document.querySelectorAll('[class*=amu], [id^=amu]').length,
    fontsLoaded: [...document.fonts].filter(f => f.status === 'loaded').map(f => f.family + ' ' + f.weight),
    bg: cs(document.body).backgroundColor, fg: cs(document.body).color,
  };
})()"""

DECK_ROWS_JS = """(() => [...document.querySelectorAll('tr.deck')].map(tr => ({
  did: Number(tr.id), name: tr.querySelector('a.deck').textContent.trim(),
  counts: [...tr.querySelectorAll('td[align=end]')].map(td => Number((td.innerText || '0').trim() || 0)),
  collapsed: (tr.querySelector('.collapse') || {}).textContent || '' })))()"""


class S1:
    """Scenario 1 steps on one session."""

    def __init__(self, s: Session, mode: str) -> None:
        self.s = s
        self.mode = mode
        self.report: dict[str, Any] = {"pages": {}, "deck_rows": {}}

    def probe(self, label: str, role: str) -> None:
        """Record fonts/links/theme for a page; capture its HTML in native mode."""
        self.report["pages"][label] = self.s.eval(role, PAGE_PROBE_JS)
        if self.mode == "native":
            html = self.s.eval(role, CAPTURE_JS)
            p = self.s.out / "pages" / f"{label}.html"
            p.parent.mkdir(exist_ok=True)
            p.write_text(html)

    def visit_all(self, theme: str) -> None:
        """Toolbar, deck list (2 sizes), overview, reviewer question/answer, congrats."""
        s = self.s
        s.pointer_home()
        time.sleep(1.5)
        s.shot(f"{theme}-01-decks-1280")
        self.probe(f"{theme}-toolbar", "toolbar")
        self.probe(f"{theme}-deckbrowser", "deckbrowser")
        self.probe(f"{theme}-deckbrowser-bottom", "bottom")
        self.report["deck_rows"][theme] = s.eval("deckbrowser", DECK_ROWS_JS)
        s.set_size(1920, 1080)
        time.sleep(1.2)
        s.shot(f"{theme}-02-decks-1920")
        s.set_size(1280, 800)
        time.sleep(1.0)
        click_deck(s, "Python")
        s.wait_for(lambda: "overview" in s.roles(), 20, "overview")
        time.sleep(1.2)
        s.shot(f"{theme}-03-overview")
        self.probe(f"{theme}-overview", "overview")
        self.probe(f"{theme}-overview-bottom", "bottom")
        x, y = s.element_screen_xy("overview", "#study")
        s.x.click(x, y)
        wait_question(s)
        s.pointer_home()
        time.sleep(0.8)
        s.shot(f"{theme}-04-question")
        self.probe(f"{theme}-reviewer-question", "reviewer")
        self.probe(f"{theme}-bottom-question", "bottom")
        s.x.key("Return")
        wait_answer(s)
        time.sleep(0.8)
        s.shot(f"{theme}-05-answer")
        self.probe(f"{theme}-reviewer-answer", "reviewer")
        self.probe(f"{theme}-bottom-answer", "bottom")
        s.set_size(1920, 1080)
        time.sleep(1.2)
        s.shot(f"{theme}-06-answer-1920")
        s.set_size(1280, 800)
        time.sleep(0.8)
        s.pointer_home()
        s.x.key("d")
        s.wait_for(lambda: "deckbrowser" in s.roles(), 20, "deck browser")
        time.sleep(1.0)
        click_deck(s, "Archive")
        time.sleep(3.0)
        s.shot(f"{theme}-07-congrats")
        self.report["pages"][f"{theme}-congrats-roles"] = sorted(s.roles())
        s.pointer_home()
        s.x.key("d")
        s.wait_for(lambda: "deckbrowser" in s.roles(), 20, "deck browser")


def run(run_name: str, mode: str, version: str = "26.09.5") -> dict[str, Any]:
    """Scenario 1 end to end (two launches on the same base)."""
    addons = {"anki_tipunchlabs_ui": ADDON_SRC} if mode == "addon" else None
    with Session(run_name, FIXTURES / "F" / "collection.anki2", addons=addons, driver=True, version=version) as s:
        s.start()
        sc = S1(s, mode)
        sc.visit_all("light")
        sc.report["switch"] = s.drive("prefs_theme", index=2)
        time.sleep(2.5)
        s.pointer_home()
        s.shot("switch-01-decks-after-runtime-switch")
        sc.visit_all("dark")
        sc.report["exit_first"] = s.quit()
        base = s.base
    with Session(f"{run_name}-restart", None, reuse_base=base, driver=False, version=version) as s2:
        s2.start()
        time.sleep(1.5)
        s2.pointer_home()
        s2.shot("restart-dark-01-decks")
        sc.report["pages"]["restart-dark-deckbrowser"] = s2.eval("deckbrowser", PAGE_PROBE_JS)
        sc.report["exit_restart"] = s2.quit()
    out = s.out / "scenario1-report.json"
    out.write_text(json.dumps(sc.report, indent=2, ensure_ascii=False))
    return sc.report


if __name__ == "__main__":
    rep = run(sys.argv[1], sys.argv[2], *(sys.argv[3:4]))
    for k, v in rep["pages"].items():
        if isinstance(v, dict):
            print(k, v["nightMode"], v["amuLinks"], v["bodyFont"][:28], len(v["fontsLoaded"]))
