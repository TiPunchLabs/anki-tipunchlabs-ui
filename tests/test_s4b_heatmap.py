"""S4b calendar heatmap: a year of answers per day against Anki's own Reviews graph, calendar dates from the
scheduler's day rollover, the rendered block, its switch and its step-back for Review Heatmap.

The data tests build a scratch collection with the anki wheel and write a 420-day revlog into it by SQL (every
revlog kind, ease-0 entries, several answers a day), then compare with the Statistics backend's `graphs()`.
"""

from __future__ import annotations

import ast
import json
import os
import random
import re
import time
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from anki.collection import Collection
from playwright.sync_api import Browser, sync_playwright

from addon import dashboard, i18n
from addon.data import indicators

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "addon" / "web"
PAGES = ROOT / "tests" / "fixtures" / "pages"
CSS = [WEB / n for n in ("fonts.css", "tokens.css", "theme.css", "deck_screen.css", "dashboard.css")]
MAIN = (ROOT / "addon" / "main.py").read_text()
HISTORY_DAYS = 420


def _with_revlog(path: Path, rows_per_day: int = 6, seed: int = 20261208) -> Collection:
    col = Collection(str(path))
    basic = col.models.by_name("Basic")
    did = col.decks.id("Heat")
    for i in range(40):
        note = col.new_note(basic)
        note["Front"], note["Back"] = f"q{i}", f"a{i}"
        col.add_note(note, did)
    cids = col.find_cards("")
    rng = random.Random(seed)
    cutoff = col.sched.day_cutoff
    rows, used = [], set()
    for day in range(HISTORY_DAYS):
        if rng.random() < 0.3:
            continue  # days without answers
        for _ in range(rng.randrange(1, rows_per_day + 1)):
            ts = (cutoff - (day + 1) * 86_400 + rng.randrange(60, 86_340)) * 1000 + rng.randrange(1000)
            while ts in used:
                ts += 1
            used.add(ts)
            kind = rng.choice([0, 1, 1, 1, 2, 3, 4, 5])
            ease = 0 if kind in (4, 5) or rng.random() < 0.05 else rng.randrange(1, 5)
            rows.append((ts, rng.choice(cids), -1, ease, 10, 5, 2500, rng.randrange(2000, 9000), kind))
    col.db.executemany(
        "insert into revlog (id, cid, usn, ease, ivl, lastIvl, factor, time, type) values (?,?,?,?,?,?,?,?,?)", rows
    )
    return col


@pytest.fixture(scope="module")
def history(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Collection]:
    col = _with_revlog(tmp_path_factory.mktemp("s4b") / "collection.anki2")
    yield col
    col.close()


def test_heatmap_equals_the_reviews_graph_over_the_whole_window(history: Collection) -> None:
    hm = indicators.heatmap(history)
    n = len(hm.counts)
    g = history._backend.graphs(search="", days=n)
    native = {k: v.learn + v.relearn + v.young + v.mature + v.filtered for k, v in g.reviews.count.items()}
    assert hm.counts == [native.get(d, 0) for d in range(-n + 1, 1)]
    assert sum(hm.counts) > 300 and 0 in hm.counts  # non-vacuous: busy days and empty days


def test_ease_zero_answers_count_like_the_graph_and_studied_today(history: Collection) -> None:
    """Non-vacuous: the window holds ease-0 entries of kinds 0-3, which Anki's graph counts (Manual and
    Rescheduled ones it does not)."""
    start = indicators.window_start_ms(history, len(indicators.heatmap(history).counts))
    assert history.db.scalar("select count() from revlog where id >= ? and ease = 0 and type < 4", start) > 0
    assert history.db.scalar("select count() from revlog where id >= ? and type in (4, 5)", start) > 0


def test_heatmap_ends_today_and_starts_on_a_monday(history: Collection) -> None:
    hm = indicators.heatmap(history)
    rollover = history.get_preferences().scheduling.rollover
    today = indicators.scheduler_today(history.sched.day_cutoff, rollover)
    assert hm.days[-1] == today and hm.first.weekday() == 0
    assert len(hm.counts) == indicators.heatmap_days(today) <= 53 * 7
    assert hm.counts[-7:] == indicators.activity(history)  # the 7-day strip is the heatmap's last week of days


