"""S4a help overlay page in headless Chromium (functional only, SwiftShader): every row visible without scrolling in
the dialog's smallest size (900 x 740 content), English and French, light and dark; keys in mono; both themes."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from anki.lang import set_lang, tr_legacyglobal
from playwright.sync_api import Browser, sync_playwright

from addon import i18n
from addon import review_extras as rx

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "addon" / "web"
FLAGS = [(1, "Red"), (2, "Orange"), (3, "Green"), (4, "Blue"), (5, "Pink"), (6, "Turquoise"), (7, "Purple")]


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def _page(lang: str, night: bool, tmp_path: Path) -> Path:
    set_lang("fr_FR" if lang == "fr" else "en_US")
    try:
        own = lambda k: i18n.t(k, lang)
        secs = rx.help_sections(tr_legacyglobal, {1: "1", 2: "2", 3: "3", 4: "4"}.get, FLAGS, own)
        body = rx.help_html(secs, own("help_title"), own("help_note"), {"Space": tr_legacyglobal.studying_space()})
    finally:
        set_lang("en_US")
    links = "".join(f'<link rel="stylesheet" href="{(WEB / n).as_uri()}">' for n in rx_css())
    f = tmp_path / f"help-{lang}-{night}.html"
    f.write_text(f'<!doctype html><html class="{"night-mode" if night else ""}"><head><meta charset="utf-8">{links}</head>'
                 f"<body>{body}</body></html>")  # fmt: skip
    return f


def rx_css() -> list[str]:
    """The help dialog's stylesheets, as review_ui.HELP_CSS lists them (review_ui needs aqt, not installed here)."""
    css = ["fonts.css", "tokens.css", "review_help.css"]
    src = (ROOT / "addon" / "review_ui.py").read_text()
    assert 'HELP_CSS = ("web/fonts.css", "web/tokens.css", "web/review_help.css")' in src
    return css


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("night", [False, True])
def test_help_fits_without_scrolling(browser: Browser, lang: str, night: bool, tmp_path: Path) -> None:
    page = browser.new_page(viewport={"width": 900, "height": 740})
    try:
        page.goto(_page(lang, night, tmp_path).as_uri())
        page.wait_for_load_state("load")
        page.evaluate("() => document.fonts.ready")
        m = page.evaluate(
            """() => ({sh: document.documentElement.scrollHeight, h: innerHeight,
                      rows: document.querySelectorAll('dt').length,
                      kbd: getComputedStyle(document.querySelector('kbd')).fontFamily,
                      bg: getComputedStyle(document.body).backgroundColor})"""
        )
    finally:
        page.close()
    assert m["rows"] == 40 and m["sh"] <= m["h"], m
    assert "JetBrains Mono" in m["kbd"]
    assert m["bg"] == ("rgb(0, 0, 0)" if night else "rgb(244, 242, 237)")


PAGES = ROOT / "tests" / "fixtures" / "pages"
BAR_CSS = ["fonts.css", "tokens.css", "theme.css", "reviewer.css", "review_help_button.css"]


@pytest.mark.parametrize("side", ["question", "answer"])
@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("width", [1280, 1920])
@pytest.mark.parametrize("label", ["Shortcuts (?)", "Raccourcis (?)"])
def test_help_button_stays_on_the_edit_row(
    browser: Browser, side: str, theme: str, width: int, label: str, tmp_path: Path
) -> None:
    """Captured native bottom bar + the reviewer and help-button sheets + the button script: the button sits on
    Edit's row, inside the bar's height, Anki's own buttons keep their row and the bar's content height is the
    same without the button."""
    html = (PAGES / f"{theme}-bottom-{side}.html").read_text()
    links = "".join(f'<link rel="stylesheet" href="{(WEB / n).as_uri()}">' for n in BAR_CSS)
    script = (WEB / "review_help_button.js").as_uri()
    stub = f"<script>window.pycmd = () => {{}}; window.amuHelpLabel = {label!r};</script>"
    html = html.replace("</head>", f'{links}{stub}<script src="{script}"></script></head>', 1)
    f = tmp_path / "bar.html"
    f.write_text(html)
    page = browser.new_page(viewport={"width": width, "height": 117})
    try:
        page.goto(f.as_uri())
        page.evaluate("() => document.fonts.ready")
        m = page.evaluate(
            """() => { const r = e => e.getBoundingClientRect(), h = document.getElementById('amu-help');
              const edit = document.querySelector('#innertable td.stat button'), more = document.querySelectorAll('#innertable td.stat')[1].querySelector('button');
              return {help: h && [r(h).top, r(h).bottom], edit: [r(edit).top, r(edit).bottom], more: [r(more).top],
                      text: h && h.textContent, scroll: document.documentElement.scrollHeight, h: innerHeight}; }"""
        )
        m["scroll_without_button"] = page.evaluate(
            "() => { document.getElementById('amu-help').remove(); return document.documentElement.scrollHeight; }"
        )
    finally:
        page.close()
    assert m["text"] == label
    assert m["help"][0] == m["edit"][0] and m["help"][1] <= m["h"], m
    # the bar's own content height (S3b layout) is unchanged by the button
    assert m["more"][0] == m["edit"][0] and m["scroll"] == m["scroll_without_button"], m
