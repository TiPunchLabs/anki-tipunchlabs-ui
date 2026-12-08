"""S3c comparator on synthetic run reports (no Anki)."""

from __future__ import annotations

import copy
from typing import Any

from harness import s3c_compare as cmp

TOPS = [[1, "Anatomie"], [2, "DevOps"]]
ORACLE = {
    "due": [40, 11, 51],
    "studied_today": "Studied \u206821\u2069 cards in \u20683.17\u2069 minutes today (9.05s/card)",
    "activity": [40, 32, 26, 16, 8, 0, 21],
    "retention": [136, 32],
    "mature": [[1, 10, 64], [2, 34, 200]],
    "top_decks": TOPS,
    "current": 1,
}
ROWS = [["1", "deck", [20, 3, 12], "Anatomie"], ["2", "deck", [20, 8, 39], "DevOps"], ["3", "deck", [5, 5, 5], "Linux"]]
DASH = {
    "today": {"cards": "21", "seconds": "190.000", "new": "40", "learn": "11", "review": "51"},
    "rows": ROWS,
    "extras": {
        "ready": "1",
        "state": "ok",
        "values": {
            "activity": ORACLE["activity"],
            "retention": [136, 32],
            "mature": ORACLE["mature"],
            "estimate": round(102 * 9.4 / 60),
            "secs_per_card": 9.4,
        },
    },
}


def _reports() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    act = {
        "action": "open deck (deck name link)",
        "ok": True,
        "new_windows": [],
        "after": {"state": "overview", "current": [1, "Anatomie"], "collapsed": {}, "popup": False},
    }
    kill = {
        "amuLinks": [],
        "head": None,
        "today": None,
        "extras": None,
        "caption": None,
        "rows": ROWS,
        "studiedToday": "x",
        "bodyClass": "fancy",
        "bodyBg": "rgb(1, 1, 1)",
    }
    n = {"oracle": copy.deepcopy(ORACLE), "dashboard": {"rows": ROWS}, "actions": [act], "after_kill": kill, "screens": {}}
    a = {
        "oracle": copy.deepcopy(ORACLE),
        "dashboard": DASH,
        "actions": [copy.deepcopy(act)],
        "after_kill": copy.deepcopy(kill),
        "after_kill_toolbar": ["toolbar.css"],
        "controller": {"timings": {"render_main_ms": 12.0, "extras_ms": {"total": 40.0}}},
        "screens": {
            "decks/light/1920": {
                "head": "DECKS",
                "caption": "MY DECKS",
                "tiles": ["1", "2", "3", "4"],
                "extras": {"ready": "1"},
                "band": {"vh": 968, "max_gap": 70},
                "bodyBg": "x",
            },
            "overview/light/1920": {"vh": 937, "top": 207, "below": 207, "max_gap": 207},
        },
    }
    c = {
        "controller": {
            "conflicts": ["Modern Stats Dashboard"],
            "stepped_back": ["deck_screen"],
            "active": ["theme", "reviewer"],
            "notices_shown": ["Modern Stats Dashboard"],
        },
        "dashboard": {"amuLinks": [], "head": None},
        "toolbar_links": ["toolbar.css"],
    }
    return n, a, c


def test_good_reports_pass() -> None:
    n, a, c = _reports()
    assert cmp.figures(n, a)["ok"], cmp.figures(n, a)["problems"]
    assert cmp.screens(n, a)["ok"] and cmp.actions(n, a)["ok"]
    assert cmp.kill_and_conflict(n, a, c)["ok"] and cmp.timings(a)["ok"]


def test_figures_catch_each_mismatch() -> None:
    for path, value in (
        (("today", "review"), "50"),
        (("extras", "values", "retention"), [135, 32]),
        (("extras", "values", "activity"), [0, 0, 0, 0, 0, 0, 21]),
        (("extras", "values", "mature"), [[1, 10, 63], [2, 34, 200]]),
        (("extras", "values", "estimate"), 99),
        (("extras", "ready"), "0"),
    ):
        n, a, _ = _reports()
        node = a["dashboard"]
        for k in path[:-1]:
            node = node[k]
        node[path[-1]] = value
        assert not cmp.figures(n, a)["ok"], path


def test_zero_studied_today_is_not_a_pass() -> None:
    n, a, _ = _reports()
    a["oracle"]["studied_today"] = n["oracle"]["studied_today"] = "Studied 0 cards in 0 minutes today."
    assert any("vacuous" in p for p in cmp.figures(n, a)["problems"])


def test_band_actions_kill_conflict_and_budget_failures() -> None:
    n, a, c = _reports()
    a["screens"]["decks/light/1920"]["band"]["max_gap"] = 400
    assert not cmp.screens(n, a)["ok"]
    n, a, c = _reports()
    a["actions"][0]["after"]["current"] = [2, "DevOps"]
    assert not cmp.actions(n, a)["ok"]
    n, a, c = _reports()
    a["after_kill"]["amuLinks"] = ["dashboard.css"]
    assert not cmp.kill_and_conflict(n, a, c)["ok"]
    n, a, c = _reports()
    c["controller"]["stepped_back"] = []
    assert not cmp.kill_and_conflict(n, a, c)["ok"]
    n, a, c = _reports()
    a["controller"]["timings"]["render_main_ms"] = 80.0
    assert not cmp.timings(a)["ok"]


def test_studied_parser_reads_anki_sentence() -> None:
    assert cmp._studied(ORACLE["studied_today"]) == (21, 3.17)
    assert cmp._studied("Studied 1 card in 40 seconds today.") == (1, 40 / 60)
    live = "Studied \u206821\u2069 cards\n\u2068in \u20682.74\u2069 minutes\u2069 today\n(\u20687.83\u2069s/card)"
    assert cmp._studied(live) == (21, 2.74)


def test_overview_band_threshold_counts_gaps_between_blocks() -> None:
    n, a, _ = _reports()
    assert cmp.screens(n, a)["ok"]
    a["screens"]["overview/light/1920"]["max_gap"] = 358
    res = cmp.screens(n, a)
    assert not res["ok"] and res["problems"] == ["overview/light/1920"]
    a["screens"]["overview/light/1920"]["max_gap"] = None
    assert not cmp.screens(n, a)["ok"]
