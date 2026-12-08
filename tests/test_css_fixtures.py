"""Frontend fixture tests (no Anki): native pages captured from Anki 26.09.5 + our CSS in headless Chromium.

Pages under tests/fixtures/pages were captured from a native disposable instance on fixture F
(harness.scenario1, native mode) with every stylesheet inlined. Checks: native selectors still present,
bundled fonts load, chrome text contrast >= 4.5:1 (V4), visible focus ring on answer buttons (V4), and
card content (#qa) computed styles identical with and without our CSS (V3 proxy). Layout checks
run at both V2 window sizes, 1280x800 and 1920x1080.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "tests" / "fixtures" / "pages"
WEB = ROOT / "addon" / "web"
SHOTS = ROOT / "test-results" / "css-fixtures"
BASE = ["fonts.css", "tokens.css", "theme.css"]
FEATURE_CSS = {
    "toolbar": [*BASE, "toolbar.css"],
    "deckbrowser": [*BASE, "deck_screen.css", "dashboard.css"],
    "deckbrowser-bottom": BASE,
    "overview": [*BASE, "overview.css"],
    "overview-bottom": BASE,
    "reviewer-question": [],
    "reviewer-answer": [],
    "bottom-question": [*BASE, "reviewer.css"],
    "bottom-answer": [*BASE, "reviewer.css"],
}
# The card page receives scripts only: the read-only ground reporter (R8), with pycmd stubbed to a recorder.
FEATURE_JS = {"reviewer-question": ["ground.js"], "reviewer-answer": ["ground.js"]}
PYCMD_STUB = "<script>window.amuSent = []; window.pycmd = (m) => window.amuSent.push(m);</script>"
EXPECTED = {
    "toolbar": [".header", ".toolbar", "#decks", "#add", "#browse", "#stats", "#sync"],
    "deckbrowser": ["tr.deck", "a.deck", ".gears", "span.new-count", "#studiedToday", ".collapse"],
    "overview": ["#study"],
    "reviewer-question": ["#qa", "#_flag", "#_mark"],
    "reviewer-answer": ["#qa", "#_flag", "#_mark"],
    "bottom-question": ["#outer", "#innertable", "#middle", "#ansbut"],
    "bottom-answer": [
        "#outer",
        "#middle",
        "button[data-ease='1']",
        "button[data-ease='2']",
        "button[data-ease='3']",
        "button[data-ease='4']",
        "#defease",
    ],
}
CASES = sorted(p.stem for p in PAGES.glob("*.html"))
SIZES = {"1280": (1280, 800), "1920": (1920, 1080)}

CONTRAST_JS = """() => {
  const parse = c => { const m = c.match(/rgba?\\(([^)]+)\\)/); if (!m) return [0,0,0,0];
    const p = m[1].split(/[ ,\\/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const over = (top, bot) => { const a = top[3]; return [0,1,2].map(i => top[i]*a + bot[i]*(1-a)).concat([1]); };
  const bgOf = el => { const stack = []; for (let e = el; e; e = e.parentElement) {
      const c = parse(getComputedStyle(e).backgroundColor); if (c[3] > 0) stack.push(c); if (c[3] >= 1) break; }
    let col = [255,255,255,1]; for (const c of stack.reverse()) col = over(c, col); return col; };
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v/12.92 : Math.pow((v+0.055)/1.055, 2.4); };
    return 0.2126*f(c[0]) + 0.7152*f(c[1]) + 0.0722*f(c[2]); };
  const out = [];
  for (const el of document.querySelectorAll('body *')) {
    if (el.closest('#qa') || el.closest('script,style')) continue;
    const own = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (!own) continue;
    const cs = getComputedStyle(el); const r = el.getBoundingClientRect();
    if (cs.visibility === 'hidden' || cs.display === 'none' || r.width === 0 || r.height === 0) continue;
    const bg = bgOf(el); const fg = over(parse(cs.color), bg);
    const L1 = lum(fg), L2 = lum(bg); const ratio = (Math.max(L1,L2)+0.05)/(Math.min(L1,L2)+0.05);
    out.push({text: el.textContent.trim().slice(0, 30), sel: el.tagName + (el.id ? '#'+el.id : '') +
      (el.className && typeof el.className === 'string' ? '.'+el.className.split(' ').join('.') : ''),
      ratio: Math.round(ratio*100)/100, fg: cs.color});
  }
  return out;
}"""

QA_STYLES_JS = """() => [...document.querySelectorAll('#qa, #qa *')].map(e => { const s = getComputedStyle(e);
  const r = e.getBoundingClientRect();
  return [e.tagName, s.display, s.fontFamily, s.fontSize, s.lineHeight, s.fontWeight, s.visibility,
          s.borderRadius, s.borderStyle, s.borderWidth, s.boxShadow, s.backgroundImage, s.color, s.backgroundColor,
          s.borderTopColor,
          e.tagName === 'BUTTON' ? s.backgroundColor + '/' + s.color : '',
          Math.round(r.width), Math.round(r.height)].join('|'); })"""


# Template content that consumes Anki's native variables, as real note types do (S3a review 1, F1).
VAR_TEMPLATE = (
    '<div id="amu-var-probe" style="color: var(--fg-faint); background: var(--canvas); border: 1px solid var(--border)">'
    '<span style="color: var(--state-new); background: var(--canvas-elevated)">n</span>'
    '<span style="color: var(--state-learn); background: var(--canvas-inset)">l</span>'
    '<span style="color: var(--state-review); border-radius: var(--border-radius)">r</span>'
    '<a style="color: var(--fg-link)">a</a><i style="color: var(--fg-subtle); background: var(--button-bg)">s</i>'
    '<b style="color: var(--fg); background: var(--canvas-glass)">f</b></div>'
)
NATIVE_VARS = (
    "--canvas",
    "--canvas-elevated",
    "--canvas-inset",
    "--canvas-glass",
    "--canvas-overlay",
    "--fg",
    "--fg-subtle",
    "--fg-faint",
    "--fg-link",
    "--border",
    "--border-subtle",
    "--border-strong",
    "--border-focus",
    "--button-bg",
    "--button-gradient-start",
    "--button-gradient-end",
    "--button-hover-border",
    "--border-radius",
    "--border-radius-medium",
    "--border-radius-large",
    "--state-new",
    "--state-learn",
    "--state-review",
)
CARD_PAGE_JS = """(vars) => { const out = {}; const qa = document.getElementById('qa');
  for (const [name, el] of [['root', document.documentElement], ['body', document.body], ['qa', qa]]) {
    const s = getComputedStyle(el); out[name] = vars.map(v => v + '=' + s.getPropertyValue(v).trim());
    out[name + ':colors'] = [s.color, s.backgroundColor]; }
  return out; }"""


def _kind(case: str) -> str:
    """Page kind from a fixture name: '<theme>-<kind>[-<notetype>]'."""
    kind = case.split("-", 1)[1]
    for suffix in ("-basicrev", "-basic", "-cloze", "-typein", "-io", "-heavy"):
        kind = kind.removesuffix(suffix)
    return kind


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    """One headless Chromium for the module."""
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def _load(browser: Browser, case: str, tmp_path: Path, with_css: bool, size: str = "1280", template: str = "") -> Page:
    kind = _kind(case)
    html = (PAGES / f"{case}.html").read_text()
    if template:
        html = re.sub(r'(<div id="qa"[^>]*>)', lambda m: m.group(1) + template, html, count=1)
    if with_css:
        links = "".join(f'<link rel="stylesheet" href="{(WEB / n).as_uri()}">' for n in FEATURE_CSS[kind])
        if FEATURE_JS.get(kind):
            links += PYCMD_STUB + "".join(f'<script src="{(WEB / n).as_uri()}"></script>' for n in FEATURE_JS[kind])
        html = html.replace("</head>", links + "</head>", 1)
    f = tmp_path / f"{case}-{'amu' if with_css else 'native'}{'-tpl' if template else ''}.html"
    f.write_text(html)
    width, height = SIZES[size]
    page = browser.new_page(viewport={"width": width, "height": height if "bottom" not in kind else 120})
    page.goto(f.as_uri())
    page.evaluate("() => document.fonts.ready")
    page.wait_for_timeout(100)
    return page


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("case", CASES)
def test_native_selectors_present(browser: Browser, case: str, size: str, tmp_path: Path) -> None:
    page = _load(browser, case, tmp_path, with_css=True, size=size)
    kind = _kind(case)
    missing = [s for s in EXPECTED.get(kind, []) if page.query_selector(s) is None]
    SHOTS.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(SHOTS / f"{case}-{size}.png"))
    page.close()
    assert missing == []


@pytest.mark.parametrize("case", [c for c in CASES if "reviewer" not in c])
def test_bundled_fonts_load(browser: Browser, case: str, tmp_path: Path) -> None:
    page = _load(browser, case, tmp_path, with_css=True)
    loaded = page.evaluate("() => [...document.fonts].filter(f => f.status === 'loaded').map(f => f.family)")
    body_font = page.evaluate("() => getComputedStyle(document.body).fontFamily")
    page.close()
    assert "AMU Space Grotesk" in body_font
    assert any("AMU" in f for f in loaded)


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("case", [c for c in CASES if "reviewer" not in c])
def test_chrome_text_contrast(browser: Browser, case: str, size: str, tmp_path: Path) -> None:
    page = _load(browser, case, tmp_path, with_css=True, size=size)
    rows = page.evaluate(CONTRAST_JS)
    page.close()
    low = [r for r in rows if r["ratio"] < 4.5]
    assert rows, "no text measured"
    assert low == [], low


@pytest.mark.parametrize("case", [c for c in CASES if c.endswith("bottom-answer")])
def test_answer_buttons_focus_ring_and_ease(browser: Browser, case: str, tmp_path: Path) -> None:
    page = _load(browser, case, tmp_path, with_css=True)
    eases = page.evaluate("() => [...document.querySelectorAll('button[data-ease]')].map(b => b.dataset.ease)")
    rings = []
    for ease in eases:
        page.focus(f"button[data-ease='{ease}']")
        rings.append(
            page.evaluate(
                "() => { const s = getComputedStyle(document.activeElement);"
                " return [document.activeElement.dataset.ease, s.outlineStyle, parseFloat(s.outlineWidth)]; }"
            )
        )
    page.close()
    assert eases == ["1", "2", "3", "4"]
    assert all(r[1] != "none" and r[2] >= 2 for r in rings), rings
    assert [r[0] for r in rings] == eases


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("case", [c for c in CASES if "reviewer" in c])
def test_card_content_untouched(browser: Browser, case: str, size: str, tmp_path: Path) -> None:
    native = _load(browser, case, tmp_path, with_css=False, size=size)
    a = native.evaluate(QA_STYLES_JS)
    native.close()
    styled = _load(browser, case, tmp_path, with_css=True, size=size)
    b = styled.evaluate(QA_STYLES_JS)
    styled.close()
    assert len(a) >= 1
    assert a == b


def test_six_note_types_captured_per_theme_and_side() -> None:
    """Every note type of fixture F has its own native question and answer page in both themes."""
    for theme in ("light", "dark"):
        for side in ("question", "answer"):
            for slug in ("basic", "basicrev", "typein", "cloze", "io", "heavy"):
                assert (PAGES / f"{theme}-reviewer-{side}-{slug}.html").is_file(), (theme, side, slug)


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("case", [c for c in CASES if "reviewer" in c])
def test_card_page_native_variables_untouched(browser: Browser, case: str, size: str, tmp_path: Path) -> None:
    """F1: with our CSS, the card page keeps every native variable, and template content consuming them
    renders with the same colours, backgrounds, borders and radii as on the native page."""
    seen = []
    for with_css in (False, True):
        page = _load(browser, case, tmp_path, with_css=with_css, size=size, template=VAR_TEMPLATE)
        assert page.query_selector("#qa #amu-var-probe") is not None
        seen.append((page.evaluate(CARD_PAGE_JS, list(NATIVE_VARS)), page.evaluate(QA_STYLES_JS)))
        page.close()
    (native_vars, native_qa), (amu_vars, amu_qa) = seen
    assert any(v.split("=", 1)[1] for v in native_vars["root"]), "fixture exposes no native variable"
    assert amu_vars == native_vars
    assert amu_qa == native_qa
