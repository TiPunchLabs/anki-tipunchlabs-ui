"""S4c check in a disposable instance: opt-in code blocks on the card page and tag chips in the toolbar.

One launch per mode on fixture F with the add-on (addon in English, fr = Anki in French). Phases:
- start: software-GL evidence, Python deck, Study.
- default: the add-on's defaults (both switches absent from the saved config, so their default applies): no
  add-on file or node on the card page, no tag slot in the toolbar.
- find: Good answers (bounded) until a note with a code block and at least one tag is shown, answer side.
- on: both switches on live: the stylesheet link appears on the card page and pre/code take the block style; the chips show the note's tags (oracle: the note's own tags), the bars keep their heights.
- screens: answer side, light and dark, 1280x800 and 1920x1080, switches on; each size also shot with them off
  (same card and side: `#qa` must keep the same HTML, the card page its ground and viewport, the bars their heights).
- kill: code blocks off alone, chips off alone (live), then a new review entry with the defaults.
Usage: uv run python -m harness.s4c_check <run> <addon|fr>
"""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable
from typing import Any

from harness import snapshot
from harness.paths import ADDON_SRC, FIXTURES
from harness.reviewer_driver import CARD_KIND_JS, bottom_state, click_deck, wait_answer, wait_question
from harness.s3a_check import gl_evidence
from harness.s3b_check import focus_card_area, poll, set_theme
from harness.s3c_check import _phase
from harness.session import Session

SIZES = ((1280, 800), (1920, 1080))
MAX_FIND = 80
BASE_CONF = {
    "features": {"theme": True, "deck_screen": True, "reviewer": True},
    "review_session_progress": True,
    "review_header": True,
    "review_shortcuts_help": True,
    "review_mark_star": True,
}
ON = {"card_code_blocks": True, "review_tag_chips": True}
OFF = {"card_code_blocks": False, "review_tag_chips": False}
CARD_JS = """(() => { const qa = document.getElementById('qa'), pre = qa && qa.querySelector('pre');
  const st = e => { if (!e) return null; const s = getComputedStyle(e);
    return {font: s.fontFamily, bg: s.backgroundColor, align: s.textAlign, borderLeft: s.borderLeftWidth,
            color: s.color, ws: s.whiteSpace}; };
  const r = getComputedStyle(document.documentElement), b = getComputedStyle(document.body);
  return {qaHtml: qa ? qa.innerHTML : null, pre: st(pre), code: st(qa && qa.querySelector('pre code')),
    hasPre: !!pre, link: !!document.getElementById('amu-card-code'),
    amuLinks: [...document.querySelectorAll('link[href*="anki_tipunchlabs_ui"]')].map(l => l.href.split('/').pop()),
    amuNodes: document.querySelectorAll('[data-amu-rv], .amu-rv-chip, #amu-help').length,
    ground: [r.backgroundColor, b.backgroundColor, b.color, b.fontFamily],
    canvas: r.getPropertyValue('--canvas').trim(),
    preBox: pre ? (() => { const x = pre.getBoundingClientRect(); return [x.left, x.right]; })() : null,
    viewport: [window.innerWidth, window.innerHeight],
    overflowX: document.documentElement.scrollWidth > window.innerWidth};
})()"""
TOOLBAR_JS = """(() => { const t = document.querySelector('[data-amu-rv="tags"]');
  const chips = [...document.querySelectorAll('.amu-rv-chip')];
  const links = [...document.querySelectorAll('.hitem')].map(a => a.getBoundingClientRect());
  const overlap = chips.some(c => { const r = c.getBoundingClientRect();
    return links.some(l => !(r.right <= l.left || r.left >= l.right || r.bottom <= l.top || r.top >= l.bottom)); });
  const deck = document.querySelector('[data-amu-rv="deck"]');
  return {slot: !!t, chips: chips.map(c => c.textContent), title: t ? t.title : null,
    drawn: chips.filter(c => { const r = c.getBoundingClientRect(); return r.width > 0 && c.offsetTop < 18; }).length,
    slotWidth: t ? t.getBoundingClientRect().width : null,
    deckClipped: !!deck && deck.scrollWidth > deck.clientWidth,
    visible: !!t && getComputedStyle(t).display !== 'none' && t.getBoundingClientRect().width > 0,
    chipHeights: chips.map(c => c.getBoundingClientRect().height), overlap: overlap,
    overflowX: document.documentElement.scrollWidth > window.innerWidth, innerHeight: window.innerHeight};
})()"""
BOTTOM_JS = "(() => ({innerHeight: window.innerHeight}))()"


