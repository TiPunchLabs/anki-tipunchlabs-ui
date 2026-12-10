"""S4b live check (calendar heatmap) on fixture F, one launch per mode, through the preflighted harness.

Modes:
- native: no add-on; Anki's heatmap oracle, the deck screen in both themes and sizes (the end state is the
  reference for the add-on run).
- addon: the heatmap against the oracle; both themes and sizes (layout probe and captures); its switch off live
  (the rest of the deck screen stays), captures off, then on again; the background op's timings.
- fr: French interface; the heatmap's own strings and month names, both themes at 1280.
- conflict: a stub under Review Heatmap's AnkiWeb id; only the heatmap steps back.
The deck screen is only read: no answer, no deck change. Usage: python -m harness.s4b_check <run> <mode>
"""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from harness import snapshot
from harness.paths import ADDON_SRC, FIXTURES
from harness.s3a_check import gl_evidence
from harness.s3b_check import poll
from harness.s3c_check import DASH_JS, SIZES, _phase, focus_main, set_theme
from harness.session import Session

STUB_RH = Path(__file__).resolve().parent / "stub_review_heatmap"
HEAT_JS = """(() => { const h = document.querySelector('#amu-heatmap'), r = e => e.getBoundingClientRect();
  if (!h) return null;
  const days = [...h.querySelectorAll('.amu-heatmap__grid .amu-heatmap__day')];
  const months = [...h.querySelectorAll('.amu-heatmap__month')], ex = document.querySelector('#amu-extras');
  const lvl = k => { const c = h.querySelector(`.amu-heatmap__legend [data-level="${k}"]`); return c ? getComputedStyle(c).backgroundColor : null; };
  return {ready: h.dataset.amuReady, state: h.dataset.amuState || null,
    values: h.dataset.values ? JSON.parse(h.dataset.values) : null,
    title: (h.querySelector('.amu-tile__label') || {}).textContent || null,
    summary: (h.querySelector('.amu-heatmap__sum') || {}).textContent || null,
    legend: [...h.querySelectorAll('.amu-heatmap__legend span')].map(e => e.textContent),
    months: months.map(m => m.textContent),
    days: days.length, titles: [days.length ? days[0].title : null, days.length ? days[days.length - 1].title : null],
    cols: new Set(days.map(d => Math.round(r(d).left))).size, rows: new Set(days.map(d => Math.round(r(d).top))).size,
    cell: days.length ? [Math.round(r(days[0]).width), Math.round(r(days[0]).height)] : null,
    right: Math.round(Math.max(0, ...days.map(d => r(d).right), ...months.map(m => r(m).right))), box: [Math.round(r(h).left), Math.round(r(h).right)],
    monthOverlap: months.some((m, i) => i && r(m).left < r(months[i - 1]).right),
    belowExtras: ex ? r(h).top >= r(ex).bottom - 1 : null,
    scrollW: document.documentElement.scrollWidth, vw: innerWidth,
    levels: [0, 1, 2, 3, 4].map(lvl), accent: getComputedStyle(document.documentElement).getPropertyValue('--amu-accent').trim(),
    bg: getComputedStyle(h).backgroundColor}; })()"""


def heat(s: Session) -> dict[str, Any] | None:
    return s.eval("deckbrowser", HEAT_JS)


def wait_decks(s: Session, addon: bool, heatmap: bool = True) -> None:
    """Deck browser shown; with the add-on, its 7-day block and its heatmap filled by the background query."""
    s.wait_for(
        lambda: "deckbrowser" in s.roles() and s.eval("deckbrowser", "!!document.querySelector('tr.deck')"), 20, "decks"
    )
    if addon:
        js = (
            "[...document.querySelectorAll('#amu-extras, #amu-heatmap')].every(e => e.dataset.amuReady === '1')"
            " && (!!document.querySelector('#amu-heatmap')) === " + ("true" if heatmap else "false")
        )
        if not poll(lambda: s.eval("deckbrowser", js), 15):
            raise TimeoutError("deck screen blocks not ready")
    time.sleep(0.8)


def to_decks(s: Session, addon: bool, heatmap: bool = True) -> None:
    if s.drive("deck_state")["result"]["state"] != "deckBrowser":
        x, y = s.element_screen_xy("toolbar", "#decks")
        s.x.click(x, y)
    wait_decks(s, addon, heatmap)


def screens(s: Session, report: dict[str, Any], addon: bool, sizes: tuple[tuple[int, int], ...] = SIZES) -> None:
    """Deck screen in both themes and the given sizes: heatmap probe, band probe, capture."""
    out: dict[str, Any] = {}
    for theme in ("light", "dark"):
        set_theme(s, theme)
        to_decks(s, addon)
        for w, h in sizes:
            s.set_size(w, h)
            time.sleep(1.5)
            wait_decks(s, addon)
            s.eval("deckbrowser", "window.scrollTo(0, document.documentElement.scrollHeight)")
            time.sleep(0.5)
            s.pointer_home()
            s.shot(f"decks-{theme}-{w}")
            out[f"{theme}-{w}"] = {"heat": heat(s), "dash": s.eval("deckbrowser", DASH_JS)}
            s.eval("deckbrowser", "window.scrollTo(0, 0)")
    set_theme(s, "light")
    s.set_size(*sizes[0])
    time.sleep(1.0)
    report["screens"] = out


