"""S3c check in a disposable instance: the deck-screen dashboard, its figures against Anki's own, the native
deck-screen actions, the overview layout, the deck_screen kill switch and the Modern Stats Dashboard step-back.

Modes, one launch each on fixture F: `native` and `addon` run the same native actions (so normalized end
states compare); `conflict` starts the add-on next to a stub enabled under Modern Stats Dashboard's folder.
Phases (native/addon): start -> figures (dashboard values, Anki's own figures, native table) -> screens (deck
screen and overview, light and dark, 1280x800 and 1920x1080, empty-band probe) -> actions (driven checklist with
the observed effect) -> kill (add-on: deck_screen off through the config-updated action, live).
A phase that fails is recorded; the report is always written and Anki always quit.
Usage: uv run python -m harness.s3c_check <run> <native|addon|conflict>
"""

from __future__ import annotations

import json
import sys
import time
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

from harness import snapshot
from harness.paths import ADDON_SRC, FIXTURES
from harness.s3a_check import gl_evidence
from harness.s3b_check import THEME_INDEX, poll
from harness.session import Session

SIZES = ((1280, 800), (1920, 1080))
STUB_MSD = Path(__file__).resolve().parent / "stub_msd"
ABOUT = "Anki TiPunchLabs UI: about"
DASH_JS = """(() => { const q = s => document.querySelector(s), vh = innerHeight;
  const ex = q('#amu-extras'), today = q('#amu-today');
  const rs = [...document.querySelectorAll('body > center > *')].filter(e => getComputedStyle(e).position !== 'absolute')
    .map(e => e.getBoundingClientRect()).filter(r => r.height > 0).sort((a, b) => a.top - b.top);
  let gaps = [], prev = 0; if (rs.length) { gaps = [rs[0].top]; prev = rs[0].bottom;
    for (const r of rs.slice(1)) { gaps.push(r.top - prev); prev = Math.max(prev, r.bottom); } gaps.push(vh - prev); }
  return {
    amuLinks: [...document.querySelectorAll('link[href*="anki_tipunchlabs_ui"]')].map(l => l.href.split('/').pop()),
    head: q('.amu-head') ? q('.amu-head').innerText : null, caption: q('caption') ? q('caption').innerText : null,
    study: q('#amu-study') ? q('#amu-study').getAttribute('onclick') : null,
    today: today ? {...today.dataset} : null,
    tiles: [...document.querySelectorAll('#amu-today .amu-tile__figure')].map(e => e.innerText),
    extras: ex ? {ready: ex.dataset.amuReady, state: ex.dataset.amuState || null,
                  values: ex.dataset.values ? JSON.parse(ex.dataset.values) : null, text: ex.innerText} : null,
    rows: [...document.querySelectorAll('tr.deck')].map(r => [r.id, r.className,
      [...r.querySelectorAll('td[align=end] span')].map(s => +s.innerText), r.querySelector('a.deck').innerText]),
    studiedToday: q('#studiedToday') ? q('#studiedToday').innerText : null,
    bodyClass: document.body.className, bodyBg: getComputedStyle(document.body).backgroundColor,
    band: {vh, gaps: gaps.map(Math.round), max_gap: gaps.length ? Math.round(Math.max(...gaps)) : null,
           scroll: document.documentElement.scrollHeight},
  }; })()"""
OVERVIEW_JS = """(() => { const vh = innerHeight;
  const rs = [...document.querySelectorAll('body > center > *, body > center > table > tbody > tr > td')]
    .filter(e => getComputedStyle(e).display !== 'none').map(e => e.getBoundingClientRect())
    .filter(r => r.height > 0).sort((a, b) => a.top - b.top);
  const top = rs.length ? rs[0].top : null, bottom = rs.length ? Math.max(...rs.map(r => r.bottom)) : null;
  let gaps = [], prev = 0; if (rs.length) { gaps = [rs[0].top]; prev = rs[0].bottom;
    for (const r of rs.slice(1)) { gaps.push(Math.max(0, r.top - prev)); prev = Math.max(prev, r.bottom); } gaps.push(vh - prev); }
  return {vh, top: Math.round(top), below: Math.round(vh - bottom),
          gaps: gaps.map(Math.round), max_gap: gaps.length ? Math.round(Math.max(...gaps)) : null,
          amuLinks: [...document.querySelectorAll('link[href*="anki_tipunchlabs_ui"]')].map(l => l.href.split('/').pop())}; })()"""