def write(s: Session, conf: dict[str, Any]) -> None:
    """Save the add-on config as the config dialog does; in review, saving redraws the card on its question side."""
    s.drive("write_config", addon="anki_tipunchlabs_ui", conf=conf)
    time.sleep(2.5)
    if s.drive("review_extras")["result"].get("state") == "review":
        wait_question(s)


def probe(s: Session) -> dict[str, Any]:
    oracle = s.drive("review_extras")["result"]
    return {
        "card": s.eval("reviewer", CARD_JS),
        "toolbar": s.eval("toolbar", TOOLBAR_JS),
        "bottom": s.eval("bottom", BOTTOM_JS),
        "oracle": {k: oracle.get(k) for k in ("on", "tags", "marked", "deck", "state")},
        "ctl": s.drive("controller_state")["result"],
    }


def record(report: dict[str, Any], name: str, s: Session) -> dict[str, Any]:
    time.sleep(0.8)
    p = probe(s)
    report.setdefault("probes", {})[name] = p
    return p


def key(s: Session, k: str) -> None:
    s.pointer_home()
    s.x.key(k)


def to_answer(s: Session) -> None:
    """Show the answer of the current card (a type-in card takes Return as its answer too)."""
    if bottom_state(s)["question"]:
        key(s, "Return")
        wait_answer(s)


def start(s: Session, report: dict[str, Any]) -> None:
    report["gl"] = gl_evidence(s)
    time.sleep(1.5)
    click_deck(s, "Python")
    s.wait_for(lambda: "overview" in s.roles(), 20, "overview")
    time.sleep(1.0)
    x, y = s.element_screen_xy("overview", "#study")
    s.x.click(x, y)
    wait_question(s)


def find(s: Session, report: dict[str, Any]) -> None:
    """Good answers until the answer side shows a code block of a note with tags (bounded)."""
    for step in range(MAX_FIND):
        to_answer(s)
        has_pre = s.eval("reviewer", "!!document.querySelector('#qa pre')")
        tags = s.drive("review_extras")["result"].get("tags") or []
        if has_pre and tags:
            report["find"] = {"steps": step, "tags": tags, "kind": s.eval("reviewer", CARD_KIND_JS)}
            return
        key(s, "3")
        wait_question(s)
    raise RuntimeError(f"no tagged card with a code block in {MAX_FIND} steps")


def default(s: Session, report: dict[str, Any]) -> None:
    record(report, "default-q", s)


def on(s: Session, report: dict[str, Any]) -> None:
    record(report, "before-on", s)
    write(s, {**BASE_CONF, **ON})
    focus_card_area(s)
    poll(lambda: s.eval("reviewer", "!!document.getElementById('amu-card-code')"), 10)
    poll(lambda: bool(s.eval("toolbar", TOOLBAR_JS)["chips"]), 10)
    to_answer(s)
    record(report, "on", s)


