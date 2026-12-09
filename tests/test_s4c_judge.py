"""Tests of harness.s4c_judge on a compact passing (addon, fr) report pair and one mutation per failure."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from harness import s4c_judge

PRE_FONT = '"AMU JetBrains Mono", ui-monospace, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace'
GROUND = ["rgba(0, 0, 0, 0)", "rgb(255, 255, 255)", "rgb(0, 0, 0)", "arial"]
EXTRAS = ["mark_star", "review_header", "session_progress", "shortcuts_help"]
PRE_NATIVE = {"font": "monospace", "align": "left", "borderLeft": "0px"}
PRE_STYLED = {"font": PRE_FONT, "align": "left", "borderLeft": "2px"}

Report = dict[str, Any]
Pair = tuple[Report, Report]


def _probe(
    *,
    styled: bool,
    chips: bool,
    lang: str = "en",
    width: int = 1280,
    extras: list[str] | None = None,
    pre: bool = True,
) -> dict[str, Any]:
    """One probe holding only the fields the judge reads."""
    on = list(EXTRAS if extras is None else extras)
    if chips:
        on.append("tag_chips")
    title = "Note tags: chap2" if lang == "en" else "Étiquettes de la note : chap2"
    box = [402, 878] if width == 1280 else [722, 1198]
    plain_box = [20, 1260] if width == 1280 else [20, 1900]
    return {
        "card": {
            "qaHtml": "<pre><code>kubectl get pods -A</code></pre>",
            "pre": dict(PRE_STYLED if styled else PRE_NATIVE) if pre else None,
            "link": styled,
            "amuLinks": ["card_code.css"] if styled else [],
            "amuNodes": 0,
            "ground": list(GROUND),
            "canvas": "#f5f5f5",
            "preBox": (box if styled else plain_box) if pre else None,
            "viewport": [width, 609],
            "overflowX": False,
        },
        "toolbar": {
            "slot": chips,
            "chips": ["chap2"] if chips else [],
            "title": title if chips else None,
            "visible": chips,
            "chipHeights": [18] if chips else [],
            "overlap": False,
            "overflowX": False,
            "innerHeight": 53,
        },
        "bottom": {"innerHeight": 117},
        "oracle": {"on": on, "tags": ["chap2"]},
    }


def _report(lang: str, kill: bool) -> Report:
    """A passing report; the add-on one (kill=True) also carries the four kill probes."""
    probes: dict[str, Any] = {
        "default-q": _probe(styled=False, chips=False, lang=lang, pre=False),
        "before-on": _probe(styled=False, chips=False, lang=lang),
        "on": _probe(styled=True, chips=True, lang=lang),
    }
    for theme in s4c_judge.THEMES:
        for w in s4c_judge.WIDTHS:
            probes[f"{theme}-{w}"] = _probe(styled=True, chips=True, lang=lang, width=w)
    for w in s4c_judge.WIDTHS:
        probes[f"off-{w}"] = _probe(styled=False, chips=False, lang=lang, width=w)
    phases = ["start", "default", "find", "on", "screens", "finish"]
    if kill:
        phases.insert(5, "kill")
        probes["kill-code"] = _probe(styled=False, chips=True, lang=lang)
        probes["kill-chips"] = _probe(styled=True, chips=False, lang=lang)
        probes["kill-reviewer"] = _probe(styled=False, chips=False, lang=lang, extras=[])
        probes["kill-defaults-entry"] = _probe(styled=False, chips=False, lang=lang, pre=False)
    return {"phases": dict.fromkeys(phases, "ok"), "n_phases": len(phases), "exit_code": 0, "probes": probes}


def _pair() -> Pair:
    """A fresh passing (addon, fr) pair."""
    return _report("en", kill=True), _report("fr", kill=False)


def _assert_fails(pair: Pair, run: str, key: str) -> None:
    """The pair is rejected and the problem lands in res[run][key]."""
    res = s4c_judge.judge(*pair)
    assert res["ok"] is False
    assert res[run][key]


def test_base_pair_is_ok() -> None:
    res = s4c_judge.judge(*_pair())
    assert res["ok"] is True
    assert all(not v for run in ("addon", "fr") for v in res[run].values())


def test_failed_phase() -> None:
    addon, fr = _pair()
    addon["phases"]["on"] = "fail"
    _assert_fails((addon, fr), "addon", "phases")


def test_tag_chips_on_by_default() -> None:
    addon, fr = _pair()
    addon["probes"]["default-q"]["oracle"]["on"].append("tag_chips")
    res = s4c_judge.judge(addon, fr)
    assert res["ok"] is False
    assert "tag chips on by default" in res["addon"]["default"]


def test_addon_link_on_default_card() -> None:
    addon, fr = _pair()
    card = addon["probes"]["default-q"]["card"]
    card["link"] = True
    card["amuLinks"] = ["card_code.css"]
    _assert_fails((addon, fr), "addon", "default")


def test_code_stylesheet_missing_when_on() -> None:
    addon, fr = _pair()
    addon["probes"]["on"]["card"]["amuLinks"] = []
    _assert_fails((addon, fr), "addon", "on")


def test_pre_not_styled() -> None:
    addon, fr = _pair()
    addon["probes"]["on"]["card"]["pre"]["align"] = "center"
    _assert_fails((addon, fr), "addon", "on")


def test_chips_differ_from_oracle_tags() -> None:
    addon, fr = _pair()
    fr["probes"]["on"]["toolbar"]["chips"] = ["chap3"]
    _assert_fails((addon, fr), "fr", "on")


def test_chips_overlap_a_link() -> None:
    addon, fr = _pair()
    addon["probes"]["on"]["toolbar"]["overlap"] = True
    _assert_fails((addon, fr), "addon", "on")


def test_french_title_wrong() -> None:
    addon, fr = _pair()
    fr["probes"]["on"]["toolbar"]["title"] = "Note tags: chap2"
    _assert_fails((addon, fr), "fr", "on")


def test_screen_code_block_outside_viewport() -> None:
    addon, fr = _pair()
    addon["probes"]["dark-1280"]["card"]["preBox"] = [402, 1400]
    _assert_fails((addon, fr), "addon", "screens")


def test_card_content_differs_between_on_and_off() -> None:
    addon, fr = _pair()
    fr["probes"]["light-1280"]["card"]["qaHtml"] = "<p>other</p>"
    _assert_fails((addon, fr), "fr", "off_equal")


def test_viewport_differs_between_on_and_off() -> None:
    addon, fr = _pair()
    addon["probes"]["light-1920"]["card"]["viewport"] = [1920, 880]
    _assert_fails((addon, fr), "addon", "off_equal")


def test_bar_height_differs_between_on_and_off() -> None:
    addon, fr = _pair()
    addon["probes"]["light-1280"]["toolbar"]["innerHeight"] = 54
    _assert_fails((addon, fr), "addon", "off_equal")


def test_kill_code_still_styled() -> None:
    addon, fr = _pair()
    card = addon["probes"]["kill-code"]["card"]
    card["pre"] = dict(PRE_STYLED)
    card["link"] = True
    _assert_fails((addon, fr), "addon", "kill")


def test_kill_chips_leaves_chips() -> None:
    addon, fr = _pair()
    addon["probes"]["kill-chips"]["toolbar"]["chips"] = ["chap2"]
    _assert_fails((addon, fr), "addon", "kill")


def test_kill_chips_removes_code_stylesheet() -> None:
    addon, fr = _pair()
    addon["probes"]["kill-chips"]["card"]["link"] = False
    res = s4c_judge.judge(addon, fr)
    assert res["ok"] is False
    assert any("stylesheet gone" in x for x in res["addon"]["kill"])


def test_kill_reviewer_leaves_extras_on() -> None:
    addon, fr = _pair()
    addon["probes"]["kill-reviewer"]["oracle"]["on"] = ["mark_star"]
    res = s4c_judge.judge(addon, fr)
    assert res["ok"] is False
    assert any("extras still on" in x for x in res["addon"]["kill"])


def test_defaults_entry_shows_chips() -> None:
    addon, fr = _pair()
    toolbar = addon["probes"]["kill-defaults-entry"]["toolbar"]
    toolbar["slot"] = True
    toolbar["chips"] = ["chap2"]
    _assert_fails((addon, fr), "addon", "kill")


def test_fr_run_ignores_kill_probes() -> None:
    addon, fr = _pair()
    assert "kill-code" not in fr["probes"]
    assert s4c_judge.judge(addon, fr)["ok"] is True


def _tags(tags: list[str], on: list[str]) -> dict[str, Any]:
    return {"oracle": {"tags": tags, "on": on}}


@pytest.mark.parametrize(
    ("tags", "on", "want"),
    [
        (["marked", "chap2"], ["mark_star"], ["chap2"]),
        (["marked", "chap2"], [], ["marked", "chap2"]),
        (["marked"], ["mark_star"], []),
        (["a::b"], [], ["a / b"]),
        (["a", "b", "c"], [], ["a", "b", "c"]),
        (["a", "b", "c", "d", "e"], [], ["a", "b", "c", "+2"]),
        ([], [], []),
    ],
)
def test_expected_chips(tags: list[str], on: list[str], want: list[str]) -> None:
    assert s4c_judge.expected_chips(_tags(tags, on)) == want


def test_base_pair_is_not_shared_between_calls() -> None:
    a, _ = _pair()
    b = copy.deepcopy(a)
    a["probes"]["on"]["toolbar"]["chips"].append("x")
    assert b["probes"]["on"]["toolbar"]["chips"] == ["chap2"]


def test_no_chip_drawn_with_room_for_one() -> None:
    addon, fr = _pair()
    addon["probes"]["on"]["toolbar"].update(drawn=0, slotWidth=120)
    _assert_fails((addon, fr), "addon", "on")


def test_no_chip_drawn_without_room_is_accepted() -> None:
    addon, fr = _pair()
    fr["probes"]["on"]["toolbar"].update(drawn=0, slotWidth=20)
    assert s4c_judge.judge(addon, fr)["ok"] is True


def test_chips_truncating_the_deck() -> None:
    addon, fr = _pair()
    fr["probes"]["light-1280"]["toolbar"]["deckClipped"] = True
    fr["probes"]["off-1280"]["toolbar"]["deckClipped"] = False
    _assert_fails((addon, fr), "fr", "off_equal")
