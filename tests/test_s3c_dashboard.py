"""S3c deck-screen dashboard: indicator figures against Anki's own, rendered blocks, conflict step-back.

Data tests open a copy of fixture F with the anki wheel, answer new, learning and review cards natively
(Again included, so learning, relearning and failed answers exist today), then compare the add-on's figures
with Anki's Statistics backend (`graphs()`: Reviews and True retention) and its search (`find_cards`).
"""

from __future__ import annotations

import ast
import json
import random
import re
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from anki.collection import Collection
from playwright.sync_api import Browser, sync_playwright

from addon import dashboard
from addon.data import adapters, indicators
from tests.test_css_fixtures import CONTRAST_JS

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "tests" / "fixtures" / "pages"
WEB = ROOT / "addon" / "web"
CSS = [WEB / n for n in ("fonts.css", "tokens.css", "theme.css", "deck_screen.css", "dashboard.css")]
MAX_BAND = 0.25  # V8: no empty vertical gap above a quarter of the deck-screen view


@pytest.fixture(scope="module")
def answered(tmp_path_factory: pytest.TempPathFactory, fixture_dir: Path) -> Iterator[Collection]:
    """A copy of F after native answers in three decks (seeded choice of Again/Hard/Good/Easy)."""
    d = tmp_path_factory.mktemp("s3c")
    shutil.copy2(fixture_dir / "collection.anki2", d / "collection.anki2")
    col = Collection(str(d / "collection.anki2"))
    rnd = random.Random(20261207)
    for name in ("Python", "Langues::Créole", "DevOps"):
        col.decks.select(col.decks.id_for_name(name))
        for _ in range(14):
            card = col.sched.getCard()
            if card is None:
                break
            col.sched.answerCard(card, rnd.choice([1, 1, 2, 3, 4]))
    yield col
    col.close()


def test_today_has_every_answer_kind(answered: Collection) -> None:
    """Non-vacuous: today holds learning (0), review (1) and relearning (2) answers, failed ones included."""
    start = (answered.sched.day_cutoff - 86_400) * 1000
    kinds = {t for (t,) in answered.db.all("select distinct type from revlog where id >= ?", start)}
    fails = answered.db.scalar("select count() from revlog where id >= ? and ease = 1", start)
    assert {0, 1, 2} <= kinds and fails > 0


def test_activity_equals_the_reviews_graph(answered: Collection) -> None:
    g = answered._backend.graphs(search="", days=7)
    native = {k: v.learn + v.relearn + v.young + v.mature + v.filtered for k, v in g.reviews.count.items()}
    mine = indicators.activity(answered)
    assert mine == [native.get(day, 0) for day in range(-6, 1)]
    assert sum(mine) > 0 and mine[-1] > 0


def test_today_bar_equals_the_studied_today_tile(answered: Collection) -> None:
    assert indicators.activity(answered)[-1] == adapters.studied_today(answered).cards


def test_retention_equals_true_retention_week(answered: Collection) -> None:
    week = answered._backend.graphs(search="", days=7).true_retention.week
    r = indicators.retention(answered)
    assert (r.passed, r.failed) == (week.young_passed + week.mature_passed, week.young_failed + week.mature_failed)
    assert r.failed > 0 and r.ratio is not None and 0 < r.ratio < 1


def test_mature_share_equals_deck_searches(answered: Collection) -> None:
    tops = [(int(n.deck_id), n.name) for n in answered.sched.deck_due_tree().children]
    rows = indicators.mature_by_deck(answered, tops)
    assert len(rows) == len(tops) >= 5
    for m in rows:
        q = f'deck:"{m.name}"'
        assert (m.mature, m.cards) == (len(answered.find_cards(q + " prop:ivl>=21")), len(answered.find_cards(q)))
    assert any(m.mature for m in rows)


def test_estimate_is_due_cards_times_recent_pace(answered: Collection) -> None:
    pace = indicators.secs_per_card(answered)
    row = answered.db.first(
        "select count(), sum(time) from revlog where id >= ? and type not in (4, 5) and ease > 0",
        indicators.window_start_ms(answered),
    )
    assert pace == pytest.approx(row[1] / 1000 / row[0])
    assert indicators.estimate_minutes(204, pace) == round(204 * pace / 60)
    assert indicators.estimate_minutes(10, None) is None


def test_compute_honours_the_switches(answered: Collection) -> None:
    ex = indicators.compute(answered, {"retention"}, 0, [])
    assert ex.retention is not None and ex.activity is None and ex.mature is None and ex.estimate_min is None
    assert set(ex.timings_ms) == {"retention"}


# rendering ------------------------------------------------------------------------------------------
FIG = dashboard.Figures(80, 31, 93, 21, 190.0, 5, "Python", 1796609202800)
EX = indicators.Extras(
    activity=[40, 32, 26, 16, 8, 0, 21],
    retention=indicators.Retention(136, 32),
    secs_per_card=9.4,
    estimate_min=32,
    mature=[indicators.Mature(1, "Anatomie", 10, 64), indicators.Mature(2, "Python", 14, 120)],
)