def screens(s: Session, report: dict[str, Any], lang: str) -> None:
    for theme in ("light", "dark"):
        set_theme(s, theme)
        to_answer(s)
        for w, h in SIZES:
            s.set_size(w, h)
            time.sleep(1.4)
            s.pointer_home()
            s.shot(f"{lang}-{theme}-a-{w}")
            record(report, f"{theme}-{w}", s)
    set_theme(s, "light")
    write(s, {**BASE_CONF, **OFF})
    to_answer(s)
    for w, h in SIZES:
        s.set_size(w, h)
        time.sleep(1.4)
        s.pointer_home()
        s.shot(f"{lang}-light-a-{w}-off")
        record(report, f"off-{w}", s)
    s.set_size(*SIZES[0])
    write(s, {**BASE_CONF, **ON})
    focus_card_area(s)
    time.sleep(1.0)


def review_again(s: Session) -> None:
    focus_card_area(s)
    to_answer(s)
    key(s, "d")
    s.wait_for(lambda: "deckbrowser" in s.roles(), 20, "deck browser")
    time.sleep(1.0)
    click_deck(s, "Python")
    s.wait_for(lambda: "overview" in s.roles(), 20, "overview")
    time.sleep(1.0)
    x, y = s.element_screen_xy("overview", "#study")
    s.x.click(x, y)
    wait_question(s)


def kill(s: Session, report: dict[str, Any]) -> None:
    """Each switch off alone, then the reviewer off (answer side, where the code block is)."""
    for name, conf in (
        ("kill-code", {**BASE_CONF, **ON, "card_code_blocks": False}),
        ("kill-chips", {**BASE_CONF, **ON, "review_tag_chips": False}),
        ("kill-reviewer", {**BASE_CONF, **ON, "features": {**BASE_CONF["features"], "reviewer": False}}),
    ):
        write(s, conf)
        to_answer(s)
        record(report, name, s)
    write(s, BASE_CONF)
    review_again(s)
    record(report, "kill-defaults-entry", s)


def finish(s: Session) -> None:
    focus_card_area(s)
    to_answer(s)
    s.pointer_home()
    s.x.key("d")
    s.wait_for(lambda: "deckbrowser" in s.roles(), 20, "deck browser")
    time.sleep(1.0)


def run(run_name: str, mode: str) -> dict[str, Any]:
    """S4c check end to end (one launch)."""
    lang = "fr" if mode == "fr" else "en"
    report: dict[str, Any] = {"run": run_name, "mode": mode, "lang": lang}
    with Session(
        run_name,
        FIXTURES / "F" / "collection.anki2",
        addons={"anki_tipunchlabs_ui": ADDON_SRC},
        driver=True,
        lang="fr_FR" if mode == "fr" else "en_US",
    ) as s:
        s.start()
        phases: list[tuple[str, Callable[[], None]]] = [
            ("start", lambda: start(s, report)),
            ("default", lambda: default(s, report)),
            ("find", lambda: find(s, report)),
            ("on", lambda: on(s, report)),
            ("screens", lambda: screens(s, report, lang)),
        ]
        if mode == "addon":
            phases.append(("kill", lambda: kill(s, report)))
        phases.append(("finish", lambda: finish(s)))
        report["n_phases"] = len(phases)
        ok = True
        try:
            for name, fn in phases:
                if not _phase(report, name, fn):
                    ok = False
                    break
        finally:
            (s.out / "s4c-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
        if not ok:
            try:
                finish(s)
            except Exception as exc:  # noqa: BLE001 - quit below still runs
                report.setdefault("errors", {})["cleanup"] = repr(exc)
        report["exit_code"] = s.quit()
        doc = s.snapshot("end")
    fixture_doc = json.loads((FIXTURES / "F" / "snapshot-fixture.json").read_text())
    report["logical_sha256"] = doc["logical_sha256"]
    report["net_effect"] = snapshot.net_effect(fixture_doc, doc)
    (s.out / "s4c-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    return report


if __name__ == "__main__":
    rep = run(sys.argv[1], sys.argv[2])
    print(json.dumps({k: rep.get(k) for k in ("run", "mode", "phases", "exit_code", "logical_sha256")}, indent=2))
    phases = rep.get("phases", {})
    sys.exit(0 if all(v == "ok" for v in phases.values()) and len(phases) == rep.get("n_phases") else 1)