def test_heatmap_window_is_bounded_by_the_revlog_id_range() -> None:
    src = (ROOT / "addon" / "data" / "indicators.py").read_text()
    body = src[src.index("def heatmap(") : src.index("def compute(")]
    assert "activity(col, days)" in body
    act = src[src.index("def activity(") : src.index("def retention(")]
    assert "where id >= ?" in act and "group by 1" in act


def test_empty_revlog_is_an_empty_grid_not_an_error(tmp_path: Path) -> None:
    col = Collection(str(tmp_path / "empty.anki2"))
    try:
        hm = indicators.heatmap(col)
    finally:
        col.close()
    assert set(hm.counts) == {0}
    html = dashboard.heatmap(hm)
    assert 'data-amu-state="ok"' in html and "0 reviews · 0 active days" in html
    assert html.count('class="amu-heatmap__day" data-level="0"') == len(hm.counts) + 1  # grid + legend


@pytest.fixture
def paris() -> Iterator[None]:
    old = os.environ.get("TZ")
    os.environ["TZ"] = "Europe/Paris"
    time.tzset()
    yield
    if old is None:
        os.environ.pop("TZ")
    else:
        os.environ["TZ"] = old
    time.tzset()


@pytest.mark.parametrize("rollover", [0, 4, 12, 23])
@pytest.mark.parametrize("day", [date(2026, 3, 29), date(2026, 3, 30), date(2026, 10, 25), date(2026, 10, 26)])
def test_scheduler_today_across_daylight_saving(paris: None, rollover: int, day: date) -> None:
    """day_cutoff = the next rollover (local) after `day`'s scheduler day; Paris changes clocks on 29 March
    and 25 October 2026."""
    nxt = day + timedelta(days=1)
    cutoff = int(datetime(nxt.year, nxt.month, nxt.day, rollover).timestamp())
    assert indicators.scheduler_today(cutoff, rollover) == day


@pytest.mark.parametrize("weekday", range(7))
def test_window_is_52_weeks_plus_the_current_week(weekday: int) -> None:
    today = date(2026, 12, 7) + timedelta(days=weekday)  # 7 December 2026 is a Monday
    days = indicators.heatmap_days(today)
    assert days == 364 + weekday + 1 and (today - timedelta(days=days - 1)).weekday() == 0


# rendering -----------------------------------------------------------------------------------------------
def _hm(counts: list[int], first: date = date(2025, 12, 8)) -> indicators.Heatmap:
    return indicators.Heatmap(first, counts)


def test_levels_follow_the_busiest_day() -> None:
    assert [dashboard.heat_level(n, 8) for n in (0, 1, 2, 3, 4, 6, 8, 9)] == [0, 1, 1, 2, 2, 3, 4, 4]
    assert dashboard.heat_level(5, 0) == 0


def test_cells_titles_months_and_values() -> None:
    first = date(2025, 12, 8)
    counts = [i % 5 for i in range(371)]
    html = dashboard.heatmap(_hm(counts, first))
    cells = re.findall(r'<i class="amu-heatmap__day" data-level="(\d)" title="([\d-]+) · (\d+)"></i>', html)
    assert len(cells) == 371 and cells[0][1] == "2025-12-08" and cells[-1][1] == "2026-12-13"
    assert [int(c[2]) for c in cells] == counts
    months = re.findall(r'<span class="amu-heatmap__month" style="grid-column:(\d+)">(\w+)</span>', html)
    assert [m[1] for m in months] == ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    assert months[0] == ("4", "Jan")  # 1 January 2026 is in the week of Monday 29 December 2025, column 4
    vals = json.loads(re.search(r'data-values="([^"]*)"', html).group(1).replace("&quot;", '"'))
    assert vals == {"first": "2025-12-08", "counts": counts}
    assert f"{sum(counts)} reviews · {sum(1 for n in counts if n)} active days" in html
    assert "--amu-weeks:53" in html and 'role="img"' in html


