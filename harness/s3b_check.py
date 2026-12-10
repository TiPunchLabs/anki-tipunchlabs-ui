"""S3b check in a disposable instance: the review screen, six note types, both themes, both sizes, every
native reviewer shortcut, the card page left alone and the reviewer kill switch.

One launch per mode on fixture F, same native actions in both modes (so normalized end states compare):
walk -> driven shortcut checklist -> kill switch (add-on mode: reviewer off through the config-updated
action, live) -> question and answer again.
The walk answers the Python deck with Return then 3 until each of the six note types has been seen. On the
first card of each type, question and answer are captured at 1280x800 and 1920x1080 in light and in dark:
the theme is switched live through Preferences on that same card (the fixture has about 52 cards due today,
too few for a separate walk per theme). Each capture probes the card page (native variables, colours,
classes, inline styles, #qa template output and styles), the bottom bar and the toolbar.
A phase that fails is recorded in the report; the report is always written and Anki always quit.
Usage: uv run python -m harness.s3b_check <run> <native|addon>
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import time
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

from harness import snapshot
from harness.paths import ADDON_SRC, FIXTURES
from harness.reviewer_driver import CARD_KIND_JS, bottom_state, click_deck, wait_answer, wait_question
from harness.s3a_check import CARD_VARS, gl_evidence
from harness.session import Session

SIZES = ((1280, 800), (1920, 1080))
NOTE_TYPES = 6
MAX_STEPS = 80  # the queue order of a fixture rebuilt at another hour can put a note type late (s4b2: none in 24)
THEME_INDEX = {"light": 1, "dark": 2}
EQUAL_VIEWPORT_H = 600
CARD_JS = """(() => { const r = getComputedStyle(document.documentElement), qa = document.getElementById('qa');
  const vars = {}; for (const v of __VARS__) vars[v] = r.getPropertyValue(v).trim();
  const styles = [...document.querySelectorAll('#qa, #qa *')].map(e => { const s = getComputedStyle(e);
    return [e.tagName, s.color, s.backgroundColor, s.fontFamily, s.fontSize, s.fontWeight, s.lineHeight,
            s.textAlign, s.width, s.margin, s.padding, s.borderTopColor, s.borderRadius].join('|'); });
  return {vars, bodyBg: getComputedStyle(document.body).backgroundColor, bodyColor: getComputedStyle(document.body).color,
          bodyClass: document.body.className, htmlClass: document.documentElement.className,
          htmlStyle: document.documentElement.getAttribute('style'), bodyStyle: document.body.getAttribute('style'),
          qaHtml: qa ? qa.innerHTML : null, qaStyles: styles, viewport: [window.innerWidth, window.innerHeight],
          amuLinks: [...document.querySelectorAll('link[href*="anki_tipunchlabs_ui"]')].map(l => l.href.split('/').pop()),
          amuScripts: [...document.querySelectorAll('script[src*="anki_tipunchlabs_ui"]')].map(l => l.src.split('/').pop())};
})()""".replace("__VARS__", json.dumps(list(CARD_VARS)))
BAR_JS = """(() => { const h = document.documentElement, cs = s => { const e = document.querySelector(s);
    return e ? getComputedStyle(e) : null; };
  const btn = s => { const c = cs(s); return c ? [c.backgroundColor, c.color, c.borderTopColor, c.fontFamily.slice(0, 30)] : null; };
  return {night: h.classList.contains('night-mode'), amuGround: h.dataset.amuGround || null,
          amuState: h.dataset.amuState || null, bodyBg: getComputedStyle(document.body).backgroundColor,
          amuLinks: [...document.querySelectorAll('link[href*="anki_tipunchlabs_ui"]')].map(l => l.href.split('/').pop()),
          ansbut: btn('#ansbut'), defease: btn('#defease'), ease1: btn('button[data-ease="1"]'),
          counters: ['new-count', 'learn-count', 'review-count'].map(c => { const e = document.querySelector('#ansbut .' + c);
            return e ? [e.innerText, getComputedStyle(e).color, getComputedStyle(e).fontFamily.slice(0, 30)] : null; }),
          intervals: [...document.querySelectorAll('button[data-ease] .nobold')].map(e => e.innerText),
          decksColor: cs('#decks') ? cs('#decks').color : null, innerHeight: window.innerHeight};
})()"""


LENGTH_FIELDS = (8, 9, 10)  # width, margin, padding in a CARD_JS style row: the lengths a viewport can change


def _mask_lengths(row: str) -> str:
    parts = row.split("|")
    return "|".join(re.sub(r"\d+(\.\d+)?", "#", p) if i in LENGTH_FIELDS else p for i, p in enumerate(parts))


def _digest(card: dict[str, Any], dump: Path | None = None) -> dict[str, Any]:
    """Card page probe with the template output reduced to hashes; the raw output goes to `dump`."""
    out = {k: v for k, v in card.items() if k not in ("qaHtml", "qaStyles")}
    html, styles = card["qaHtml"] or "", card["qaStyles"]
    out["qaHtml_sha256"] = hashlib.sha256(html.encode()).hexdigest()
    out["qaStyles_sha256"] = hashlib.sha256("\n".join(styles).encode()).hexdigest()
    # Viewport-derived sizes masked (numbers in the HTML; width, margin, padding in the styles; colours, fonts,
    # weights and borders stay exact): tells sizes computed from the card viewport from any other change.
    out["qaHtml_masked_sha256"] = hashlib.sha256(re.sub(r"\d+(\.\d+)?", "#", html).encode()).hexdigest()
    out["qaStyles_masked_sha256"] = hashlib.sha256("\n".join(_mask_lengths(r) for r in styles).encode()).hexdigest()
    out["qaStyles_count"] = len(styles)
    if dump is not None:
        dump.parent.mkdir(parents=True, exist_ok=True)
        dump.write_text(json.dumps({"qaHtml": html, "qaStyles": styles}, ensure_ascii=False, indent=1))
        out["dump"] = dump.name
    return out


def probe_review(s: Session, name: str | None = None) -> dict[str, Any]:
    """Card page, bottom bar and toolbar of the current review screen (raw card output dumped under `name`)."""
    dump = s.out / "cards" / f"{name}.json" if name else None
    return {
        "card_page": _digest(s.eval("reviewer", CARD_JS), dump),
        "bottom": s.eval("bottom", BAR_JS),
        "toolbar": s.eval("toolbar", BAR_JS),
    }


def state(s: Session) -> dict[str, Any]:
    """Reviewer, card and collection state through the driver (read-only)."""
    return s.drive("review_state")["result"]


def poll(cond: Callable[[], bool], timeout: float, step: float = 0.3) -> bool:
    """Bounded wait for a condition; returns whether it held (never raises)."""
    end = time.time() + timeout
    while time.time() < end:
        try:
            held = bool(cond())
        except Exception:  # noqa: BLE001 - transient DevTools/driver states while pages reload
            held = False
        if held:
            return True
        time.sleep(step)
    return False


def both_sizes(s: Session, name: str) -> None:
    """Screenshots at both window sizes, back to the first size."""
    for w, h in SIZES:
        s.set_size(w, h)
        time.sleep(1.2)
        s.pointer_home()
        s.shot(f"{name}-{w}")
    s.set_size(*SIZES[0])
    time.sleep(0.8)


def set_theme(s: Session, theme: str) -> dict[str, Any]:
    """Switch the theme live through Preferences and wait until the pages follow."""
    res = s.drive("prefs_theme", index=THEME_INDEX[theme])
    night = theme == "dark"
    poll(lambda: s.eval("bottom", "document.documentElement.classList.contains('night-mode')") == night, 10)
    time.sleep(1.5)
    return res


def focus_card_area(s: Session) -> None:
    """Give X keyboard focus back to the main window with a click on the bottom-right corner of the card page.

    :72 has no window manager; a window opened by a shortcut can keep the X focus after it closes.
    """
    ox, oy = s.page_origin("reviewer")
    w, h = s.eval("reviewer", "[window.innerWidth, window.innerHeight]")
    s.x.click(ox + w - 12, oy + h - 12)
    time.sleep(0.5)


def equal_viewport(s: Session, name: str) -> dict[str, Any]:
    """Control for card scripts that size from the viewport (Image Occlusion): resize the window until the card
    page is EQUAL_VIEWPORT_H high, probe, restore. Fail-soft: the outcome is recorded, never raised."""
    try:
        for _ in range(4):
            h = s.eval("reviewer", "window.innerHeight")
            if h == EQUAL_VIEWPORT_H:
                break
            s.set_size(SIZES[0][0], s.size[1] + EQUAL_VIEWPORT_H - h)
            time.sleep(1.5)
        s.pointer_home()
        s.shot(name)
        out = {"reached": s.eval("reviewer", "window.innerHeight") == EQUAL_VIEWPORT_H, "window": list(s.size)}
        out["card_page"] = _digest(s.eval("reviewer", CARD_JS), s.out / "cards" / f"{name}.json")
    except Exception as exc:  # noqa: BLE001 - control only
        out = {"error": repr(exc)}
    s.set_size(*SIZES[0])
    time.sleep(1.2)
    return out


def walk(s: Session, report: dict[str, Any]) -> None:
    """Answer with Return then 3 until every note type is captured, both themes, both sides, both sizes."""
    seen: dict[str, int] = {}
    steps: list[dict[str, Any]] = []
    report["walk"] = {"steps": steps}
    for i in range(1, MAX_STEPS + 1):
        wait_question(s)
        st = state(s)
        nt = st["card"]["notetype"]
        first = nt not in seen
        entry: dict[str, Any] = {"step": i, "cid": st["card"]["cid"], "notetype": nt, "captured": first}
        steps.append(entry)
        if first:
            n = len(seen) + 1
            both_sizes(s, f"t{n}-light-q")
            entry["question"] = {"light": probe_review(s, f"t{n}-light-q")}
            if nt == "Image Occlusion":
                entry["equal_viewport"] = equal_viewport(s, f"t{n}-light-q-eqvp")
            entry["switch_dark"] = set_theme(s, "dark")
            both_sizes(s, f"t{n}-dark-q")
            entry["question"]["dark"] = probe_review(s, f"t{n}-dark-q")
        s.pointer_home()
        s.x.key("Return")
        wait_answer(s)
        if first:
            both_sizes(s, f"t{n}-dark-a")
            entry["answer"] = {"dark": probe_review(s, f"t{n}-dark-a")}
            entry["switch_light"] = set_theme(s, "light")
            both_sizes(s, f"t{n}-light-a")
            entry["answer"]["light"] = probe_review(s, f"t{n}-light-a")
            seen[nt] = i
        s.pointer_home()
        s.x.key("3")
        if len(seen) == NOTE_TYPES:
            break
    wait_question(s)
    report["walk"]["note_types"] = seen
    if len(seen) < NOTE_TYPES:
        raise RuntimeError(f"walk saw {len(seen)} note types: {sorted(seen)}")


# shortcut checklist ------------------------------------------------------------------------------------
Check = Callable[[dict[str, Any], dict[str, Any]], bool]


def _same_card(b: dict[str, Any], a: dict[str, Any]) -> bool:
    return b.get("card", {}).get("cid") == a.get("card", {}).get("cid")


def press(
    s: Session,
    name: str,
    key: str,
    expect: Check,
    log: list[dict[str, Any]],
    opens_window: bool = False,
    popup: bool = False,
) -> None:
    """Press one key on the main window, record before/after state and whether the native effect was observed.

    A window or popup the shortcut opens is awaited (bounded), then closed through its close() and awaited
    gone; X keyboard focus is then given back to the card area.
    """
    before = state(s)
    s.pointer_home()
    s.x.key(key)
    if opens_window:
        poll(lambda: len(set(state(s)["windows"]) - set(before["windows"])) == 1, 20)
    elif popup:
        poll(lambda: state(s)["popup"], 10)
    time.sleep(1.2)
    after = state(s)
    new = sorted(set(after["windows"]) - set(before["windows"]))
    item: dict[str, Any] = {
        "shortcut": name,
        "key": key,
        "before": {k: before.get(k) for k in ("state", "reviewer_state", "revlog", "notes", "card")},
        "after": {k: after.get(k) for k in ("state", "reviewer_state", "revlog", "notes", "card", "auto_advance")},
        "new_windows": new,
        "popup": after["popup"],
        "last_ease": after["last_ease"] if after["revlog"] != before["revlog"] else None,
    }
    item["ok"] = bool(expect(before, {**after, "new_windows": new, "last_ease": item["last_ease"]}))
    if opens_window or popup:
        if after["popup"]:
            item["closed_popup"] = s.drive("close_popup")["result"]
        for title in new:
            item.setdefault("closed", []).append(s.drive("close_window", title=title)["result"])
        gone = poll(lambda: state(s)["windows"] == before["windows"] and not state(s)["popup"], 20)
        if "reviewer" in s.roles():
            focus_card_area(s)
        item["windows_after_close"] = state(s)["windows"]
        item["ok"] = item["ok"] and gone
    log.append(item)
    s.log("shortcut", **{k: item[k] for k in ("shortcut", "key", "ok", "new_windows")})


def to_question(s: Session, plain: bool = True) -> None:
    """Make sure the reviewer shows a question; with `plain`, not a type-in card (its input takes the keys)."""
    for _ in range(8):
        if not bottom_state(s)["question"]:
            s.pointer_home()
            s.x.key("3")
            wait_question(s)
        if not plain or s.eval("reviewer", CARD_KIND_JS)["kind"] != "TY":
            return
        s.pointer_home()
        s.x.key("Return")
        wait_answer(s)
    raise RuntimeError("no plain question card reached")


def to_answer(s: Session) -> None:
    """Make sure the reviewer shows the answer side."""
    if not bottom_state(s)["question"]:
        return
    s.pointer_home()
    s.x.key("Return")
    wait_answer(s)


def _answered(ease: int) -> Check:
    return lambda b, a: a["revlog"] == b["revlog"] + 1 and a["last_ease"] == ease and not _same_card(b, a)


def _shows_answer(b: dict[str, Any], a: dict[str, Any]) -> bool:
    return b["reviewer_state"] == "question" and a["reviewer_state"] == "answer" and _same_card(b, a)


def _opened(b: dict[str, Any], a: dict[str, Any]) -> bool:
    return len(a["new_windows"]) == 1


def _no_change(b: dict[str, Any], a: dict[str, Any]) -> bool:
    keys = ("state", "reviewer_state", "revlog", "notes", "card")
    return all(b.get(k) == a.get(k) for k in keys) and not a["new_windows"] and not a["popup"]


def _queue_of(s: Session, cid: int) -> int:
    return s.drive("card", cid=cid)["result"]["queue"]


def shortcuts(s: Session, report: dict[str, Any]) -> None:
    """Drive every native reviewer shortcut of 26.09.5 (aqt/reviewer.py _shortcutKeys, main.py global keys).

    Answers with Again or Hard bring a card back within minutes, so they come last (card order must not
    depend on the clock); everything before answers with Good or not at all.
    """
    log: list[dict[str, Any]] = []
    report["shortcuts"] = log
    for key in ("space", "Return", "KP_Enter"):
        to_question(s)
        press(s, f"{key} (question: show answer)", key, _shows_answer, log)
        press(s, f"{key} (answer: default ease Good)", key, _answered(3), log)
        wait_question(s)
    to_question(s)
    press(s, "e (edit current note)", "e", _opened, log, opens_window=True)
    to_question(s)
    press(s, "m (context menu)", "m", lambda b, a: a["popup"], log, popup=True)
    for key in ("r", "F5", "5", "6", "7", "v"):
        to_question(s)
        press(s, f"{key} (audio: no audio in fixture F, nothing else may change)", key, _no_change, log)
    to_question(s)
    for flag in range(1, 8):
        press(s, f"Ctrl+{flag} (flag {flag})", f"ctrl+{flag}", lambda b, a, f=flag: a["card"]["flags"] == f, log)
    press(s, "Ctrl+7 again (flag off)", "ctrl+7", lambda b, a: a["card"]["flags"] == 0, log)
    press(s, "* (mark note)", "*", lambda b, a: "marked" in a["card"]["tags"], log)
    press(s, "* again (unmark)", "*", lambda b, a: "marked" not in a["card"]["tags"], log)
    press(s, "Shift+A (auto advance on)", "shift+a", lambda b, a: a["auto_advance"] is True, log)
    press(s, "Shift+A again (auto advance off)", "shift+a", lambda b, a: a["auto_advance"] is False, log)
    for name, key in (
        ("i (card info)", "i"),
        ("Ctrl+Alt+I (previous card info)", "ctrl+alt+i"),
        ("o (deck options)", "o"),
        ("Ctrl+Alt+N (forget card dialog)", "ctrl+alt+n"),
        ("Ctrl+Shift+D (set due date dialog)", "ctrl+shift+d"),
    ):
        to_question(s)
        press(s, name, key, _opened, log, opens_window=True)
    for name, key, queue in (
        ("- (bury card)", "minus", -3),
        ("= (bury note)", "equal", -3),
        ("@ (suspend card)", "shift+at", -1),
        ("! (suspend note)", "shift+exclam", -1),
    ):
        to_question(s)
        cid = state(s)["card"]["cid"]
        press(s, name, key, lambda b, a, c=cid, q=queue: not _same_card(b, a) and _queue_of(s, c) == q, log)
        log[-1]["acted_card_queue"] = _queue_of(s, cid)
        focus_card_area(s)  # the next card may be a type-in card whose focused input would take the `u`
        press(s, "u (undo)", "u", lambda b, a, c=cid: _queue_of(s, c) >= 0, log)
        log[-1]["acted_card_queue"] = _queue_of(s, cid)
    to_question(s)
    press(s, "Ctrl+Delete (delete note)", "ctrl+Delete", lambda b, a: a["notes"] == b["notes"] - 1, log)
    focus_card_area(s)
    press(s, "u (undo delete)", "u", lambda b, a: a["notes"] == b["notes"] + 1, log)
    for name, key in (("t (statistics)", "t"), ("b (browse)", "b"), ("a (add)", "a")):
        to_question(s)
        press(s, name, key, _opened, log, opens_window=True)
    to_question(s)
    press(s, "s (study key: review -> overview)", "s", lambda b, a: a["state"] == "overview", log)
    press(s, "s again (overview -> review)", "s", lambda b, a: a["state"] == "review", log)
    wait_question(s)
    for ease in (4, 3, 2, 1):
        to_question(s, plain=False)
        to_answer(s)
        press(s, f"{ease} (answer: ease {ease})", str(ease), _answered(ease), log)
        wait_question(s)
    focus_card_area(s)  # after Again the next card may be a type-in card whose focused input would take the `d`
    press(s, "d (decks)", "d", lambda b, a: a["state"] == "deckBrowser", log)
    report["shortcuts_ok"] = all(i["ok"] for i in log)
    report["shortcuts_not_driven"] = {
        "y": "sync: network action from the disposable profile",
        "Shift+V": "record voice: opens the microphone recorder",
        "Ctrl+Alt+E": "create copy: opens Add with the note's content; closing it needs a discard confirmation",
        "Ctrl+:": "debug console (main window, not the reviewer)",
        "Korean layout keys": "duplicates of 1-4 for a Korean keyboard layout",
    }


def review_again(s: Session, label: str, report: dict[str, Any]) -> None:
    """From the deck list: open Python, study, capture question and answer with probes."""
    s.wait_for(lambda: "deckbrowser" in s.roles(), 20, "deck browser")
    time.sleep(1.0)
    click_deck(s, "Python")
    s.wait_for(lambda: "overview" in s.roles(), 20, "overview")
    time.sleep(1.0)
    x, y = s.element_screen_xy("overview", "#study")
    s.x.click(x, y)
    wait_question(s)
    both_sizes(s, f"{label}-q")
    report[label] = {"question": probe_review(s, f"{label}-q")}
    s.pointer_home()
    s.x.key("Return")
    wait_answer(s)
    both_sizes(s, f"{label}-a")
    report[label]["answer"] = probe_review(s, f"{label}-a")
    s.pointer_home()
    s.x.key("3")
    wait_question(s)
    s.x.key("d")
    s.wait_for(lambda: "deckbrowser" in s.roles(), 20, "deck browser")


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


def run(run_name: str, mode: str) -> dict[str, Any]:
    """S3b check end to end (one launch)."""
    addons = {"anki_tipunchlabs_ui": ADDON_SRC} if mode == "addon" else None
    report: dict[str, Any] = {"run": run_name, "mode": mode}

    def start_review() -> None:
        report["gl"] = gl_evidence(s)
        time.sleep(1.5)
        click_deck(s, "Python")
        s.wait_for(lambda: "overview" in s.roles(), 20, "overview")
        time.sleep(1.0)
        x, y = s.element_screen_xy("overview", "#study")
        s.x.click(x, y)

    def kill() -> None:
        if mode == "addon":
            conf = {"features": {"theme": True, "deck_screen": True, "reviewer": False}, "deck_screen_today_block": True}
            report["kill_reviewer"] = s.drive("write_config", addon="anki_tipunchlabs_ui", conf=conf)
        time.sleep(2.0)
        review_again(s, "reviewer-off", report)

    with Session(run_name, FIXTURES / "F" / "collection.anki2", addons=addons, driver=True) as s:
        s.start()
        try:
            for name, fn in (
                ("start", start_review),
                ("walk", lambda: walk(s, report)),
                ("shortcuts", lambda: shortcuts(s, report)),
                ("kill", kill),
            ):
                if not _phase(report, name, fn):
                    break
        finally:
            (s.out / "s3b-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
        report["exit_code"] = s.quit()
        doc = s.snapshot("end")
    fixture_doc = json.loads((FIXTURES / "F" / "snapshot-fixture.json").read_text())
    report["logical_sha256"] = doc["logical_sha256"]
    report["net_effect"] = snapshot.net_effect(fixture_doc, doc)
    (s.out / "s3b-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    return report


if __name__ == "__main__":
    rep = run(sys.argv[1], sys.argv[2])
    keys = ("run", "mode", "phases", "exit_code", "logical_sha256", "shortcuts_ok")
    print(json.dumps({k: rep.get(k) for k in keys}, indent=2))
    sys.exit(0 if all(v == "ok" for v in rep.get("phases", {}).values()) and len(rep.get("phases", {})) == 4 else 1)