def test_blocks_escape_names_and_use_the_native_open_command() -> None:
    hostile = '<img src=x onerror="pycmd(1)">'
    fig = dashboard.Figures(1, 2, 3, 4, 60.0, 6, hostile, 42)
    ex = indicators.Extras(mature=[indicators.Mature(7, hostile, 1, 2)])
    html = dashboard.stats(fig) + dashboard.extras(ex, ["mature"])
    assert "<img" not in html and "&lt;img" in html
    assert "pycmd('open:42')" in html
    assert "6 decks" in html and "6 to study today" in html
    assert "amu-primary" not in dashboard.stats(dashboard.Figures(0, 0, 0, 0, 0, 1, None, None))


def test_extras_carry_their_values_and_ready_flag() -> None:
    want = list(dashboard.EXTRAS_KEYS)
    assert 'data-amu-ready="0"' in dashboard.extras_placeholder(want)
    html = dashboard.extras(EX, want)
    raw = re.search(r'data-values="([^"]*)"', html)
    assert raw and 'data-amu-ready="1"' in html
    values = json.loads(raw.group(1).replace("&quot;", '"'))
    assert values == {
        "activity": EX.activity,
        "retention": [136, 32],
        "estimate": 32,
        "secs_per_card": 9.4,
        "mature": [[1, 10, 64], [2, 14, 120]],
    }
    assert "81.0%" in html and "≈32" in html
    assert dashboard.extras_placeholder([]) == "" and dashboard.extras(EX, []) == ""
    only = dashboard.extras(EX, ["estimate"])
    assert "amu-tile--estimate" in only and "amu-tile--activity" not in only


def test_extras_without_data_say_so() -> None:
    html = dashboard.extras(indicators.Extras(retention=indicators.Retention(0, 0)), ["retention", "estimate"])
    assert html.count("—") == 2
    assert 'data-amu-state="error"' in dashboard.extras(None, ["retention"], failed=True)


def test_replace_js_swaps_the_placeholder_safely() -> None:
    js = dashboard.replace_js('<section id="amu-extras">"</script>\'</section>')
    assert js.startswith("(() => {") and 'getElementById("amu-extras")' in js


def _page(browser: Browser, tmp: Path, theme: str, size: tuple[int, int], extras: bool = True):
    html = (PAGES / f"{theme}-deckbrowser.html").read_text()
    html = re.sub(r"(<table[^>]*>)", lambda m: m.group(1) + dashboard.caption(), html, count=1)
    i = html.rindex("</center>")
    block = dashboard.stats(FIG) + (dashboard.extras(EX, list(dashboard.EXTRAS_KEYS)) if extras else "")
    html = html[:i] + block + html[i:]
    links = "".join(f'<link rel="stylesheet" href="{c.as_uri()}">' for c in CSS)
    f = tmp / f"{theme}-{size[0]}.html"
    f.write_text(html.replace("</head>", links + "</head>", 1))
    # main web view at this window size: window minus the toolbar (52) and the bottom bar (60)
    page = browser.new_page(viewport={"width": size[0], "height": size[1] - 112})
    page.goto(f.as_uri())
    page.evaluate("() => document.fonts.ready")
    return page


BAND_JS = """() => { const vh = innerHeight;
  const rs = [...document.querySelectorAll('body > center > *')].filter(e => getComputedStyle(e).position !== 'absolute')
    .map(e => e.getBoundingClientRect()).filter(r => r.height > 0).sort((a, b) => a.top - b.top);
  const gaps = [rs[0].top]; let prev = rs[0].bottom;
  for (const r of rs.slice(1)) { gaps.push(r.top - prev); prev = Math.max(prev, r.bottom); }
  gaps.push(vh - prev); return {vh, max_gap: Math.max(...gaps)}; }"""


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("size", [(1280, 800), (1920, 1080)])
def test_dashboard_order_native_anchors_band_and_contrast(browser: Browser, tmp_path: Path, theme: str, size) -> None:
    page = _page(browser, tmp_path, theme, size)
    tops = page.evaluate(
        "() => ['.amu-head', '.amu-tiles', 'table', '.amu-extras'].map(s => document.querySelector(s).getBoundingClientRect().top)"
    )
    native = page.evaluate(
        "() => ['tr.deck', 'a.deck', '.gears', '.collapse', '#studiedToday'].every(s => document.querySelector(s))"
    )
    band = page.evaluate(BAND_JS)
    rows = page.evaluate(CONTRAST_JS)
    page.close()
    assert tops == sorted(tops) and native
    assert band["max_gap"] <= MAX_BAND * band["vh"], band
    ours = [r for r in rows if "amu" in r["sel"] or r["sel"].startswith(("H1", "LI", "B", "SPAN"))]
    assert ours and [r for r in rows if r["ratio"] < 4.5] == []


def test_without_extras_the_tiles_and_table_still_lead(browser: Browser, tmp_path: Path) -> None:
    page = _page(browser, tmp_path, "light", (1920, 1080), extras=False)
    n = page.evaluate("() => [document.querySelectorAll('.amu-tile').length, !!document.querySelector('.amu-extras')]")
    page.close()
    assert n == [4, False]


