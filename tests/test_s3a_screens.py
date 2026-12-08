"""S3a screens (no Anki): toolbar marker, overview tiles, prototype deck-screen blocks, feature ownership.

Native pages captured from Anki 26.09.5 plus the stylesheets each feature injects, in headless Chromium.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, sync_playwright

from prototype import dashboard

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "tests" / "fixtures" / "pages"
WEB = ROOT / "addon" / "web"
PROTO = ROOT / "prototype" / "web"
BASE = [WEB / n for n in ("fonts.css", "tokens.css", "theme.css")]
ACCENT = {"light": "rgb(79, 111, 10)", "dark": "rgb(168, 207, 62)"}
FIG = dashboard.Figures(80, 31, 93, 21, 3, 5, "Python", "1796609202800")


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    """One headless Chromium for the module."""
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def _open(browser: Browser, tmp: Path, name: str, css: list[Path], head: str = "", edit=None, size=(1280, 800)) -> Page:
    html = (PAGES / f"{name}.html").read_text()
    if edit:
        html = edit(html)
    links = "".join(f'<link rel="stylesheet" href="{c.as_uri()}">' for c in css)
    f = tmp / f"{name}.html"
    f.write_text(html.replace("</head>", links + head + "</head>", 1))
    page = browser.new_page(viewport={"width": size[0], "height": size[1]})
    page.goto(f.as_uri())
    page.evaluate("() => document.fonts.ready")
    return page


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("state", ["deckBrowser", "overview", "review", "browse"])
def test_toolbar_marks_current_screen(browser: Browser, tmp_path: Path, theme: str, state: str) -> None:
    head = f"<script>document.documentElement.dataset.amuState = {state!r};</script>"
    page = _open(browser, tmp_path, f"{theme}-toolbar", [*BASE, WEB / "toolbar.css"], head)
    colors = page.evaluate("() => [...document.querySelectorAll('.hitem')].map(e => [e.id, getComputedStyle(e).color])")
    page.close()
    marked = [i for i, c in colors if c == ACCENT[theme]]
    assert marked == ([] if state == "browse" else ["decks"])


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("size", [(1280, 800), (1920, 1080)])
def test_overview_counts_become_one_row_of_tiles(browser: Browser, tmp_path: Path, theme: str, size) -> None:
    page = _open(browser, tmp_path, f"{theme}-overview", [*BASE, WEB / "overview.css"], size=size)
    boxes = page.evaluate(
        "() => [...document.querySelectorAll('center table table tr')].map(r => r.getBoundingClientRect().top)"
    )
    study = page.evaluate("() => getComputedStyle(document.querySelector('#study')).backgroundColor")
    page.close()
    assert len(boxes) == 3 and len({round(t) for t in boxes}) == 1
    assert study == ACCENT[theme]


def _dashboard(html: str) -> str:
    html = re.sub(r"(<table[^>]*>)", lambda m: m.group(1) + dashboard.caption(), html, count=1)
    i = html.rindex("</center>")
    return html[:i] + dashboard.stats(FIG) + html[i:]


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_prototype_blocks_sit_above_the_native_table(browser: Browser, tmp_path: Path, theme: str) -> None:
    css = [*BASE, WEB / "deck_screen.css", PROTO / "dashboard.css"]
    page = _open(browser, tmp_path, f"{theme}-deckbrowser", css, edit=_dashboard)
    tops = page.evaluate(
        "() => ['.amu-head', '.amu-tiles', 'table'].map(s => document.querySelector(s).getBoundingClientRect().top)"
    )
    native = page.evaluate("() => ['tr.deck', 'a.deck', '.gears', '#studiedToday'].every(s => document.querySelector(s))")
    tiles = page.evaluate("() => document.querySelectorAll('.amu-tile').length")
    page.close()
    assert tops == sorted(tops)
    assert native and tiles == 4


def test_dashboard_blocks_escape_and_use_native_open_command() -> None:
    fig = dashboard.Figures(1, 2, 3, 4, 5, 6, "<b>x</b>", "42")
    html = dashboard.stats(fig)
    assert "<b>x</b>" not in html and "&lt;b&gt;x&lt;/b&gt;" in html
    assert "pycmd('open:42')" in html
    assert "6 decks" in html and "6 to study today" in html
    assert dashboard.caption().startswith("<caption")
    assert "amu-primary" not in dashboard.stats(dashboard.Figures(0, 0, 0, 0, 0, 1, None, None))


def _features() -> dict[str, dict[str, ast.expr]]:
    tree = ast.parse((ROOT / "addon" / "features" / "__init__.py").read_text())
    out = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "Feature":
            kw = {k.arg: k.value for k in node.keywords}
            out[ast.literal_eval(kw["name"])] = kw
    return out


def test_each_screen_has_exactly_one_owner() -> None:
    owners: dict[str, list[str]] = {}
    for name, kw in _features().items():
        for elt in getattr(kw.get("owns"), "elts", []):
            owners.setdefault(elt.id, []).append(name)
    assert owners == {
        "TopToolbar": ["theme"],
        "Overview": ["theme"],
        "OverviewBottomBar": ["theme"],
        "DeckBrowser": ["deck_screen"],
        "DeckBrowserBottomBar": ["deck_screen"],
        "Reviewer": ["reviewer"],
        "ReviewerBottomBar": ["reviewer"],
    }


def test_context_stylesheets_exist() -> None:
    for name in ("theme", "deck_screen"):
        kw = _features()[name]["context_css"]
        assert isinstance(kw, ast.Dict)
        for value in kw.values:
            for rel in ast.literal_eval(value):
                assert (ROOT / "addon" / rel).is_file(), rel


def test_deck_screen_carries_its_own_foundations() -> None:
    kw = _features()["deck_screen"]
    assert any(isinstance(e, ast.Constant) and e.value == "web/theme.css" for e in kw["css"].elts)
    assert {e.id for e in kw["contexts"].elts} == {"DeckBrowser", "DeckBrowserBottomBar"}


_GAPS_JS = """(() => { const vh = innerHeight;
  const rs = [...document.querySelectorAll('body > center > *, body > center > table > tbody > tr > td')]
    .filter(e => getComputedStyle(e).display !== 'none').map(e => e.getBoundingClientRect())
    .filter(r => r.height > 0).sort((a, b) => a.top - b.top);
  let gaps = [rs[0].top], prev = rs[0].bottom;
  for (const r of rs.slice(1)) { gaps.push(Math.max(0, r.top - prev)); prev = Math.max(prev, r.bottom); }
  gaps.push(vh - prev); return {vh, gaps}; })()"""
_DESC = '<div class="descfont descmid description ">Une description de paquet assez longue pour deux lignes.</div>'


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("view", [(1280, 657), (1920, 937)])
@pytest.mark.parametrize("desc", [False, True])
def test_overview_leaves_no_band_over_a_quarter_of_the_view(
    browser: Browser, tmp_path: Path, theme: str, view, desc: bool
) -> None:
    """S3d V8: above, between and below the overview blocks (webview heights of 1280x800 and 1920x1080)."""
    edit = (lambda h: h.replace("<p>", _DESC, 1)) if desc else None
    page = _open(browser, tmp_path, f"{theme}-overview", [*BASE, WEB / "overview.css"], edit=edit, size=view)
    r = page.evaluate(_GAPS_JS)
    scroll = page.evaluate("() => document.documentElement.scrollHeight")
    page.close()
    assert max(r["gaps"]) <= 0.25 * r["vh"], r
    assert scroll <= view[1]
