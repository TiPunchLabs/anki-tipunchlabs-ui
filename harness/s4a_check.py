"""S4a check in a disposable instance: session progress, review header, shortcuts help and mark/star.

One launch per mode on fixture F (native, addon in English, fr = add-on with Anki in French). Native and addon
perform the same native actions in the same order, so their normalized end states compare; the add-on run toggles
Mark through its star where the native run presses `*` (the same native Mark Note action).

Phases (addon; native does the same native actions and records what the bare screen shows):
- start: software-GL evidence, Python deck, Study.
- screens: question and answer in light and dark at 1280x800 and 1920x1080, probing toolbar, bottom bar and the
  bar heights (the card viewport must not change).
- progress: three Good answers, an undo, an Again, a bury and its undo; after each, the toolbar figures against the
  oracle (today's revlog answers since the review screen opened, the scheduler's queue counts, the native counters
  on Show answer, the current card's deck).
- mark: star click (native run: `*`), then Space must show the answer (the toolbar kept no keyboard focus), `*`,
  `u`, `*`; after each, the note's marked tag, the star and Anki's own card-page star (#_mark, read only).
- help: `?` opens the overlay (no Study Deck), every listed key is one Anki binds, Esc closes it and Space works
  again; the bottom-bar button opens it too. Native run: `?` changes nothing.
- due_counts: Preferences > Show remaining card count off, then on again: counters and progress follow it.
- typein: on the type-in card, `?` goes into the answer field and opens nothing.
- kill (addon only): each extra off alone, then all four, then the reviewer: the extra disappears (the key unbound),
  the bars keep their heights; a new review entry with all off has no add-on file on the bottom bar.
Usage: uv run python -m harness.s4a_check <run> <native|addon|fr>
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
HELP_TITLE = {"en": "Anki TiPunchLabs UI: shortcuts", "fr": "Anki TiPunchLabs UI : raccourcis"}
SWITCH = {
    "session_progress": "review_session_progress",
    "review_header": "review_header",
    "shortcuts_help": "review_shortcuts_help",
    "mark_star": "review_mark_star",
}
DEFAULT_CONF = {
    "features": {"theme": True, "deck_screen": True, "reviewer": True},
    **{k: True for k in SWITCH.values()},
}
TOOLBAR_JS = """(() => { const q = s => document.querySelector(s), slot = n => q('[data-amu-rv="' + n + '"]');
  const vis = n => { const e = slot(n); return !!e && getComputedStyle(e).display !== 'none' && e.getBoundingClientRect().width > 0; };
  const star = q('[data-amu-rv="mark"] button'), prog = slot('progress');
  return {review: document.documentElement.dataset.amuReview || null, state: document.documentElement.dataset.amuState || null,
    slots: [...document.querySelectorAll('[data-amu-rv]')].map(e => e.dataset.amuRv),
    deck: slot('deck') ? slot('deck').textContent : null,
    counts: [...document.querySelectorAll('[data-amu-rv="counts"] .amu-rv-n')].map(e => e.textContent),
    progress: q('.amu-rv-progress-text') ? q('.amu-rv-progress-text').textContent : null,
    progressDetail: prog ? prog.title : null,
    done: prog && prog.dataset.done !== undefined ? Number(prog.dataset.done) : null,
    remaining: prog && prog.dataset.remaining !== undefined ? Number(prog.dataset.remaining) : null,
    fill: q('.amu-rv-fill') ? q('.amu-rv-fill').style.width : null,
    star: star ? {text: star.textContent, pressed: star.getAttribute('aria-pressed'), title: star.title} : null,
    visible: {deck: vis('deck'), counts: vis('counts'), progress: vis('progress'), mark: vis('mark')},
    amuLinks: [...document.querySelectorAll('link[href*="anki_tipunchlabs_ui"]')].map(l => l.href.split('/').pop()),
    amuScripts: [...document.querySelectorAll('script[src*="anki_tipunchlabs_ui"]')].map(l => l.src.split('/').pop()),
    overflowX: document.documentElement.scrollWidth > window.innerWidth,
    innerHeight: window.innerHeight, focus: document.hasFocus()};
})()"""
BOTTOM_JS = """(() => { const q = s => document.querySelector(s), b = q('#amu-help');
  return {question: !!q('#ansbut'),
    ansCounts: ['new-count', 'learn-count', 'review-count'].map(c => { const e = q('#ansbut .' + c); return e ? e.innerText : null; }),
    help: b ? {text: b.innerText, title: b.title,
      editRow: b.getBoundingClientRect().top === q('#innertable td.stat button').getBoundingClientRect().top,
      inside: b.getBoundingClientRect().bottom <= window.innerHeight} : null,
    amuLinks: [...document.querySelectorAll('link[href*="anki_tipunchlabs_ui"]')].map(l => l.href.split('/').pop()),
    amuScripts: [...document.querySelectorAll('script[src*="anki_tipunchlabs_ui"]')].map(l => l.src.split('/').pop()),
    innerHeight: window.innerHeight, focus: document.hasFocus()};
})()"""
CARD_JS = """(() => { const m = document.getElementById('_mark');
  return {nativeStar: m ? (!m.hidden && getComputedStyle(m).display !== 'none') : null,
    amuLinks: [...document.querySelectorAll('link[href*="anki_tipunchlabs_ui"]')].map(l => l.href.split('/').pop()),
    amuScripts: [...document.querySelectorAll('script[src*="anki_tipunchlabs_ui"]')].map(l => l.src.split('/').pop()),
    amuNodes: document.querySelectorAll('[data-amu-rv], #amu-help, .amu-help').length,
    viewport: [window.innerWidth, window.innerHeight], focus: document.hasFocus()};
})()"""
HELP_JS = """(() => ({title: document.querySelector('h1') ? document.querySelector('h1').innerText : null,
  sections: [...document.querySelectorAll('.amu-help section')].map(s => ({name: s.querySelector('h2').innerText,
    rows: [...s.querySelectorAll('dt')].map(dt => [[...dt.querySelectorAll('kbd')].map(k => k.innerText).join(' / '),
                                                   dt.nextElementSibling ? dt.nextElementSibling.innerText : null])})),
  bg: getComputedStyle(document.body).backgroundColor, night: document.documentElement.classList.contains('night-mode'),
  amuLinks: [...document.querySelectorAll('link[href*="anki_tipunchlabs_ui"]')].map(l => l.href.split('/').pop())}))()"""


def probe(s: Session) -> dict[str, Any]:
    """Toolbar, bottom bar and card page of the current review screen, and the oracle."""
    out = {
        "toolbar": s.eval("toolbar", TOOLBAR_JS),
        "bottom": s.eval("bottom", BOTTOM_JS),
        "card": s.eval("reviewer", CARD_JS),
    }
    out["oracle"] = s.drive("review_extras")["result"]
    out["review_state"] = s.drive("review_state")["result"]
    return out


def settle(s: Session, addon: bool) -> None:
    """Give the toolbar the time to receive the state Anki computes after a question, answer or operation."""
    time.sleep(0.8)
    if addon:
        poll(lambda: s.eval("toolbar", "document.documentElement.dataset.amuReview") is not None, 5)


def both_sizes(s: Session, name: str) -> None:
    for w, h in SIZES:
        s.set_size(w, h)
        time.sleep(1.2)
        s.pointer_home()
        s.shot(f"{name}-{w}")
    s.set_size(*SIZES[0])
    time.sleep(0.8)


def key(s: Session, k: str) -> None:
    s.pointer_home()
    s.x.key(k)


def to_plain_question(s: Session) -> None:
    """A question that is not a type-in card (its field would take the keys). Each Good it gives on the way is
    counted on the session (`skips`): which cards it meets depends on the fixture's queue order."""
    for _ in range(10):
        if not bottom_state(s)["question"]:
            key(s, "3")
            wait_question(s)
            s.skips = getattr(s, "skips", 0) + 1
        if s.eval("reviewer", CARD_KIND_JS)["kind"] != "TY":
            return
        key(s, "Return")
        wait_answer(s)
    raise RuntimeError("no plain question reached")


