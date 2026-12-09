"""S4c opt-in card styling, offline: switches off by default, the code-block stylesheet's limits (inside #qa only,
specificity 0, no variable, no ground), its effect on captured card pages, the live toggle, and the tag chips
(data, escaping, toolbar fit)."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, sync_playwright

from addon import card_style, i18n
from addon import review_extras as rx

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "addon" / "web"
PAGES = ROOT / "tests" / "fixtures" / "pages"
CSS = (WEB / "card_code.css").read_text()
MAIN = (ROOT / "addon" / "main.py").read_text()
SIZES = {"1280": (1280, 800), "1920": (1920, 1080)}
CODE_PAGES = [f"{t}-reviewer-answer-cloze" for t in ("light", "dark")]
CARD_PAGES = sorted(p.stem for p in PAGES.glob("*-reviewer-*.html"))

STYLES_JS = """(sel) => [...document.querySelectorAll(sel)].map(e => { const s = getComputedStyle(e);
  return [e.tagName, s.color, s.backgroundColor, s.fontFamily, s.fontSize, s.textAlign, s.borderLeftWidth,
          s.paddingLeft, s.whiteSpace].join('|'); })"""
ROOT_JS = """() => { const r = getComputedStyle(document.documentElement), b = getComputedStyle(document.body);
  const vars = [...document.styleSheets].flatMap(s => { try { return [...s.cssRules]; } catch (e) { return []; } })
    .flatMap(r => r.style ? [...r.style].filter(p => p.startsWith('--')) : []);
  return {vars: [...new Set(vars)].sort().map(v => v + '=' + r.getPropertyValue(v).trim()),
          ground: [r.backgroundColor, b.backgroundColor, b.color, b.fontFamily, b.textAlign]}; }"""


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def _card(browser: Browser, case: str, tmp_path: Path, code: bool, size: str = "1280", extra: str = "") -> Page:
    html = (PAGES / f"{case}.html").read_text()
    if extra:
        html = re.sub(r'(<div id="qa"[^>]*>)', lambda m: m.group(1) + extra, html, count=1)
    if code:
        html = html.replace("</head>", card_style.link_html((WEB / "card_code.css").as_uri()) + "</head>", 1)
    f = tmp_path / f"{case}-{size}-{'code' if code else 'native'}{'-x' if extra else ''}.html"
    f.write_text(html)
    w, h = SIZES[size]
    page = browser.new_page(viewport={"width": w, "height": h})
    page.goto(f.as_uri())
    page.evaluate("() => document.fonts.ready")
    return page


# switches --------------------------------------------------------------------------------------
def test_both_switches_are_off_by_default_and_top_level() -> None:
    conf = json.loads((ROOT / "addon" / "config.json").read_text())
    assert conf["card_code_blocks"] is False and conf["review_tag_chips"] is False
    assert "card_code_blocks" not in conf["features"] and "review_tag_chips" not in conf["features"]
    assert card_style.wanted({}) is False and card_style.wanted({"card_code_blocks": True}) is True
    assert "tag_chips" not in rx.wanted({}) and "tag_chips" in rx.wanted({"review_tag_chips": True})
    assert rx.OPT_IN == {"tag_chips"} and "tag_chips" in rx.TOOLBAR_EXTRAS


def test_code_css_reaches_only_the_reviewer_card_page_while_its_switch_and_the_reviewer_are_on() -> None:
    hook = MAIN[MAIN.index("def on_set_content") : MAIN.index("def _state_js")]
    assert 'feature.name == "reviewer" and isinstance(context, Reviewer) and card_style.wanted(self.config())' in hook
    on = MAIN[MAIN.index("def _card_code_on") : MAIN.index("def _push_card_style")]
    assert 'self._is_active("reviewer") and card_style.wanted(self.config())' in on
    upd = MAIN[MAIN.index("def on_config_updated") : MAIN.index("def _card_code_on")]
    assert "self._push_card_style()" in upd
    # the code-block stylesheet is not a feature stylesheet: features never list it
    assert "card_code" not in (ROOT / "addon" / "features" / "__init__.py").read_text().replace("card_style", "")


# stylesheet limits -----------------------------------------------------------------------------
def test_code_css_has_no_variable_no_important_and_only_zero_specificity_rules_inside_qa() -> None:
    body = re.sub(r"/\*.*?\*/", "", CSS, flags=re.DOTALL)
    assert "!important" not in body and not re.search(r"(^|[;{\s])--[\w-]+\s*:", body) and "var(" not in body
    selectors = [s.strip() for s in re.findall(r"([^{}]+)\{", re.sub(r"@font-face\s*\{[^}]*\}", "", body))]
    assert selectors and all(re.fullmatch(r":where\(#qa [^{}]+\)", s) for s in selectors), selectors
    assert not re.search(r"\b(html|body|\.card|:root|\.nightMode|\.night_mode)\b", " ".join(selectors))


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("case", CARD_PAGES)
def test_code_css_changes_only_pre_and_code(browser: Browser, case: str, size: str, tmp_path: Path) -> None:
    """Variables, ground, body and every element of #qa other than pre/code/kbd/samp keep their native style."""
    seen = []
    for code in (False, True):
        page = _card(browser, case, tmp_path, code, size)
        other = page.evaluate(STYLES_JS, "#qa *:not(pre):not(code):not(kbd):not(samp)")
        seen.append((page.evaluate(ROOT_JS), other, page.evaluate("() => document.documentElement.scrollWidth")))
        page.close()
    assert seen[0] == seen[1]


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("case", CODE_PAGES)
def test_code_blocks_are_styled_readable_and_fit(browser: Browser, case: str, size: str, tmp_path: Path) -> None:
    native = _card(browser, case, tmp_path, code=False, size=size)
    before = native.evaluate(STYLES_JS, "#qa pre")
    native.close()
    page = _card(browser, case, tmp_path, code=True, size=size)
    after = page.evaluate(STYLES_JS, "#qa pre")
    box = page.evaluate("""() => { const p = document.querySelector('#qa pre'), r = p.getBoundingClientRect();
      return {left: r.left, right: r.right, vw: innerWidth, scroll: document.documentElement.scrollWidth,
              text: p.textContent, font: getComputedStyle(p).fontFamily}; }""")
    shot = ROOT / "test-results" / "s4c"
    shot.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(shot / f"{case}-{size}.png"))
    page.close()
    assert before and after and before != after
    _tag, _color, bg, font, _size, align, left, _pad, ws = after[0].split("|")
    assert "AMU JetBrains Mono" in font and align == "left" and left == "2px" and ws == "pre"
    assert bg not in ("rgba(0, 0, 0, 0)", "transparent")
    assert box["left"] >= 0 and box["right"] <= box["vw"] and box["scroll"] <= box["vw"]
    assert "return x *" in box["text"]  # content untouched