def write(s: Session, conf: dict[str, Any]) -> dict[str, Any]:
    res = s.drive("write_config", addon="anki_tipunchlabs_ui", conf=conf)["result"]
    time.sleep(2.5)
    return res


def kill(s: Session, report: dict[str, Any]) -> None:
    """The heatmap's switch off live: the block goes, the rest of the deck screen stays; captures; on again."""
    before = s.eval("deckbrowser", DASH_JS)
    report["kill_write"] = write(s, {"dashboard_heatmap": False})
    to_decks(s, True, heatmap=False)
    off = {"heat": heat(s), "dash": s.eval("deckbrowser", DASH_JS)}
    for w, h in SIZES:
        s.set_size(w, h)
        time.sleep(1.5)
        wait_decks(s, True, heatmap=False)
        s.eval("deckbrowser", "window.scrollTo(0, document.documentElement.scrollHeight)")
        time.sleep(0.5)
        s.pointer_home()
        s.shot(f"decks-heatmap-off-{w}")
    s.set_size(*SIZES[0])
    time.sleep(1.0)
    report["restore_write"] = write(s, {"dashboard_heatmap": True})
    to_decks(s, True)
    report["kill"] = {"before": before, "off": off, "on": heat(s)}


def run(run_name: str, mode: str) -> dict[str, Any]:
    """S4b check end to end (one launch)."""
    addon = mode in ("addon", "fr", "conflict")
    addons: dict[str, Path] | None = {"anki_tipunchlabs_ui": ADDON_SRC} if addon else None
    if mode == "conflict":
        addons = {**(addons or {}), "1771074083": STUB_RH}
    lang = "fr_FR" if mode == "fr" else "en_US"
    report: dict[str, Any] = {"run": run_name, "mode": mode}

    def start() -> None:
        report["gl"] = gl_evidence(s)
        wait_decks(s, addon, heatmap=mode != "conflict")
        s.pointer_home()
        s.shot("start")

    def figures() -> None:
        h = heat(s)
        today = date.fromisoformat(s.drive("heatmap_oracle", days=1)["result"]["today"])
        days = 52 * 7 + today.weekday() + 1  # both runs: the window from Anki's own date, not from the page
        report["oracle"] = s.drive("heatmap_oracle", days=days)["result"]
        report["heat"] = h
        report["dashboard"] = s.eval("deckbrowser", DASH_JS)
        if addon:
            report["controller"] = s.drive("controller_state")["result"]

    def conflict() -> None:
        report["controller"] = s.drive("controller_state")["result"]
        report["heat"] = heat(s)
        report["dashboard"] = s.eval("deckbrowser", DASH_JS)
        for w, h in SIZES:
            s.set_size(w, h)
            time.sleep(1.5)
            s.pointer_home()
            s.shot(f"conflict-decks-{w}")
        s.set_size(*SIZES[0])
        time.sleep(9.0)  # the one-time notice is a tooltip (8 s); quit refuses any window but the main one

    if mode == "conflict":
        phases: list[tuple[str, Callable[[], None]]] = [("start", start), ("conflict", conflict)]
    elif mode == "fr":
        phases = [("start", start), ("figures", figures), ("screens", lambda: screens(s, report, True, SIZES[:1]))]
    else:
        phases = [("start", start), ("figures", figures), ("screens", lambda: screens(s, report, addon))]
        if addon:
            phases.append(("kill", lambda: kill(s, report)))
    with Session(run_name, FIXTURES / "F" / "collection.anki2", addons=addons, driver=True, lang=lang) as s:
        s.start()
        try:
            for name, fn in phases:
                if not _phase(report, name, fn):
                    break
        finally:
            (s.out / "s4b-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
        focus_main(s)
        report["exit_code"] = s.quit()
        doc = s.snapshot("end")
    fixture_doc = json.loads((FIXTURES / "F" / "snapshot-fixture.json").read_text())
    report["logical_sha256"] = doc["logical_sha256"]
    report["net_effect"] = snapshot.net_effect(fixture_doc, doc)
    report["n_phases"] = len(phases)
    (s.out / "s4b-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    return report


if __name__ == "__main__":
    rep = run(sys.argv[1], sys.argv[2])
    print(json.dumps({k: rep.get(k) for k in ("run", "mode", "phases", "exit_code", "logical_sha256")}, indent=2))
    ok = all(v == "ok" for v in rep.get("phases", {}).values()) and len(rep.get("phases", {})) == rep["n_phases"]
    sys.exit(0 if ok else 1)