def record(report: dict[str, Any], name: str, s: Session, addon: bool) -> dict[str, Any]:
    settle(s, addon)
    p = probe(s)
    p["skips"] = getattr(s, "skips", 0)
    report.setdefault("probes", {})[name] = p
    return p


# phases --------------------------------------------------------------------------------------------------
def start(s: Session, report: dict[str, Any]) -> None:
    report["gl"] = gl_evidence(s)
    time.sleep(1.5)
    click_deck(s, "Python")
    s.wait_for(lambda: "overview" in s.roles(), 20, "overview")
    time.sleep(1.0)
    x, y = s.element_screen_xy("overview", "#study")
    s.x.click(x, y)
    wait_question(s)


def screens(s: Session, report: dict[str, Any], addon: bool, lang: str) -> None:
    """Question and answer in both themes and both sizes."""
    for theme in ("light", "dark"):
        set_theme(s, theme)
        to_plain_question(s)
        both_sizes(s, f"{lang}-{theme}-q")
        record(report, f"{theme}-q", s, addon)
        key(s, "Return")
        wait_answer(s)
        both_sizes(s, f"{lang}-{theme}-a")
        record(report, f"{theme}-a", s, addon)
        key(s, "3")
        wait_question(s)
    set_theme(s, "light")


def progress(s: Session, report: dict[str, Any], addon: bool) -> None:
    """Answers, undo, Again, bury and undo; the toolbar figures are judged against the oracle afterwards."""
    steps: list[tuple[str, Callable[[], None]]] = [("open", lambda: None)]

    def answer(ease: str) -> Callable[[], None]:
        def run() -> None:
            to_plain_question(s)
            key(s, "Return")
            wait_answer(s)
            key(s, ease)
            wait_question(s)

        return run

    def undo() -> None:
        focus_card_area(s)
        key(s, "u")
        wait_question(s)

    def bury() -> None:
        to_plain_question(s)
        key(s, "minus")
        wait_question(s)

    steps += [("good-1", answer("3")), ("good-2", answer("3")), ("good-3", answer("3")), ("undo-answer", undo)]
    steps += [("again", answer("1")), ("bury", bury), ("undo-bury", undo)]
    for name, fn in steps:
        fn()
        record(report, f"progress-{name}", s, addon)
    report["progress_steps"] = [n for n, _ in steps]