def test_french_labels_and_escaping() -> None:
    own = {k: i18n.t(k, "fr") for k in dashboard.OWN_LABELS}
    labels = dashboard.Labels(**{**own, "heatmap": "<b>&"})
    html = dashboard.heatmap(_hm([1, 0, 2] + [0] * 368), labels)
    assert "&lt;b&gt;&amp;" in html and "<b>&" not in html
    assert "3 révisions · 2 jours actifs" in html and ">janv.<" in html and ">Moins<" in html and ">Plus<" in html


def test_placeholder_and_error_states() -> None:
    assert 'data-amu-ready="0"' in dashboard.heatmap_placeholder()
    err = dashboard.heatmap(None, failed=True)
    assert 'data-amu-state="error"' in err and "—" in err and "amu-heatmap__day" not in err
    js = dashboard.replace_js(dashboard.heatmap(_hm([0] * 7)), dashboard.HEATMAP_ID)
    assert js.startswith('(() => { const e = document.getElementById("amu-heatmap");')


# wiring -------------------------------------------------------------------------------------------------
def test_switch_in_config_documented_both_languages() -> None:
    conf = json.loads((ROOT / "addon" / "config.json").read_text())
    assert conf["dashboard_heatmap"] is True
    for doc in ("config.md", "config.fr.md"):
        assert "`dashboard_heatmap`" in (ROOT / "addon" / doc).read_text()
    assert 'HEATMAP_SWITCH = "dashboard_heatmap"' in MAIN


def test_heatmap_is_computed_in_the_background_op_with_the_indicators() -> None:
    body = MAIN[MAIN.index("def _query_extras(") : MAIN.index("def on_js_message(")]
    op = body[body.index("def op(") : body.index("def fill(")]
    assert "indicators.compute(col, want" in op and "dashboard.heatmap(ex.heatmap" in op
    assert op.index("dashboard.heatmap(") < op.index('ex.timings_ms["total"]')  # the HTML counts in the budget
    assert "fill(heat_block, dashboard.HEATMAP_ID)" in body
    render = MAIN[MAIN.index("def on_deck_browser_render(") : MAIN.index("def study_target(")]
    assert "heat = self._heatmap_on(conf)" in render and "if want or heat:" in render


def _compat() -> dict:
    src = (ROOT / "addon" / "compat.py").read_text()
    keep = [
        n
        for n in ast.parse(src).body
        if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.Assign, ast.ImportFrom))
        and getattr(n, "name", "") in ("Capabilities", "apply_step_back", "")
        and not (isinstance(n, ast.ImportFrom) and n.module in ("aqt", "anki.utils"))
    ]
    ns: dict = {}
    exec(compile(ast.Module(body=keep, type_ignores=[]), "compat", "exec"), ns)  # noqa: S102 - own source
    return ns


def test_review_heatmap_makes_only_the_heatmap_step_back() -> None:
    ns = _compat()
    every = {"theme", "deck_screen", "reviewer", "heatmap", "review_extras"}
    caps = ns["Capabilities"](version=260905, in_tested_range=True, allowed=set(every))
    caps.conflicts.append("Review Heatmap")
    ns["apply_step_back"](caps)
    assert caps.allowed == every - {"heatmap"} and caps.stepped_back == ["heatmap"]
    assert ns["KNOWN_CONFLICTS"]["1771074083"] == "Review Heatmap"
    msd = ns["Capabilities"](version=260905, in_tested_range=True, allowed=set(every))
    msd.conflicts.append("Modern Stats Dashboard")
    ns["apply_step_back"](msd)
    assert msd.stepped_back == ["deck_screen"]  # unchanged since S3c; the heatmap goes with the deck screen
    assert "def _heatmap_on(" in MAIN and 'self._is_active("deck_screen")' in MAIN


