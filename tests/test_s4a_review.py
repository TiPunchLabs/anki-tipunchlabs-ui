"""S4a review extras, offline: switches and hosts, progress figures, help content with Anki's own labels,
the toolbar/bottom-bar wiring kept off the card page, and the kill-switch contract with earlier configs."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from anki.lang import set_lang, tr_legacyglobal

from addon import i18n
from addon import review_extras as rx

ROOT = Path(__file__).resolve().parents[1]
UI = (ROOT / "addon" / "review_ui.py").read_text()
MAIN = (ROOT / "addon" / "main.py").read_text()
WEB = ROOT / "addon" / "web"
FLAGS = [(1, "Red"), (2, "Orange"), (3, "Green"), (4, "Blue"), (5, "Pink"), (6, "Turquoise"), (7, "Purple")]
KEYS = {1: "1", 2: "2", 3: "3", 4: "4"}


@pytest.fixture(params=["en_US", "fr_FR"])
def lang(request: pytest.FixtureRequest) -> str:
    set_lang(request.param)
    yield request.param
    set_lang("en_US")


def sections(lang: str, keys: dict[int, str] = KEYS) -> list[tuple[str, list[tuple[str, str]]]]:
    return rx.help_sections(tr_legacyglobal, keys.get, FLAGS, lambda k: i18n.t(k, i18n.lang_of(lang)))


def test_every_extra_has_its_own_top_level_switch_default_on() -> None:
    conf = json.loads((ROOT / "addon" / "config.json").read_text())
    assert set(rx.SWITCHES.values()) <= set(conf)
    assert all(conf[k] is (name not in rx.OPT_IN) for name, k in rx.SWITCHES.items())
    assert not set(rx.SWITCHES.values()) & set(conf["features"])
    # a config saved by 0.1.0 has none of the keys: the S4a extras on, the S4c opt-in ones off
    assert rx.wanted({}) == set(rx.SWITCHES) - rx.OPT_IN
    every = {key: True for key in rx.SWITCHES.values()}
    for name, key in rx.SWITCHES.items():
        assert rx.wanted({**every, key: False}) == set(rx.SWITCHES) - {name}


def test_extras_need_the_reviewer_and_the_toolbar_ones_the_theme() -> None:
    every = set(rx.SWITCHES)
    assert rx.allowed(every, reviewer=False, theme=True) == set()
    assert rx.allowed(every, reviewer=True, theme=True) == every
    assert rx.allowed(every, reviewer=True, theme=False) == {"shortcuts_help"}
    assert set(rx.TOOLBAR_EXTRAS) == every - {"shortcuts_help"}


def test_progress_counts_answers_since_the_screen_opened_and_undo_counts_down() -> None:
    p = rx.progress(studied_now=24, baseline=21, counts=(5, 2, 40))
    assert (p.done, p.remaining, p.total) == (3, 47, 50) and p.ratio == pytest.approx(0.06)
    assert rx.progress(21, 21, (0, 0, 0)).ratio == 0.0
    assert rx.progress(20, 21, (1, 0, 0)).done == 0  # an undo below the opening count never goes negative


def test_help_lists_native_shortcuts_with_anki_labels(lang: str) -> None:
    secs = sections(lang)
    rows = dict(r for _t, rs in secs for r in rs)
    tr = tr_legacyglobal
    assert rows["Space / Enter"] == tr.studying_show_answer()
    assert rows["3"] == tr.studying_good() and rows["1"] == tr.studying_again()
    assert rows["*"] == tr.studying_mark_note() and rows["u"] == tr.undo_undo()
    assert rows["Ctrl+3"] == "Green" and rows["Ctrl+7"] == "Purple"
    assert rows["Shift+A"] == tr.actions_auto_advance() and rows["b"] == tr.qt_misc_browse()
    assert rows[rx.HELP_KEY] == i18n.t("help_title", i18n.lang_of(lang))
    keys = rx.help_keys(secs)
    assert len(keys) == len(set(keys)) == 42
    native = {"Space", "Enter", "1", "2", "3", "4", "u", "e", "m", "*", "-", "=", "@", "!", "o", "i", "r", "F5",
              "5", "6", "7", "v", "Shift+V", "Shift+A", "Ctrl+Alt+N", "Ctrl+Shift+D", "Ctrl+Alt+E", "Ctrl+Delete",
              "Ctrl+Alt+I", "d", "a", "b", "t", "y"} | {f"Ctrl+{i}" for i in range(1, 8)}  # fmt: skip
    assert set(keys) - {rx.HELP_KEY} == native


def test_help_follows_the_profile_answer_keys() -> None:
    keys = rx.help_keys(sections("en_US", {1: "j", 2: None, 3: "k", 4: "l"}))
    assert {"j", "k", "l"} <= set(keys) and "2" not in keys


def test_help_html_escapes_and_names_the_space_key(lang: str) -> None:
    secs = [("A <b>", [("Space / Enter", "x & y"), ("<", "z")])]
    out = rx.help_html(secs, "T<", "N>", {"Space": tr_legacyglobal.studying_space()})
    assert "<b>" not in out and "A &lt;b&gt;" in out and "x &amp; y" in out and "<kbd>&lt;</kbd>" in out
    assert f"<kbd>{tr_legacyglobal.studying_space()}</kbd><kbd>Enter</kbd>" in out


def test_help_key_is_not_a_native_key_and_differs_from_study_deck() -> None:
    keys = rx.help_keys(sections("en_US"))
    assert rx.HELP_KEY == "?" and keys.count(rx.HELP_KEY) == 1
    assert "/" not in rx.help_keys(sections("en_US"))


def test_update_js_and_tray_slots() -> None:
    assert rx.update_js(None) == "window.amuReview && window.amuReview.update(null);"
    js = rx.update_js({"deck": "Python</script>"})
    assert "Python</script>" in js  # handed over as JSON data; the toolbar script sets it with textContent only
    assert 'data-amu-rv="deck"' in rx.tray_html("left", "deck")


def test_toolbar_script_uses_text_only_and_never_keeps_focus() -> None:
    js = (WEB / "review_extras.js").read_text() + (WEB / "review_help_button.js").read_text()
    assert "innerHTML" not in js and "insertAdjacentHTML" not in js
    assert js.count('addEventListener("mousedown"') == 2 and js.count("tabIndex = -1") == 2
    assert 'pycmd("amu:review:mark")' in js and 'pycmd("amu:review:help")' in js
    assert rx.MSG_MARK == "amu:review:mark" and rx.MSG_HELP == "amu:review:help"


def test_nothing_reaches_the_card_page() -> None:
    inject = UI[UI.index("def inject") : UI.index("def _left_tray")]
    assert "TopToolbar" in inject and "ReviewerBottomBar" in inject and "Reviewer)" not in inject
    assert not re.search(r"isinstance\(context, Reviewer\)", UI)
    assert "mw.reviewer.web.eval" not in UI and "reviewer.web.eval" not in UI


def test_messages_are_accepted_only_from_their_own_page() -> None:
    body = UI[UI.index("def on_message") : UI.index("# help ---")]
    assert "isinstance(context, TopToolbar)" in body and "isinstance(context, ReviewerBottomBar)" in body
    assert body.count('mw.state == "review"') == 2
    assert "toggle_mark_on_current_note()" in body and "add_tags" not in UI and "remove_tags" not in UI


def test_controller_routes_the_extras() -> None:
    assert "self.review.inject(web_content, context)" in MAIN
    assert "self.review.on_message(message, _context)" in MAIN
    assert "self.review.on_state_change(new_state)" in MAIN
    assert '"review_extras" in self.caps.allowed' in MAIN
    compat = (ROOT / "addon" / "compat.py").read_text()
    assert '"review_extras": (' in compat and "top_toolbar_will_set_right_tray_content" in compat


def test_help_key_is_unbound_unless_the_help_runs_in_review() -> None:
    bind = UI[UI.index("def _bind_key") : UI.index("# content ---")]
    assert '"shortcuts_help" in self.on and mw.state == "review"' in bind and "setEnabled(enable)" in bind
    assert "state_shortcuts_will_change" not in UI  # our own QShortcut: no native state shortcut is touched


def test_new_strings_exist_in_both_languages() -> None:
    keys = {"progress_title", "progress_detail", "help_button", "help_window", "help_title", "help_answer",
            "help_card", "help_audio", "help_global", "help_note"}  # fmt: skip
    assert keys <= set(i18n.STRINGS["en"]) and keys <= set(i18n.STRINGS["fr"])
    assert i18n.t("help_title", "fr") == "Raccourcis" and i18n.t("progress_title", "fr", done=3, total=50) == "3 / 50"
