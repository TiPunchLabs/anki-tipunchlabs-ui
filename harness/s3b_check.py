"""S3b check in a disposable instance: the review screen, six note types, both themes, both sizes, every
native reviewer shortcut, the card page left alone and the reviewer kill switch.

One launch per mode on fixture F, same native actions in both modes (so normalized end states compare):
light walk -> Preferences switch to dark at runtime -> dark walk -> driven shortcut checklist (dark) ->
kill switch (add-on mode: reviewer off through the config-updated action, live) -> question and answer again.
A walk answers the Python deck with Return then 3 until each of the six note types has been seen on both
sides; the first card of each type is captured at 1280x800 and 1920x1080 on both sides, with probes of the
card page (native variables, colours, #qa template output and styles), the bottom bar and the toolbar.
Usage: uv run python -m harness.s3b_check <run> <native|addon>
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from collections.abc import Callable
from typing import Any

from harness import snapshot
from harness.paths import ADDON_SRC, FIXTURES
from harness.reviewer_driver import bottom_state, click_deck, wait_answer, wait_question
from harness.s3a_check import CARD_VARS, gl_evidence
from harness.session import Session

SIZES = ((1280, 800), (1920, 1080))
NOTE_TYPES = 6
MAX_STEPS = 24
CARD_JS = """(() => { const r = getComputedStyle(document.documentElement), qa = document.getElementById('qa');
  const vars = {}; for (const v of __VARS__) vars[v] = r.getPropertyValue(v).trim();
  const styles = [...document.querySelectorAll('#qa, #qa *')].map(e => { const s = getComputedStyle(e);
    return [e.tagName, s.color, s.backgroundColor, s.fontFamily, s.fontSize, s.fontWeight, s.lineHeight,
            s.textAlign, s.width, s.margin, s.padding, s.borderTopColor, s.borderRadius].join('|'); });
  return {vars, bodyBg: getComputedStyle(document.body).backgroundColor, bodyColor: getComputedStyle(document.body).color,
          bodyClass: document.body.className, htmlStyle: document.documentElement.getAttribute('style'),
          bodyStyle: document.body.getAttribute('style'), qaHtml: qa ? qa.innerHTML : null, qaStyles: styles,
          amuLinks: [...document.querySelectorAll('link[href*="anki_modern_ui"]')].map(l => l.href.split('/').pop()),
          amuScripts: [...document.querySelectorAll('script[src*="anki_modern_ui"]')].map(l => l.src.split('/').pop())};
})()""".replace("__VARS__", json.dumps(list(CARD_VARS)))
BAR_JS = """(() => { const h = document.documentElement, cs = s => { const e = document.querySelector(s);
    return e ? getComputedStyle(e) : null; };
  const btn = s => { const c = cs(s); return c ? [c.backgroundColor, c.color, c.borderTopColor, c.fontFamily.slice(0, 30)] : null; };
  return {night: h.classList.contains('night-mode'), amuGround: h.dataset.amuGround || null,
          amuState: h.dataset.amuState || null, bodyBg: getComputedStyle(document.body).backgroundColor,
          amuLinks: [...document.querySelectorAll('link[href*="anki_modern_ui"]')].map(l => l.href.split('/').pop()),
          ansbut: btn('#ansbut'), defease: btn('#defease'), ease1: btn('button[data-ease="1"]'),
          counters: ['new-count', 'learn-count', 'review-count'].map(c => { const e = document.querySelector('#ansbut .' + c);
            return e ? [e.innerText, getComputedStyle(e).color, getComputedStyle(e).fontFamily.slice(0, 30)] : null; }),
          intervals: [...document.querySelectorAll('button[data-ease] .nobold')].map(e => e.innerText),
          decksColor: cs('#decks') ? cs('#decks').color : null};
})()"""


def _digest(card: dict[str, Any]) -> dict[str, Any]:
    """Card page probe with the template output reduced to hashes (full text kept out of the report)."""
    out = {k: v for k, v in card.items() if k not in ("qaHtml", "qaStyles")}
    out["qaHtml_sha256"] = hashlib.sha256((card["qaHtml"] or "").encode()).hexdigest()
    out["qaStyles_sha256"] = hashlib.sha256("\n".join(card["qaStyles"]).encode()).hexdigest()
    out["qaStyles_count"] = len(card["qaStyles"])
    return out


def probe_review(s: Session) -> dict[str, Any]:
    """Card page, bottom bar and toolbar of the current review screen."""
    return {
        "card_page": _digest(s.eval("reviewer", CARD_JS)),
        "bottom": s.eval("bottom", BAR_JS),
        "toolbar": s.eval("toolbar", BAR_JS),
    }


def state(s: Session) -> dict[str, Any]:
    """Reviewer, card and collection state through the driver (read-only)."""
    return s.drive("review_state")["result"]


def both_sizes(s: Session, name: str) -> None:
    """Screenshots at both window sizes, back to the first size."""
    for w, h in SIZES:
        s.set_size(w, h)
        time.sleep(1.2)
        s.pointer_home()
        s.shot(f"{name}-{w}")
    s.set_size(*SIZES[0])
    time.sleep(0.8)


def focus_card_area(s: Session) -> None:
    """Give X keyboard focus back to the main window with a click on the bottom-right corner of the card page.

    :72 has no window manager; a window opened by a shortcut can keep the X focus after it closes.
    """
    ox, oy = s.page_origin("reviewer")
    w, h = s.eval("reviewer", "[window.innerWidth, window.innerHeight]")
    s.x.click(ox + w - 12, oy + h - 12)
    time.sleep(0.5)


def walk(s: Session, theme: str, report: dict[str, Any]) -> None:
    """Answer with Return then 3 until every note type is captured on both sides in this theme."""
    seen: dict[str, dict[str, Any]] = {}
    steps: list[dict[str, Any]] = []
    for i in range(1, MAX_STEPS + 1):
        wait_question(s)
        st = state(s)
        nt = st["card"]["notetype"]
        first = nt not in seen
        entry: dict[str, Any] = {"step": i, "cid": st["card"]["cid"], "notetype": nt, "captured": first}
        if first:
            slug = f"{theme}-{len(seen) + 1}"
            both_sizes(s, f"{slug}-q")
            entry["question"] = probe_review(s)
        s.pointer_home()
        s.x.key("Return")
        wait_answer(s)
        if first:
            both_sizes(s, f"{slug}-a")
            entry["answer"] = probe_review(s)
            seen[nt] = {"slug": slug, "step": i}
        s.pointer_home()
        s.x.key("3")
        steps.append(entry)
        if len(seen) == NOTE_TYPES:
            break
    wait_question(s)
    report[f"{theme}-walk"] = {"note_types": seen, "steps": steps}


# shortcut checklist ------------------------------------------------------------------------------------
Check = Callable[[dict[str, Any], dict[str, Any]], bool]


def _same_card(b: dict[str, Any], a: dict[str, Any]) -> bool:
    return b.get("card", {}).get("cid") == a.get("card", {}).get("cid")


def press(s: Session, name: str, key: str, expect: Check, log: list[dict[str, Any]], close_new: bool = False) -> None:
    """Press one key on the main window, record before/after state and whether the native effect was observed."""
    before = state(s)
    s.pointer_home()
    s.x.key(key)
    time.sleep(1.5)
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
    if close_new:
        if after["popup"]:
            item["closed_popup"] = s.drive("close_popup")["result"]
        for title in new:
            item.setdefault("closed", []).append(s.drive("close_window", title=title)["result"])
        time.sleep(1.0)
        if "reviewer" in s.roles():
            focus_card_area(s)
        item["windows_after_close"] = state(s)["windows"]
        item["ok"] = item["ok"] and item["windows_after_close"] == before["windows"]
    log.append(item)
    s.log("shortcut", **{k: item[k] for k in ("shortcut", "key", "ok", "new_windows")})


def to_question(s: Session) -> None:
    """Make sure the reviewer shows a question (answer the current card with Good if needed)."""
    if bottom_state(s)["question"]:
        return
    s.pointer_home()
    s.x.key("3")
    wait_question(s)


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


def _opens_window(b: dict[str, Any], a: dict[str, Any]) -> bool:
    return len(a["new_windows"]) == 1


def _no_change(b: dict[str, Any], a: dict[str, Any]) -> bool:
    keys = ("state", "reviewer_state", "revlog", "notes", "card")
    return all(b.get(k) == a.get(k) for k in keys) and not a["new_windows"] and not a["popup"]


def _queue_of(s: Session, cid: int) -> int:
    return s.drive("card", cid=cid)["result"]["queue"]


def shortcuts(s: Session, report: dict[str, Any]) -> None:
    """Drive every native reviewer shortcut of 26.09.5 (aqt/reviewer.py _shortcutKeys, main.py global keys)."""
    log: list[dict[str, Any]] = []
    to_question(s)
    for key in ("space", "Return", "KP_Enter"):
        press(s, f"{key} (question: show answer)", key, _shows_answer, log)
        press(s, f"{key} (answer: default ease Good)", key, _answered(3), log)
        wait_question(s)
    for ease in (1, 2, 3, 4):
        to_answer(s)
        press(s, f"{ease} (answer: ease {ease})", str(ease), _answered(ease), log)
        wait_question(s)
    press(s, "e (edit current note)", "e", _opens_window, log, close_new=True)
    press(s, "m (context menu)", "m", lambda b, a: a["popup"], log, close_new=True)
    for key in ("r", "F5", "5", "6", "7", "v"):
        press(s, f"{key} (audio: no audio in fixture F, nothing else may change)", key, _no_change, log)
    for flag in range(1, 8):
        press(s, f"Ctrl+{flag} (flag {flag})", f"ctrl+{flag}", lambda b, a, f=flag: a["card"]["flags"] == f, log)
    press(s, "Ctrl+7 again (flag off)", "ctrl+7", lambda b, a: a["card"]["flags"] == 0, log)
    press(s, "* (mark note)", "*", lambda b, a: "marked" in a["card"]["tags"], log)
    press(s, "* again (unmark)", "*", lambda b, a: "marked" not in a["card"]["tags"], log)
    press(s, "Shift+A (auto advance on)", "shift+a", lambda b, a: a["auto_advance"] is True, log)
    press(s, "Shift+A again (auto advance off)", "shift+a", lambda b, a: a["auto_advance"] is False, log)
    press(s, "i (card info)", "i", _opens_window, log, close_new=True)
    press(s, "Ctrl+Alt+I (previous card info)", "ctrl+alt+i", _opens_window, log, close_new=True)
    press(s, "o (deck options)", "o", _opens_window, log, close_new=True)
    press(s, "Ctrl+Alt+N (forget card dialog)", "ctrl+alt+n", _opens_window, log, close_new=True)
    press(s, "Ctrl+Shift+D (set due date dialog)", "ctrl+shift+d", _opens_window, log, close_new=True)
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
        press(s, "u (undo)", "u", lambda b, a, c=cid: _queue_of(s, c) >= 0, log)
        log[-1]["acted_card_queue"] = _queue_of(s, cid)
    to_question(s)
    press(s, "Ctrl+Delete (delete note)", "ctrl+Delete", lambda b, a: a["notes"] == b["notes"] - 1, log)
    press(s, "u (undo delete)", "u", lambda b, a: a["notes"] == b["notes"] + 1, log)
    for name, key in (("t (statistics)", "t"), ("b (browse)", "b"), ("a (add)", "a")):
        to_question(s)
        press(s, name, key, _opens_window, log, close_new=True)
    to_question(s)
    press(s, "s (study key: review -> overview)", "s", lambda b, a: a["state"] == "overview", log)
    press(s, "s again (overview -> review)", "s", lambda b, a: a["state"] == "review", log)
    wait_question(s)
    press(s, "d (decks)", "d", lambda b, a: a["state"] == "deckBrowser", log)
    report["shortcuts"] = log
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
    q = probe_review(s)
    s.pointer_home()
    s.x.key("Return")
    wait_answer(s)
    both_sizes(s, f"{label}-a")
    report[label] = {"question": q, "answer": probe_review(s)}
    s.pointer_home()
    s.x.key("3")
    wait_question(s)
    s.x.key("d")
    s.wait_for(lambda: "deckbrowser" in s.roles(), 20, "deck browser")


def run(run_name: str, mode: str) -> dict[str, Any]:
    """S3b check end to end (one launch)."""
    addons = {"anki_modern_ui": ADDON_SRC} if mode == "addon" else None
    report: dict[str, Any] = {"run": run_name, "mode": mode}
    with Session(run_name, FIXTURES / "F" / "collection.anki2", addons=addons, driver=True) as s:
        s.start()
        report["gl"] = gl_evidence(s)
        time.sleep(1.5)
        click_deck(s, "Python")
        s.wait_for(lambda: "overview" in s.roles(), 20, "overview")
        time.sleep(1.0)
        x, y = s.element_screen_xy("overview", "#study")
        s.x.click(x, y)
        walk(s, "light", report)
        report["switch_dark"] = s.drive("prefs_theme", index=2)
        time.sleep(2.5)
        s.pointer_home()
        s.shot("switch-dark-review-1280")
        report["after-switch"] = probe_review(s)
        walk(s, "dark", report)
        shortcuts(s, report)
        if mode == "addon":
            conf = {"features": {"theme": True, "deck_screen": True, "reviewer": False}, "deck_screen_today_block": True}
            report["kill_reviewer"] = s.drive("write_config", addon="anki_modern_ui", conf=conf)
        time.sleep(2.0)
        review_again(s, "reviewer-off", report)
        report["exit_code"] = s.quit()
        doc = s.snapshot("end")
    fixture_doc = json.loads((FIXTURES / "F" / "snapshot-fixture.json").read_text())
    report["logical_sha256"] = doc["logical_sha256"]
    report["net_effect"] = snapshot.net_effect(fixture_doc, doc)
    (s.out / "s3b-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    return report


if __name__ == "__main__":
    rep = run(sys.argv[1], sys.argv[2])
    print(json.dumps({k: rep.get(k) for k in ("run", "mode", "exit_code", "logical_sha256", "shortcuts_ok")}, indent=2))