@pytest.mark.parametrize("case", CODE_PAGES)
def test_code_text_keeps_contrast_on_its_block(browser: Browser, case: str, tmp_path: Path) -> None:
    page = _card(browser, case, tmp_path, code=True)
    ratio = page.evaluate("""() => {
      const p = document.querySelector('#qa pre'); const s = getComputedStyle(p);
      const rgb = c => c.match(/[\\d.]+/g).map(Number);
      const ground = (el) => { while (el) { const b = rgb(getComputedStyle(el).backgroundColor);
        if ((b[3] ?? 1) > 0) return b; el = el.parentElement; } return [255,255,255,1]; };
      const under = ground(p.parentElement), [r,g,b,a] = rgb(s.backgroundColor);
      const mix = [r,g,b].map((v,i) => v * a + under[i] * (1 - a));
      const lum = c => { const l = c.map(v => { v /= 255; return v <= 0.03928 ? v/12.92 : ((v+0.055)/1.055) ** 2.4; });
        return 0.2126*l[0] + 0.7152*l[1] + 0.0722*l[2]; };
      const L1 = lum(rgb(s.color).slice(0,3)), L2 = lum(mix);
      return (Math.max(L1,L2) + 0.05) / (Math.min(L1,L2) + 0.05); }""")
    page.close()
    assert ratio >= 4.5, ratio