def mark(s: Session, report: dict[str, Any], addon: bool) -> None:
    to_plain_question(s)
    record(report, "mark-0", s, addon)
    if addon:
        x, y = s.element_screen_xy("toolbar", '[data-amu-rv="mark"] button')
        s.x.click(x, y)
    else:
        key(s, "*")
    poll(lambda: s.drive("review_extras")["result"]["marked"], 10)
    record(report, "mark-click", s, addon)
    s.x.key("space")  # no pointer move: the key must reach the reviewer right after the click
    report["space_after_star"] = poll(lambda: len(bottom_state(s)["eases"]) >= 2, 10)
    record(report, "mark-space", s, addon)
    for name, k in (("mark-star-key", "*"), ("mark-undo", "u"), ("mark-star-key-2", "*")):
        key(s, k)
        time.sleep(1.0)
        record(report, name, s, addon)
    key(s, "3")
    wait_question(s)


def help_phase(s: Session, report: dict[str, Any], addon: bool, lang: str) -> None:
    """`?` and the bottom-bar button; in the native run `?` must change nothing."""
    to_plain_question(s)
    before = s.drive("review_state")["result"]
    s.pointer_home()
    s.x.key("shift+question")
    title = HELP_TITLE[lang]
    opened = poll(lambda: title in s.drive("review_state")["result"]["windows"], 10)
    time.sleep(1.5)
    after = s.drive("review_state")["result"]
    h: dict[str, Any] = {"key_opened": opened, "windows_before": before["windows"], "windows_after": after["windows"]}
    h["unchanged"] = all(before.get(k) == after.get(k) for k in ("state", "reviewer_state", "revlog", "notes", "card"))
    report["help"] = h
    # Same native actions in both modes from here (Space, Good, theme and size), so end states compare.
    if addon:
        s.wait_for(lambda: "help" in s.roles(), 15, "help page")
        time.sleep(1.0)
        h["page"] = s.eval("help", HELP_JS)
        h["oracle"] = s.drive("review_extras")["result"]
        s.shot(f"{lang}-light-help-1280")
        s.x.key("Escape")
        h["esc_closed"] = poll(lambda: title not in s.drive("review_state")["result"]["windows"], 10)
        time.sleep(0.8)
    s.x.key("space")
    h["space_after_close"] = poll(lambda: len(bottom_state(s)["eases"]) >= 2, 10)
    key(s, "3")
    wait_question(s)
    to_plain_question(s)
    set_theme(s, "dark")
    s.set_size(*SIZES[1])
    time.sleep(1.5)
    if addon:
        x, y = s.element_screen_xy("bottom", "#amu-help")
        s.x.click(x, y)
        h["button_opened"] = poll(lambda: title in s.drive("review_state")["result"]["windows"], 10)
        s.wait_for(lambda: "help" in s.roles(), 15, "help page")
        time.sleep(1.2)
        h["page_dark"] = s.eval("help", HELP_JS)
        s.shot(f"{lang}-dark-help-1920")
        s.x.key("Escape")
        h["button_esc_closed"] = poll(lambda: title not in s.drive("review_state")["result"]["windows"], 10)
    s.set_size(*SIZES[0])
    set_theme(s, "light")
    focus_card_area(s)


