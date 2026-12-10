"""S3a static prototype: every MVP screen over the captured native pages + our CSS, in headless Chromium.

Each screen is composited like Anki's main window: toolbar webview (height fitted to its content), main
webview, bottom-bar webview (fitted), stacked to the full window size. Functional screenshots only
(SwiftShader), no performance measure. Figures come from the captured native pages.
Usage: uv run python -m prototype.build <out-dir> [--montages]
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from playwright.sync_api import Browser, sync_playwright

from prototype import dashboard

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "tests" / "fixtures" / "pages"
ADDON_WEB = ROOT / "addon" / "web"
PROTO_WEB = ROOT / "prototype" / "web"
MOCKUPS = ROOT.parent / "anki-tipunchlabs-ui" / "docs" / "missions" / "2026-12-06-s1-audit" / "artifacts" / "mockups"
SIZES = {"1280": (1280, 800), "1920": (1920, 1080)}
THEMES = ("light", "dark")
BASE = [ADDON_WEB / n for n in ("fonts.css", "tokens.css", "theme.css")]


@dataclass(frozen=True)
class Part:
    """One webview of the composite: a native page, the stylesheets layered on it, an HTML edit."""

    page: str
    css: list[Path]
    state: str | None = None
    edit: str | None = None


@dataclass(frozen=True)
class Screen:
    """A main-window screen: toolbar, main page, bottom bar."""

    name: str
    main: Part
    bottom: Part
    state: str
    full_height: bool = False


SCREENS = [
    Screen(
        "decks",
        Part("deckbrowser", [*BASE, ADDON_WEB / "deck_screen.css", PROTO_WEB / "dashboard.css"], edit="dashboard"),
        Part("deckbrowser-bottom", BASE),
        "deckBrowser",
    ),
    Screen(
        "decks-optional",
        Part("deckbrowser", [*BASE, ADDON_WEB / "deck_screen.css", PROTO_WEB / "dashboard.css"], edit="dashboard+optional"),
        Part("deckbrowser-bottom", BASE),
        "deckBrowser",
        full_height=True,
    ),
    Screen("overview", Part("overview", [*BASE, ADDON_WEB / "overview.css"]), Part("overview-bottom", BASE), "overview"),
    Screen(
        "review-question",
        Part(
            "reviewer-question-basic", [*BASE, ADDON_WEB / "reviewer.css", PROTO_WEB / "reviewer_shell.css"], edit="session"
        ),
        Part("bottom-question", [*BASE, ADDON_WEB / "reviewer.css", PROTO_WEB / "reviewer_shell.css"]),
        "review",
    ),
    Screen(
        "review-answer",
        Part("reviewer-answer-basic", [*BASE, ADDON_WEB / "reviewer.css", PROTO_WEB / "reviewer_shell.css"], edit="session"),
        Part("bottom-answer", [*BASE, ADDON_WEB / "reviewer.css", PROTO_WEB / "reviewer_shell.css"]),
        "review",
    ),
]
TOOLBAR_CSS = [*BASE, ADDON_WEB / "toolbar.css"]

FIGURES_JS = """() => {
  const sum = cls => [...document.querySelectorAll('tr.deck .' + cls)].reduce((a, e) => a + Number(e.textContent), 0);
  const cur = document.querySelector('tr.deck.current') ||
    [...document.querySelectorAll('tr.deck')].find(r => r.querySelector('.new-count, .learn-count, .review-count'));
  const txt = document.querySelector('#studiedToday').textContent.replace(/[\\u2068\\u2069]/g, '');
  const m = txt.match(/(\\d+) cards?\\s+in\\s+([\\d.]+) minutes?/);
  return {new: sum('new-count'), learning: sum('learn-count'), review: sum('review-count'),
          decks: document.querySelectorAll('tr.deck').length,
          current: cur ? cur.querySelector('a.deck').textContent : null, current_id: cur ? cur.id : null,
          studied_cards: m ? Number(m[1]) : 0, studied_minutes: m ? Math.round(Number(m[2])) : 0};
}"""

COUNTS_JS = """() => ['new-count', 'learn-count', 'review-count'].map(c =>
  document.querySelector('#ansbut .' + c).textContent.trim())"""


def _read_native(browser: Browser, theme: str, page: str, js: str) -> object:
    p = browser.new_page()
    p.goto((PAGES / f"{theme}-{page}.html").as_uri())
    out = p.evaluate(js)
    p.close()
    return out


def _edit(html: str, kind: str | None, theme: str, browser: Browser) -> str:
    """Apply the prototype blocks at the positions the documented hooks give (see dashboard.py)."""
    if not kind:
        return html
    if kind.startswith("dashboard"):
        f = _read_native(browser, theme, "deckbrowser", FIGURES_JS)
        assert isinstance(f, dict)
        fig = dashboard.Figures(
            f["new"],
            f["learning"],
            f["review"],
            f["studied_cards"],
            f["studied_minutes"],
            f["decks"],
            f["current"],
            f["current_id"],
        )
        html = re.sub(r"(<table[^>]*>)", lambda m: m.group(1) + dashboard.caption(), html, count=1)
        block = dashboard.stats(fig)
        if kind.endswith("optional"):
            block += dashboard.optional_block(
                "91%",
                24,
                [38, 52, 0, 61, 45, 30, f["studied_cards"]],
                [("Anatomie", 64), ("DevOps", 41), ("Langues", 72), ("Python", 58)],
            )
        i = html.rindex("</center>")
        return html[:i] + block + html[i:]
    if kind == "session":
        new, learn, review = _read_native(browser, theme, "bottom-question", COUNTS_JS)  # type: ignore[misc]
        deck = re.search(r"<h3>([^<]+)", (PAGES / f"{theme}-overview.html").read_text())
        strip = (
            f'<div class="amu-session"><span class="amu-session__deck">{deck.group(1) if deck else ""}</span>'
            f'<span class="amu-session__counts"><span class="new-count">{new}</span>'
            f'<span class="learn-count">{learn}</span><span class="review-count">{review}</span></span></div>'
        )
        return re.sub(r"(<body[^>]*>)", lambda m: m.group(1) + strip, html, count=1)
    raise ValueError(kind)


def _render(browser: Browser, part: Part, theme: str, width: int, height: int | None, tmp: Path, out: Path) -> int:
    """Render one webview; height None = fit to content like Anki's toolbar and bottom bars. Returns the height."""
    html = (PAGES / f"{theme}-{part.page}.html").read_text()
    html = _edit(html, part.edit, theme, browser)
    head = "".join(f'<link rel="stylesheet" href="{c.as_uri()}">' for c in part.css)
    if part.state:
        head += f"<script>document.documentElement.dataset.amuState = {json.dumps(part.state)};</script>"
    html = html.replace("</head>", head + "</head>", 1)
    src = tmp / f"{theme}-{part.page}-{width}-{abs(hash(part.edit))}.html"
    src.write_text(html)
    min_height = -height if height and height < 0 else 0
    height = None if min_height else height
    page = browser.new_page(viewport={"width": width, "height": height or min_height or 400})
    page.goto(src.as_uri())
    page.evaluate("() => document.fonts.ready")
    page.wait_for_timeout(150)
    if height is None:
        height = int(
            page.evaluate(
                "() => Math.ceil([...document.body.children].reduce("
                "(h, e) => Math.max(h, e.getBoundingClientRect().bottom + parseFloat(getComputedStyle(e).marginBottom)), 0))"
            )
        )
        height = max(height, min_height)
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_timeout(50)
    page.screenshot(path=str(out))
    page.close()
    return height