def test_note_type_pre_and_code_rules_win(browser: Browser, tmp_path: Path) -> None:
    own = "<style>pre { background: rgb(1, 2, 3); font-family: serif; } code { color: rgb(200, 0, 0); }</style>"
    page = _card(browser, CODE_PAGES[0], tmp_path, code=True, extra=own)
    style = page.evaluate("""() => { const p = getComputedStyle(document.querySelector('#qa pre'));
      const c = getComputedStyle(document.querySelector('#qa pre code'));
      return [p.backgroundColor, p.fontFamily, c.color, p.textAlign]; }""")
    page.close()
    assert style[:3] == ["rgb(1, 2, 3)", "serif", "rgb(200, 0, 0)"] and style[3] == "left"


def test_inline_code_gets_a_hairline_chip(browser: Browser, tmp_path: Path) -> None:
    page = _card(browser, "light-reviewer-question-basic", tmp_path, code=True, extra="<p>Run <code>ls -la</code></p>")
    s = page.evaluate(
        "() => { const c = getComputedStyle(document.querySelector('#qa p code'));"
        " return [c.fontFamily, c.borderTopWidth, c.backgroundColor]; }"
    )
    page.close()
    assert "AMU JetBrains Mono" in s[0] and s[1] == "1px" and s[2] != "rgba(0, 0, 0, 0)"


def test_toggle_adds_once_and_removes_live(browser: Browser, tmp_path: Path) -> None:
    page = _card(browser, CODE_PAGES[0], tmp_path, code=False)
    url = (WEB / "card_code.css").as_uri()
    font = "() => getComputedStyle(document.querySelector('#qa pre')).fontFamily"
    native = page.evaluate(font)
    page.evaluate(card_style.toggle_js(url))
    page.evaluate(card_style.toggle_js(url))
    page.wait_for_function("() => getComputedStyle(document.querySelector('#qa pre')).textAlign === 'left'")
    assert page.evaluate(f"() => document.querySelectorAll('#{card_style.LINK_ID}').length") == 1
    assert "AMU JetBrains Mono" in page.evaluate(font)
    page.evaluate(card_style.toggle_js(None))
    assert page.evaluate(f"() => document.querySelectorAll('#{card_style.LINK_ID}').length") == 0
    assert page.evaluate(font) == native
    page.close()


# tag chips -------------------------------------------------------------------------------------
def test_tag_chips_data() -> None:
    assert rx.tag_chips([], star=True) is None
    assert rx.tag_chips(["marked"], star=True) is None
    assert rx.tag_chips(["marked"], star=False) == {"chips": ["marked"], "more": 0, "all": "marked"}
    t = rx.tag_chips(["devops::k8s", "chap1", "Marked", "examen", "difficile"], star=True)
    assert t == {"chips": ["devops / k8s", "chap1", "examen"], "more": 1, "all": "devops / k8s, chap1, examen, difficile"}


def test_tag_chips_strings_and_docs_in_both_languages() -> None:
    assert i18n.t("tags_title", "en", tags="a, b") == "Note tags: a, b"
    assert i18n.t("tags_title", "fr", tags="a") == "Étiquettes de la note : a"
    for doc in ("config.md", "config.fr.md"):
        text = (ROOT / "addon" / doc).read_text()
        assert "`review_tag_chips`" in text and "`card_code_blocks`" in text


def test_tag_chips_never_write_and_are_read_from_the_note() -> None:
    ui = (ROOT / "addon" / "review_ui.py").read_text()
    body = ui[
        ui.index('if "tag_chips" in self.on:\n            chips') : ui.index(
            'if "mark_star" in self.on:\n            marked'
        )
    ]
    assert "rx.tag_chips(list(col.get_note(card.nid).tags)" in body
    for write in ("add_tags", "remove_tags", "update_note", ".flush(", "set_tags", "tags =", "tags.append"):
        assert write not in ui, write


