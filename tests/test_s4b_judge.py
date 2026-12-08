"""harness.s4b_judge on synthetic reports: each check passes on a good report and names the fault on a bad one."""

from __future__ import annotations

import copy
from datetime import date, timedelta
from typing import Any

from harness import s4b_judge as j

TODAY = date(2026, 12, 8)  # a Tuesday: 52 weeks + 2 days
N = 52 * 7 + 2
COUNTS = [(i * 3) % 7 if i > N - 60 else 0 for i in range(N)]


def _heat(counts: list[int] = COUNTS, months: list[str] | None = None, fr: bool = False) -> dict[str, Any]:
    total, active = sum(counts), sum(1 for c in counts if c)
    first = TODAY - timedelta(days=N - 1)
    return {
        "ready": "1",
        "state": "ok",
        "values": {"first": first.isoformat(), "counts": list(counts)},
        "title": "Révisions · 12 mois" if fr else "Reviews · 12 months",
        "summary": f"{total} révisions · {active} jours actifs" if fr else f"{total} reviews · {active} active days",
        "legend": ["Moins", "Plus"] if fr else ["Less", "More"],
        "months": months or ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        "days": N,
        "titles": [f"{first.isoformat()} · {counts[0]}", f"{TODAY.isoformat()} · {counts[-1]}"],
        "cols": 53,
        "rows": 7,
        "cell": [15, 15],
        "right": 1093,
        "box": [154, 1114],
        "monthOverlap": False,
        "belowExtras": True,
        "scrollW": 1280,
        "vw": 1280,
        "levels": ["a", "b", "c", "d", "e"],
        "accent": "#4f6f0a",
        "bg": "rgb(244, 242, 237)",
    }


def _dash() -> dict[str, Any]:
    return {
        "head": "DECKS",
        "caption": "MY DECKS",
        "tiles": ["1"],
        "rows": [["1"]],
        "studiedToday": "x",
        "bodyClass": "fancy",
        "bodyBg": "w",
        "extras": {"ready": "1"},
        "band": {"vh": 657, "max_gap": 46},
    }


def _screens(fr: bool = False) -> dict[str, Any]:
    out = {}
    for theme in ("light", "dark"):
        h = _heat(
            fr=fr,
            months=["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov."]
            if fr
            else None,
        )
        h["bg"] = "rgb(244, 242, 237)" if theme == "light" else "rgb(10, 10, 10)"
        out[f"{theme}-1280"] = {"heat": h, "dash": _dash()}
    return out


def _docs() -> tuple[dict, dict, dict, dict]:
    oracle = {"today": TODAY.isoformat(), "counts": list(COUNTS), "days": N}
    native = {"heat": None, "dashboard": {"amuLinks": [], "head": None}, "oracle": oracle}
    addon = {
        "heat": _heat(),
        "oracle": oracle,
        "screens": _screens(),
        "kill": {"before": _dash(), "off": {"heat": None, "dash": _dash()}, "on": _heat()},
        "controller": {"timings": {"extras_ms": {"heatmap": 0.4, "total": 3.0}}},
    }
    fr = {"heat": _heat(fr=True), "oracle": oracle, "screens": _screens(fr=True)}
    conflict = {
        "controller": {"conflicts": ["Review Heatmap"], "stepped_back": ["heatmap"], "active": ["theme", "deck_screen"]},
        "heat": None,
        "dashboard": _dash(),
    }
    return native, addon, fr, conflict


def test_good_reports_pass() -> None:
    res = j.judge(*_docs())
    assert res["ok"], res["problems"]


def test_each_fault_is_named() -> None:
    n, a, f, c = _docs()
    bad = copy.deepcopy(a)
    bad["heat"]["values"]["counts"][-1] += 1
    assert any("Reviews graph" in p for p in j.check_figures(bad))
    bad = copy.deepcopy(a)
    bad["screens"]["light-1280"]["heat"]["scrollW"] = 1300
    assert any("overflow" in p for p in j.check_screens(bad))
    bad = copy.deepcopy(a)
    bad["kill"]["off"]["heat"] = _heat()
    assert any("still drawn" in p for p in j.check_kill(bad))
    bad = copy.deepcopy(a)
    bad["controller"]["timings"]["extras_ms"]["total"] = 301
    assert j.check_budget(bad)
    bad = copy.deepcopy(c)
    bad["controller"]["stepped_back"] = ["deck_screen", "heatmap"]
    assert j.check_conflict(bad)
    bad = copy.deepcopy(f)
    bad["heat"]["legend"] = ["Less", "More"]
    assert any("legend" in p for p in j.check_fr(bad))
    assert j.check_native({**n, "heat": _heat()})


def test_vacuous_oracle_is_a_fault() -> None:
    a = _docs()[1]
    zero = [0] * N
    a["oracle"]["counts"] = zero
    a["heat"] = _heat(zero)
    assert any("vacuous" in p for p in j.check_figures(a))