def test_step_back_notice_names_what_steps_back() -> None:
    assert 'STEP_BACK_NOTICES = {"deck_screen": "notice_step_back", "heatmap": "notice_step_back_heatmap"}' in MAIN
    for lang in ("en", "fr"):
        assert i18n.t("notice_step_back_heatmap", lang).strip()


# layout (offline, headless Chromium) -------------------------------------------------------------------------
@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def _page(browser: Browser, tmp: Path, theme: str, size: tuple[int, int], lang: str, extras: bool = True):
    from tests.test_s3c_dashboard import EX, FIG

    html = (PAGES / f"{theme}-deckbrowser.html").read_text()
    labels = dashboard.Labels(**{k: i18n.t(k, lang) for k in dashboard.OWN_LABELS})
    counts = [(i * 7) % 23 if i % 4 else 0 for i in range(371)]
    i = html.rindex("</center>")
    block = dashboard.stats(FIG, labels) + (dashboard.extras(EX, list(dashboard.EXTRAS_KEYS), labels) if extras else "")
    block += dashboard.heatmap(_hm(counts), labels)
    html = html[:i] + block + html[i:]
    links = "".join(f'<link rel="stylesheet" href="{c.as_uri()}">' for c in CSS)
    f = tmp / f"{theme}-{size[0]}-{lang}-{extras}.html"
    f.write_text(html.replace("</head>", links + "</head>", 1))
    page = browser.new_page(viewport={"width": size[0], "height": size[1] - 112})
    page.goto(f.as_uri())
    page.evaluate("() => document.fonts.ready")
    return page


HEAT_JS = """() => { const h = document.querySelector('#amu-heatmap'), r = e => e.getBoundingClientRect();
  const days = [...h.querySelectorAll('.amu-heatmap__grid .amu-heatmap__day')], months = [...h.querySelectorAll('.amu-heatmap__month')];
  const cols = new Set(days.map(d => Math.round(r(d).left))), rows = new Set(days.map(d => Math.round(r(d).top)));
  const ex = document.querySelector('.amu-extras');
  return {days: days.length, cols: cols.size, rows: rows.size, w: Math.round(r(days[0]).width), h: Math.round(r(days[0]).height),
    right: Math.max(...days.map(d => r(d).right), ...months.map(m => r(m).right)), boxRight: r(h).right,
    scrollW: document.documentElement.scrollWidth, vw: innerWidth,
    below: ex ? r(h).top >= r(ex).bottom : null,
    lv: [0, 4].map(k => getComputedStyle(h.querySelector(`.amu-heatmap__grid [data-level="${k}"]`)).backgroundColor),
    accent: getComputedStyle(document.documentElement).getPropertyValue('--amu-accent').trim(),
    monthOverlap: months.some((m, i) => i && r(m).left < r(months[i - 1]).right)}; }"""


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("size", [(1280, 800), (1920, 1080)])
def test_heatmap_layout(browser: Browser, tmp_path: Path, theme: str, size: tuple[int, int], lang: str) -> None:
    page = _page(browser, tmp_path, theme, size, lang)
    m = page.evaluate(HEAT_JS)
    page.close()
    assert m["days"] == 371 and m["cols"] == 53 and m["rows"] == 7, m
    assert m["w"] >= 9 and abs(m["w"] - m["h"]) <= 1, m  # square cells, readable
    assert m["right"] <= m["boxRight"] and m["scrollW"] <= m["vw"], m  # no horizontal overflow
    assert m["below"] and not m["monthOverlap"], m
    assert m["lv"][0] != m["lv"][1], m


def test_heatmap_without_the_7_day_band_still_sits_at_the_foot(browser: Browser, tmp_path: Path) -> None:
    page = _page(browser, tmp_path, "light", (1920, 1080), "en", extras=False)
    m = page.evaluate(
        "() => { const h = document.querySelector('#amu-heatmap').getBoundingClientRect(),"
        " t = document.querySelector('body > center > table').getBoundingClientRect(); return [h.top >= t.bottom]; }"
    )
    page.close()
    assert m == [True]