# wiring -------------------------------------------------------------------------------------------
MAIN = (ROOT / "addon" / "main.py").read_text()


def test_switches_are_in_config_and_documented() -> None:
    conf = json.loads((ROOT / "addon" / "config.json").read_text())
    doc = (ROOT / "addon" / "config.md").read_text()
    tree = ast.parse(MAIN)
    switches = next(
        ast.literal_eval(n.value)
        for n in ast.walk(tree)
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "EXTRA_SWITCHES"
    )
    assert set(switches.values()) == set(dashboard.EXTRAS_KEYS)
    for key in [*switches, "deck_screen_today_block", "notices_shown"]:
        assert key in conf and f"`{key}`" in doc


def test_indicators_run_off_the_ui_thread_and_drop_stale_results() -> None:
    body = MAIN[MAIN.index("def _query_extras(") : MAIN.index("def on_js_message(")]
    assert "QueryOp(" in body and ".failure(failure)" in body and "run_in_background()" in body
    assert "gen != self.dash_gen" in body and 'mw.state != "deckBrowser"' in body


def test_indicator_sql_only_reads() -> None:
    src = (ROOT / "addon" / "data" / "indicators.py").read_text()
    sql = " ".join(re.findall(r'"([^"]*(?:select|from)[^"]*)"', src, re.IGNORECASE))
    assert "select" in sql and not re.search(r"\b(insert|update|delete|replace|alter|drop|create)\b", sql, re.IGNORECASE)


def test_modern_stats_dashboard_makes_the_deck_screen_step_back() -> None:
    """compat.apply_step_back, loaded by path (compat imports aqt at module level)."""
    src = (ROOT / "addon" / "compat.py").read_text()
    tree = ast.parse(src)
    keep = [
        n
        for n in tree.body
        if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.Assign, ast.ImportFrom))
        and getattr(n, "name", "") in ("Capabilities", "apply_step_back", "")
        and not (isinstance(n, ast.ImportFrom) and n.module in ("aqt", "anki.utils"))
    ]
    ns: dict = {}
    exec(compile(ast.Module(body=keep, type_ignores=[]), "compat", "exec"), ns)  # noqa: S102 - own source
    caps = ns["Capabilities"](version=260905, in_tested_range=True, allowed={"theme", "deck_screen", "reviewer"})
    caps.conflicts.append("Modern Stats Dashboard")
    ns["apply_step_back"](caps)
    assert caps.allowed == {"theme", "reviewer"} and caps.stepped_back == ["deck_screen"]
    quiet = ns["Capabilities"](version=260905, in_tested_range=True, allowed={"theme", "deck_screen"})
    ns["apply_step_back"](quiet)
    assert quiet.allowed == {"theme", "deck_screen"} and quiet.stepped_back == []


def test_conflict_notice_is_one_time_and_non_blocking() -> None:
    body = MAIN[MAIN.index("def _warn_conflicts(") : MAIN.index("# about")]
    assert "tooltip(" in body and "showInfo" not in body and "askUser" not in body
    assert 'conf["notices_shown"] = shown + new' in body and "if not new:" in body


def test_about_states_addon_and_anki_versions() -> None:
    body = MAIN[MAIN.index("def about_text(") : MAIN.index("def _add_about_action(")]
    assert 'manifest.get("human_version"' in body and "aqt.appVersion" in body


def test_kill_switch_redraws_the_main_screen_now() -> None:
    body = MAIN[MAIN.index("def refresh_screens(") : MAIN.index("def on_config_updated(")]
    assert "mw.deckBrowser.refresh()" in body and "mw.overview.refresh()" in body


def test_study_action_falls_back_to_a_shown_deck() -> None:
    """Loaded by AST (main.py imports aqt): current deck when shown, else the first top-level deck with cards due."""
    tree = ast.parse(MAIN)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Controller")
    keep = [f for f in cls.body if isinstance(f, ast.FunctionDef) and f.name in ("study_target", "_deck_nodes")]
    mod = ast.Module(body=[ast.ClassDef("C", [], [], keep, [], type_params=[])], type_ignores=[])
    ns: dict = {"Any": object}
    exec(compile(ast.fix_missing_locations(mod), "main", "exec"), ns)  # noqa: S102 - own source

    class Node:
        def __init__(self, did: int, name: str, due: int, children: list | None = None) -> None:
            self.deck_id, self.name, self.children = did, name, children or []
            self.new_count, self.learn_count, self.review_count = due, 0, 0

    root = Node(0, "", 0, [Node(2, "Archive", 0), Node(3, "DevOps", 5, [Node(4, "Linux", 5)])])
    assert ns["C"].study_target(root, 4) == (4, "DevOps::Linux")
    assert ns["C"].study_target(root, 1) == (3, "DevOps")
    assert ns["C"].study_target(Node(0, "", 0, [Node(2, "Archive", 0)]), 1) == (2, "Archive")
    assert ns["C"].study_target(Node(0, "", 0), 1) == (1, None)