def focus_main(s: Session) -> None:
    """Give X keyboard focus back to the main window (no window manager on :72; a closed dialog can keep it) with a
    click on an empty corner of the main page, so Ctrl+Q reaches Anki."""
    role = next((r for r in ("deckbrowser", "overview") if r in s.roles()), None)
    if role is None:
        return
    ox, oy = s.page_origin(role)
    w, h = s.eval(role, "[window.innerWidth, window.innerHeight]")
    s.x.click(ox + w - 12, oy + h - 12)
    time.sleep(0.5)


def deck_state(s: Session) -> dict[str, Any]:
    return s.drive("deck_state")["result"]


def dash(s: Session) -> dict[str, Any]:
    return s.eval("deckbrowser", DASH_JS)


def wait_decks(s: Session, addon: bool) -> None:
    """Deck browser shown, and in add-on mode its 7-day block filled by the background query."""
    s.wait_for(
        lambda: "deckbrowser" in s.roles() and s.eval("deckbrowser", "!!document.querySelector('tr.deck')"), 20, "decks"
    )
    if addon:
        poll(
            lambda: (
                s.eval(
                    "deckbrowser", "(document.querySelector('#amu-extras') || {dataset: {amuReady: '1'}}).dataset.amuReady"
                )
                == "1"
            ),
            15,
        )
    time.sleep(0.8)


def click(s: Session, role: str, selector: str) -> None:
    x, y = s.element_screen_xy(role, selector)
    s.x.click(x, y)


def to_decks(s: Session, addon: bool) -> None:
    if deck_state(s)["state"] != "deckBrowser":
        click(s, "toolbar", "#decks")
    wait_decks(s, addon)


def set_theme(s: Session, theme: str) -> None:
    s.drive("prefs_theme", index=THEME_INDEX[theme])
    night = theme == "dark"
    poll(lambda: s.eval("toolbar", "document.documentElement.classList.contains('night-mode')") == night, 10)
    time.sleep(1.5)


def screens(s: Session, report: dict[str, Any], addon: bool) -> None:
    """Deck screen and overview, both themes, both sizes; empty-band probes on each."""
    out: dict[str, Any] = {}
    for theme in ("light", "dark"):
        set_theme(s, theme)
        to_decks(s, addon)
        for w, h in SIZES:
            s.set_size(w, h)
            time.sleep(1.5)
            wait_decks(s, addon)
            s.pointer_home()
            s.shot(f"decks-{theme}-{w}")
            out[f"decks/{theme}/{w}"] = dash(s)
        s.set_size(*SIZES[0])
        time.sleep(1.0)
        top = report["oracle"]["top_decks"][-1][1]
        click(s, "deckbrowser", f"tr[id='{report['oracle']['top_decks'][-1][0]}'] a.deck")
        s.wait_for(lambda: "overview" in s.roles(), 20, f"overview {top}")
        for w, h in SIZES:
            s.set_size(w, h)
            time.sleep(1.5)
            s.pointer_home()
            s.shot(f"overview-{theme}-{w}")
            out[f"overview/{theme}/{w}"] = s.eval("overview", OVERVIEW_JS)
        s.set_size(*SIZES[0])
        time.sleep(1.0)
        to_decks(s, addon)
    set_theme(s, "light")
    to_decks(s, addon)
    report["screens"] = out


Check = Callable[[dict[str, Any], dict[str, Any]], bool]


def act(
    s: Session,
    report: dict[str, Any],
    name: str,
    do: Callable[[], None],
    check: Check,
    after: Callable[[], None] | None = None,
) -> None:
    """One driven action: state before, the action, state after (observed effect), then its undo/cleanup."""
    before = deck_state(s)
    row: dict[str, Any] = {"action": name}
    try:
        do()
        time.sleep(2.0)
        aft = deck_state(s)
        row.update(before=before, after=aft, new_windows=sorted(set(aft["windows"]) - set(before["windows"])))
        row["ok"] = bool(check(before, aft))
    except Exception as exc:  # noqa: BLE001 - recorded, the checklist goes on
        row.update(ok=False, error=repr(exc)[:500])
    if after:
        try:
            after()
        except Exception as exc:  # noqa: BLE001
            row["cleanup_error"] = repr(exc)[:300]
    report.setdefault("actions", []).append(row)
    s.log("action", **{k: v for k, v in row.items() if k in ("action", "ok", "new_windows", "error")})