FR_LINKS = {"Decks": "Cartes", "Add": "Ajouter", "Browse": "Parcourir", "Stats": "Statistiques", "Sync": "Synchronisation"}


def _toolbar(browser: Browser, tmp_path: Path, theme: str, size: str, state: dict | None, lang: str = "en") -> Page:
    html = (PAGES / f"{theme}-toolbar.html").read_text()
    if lang == "fr":  # Anki's French link labels, the longest row the toolbar must keep
        for en, fr in FR_LINKS.items():
            html = re.sub(rf'(id="{en.lower()}" href="#" onclick="[^"]*">){en}', rf"\g<1>{fr}", html)
    css = ["fonts.css", "tokens.css", "theme.css", "toolbar.css", "review_extras.css"]
    links = "".join(f'<link rel="stylesheet" href="{(WEB / n).as_uri()}">' for n in css)
    links += f'<script src="{(WEB / "review_extras.js").as_uri()}"></script>'
    html = html.replace("</head>", links + "</head>", 1)
    slots = lambda kind, names: "".join(f'<div class="tray-item">{rx.tray_html(kind, n)}</div>' for n in names)
    html = html.replace('<div class="left-tray"></div>', f'<div class="left-tray">{slots("left", ["deck", "tags"])}</div>')
    html = html.replace(
        '<div class="right-tray"></div>', f'<div class="right-tray">{slots("right", ["counts", "progress", "mark"])}</div>'
    )
    f = tmp_path / f"toolbar-{theme}-{size}-{lang}-{bool(state and state.get('tags'))}.html"
    f.write_text(html)
    w, _h = SIZES[size]
    page = browser.new_page(viewport={"width": w, "height": 120})
    page.goto(f.as_uri())
    page.evaluate("() => { document.documentElement.dataset.amuState = 'review'; window.pycmd = () => {}; }")
    page.evaluate(rx.update_js(state))
    page.evaluate("() => document.fonts.ready")
    return page


TOOLBAR_STATE = {
    "deck": "Informatique::Python::Avancé",
    "counts": [12, 3, 140],
    "progress": {"done": 12, "remaining": 155, "ratio": 0.07, "label": "12 / 167", "detail": "x"},
    "mark": {"on": True, "title": "Mark Note (*)"},
}
GEOM_JS = """() => { const tb = document.querySelector('.toolbar') || document.body;
  const links = [...document.querySelectorAll('.hitem')].map(a => a.getBoundingClientRect());
  const chips = [...document.querySelectorAll('.amu-rv-chip')].map(c => c.getBoundingClientRect());
  const header = document.querySelector('.header').getBoundingClientRect();
  const tray = document.querySelector('[data-amu-rv="tags"]');
  return {h: header.height, scroll: document.documentElement.scrollWidth, vw: innerWidth,
          tags: tray ? (r => [r.left, r.right])(tray.getBoundingClientRect()) : null,
          tray: (r => [r.left, r.right])(document.querySelector('.right-tray').getBoundingClientRect()),
          shown: [...document.querySelectorAll('.amu-rv-chip')]
            .filter(c => c.getBoundingClientRect().width > 0 && c.offsetTop < 18).length,
          linkText: [...document.querySelectorAll('.hitem')].map(a => [a.scrollWidth, a.clientWidth]),
          chips: chips.map(c => [c.left, c.right, c.top, c.bottom]),
          links: links.map(l => [l.left, l.right, l.top, l.bottom])}; }"""


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_tag_chips_keep_the_toolbar_height_and_overlap_nothing(
    browser: Browser, theme: str, size: str, lang: str, tmp_path: Path
) -> None:
    """The chips take only the room left: the native links keep their size and place, nothing is clipped."""
    long_tags = rx.tag_chips(["informatique::python::asynchrone_avancé", "examen-final-2026", "difficile", "x"], True)
    long_tags["title"] = "t"
    plain = _toolbar(browser, tmp_path, theme, size, TOOLBAR_STATE, lang)
    base = plain.evaluate(GEOM_JS)
    plain.close()
    page = _toolbar(browser, tmp_path, theme, size, {**TOOLBAR_STATE, "tags": long_tags}, lang)
    g = page.evaluate(GEOM_JS)
    shot = ROOT / "test-results" / "s4c"
    shot.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(shot / f"toolbar-chips-{theme}-{size}-{lang}.png"))
    texts = page.evaluate("() => [...document.querySelectorAll('.amu-rv-chip')].map(c => c.textContent)")
    page.close()
    assert texts == ["informatique / python / asynchrone_avancé", "examen-final-2026", "difficile", "+1"]
    assert g["h"] == base["h"] and g["scroll"] <= g["vw"]
    assert g["links"] == base["links"], "a native link moved or shrank"
    for geo in (base, g):
        assert all(sw <= cw for sw, cw in geo["linkText"]), "a native link label is clipped"
        assert geo["links"][-1][1] <= geo["tray"][0], "the last link runs under the right tray"
    assert g["tags"][1] <= g["links"][0][0]
    room = g["tags"][1] - g["tags"][0]
    assert (g["shown"] >= 1) if room >= 64 else (g["shown"] == 0), (room, g["shown"])
    if lang == "en":  # the English row leaves room: the chips show
        assert g["shown"] >= 1
    for cl, cr, ct, cb in g["chips"]:
        assert cb - ct <= 18
        for ll, lr, lt, lb in g["links"]:
            assert cr <= ll or cl >= lr or cb <= lt or ct >= lb, "chip overlaps a toolbar link"


