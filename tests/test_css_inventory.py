"""Static CSS checks (no Anki): selector inventory, `!important` budget and DS bans for every stylesheet.

Each stylesheet declares, in its header comment, the Anki selectors it relies on
(`---- anki-selectors (26.09.5): ... ----`) and its `!important` budget (`---- important-budget: N`).
Checked here: the budget holds; every Anki id/class the rules use is listed in the inventory; every listed
id/class exists in the captured native pages of the file's screens; no shadow, radius, gradient, glow or
blur is introduced (design system: radius 0, 1px hairlines, no shadow, no decorative gradient).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "tests" / "fixtures" / "pages"
KINDS = {
    "addon/web/tokens.css": ("",),
    "addon/web/theme.css": ("",),
    "addon/web/toolbar.css": ("toolbar",),
    "addon/web/overview.css": ("overview",),
    "addon/web/deck_screen.css": ("deckbrowser",),
    "addon/web/dashboard.css": ("deckbrowser",),
    "addon/web/reviewer.css": ("reviewer-", "bottom-"),
    "prototype/web/dashboard.css": ("deckbrowser",),
    "prototype/web/reviewer_shell.css": ("reviewer-", "bottom-"),
}
# Absent from the static captures: .drag-hover is added at runtime (jQuery drag and drop); .descfont
# is rendered by the overview only for a deck that has a description (native CSS rule present).
RUNTIME_ONLY = {".drag-hover", ".descfont"}
WIRED_BUDGET = 33  # S2 report R1: 33 declarations; S3a must not grow it.


def _header(css: str) -> tuple[str, int]:
    inv = re.search(r"---- anki-selectors \([\d.]+\):(.*?)----", css, re.DOTALL)
    budget = re.search(r"---- important-budget: (\d+)", css)
    assert inv and budget, "header inventory or budget missing"
    return re.sub(r":not\([^)]*\)", "", inv.group(1)), int(budget.group(1))


def _names(text: str) -> set[str]:
    """Ids and classes in a selector text, our own .amu-* excluded."""
    return {n for n in re.findall(r"[#.][A-Za-z_][\w-]*", text) if not n.startswith(".amu-")}


def _rule_selectors(css: str) -> str:
    body = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    sels = re.findall(r"([^{}]+)\{", body)
    sels = [s for s in sels if not s.strip().startswith("@")]
    text = " ".join(sels)
    return re.sub(r":not\([^)]*\)", "", text)


def _fixture_html(prefixes: tuple[str, ...]) -> str:
    return "".join(
        p.read_text() for p in sorted(PAGES.glob("*.html")) if any(_matches(p.stem.split("-", 1)[1], x) for x in prefixes)
    )


def _matches(kind: str, want: str) -> bool:
    """'' = any page; 'x-' = every kind starting with x-; otherwise the exact page kind."""
    return want == "" or kind == want or (want.endswith("-") and kind.startswith(want))


@pytest.mark.parametrize("rel", sorted(KINDS))
def test_important_budget(rel: str) -> None:
    css = (ROOT / rel).read_text()
    _, budget = _header(css)
    assert css.count("!important") <= budget


def test_wired_important_total_not_above_s2() -> None:
    total = sum((ROOT / r).read_text().count("!important") for r in KINDS if r.startswith("addon/"))
    assert total <= WIRED_BUDGET, total


@pytest.mark.parametrize("rel", sorted(KINDS))
def test_used_anki_selectors_are_inventoried(rel: str) -> None:
    css = (ROOT / rel).read_text()
    inv, _ = _header(css)
    used = _names(_rule_selectors(css))
    assert used <= _names(inv), sorted(used - _names(inv))


@pytest.mark.parametrize("rel", sorted(KINDS))
def test_inventoried_selectors_exist_in_native_pages(rel: str) -> None:
    inv, _ = _header((ROOT / rel).read_text())
    html = _fixture_html(KINDS[rel])
    missing = []
    for name in _names(inv) - RUNTIME_ONLY:
        word = re.escape(name[1:])
        pat = rf'id="{word}"' if name.startswith("#") else rf'class="[^"]*\b{word}\b'
        if not re.search(pat, html):
            missing.append(name)
    assert missing == []


@pytest.mark.parametrize("rel", sorted(KINDS))
def test_design_system_bans(rel: str) -> None:
    body = re.sub(r"/\*.*?\*/", "", (ROOT / rel).read_text(), flags=re.DOTALL)
    decls = re.findall(r"([\w-]+)\s*:\s*([^;{}]+);", body)
    bad = []
    for prop, value in decls:
        v = value.replace("!important", "").strip()
        if prop == "box-shadow" and v != "none":
            bad.append((prop, v))
        if prop.startswith("border") and "radius" in prop and v not in ("0", "0 !important"):
            bad.append((prop, v))
        if "gradient(" in v or prop in ("text-shadow", "filter") or (prop == "backdrop-filter" and v != "none"):
            bad.append((prop, v))
    assert bad == []