def actions(s: Session, report: dict[str, Any], addon: bool) -> None:
    """Driven checklist; every action is the native one (pycmd links, native buttons, toolbar links)."""
    tops = {name: did for did, name in report["oracle"]["top_decks"]}
    back = lambda: to_decks(s, addon)

    def close_new(b: dict[str, Any]) -> Callable[[], None]:
        def run() -> None:
            for t in sorted(set(deck_state(s)["windows"]) - set(b["windows"])):
                s.drive("close_window", title=t)
                time.sleep(1.0)
            to_decks(s, addon)

        return run

    to_decks(s, addon)
    act(
        s,
        report,
        "open deck (deck name link)",
        lambda: click(s, "deckbrowser", f"tr[id='{tops['Anatomie']}'] a.deck"),
        lambda b, a: a["state"] == "overview" and a["current"][1] == "Anatomie",
        back,
    )
    # Study: the add-on's primary action sends the native open command for the current deck; natively the same
    # command is the current deck's name link.
    act(
        s,
        report,
        "study current deck",
        lambda: click(s, "deckbrowser", "#amu-study" if addon else "tr.deck.current a.deck"),
        lambda b, a: a["state"] == "overview" and a["current"] == b["current"],
        back,
    )
    act(
        s,
        report,
        "collapse DevOps",
        lambda: click(s, "deckbrowser", f"tr[id='{tops['DevOps']}'] a.collapse"),
        lambda b, a: a["collapsed"]["DevOps"] != b["collapsed"]["DevOps"] and a["state"] == "deckBrowser",
    )
    act(
        s,
        report,
        "expand DevOps",
        lambda: click(s, "deckbrowser", f"tr[id='{tops['DevOps']}'] a.collapse"),
        lambda b, a: a["collapsed"]["DevOps"] != b["collapsed"]["DevOps"],
    )
    act(
        s,
        report,
        "shift-click selects Langues",
        lambda: s.eval(
            "deckbrowser",
            f"document.getElementById('{tops['Langues']}').dispatchEvent(new MouseEvent('click', {{bubbles: true, shiftKey: true}}))",
        ),
        lambda b, a: a["current"][1] == "Langues" and a["state"] == "deckBrowser",
    )
    state_b: dict[str, Any] = {}
    act(
        s,
        report,
        "gear menu Python",
        lambda: (state_b.update(deck_state(s)), click(s, "deckbrowser", f"tr[id='{tops['Python']}'] .gears")),
        lambda b, a: a["popup"] and a["state"] == "deckBrowser",
        lambda: (s.drive("close_popup"), time.sleep(0.8)),
    )
    for name, sel in (("create deck", "button[onclick*='create']"),):
        b0 = deck_state(s)
        act(
            s,
            report,
            name,
            lambda sel=sel: click(s, "bottom", sel),
            lambda b, a: bool(set(a["windows"]) - set(b["windows"])),
            close_new(b0),
        )
    for link in ("add", "browse", "stats"):
        b0 = deck_state(s)
        act(
            s,
            report,
            f"toolbar {link}",
            lambda link=link: click(s, "toolbar", f"#{link}"),
            lambda b, a: bool(set(a["windows"]) - set(b["windows"])),
            close_new(b0),
        )
    if addon:
        b0 = deck_state(s)
        text: dict[str, Any] = {}
        act(
            s,
            report,
            "about (Tools menu)",
            lambda: (
                s.drive("trigger_menu", text=ABOUT),
                time.sleep(1.5),
                text.update(s.drive("window_text", title="Anki TiPunchLabs UI")["result"]),
            ),
            lambda b, a: "Anki TiPunchLabs UI" in a["windows"],
            close_new(b0),
        )
        report["about"] = text
    report["not_driven"] = {
        "import": "QFileDialog.exec() through getFile: may use the desktop portal, a window outside :72 control",
        "get shared": "opens AnkiWeb in the system browser (openLink)",
        "drag and drop": "reparents decks in the collection; the native jQuery UI handlers and row ids are untouched",
    }
    to_decks(s, addon)