def due_counts(s: Session, report: dict[str, Any], addon: bool) -> None:
    to_plain_question(s)
    s.drive("prefs_due_counts", on=False)
    time.sleep(1.5)
    key(s, "Return")  # the native counters follow on the next screen of the reviewer
    wait_answer(s)
    key(s, "3")
    wait_question(s)
    record(report, "duecounts-off", s, addon)
    s.drive("prefs_due_counts", on=True)
    time.sleep(1.5)
    key(s, "Return")
    wait_answer(s)
    key(s, "3")
    wait_question(s)
    record(report, "duecounts-on", s, addon)


def typein(s: Session, report: dict[str, Any], addon: bool) -> None:
    """Walk with Return + Good to the type-in card, type `?` into its field."""
    for _ in range(30):
        wait_question(s)
        if s.eval("reviewer", CARD_KIND_JS)["kind"] == "TY":
            break
        key(s, "Return")
        wait_answer(s)
        key(s, "3")
    else:
        raise RuntimeError("no type-in card reached")
    x, y = s.element_screen_xy("reviewer", "#typeans")
    s.x.click(x, y)
    time.sleep(0.5)
    before = s.drive("review_state")["result"]["windows"]
    s.x.key("shift+question")
    time.sleep(1.5)
    report["typein"] = {
        "value": s.eval("reviewer", "document.getElementById('typeans').value"),
        "windows_before": before,
        "windows_after": s.drive("review_state")["result"]["windows"],
    }
    key(s, "Return")
    wait_answer(s)
    key(s, "3")
    wait_question(s)


def write(s: Session, conf: dict[str, Any]) -> dict[str, Any]:
    res = s.drive("write_config", addon="anki_tipunchlabs_ui", conf=conf)["result"]
    time.sleep(2.0)
    return res


def review_again(s: Session) -> None:
    s.x.key("d")
    s.wait_for(lambda: "deckbrowser" in s.roles(), 20, "deck browser")
    time.sleep(1.0)
    click_deck(s, "Python")
    s.wait_for(lambda: "overview" in s.roles(), 20, "overview")
    time.sleep(1.0)
    x, y = s.element_screen_xy("overview", "#study")
    s.x.click(x, y)
    wait_question(s)


