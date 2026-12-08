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