def run(run_name: str, mode: str) -> dict[str, Any]:
    """S3c check end to end (one launch)."""
    addon = mode in ("addon", "conflict")
    addons: dict[str, Path] | None = {"anki_tipunchlabs_ui": ADDON_SRC} if addon else None
    if mode == "conflict":
        addons = {**(addons or {}), "1063901297": STUB_MSD}
    report: dict[str, Any] = {"run": run_name, "mode": mode}

    def start() -> None:
        report["gl"] = gl_evidence(s)
        wait_decks(s, mode == "addon")
        s.pointer_home()
        s.shot("start")

    def figures() -> None:
        report["oracle"] = s.drive("oracle")["result"]
        report["dashboard"] = dash(s)
        if addon:
            report["controller"] = s.drive("controller_state")["result"]

    def kill() -> None:
        if mode == "addon":
            conf = {
                "features": {"theme": True, "deck_screen": False, "reviewer": True},
                "deck_screen_today_block": True,
            }
            report["kill_deck_screen"] = s.drive("write_config", addon="anki_tipunchlabs_ui", conf=conf)
            time.sleep(2.5)
        wait_decks(s, False)
        report["after_kill"] = dash(s)
        report["after_kill_toolbar"] = s.eval(
            "toolbar",
            "[...document.querySelectorAll('link[href*=\"anki_tipunchlabs_ui\"]')].map(l => l.href.split('/').pop())",
        )
        for w, h in SIZES:
            s.set_size(w, h)
            time.sleep(1.5)
            s.pointer_home()
            s.shot(f"decks-off-{w}")
        s.set_size(*SIZES[0])
        time.sleep(1.0)

    def conflict() -> None:
        report["controller"] = s.drive("controller_state")["result"]
        report["dashboard"] = dash(s)
        report["toolbar_links"] = s.eval(
            "toolbar",
            "[...document.querySelectorAll('link[href*=\"anki_tipunchlabs_ui\"]')].map(l => l.href.split('/').pop())",
        )
        for w, h in SIZES:
            s.set_size(w, h)
            time.sleep(1.5)
            s.pointer_home()
            s.shot(f"conflict-decks-{w}")
        s.set_size(*SIZES[0])
        time.sleep(9.0)  # the one-time notice is a tooltip (8 s); quit refuses any window but the main one

    if mode == "conflict":
        phases: list[tuple[str, Callable[[], None]]] = [("start", start), ("conflict", conflict)]
    else:
        phases = [
            ("start", start),
            ("figures", figures),
            ("screens", lambda: screens(s, report, addon)),
            ("actions", lambda: actions(s, report, addon)),
            ("kill", kill),
        ]
    with Session(run_name, FIXTURES / "F" / "collection.anki2", addons=addons, driver=True) as s:
        s.start()
        try:
            for name, fn in phases:
                if not _phase(report, name, fn):
                    break
        finally:
            (s.out / "s3c-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
        focus_main(s)
        report["exit_code"] = s.quit()
        doc = s.snapshot("end")
    fixture_doc = json.loads((FIXTURES / "F" / "snapshot-fixture.json").read_text())
    report["logical_sha256"] = doc["logical_sha256"]
    report["net_effect"] = snapshot.net_effect(fixture_doc, doc)
    report["n_phases"] = len(phases)
    (s.out / "s3c-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    return report


def _phase(report: dict[str, Any], name: str, fn: Callable[[], None]) -> bool:
    """Run one phase; on failure record it (the remaining phases are skipped)."""
    try:
        fn()
        report.setdefault("phases", {})[name] = "ok"
        return True
    except Exception:  # noqa: BLE001 - evidence first: the report must be written
        report.setdefault("phases", {})[name] = "failed"
        report.setdefault("errors", {})[name] = traceback.format_exc()[-4000:]
        return False


if __name__ == "__main__":
    rep = run(sys.argv[1], sys.argv[2])
    print(json.dumps({k: rep.get(k) for k in ("run", "mode", "phases", "exit_code", "logical_sha256")}, indent=2))
    ok = all(v == "ok" for v in rep.get("phases", {}).values()) and len(rep.get("phases", {})) == rep["n_phases"]
    sys.exit(0 if ok else 1)