def build(out_dir: Path) -> list[Path]:
    """Render every screen in both themes and both sizes; return the composite paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    made: list[Path] = []
    with sync_playwright() as p, tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        browser = p.chromium.launch()
        try:
            for theme in THEMES:
                for size, (w, h) in SIZES.items():
                    for sc in SCREENS:
                        top, mid, bot = (tmp / f"{n}.png" for n in ("top", "mid", "bot"))
                        th = _render(browser, Part("toolbar", TOOLBAR_CSS, state=sc.state), theme, w, None, tmp, top)
                        bh = _render(browser, sc.bottom, theme, w, None, tmp, bot)
                        mh = _render(browser, sc.main, theme, w, h - th - bh, tmp, mid)
                        if sc.full_height:
                            _render(browser, sc.main, theme, w, -mh, tmp, mid)
                        dst = out_dir / f"proto-{sc.name}-{theme}-{size}.png"
                        subprocess.run(["convert", str(top), str(mid), str(bot), "-append", str(dst)], check=True)
                        made.append(dst)
        finally:
            browser.close()
    return made


MONTAGES = {
    "montage-decks-dark": ("proto-decks-dark-1920.png", "Tableau de bord Anki moderne neon-lime.png"),
    "montage-decks-dark-alt": ("proto-decks-dark-1920.png", "Tableau de bord Anki Tipunch Labs.png"),
    "montage-decks-light": ("proto-decks-light-1920.png", "Interface Anki moderne TiPunch Labs en lime.png"),
    "montage-review-question-dark": ("proto-review-question-dark-1280.png", "Révision Pydantic en mode sombre.png"),
    "montage-review-answer-dark": ("proto-review-answer-dark-1280.png", "Révision Pydantic en mode sombre.png"),
    "montage-review-answer-light": ("proto-review-answer-light-1280.png", "Interface Anki moderne TiPunch Labs en lime.png"),
}


def montages(out_dir: Path) -> list[Path]:
    """Side-by-side prototype | mockup, both scaled to 900 px high, labelled."""
    made = []
    for name, (proto, mock) in MONTAGES.items():
        dst = out_dir / f"{name}.png"
        subprocess.run(
            [
                "convert",
                "(",
                str(out_dir / proto),
                "-resize",
                "x900",
                "-gravity",
                "north",
                "-background",
                "#777",
                "-splice",
                "0x36",
                "-fill",
                "white",
                "-pointsize",
                "22",
                "-annotate",
                "+0+6",
                f"PROTOTYPE  {proto}",
                ")",
                "(",
                str(MOCKUPS / mock),
                "-resize",
                "x900",
                "-gravity",
                "north",
                "-background",
                "#777",
                "-splice",
                "0x36",
                "-fill",
                "white",
                "-pointsize",
                "22",
                "-annotate",
                "+0+6",
                f"MOCKUP  {mock}",
                ")",
                "-gravity",
                "north",
                "-background",
                "#777",
                "-splice",
                "0x0",
                "+append",
                str(dst),
            ],
            check=True,
        )
        made.append(dst)
    return made


if __name__ == "__main__":
    target = Path(sys.argv[1])
    shots = build(target)
    print(f"{len(shots)} screens")
    if "--montages" in sys.argv:
        print(f"{len(montages(target))} montages")