def kill(s: Session, report: dict[str, Any]) -> None:
    """Each extra off alone, all four off, reviewer off; back to the defaults."""
    k: dict[str, Any] = {}
    report["kill"] = k
    to_plain_question(s)
    for extra, cfg in SWITCH.items():
        write(s, {**DEFAULT_CONF, cfg: False})
        focus_card_area(s)
        p = record(report, f"kill-{extra}", s, True)
        if extra == "shortcuts_help":
            s.pointer_home()
            s.x.key("shift+question")
            time.sleep(1.5)
            p["help_key_windows"] = s.drive("review_state")["result"]["windows"]
        k[extra] = {"on": p["oracle"]["on"]}
    write(s, {**DEFAULT_CONF, **{c: False for c in SWITCH.values()}})
    focus_card_area(s)
    record(report, "kill-all-live", s, True)
    review_again(s)
    p = record(report, "kill-all-entry", s, True)
    both_sizes(s, "en-light-q-extras-off")
    k["all"] = {"on": p["oracle"]["on"]}
    write(s, {**DEFAULT_CONF, "features": {**DEFAULT_CONF["features"], "reviewer": False}})
    review_again(s)
    p = record(report, "kill-reviewer-entry", s, True)
    k["reviewer"] = {"on": p["oracle"]["on"]}
    write(s, DEFAULT_CONF)
    review_again(s)
    p = record(report, "kill-restored", s, True)
    k["restored"] = {"on": p["oracle"]["on"]}


def finish(s: Session) -> None:
    for t in [w for w in s.drive("review_state")["result"]["windows"] if "shortcuts" in w or "raccourcis" in w]:
        s.drive("close_window", title=t)
    to_plain_question(s)  # a type-in field would take the `d`; the add-on run's kill phase has done the same
    s.pointer_home()
    s.x.key("d")
    s.wait_for(lambda: "deckbrowser" in s.roles(), 20, "deck browser")
    time.sleep(1.0)


def run(run_name: str, mode: str) -> dict[str, Any]:
    """S4a check end to end (one launch)."""
    addon = mode in ("addon", "fr")
    lang = "fr" if mode == "fr" else "en"
    addons = {"anki_tipunchlabs_ui": ADDON_SRC} if addon else None
    report: dict[str, Any] = {"run": run_name, "mode": mode, "lang": lang}
    with Session(
        run_name,
        FIXTURES / "F" / "collection.anki2",
        addons=addons,
        driver=True,
        lang="fr_FR" if mode == "fr" else "en_US",
    ) as s:
        s.start()
        phases: list[tuple[str, Callable[[], None]]] = [
            ("start", lambda: start(s, report)),
            ("screens", lambda: screens(s, report, addon, lang)),
        ]
        if mode == "fr":
            phases += [("help", lambda: help_phase(s, report, True, lang))]
        else:
            phases += [
                ("progress", lambda: progress(s, report, addon)),
                ("mark", lambda: mark(s, report, addon)),
                ("help", lambda: help_phase(s, report, addon, lang)),
                ("due_counts", lambda: due_counts(s, report, addon)),
                ("typein", lambda: typein(s, report, addon)),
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
            (s.out / "s4a-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
        if not ok:
            try:
                finish(s)
            except Exception as exc:  # noqa: BLE001 - quit below still runs and records the windows left
                report.setdefault("errors", {})["cleanup"] = repr(exc)
        report["exit_code"] = s.quit()
        doc = s.snapshot("end")
    fixture_doc = json.loads((FIXTURES / "F" / "snapshot-fixture.json").read_text())
    report["logical_sha256"] = doc["logical_sha256"]
    report["net_effect"] = snapshot.net_effect(fixture_doc, doc)
    (s.out / "s4a-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    return report


if __name__ == "__main__":
    rep = run(sys.argv[1], sys.argv[2])
    print(json.dumps({k: rep.get(k) for k in ("run", "mode", "phases", "exit_code", "logical_sha256")}, indent=2))
    phases = rep.get("phases", {})
    sys.exit(0 if all(v == "ok" for v in phases.values()) and len(phases) == rep.get("n_phases") else 1)
