"""S3b reviewer: ownership, the read-only ground reporter (R8) and the restyled bottom bar."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
from playwright.sync_api import Browser

from tests.test_css_fixtures import CASES, CONTRAST_JS, SIZES, WEB, _load, browser  # noqa: F401
from tests.test_s3a_screens import _features

ROOT = Path(__file__).resolve().parents[1]
CARD_CASES = [c for c in CASES if "reviewer" in c]
BOTTOM_CASES = [c for c in CASES if "bottom-question" in c or "bottom-answer" in c]
DOM_JS = """() => ({html: document.documentElement.getAttribute('style'), htmlClass: document.documentElement.className,
  body: document.body.getAttribute('style'), bodyClass: document.body.className,
  qa: document.getElementById('qa').outerHTML, bg: getComputedStyle(document.body).backgroundColor,
  rootBg: getComputedStyle(document.documentElement).backgroundColor})"""


def _strs(node: ast.expr) -> list[str]:
    return [e.value for e in ast.walk(node) if isinstance(e, ast.Constant) and isinstance(e.value, str)]


def test_card_page_receives_no_stylesheet() -> None:
    feats = _features()
    rev = feats["reviewer"]
    assert _strs(rev["css"]) == []
    ctx = rev["context_css"]
    assert isinstance(ctx, ast.Dict)
    assert [k.id for k in ctx.keys] == ["ReviewerBottomBar"]
    assert "web/theme.css" in _strs(ctx.values[0]) and "web/reviewer.css" in _strs(ctx.values[0])
    assert _strs(rev["context_js"]) == ["web/ground.js"]
    for name, kw in feats.items():
        if name != "reviewer":
            assert {e.id for e in kw["contexts"].elts}.isdisjoint({"Reviewer", "ReviewerBottomBar"}), name


def test_ground_reporter_never_writes_to_the_page() -> None:
    js = (WEB / "ground.js").read_text()
    code = re.sub(r"/\*.*?\*/", "", js, flags=re.DOTALL)
    writes = re.findall(
        r"\.style\.[\w-]+\s*=(?!=)|setProperty|setAttribute|removeAttribute|innerHTML|outerHTML|textContent\s*=(?!=)"
        r"|classList\.(?:add|remove|toggle|replace)|appendChild|insertBefore|\.remove\(|\.dataset\.|document\.write",
        code,
    )
    assert writes == []


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("case", CARD_CASES)
def test_ground_reporter_sends_the_card_ground_and_leaves_the_card_alone(
    browser: Browser,  # noqa: F811
    case: str,
    size: str,
    tmp_path: Path,
) -> None:
    native = _load(browser, case, tmp_path, with_css=False, size=size)
    before = native.evaluate(DOM_JS)
    native.close()
    page = _load(browser, case, tmp_path, with_css=True, size=size)
    page.wait_for_function("() => window.amuSent.length > 0", timeout=3000)
    after = page.evaluate(DOM_JS)
    sent = page.evaluate("() => window.amuSent")
    page.close()
    assert after == before
    expected = before["bg"] if not before["bg"].endswith(", 0)") else before["rootBg"]
    night = "true" if case.startswith("dark") else "false"
    assert sent == [f'amu:ground:{{"bg":"{expected}","night":{night}}}']


@pytest.mark.parametrize("ground", ["44 44 44", "255 255 255", "0 0 0"])
@pytest.mark.parametrize("case", BOTTOM_CASES)
def test_bars_on_an_adopted_ground_keep_contrast(
    browser: Browser,  # noqa: F811
    case: str,
    ground: str,
    tmp_path: Path,
) -> None:
    night = case.startswith("dark")
    if (ground == "255 255 255") == night:
        pytest.skip("not adoptable in this theme (addon/ground.py)")
    page = _load(browser, case, tmp_path, with_css=True)
    page.evaluate(f"() => document.documentElement.style.setProperty('--amu-ground', '{ground}')")
    bg = page.evaluate("() => getComputedStyle(document.body).backgroundColor")
    rows = page.evaluate(CONTRAST_JS)
    page.close()
    assert bg == f"rgb({ground.replace(' ', ', ')})"
    assert rows
    assert [r for r in rows if r["ratio"] < 4.5] == []


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("case", [c for c in BOTTOM_CASES if c.endswith("answer")])
def test_rating_buttons_show_label_and_native_interval(
    browser: Browser,  # noqa: F811
    case: str,
    size: str,
    tmp_path: Path,
) -> None:
    page = _load(browser, case, tmp_path, with_css=True, size=size)
    r = page.evaluate(
        """() => [...document.querySelectorAll('button[data-ease]')].map(b => {
          const i = b.querySelector('.nobold'), bb = b.getBoundingClientRect(), ib = i.getBoundingClientRect();
          return {ease: b.dataset.ease, inside: ib.top >= bb.top && ib.bottom <= bb.bottom,
                  interval: i.innerText, bg: getComputedStyle(b).backgroundColor, id: b.id,
                  font: getComputedStyle(b).fontFamily}; })"""
    )
    accent = page.evaluate("() => getComputedStyle(document.documentElement).getPropertyValue('--amu-accent').trim()")
    page.close()
    assert [b["ease"] for b in r] == ["1", "2", "3", "4"]
    assert all(b["inside"] and b["interval"] for b in r), r
    assert all("Mono" in b["font"] for b in r)
    good = next(b for b in r if b["id"] == "defease")
    assert good["ease"] == "3"
    h = accent.lstrip("#")
    assert good["bg"] == f"rgb({int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)})"
    assert len({b["bg"] for b in r if b["id"] != "defease"}) == 1


@pytest.mark.parametrize("case", [c for c in BOTTOM_CASES if c.endswith("question")])
def test_counters_stay_native_and_mono(browser: Browser, case: str, tmp_path: Path) -> None:  # noqa: F811
    page = _load(browser, case, tmp_path, with_css=True)
    r = page.evaluate(
        """() => ['new-count', 'learn-count', 'review-count'].map(c => { const e = document.querySelector('#ansbut .' + c);
          return [e.innerText, getComputedStyle(e).fontFamily]; })"""
    )
    page.close()
    assert all(t.strip().isdigit() and "Mono" in f for t, f in r), r


def test_svelte_reviewer_keeps_the_reviewer_native() -> None:
    """Mission: detect the experimental Svelte reviewer (flag SVELTE_REVIEWER, 26.11) and leave it native."""
    main = (ROOT / "addon" / "main.py").read_text()
    compat = (ROOT / "addon" / "compat.py").read_text()
    active = main[main.index("def active(") : main.index("# lifecycle")]
    assert 'f.name == "reviewer" and compat.svelte_reviewer_enabled()' in active
    assert 'getattr(ExperimentFlag, "SVELTE_REVIEWER", None)' in compat