def test_tag_text_is_never_html(browser: Browser, tmp_path: Path) -> None:
    evil = {"chips": ['<img src=x onerror="window.pwned=1">', "a&b"], "more": 0, "all": "x", "title": "<b>t</b>"}
    page = _toolbar(browser, tmp_path, "light", "1280", {**TOOLBAR_STATE, "tags": evil})
    out = page.evaluate("""() => ({imgs: document.querySelectorAll('.amu-rv-tags img, .amu-rv-tags b').length,
      text: [...document.querySelectorAll('.amu-rv-chip')].map(c => c.textContent), pwned: !!window.pwned,
      title: document.querySelector('.amu-rv-tags').title})""")
    page.evaluate(rx.update_js(None))
    gone = page.evaluate("() => document.querySelector('.amu-rv-tags').childElementCount")
    page.close()
    assert out == {"imgs": 0, "text": [evil["chips"][0], "a&b"], "pwned": False, "title": "<b>t</b>"}
    assert gone == 0


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("lang", ["en", "fr"])
def test_hidden_chips_take_no_room_from_the_deck(browser: Browser, lang: str, size: str, tmp_path: Path) -> None:
    """Live s4c2, French at 1280: no room for a chip, and the empty slot's spacing truncated the deck name. Chips
    show only with room for them; hidden, they leave the deck exactly as without them."""
    state = {**TOOLBAR_STATE, "deck": "Python::Pydantic"}
    deck_js = """() => { const d = document.querySelector('[data-amu-rv="deck"]'),
      t = document.querySelector('[data-amu-rv="tags"]');
      return {w: d.getBoundingClientRect().width, clipped: d.scrollWidth > d.clientWidth,
        slot: t ? t.getBoundingClientRect().width : 0,
        drawn: [...document.querySelectorAll('.amu-rv-chip')]
          .filter(c => c.getBoundingClientRect().width > 0 && c.offsetTop < 18).length}; }"""
    plain = _toolbar(browser, tmp_path, "light", size, state, lang)
    base = plain.evaluate(deck_js)
    plain.close()
    page = _toolbar(
        browser, tmp_path, "light", size, {**state, "tags": rx.tag_chips(["difficile"], True) | {"title": "t"}}, lang
    )
    on = page.evaluate(deck_js)
    page.close()
    assert on["w"] == base["w"] and on["clipped"] == base["clipped"]
    assert (on["drawn"] == 1) if on["slot"] >= 64 else (on["drawn"] == 0)
