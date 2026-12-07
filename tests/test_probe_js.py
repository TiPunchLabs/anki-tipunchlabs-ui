"""DOM probe tests (no Anki): probe.js on captured native pages with a late pycmd bridge (F4).

Anki defines pycmd after DOMContentLoaded (QWebChannel callback), so the stub bridge appears 500 ms
after load. The probe must send nothing when every anchor exists and exactly one report per feature
when one is missing. The selector table of addon/features is read with ast (aqt is not installed
here) and every selector is checked against the native pages of its context.
"""

from __future__ import annotations

import ast
import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Browser, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "tests" / "fixtures" / "pages"
PROBE = ROOT / "addon" / "web" / "probe.js"
FEATURES = ROOT / "addon" / "features" / "__init__.py"
CONTEXT_PAGES = {
    "TopToolbar": ["toolbar"],
    "DeckBrowser": ["deckbrowser"],
    "Overview": ["overview"],
    "Reviewer": ["reviewer-question", "reviewer-answer"],
    "ReviewerBottomBar": ["bottom-question"],
}
LATE_BRIDGE = """window.amuCalls = [];
setTimeout(() => { window.pycmd = m => { window.amuCalls.push(m); }; }, 500);"""


def _probe_table() -> dict[str, dict[str, list[str]]]:
    """{feature: {context: [selectors]}} from the Feature(...) calls in addon/features."""
    table: dict[str, dict[str, list[str]]] = {}
    for node in ast.walk(ast.parse(FEATURES.read_text())):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "Feature":
            kw = {k.arg: k.value for k in node.keywords}
            name = ast.literal_eval(kw["name"])
            table[name] = ast.literal_eval(kw["probes"]) if "probes" in kw else {}
    return table


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    """One headless Chromium for the module."""
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def _run_probe(browser: Browser, page_name: str, expected: dict[str, list[str]], tmp_path: Path) -> dict:
    html = (PAGES / f"{page_name}.html").read_text()
    inject = (
        f"<script>{LATE_BRIDGE}</script><script>window.amuProbe = {json.dumps(expected)};</script>"
        f'<script src="{PROBE.as_uri()}"></script>'
    )
    html = html.replace("</body>", inject + "</body>", 1)
    f = tmp_path / f"{page_name}-probe.html"
    f.write_text(html)
    page = browser.new_page()
    page.goto(f.as_uri())
    page.wait_for_function("() => window.amuProbeResult !== undefined", timeout=15000)
    page.wait_for_timeout(300)
    out = page.evaluate("() => ({result: window.amuProbeResult, calls: window.amuCalls})")
    page.close()
    return out


def _cases() -> list[tuple[str, str, str]]:
    cases = []
    for feature, contexts in _probe_table().items():
        for context, _sels in contexts.items():
            for kind in CONTEXT_PAGES[context]:
                for theme in ("light", "dark"):
                    base = f"{theme}-{kind}"
                    for p in sorted(PAGES.glob(f"{base}*.html")):
                        if p.stem == base or (p.stem.startswith(base + "-") and not p.stem.endswith("-bottom")):
                            cases.append((feature, context, p.stem))
    return cases


def test_probe_table_parsed() -> None:
    table = _probe_table()
    assert set(table) == {"theme", "deck_screen", "reviewer"}
    assert ".header" in table["theme"]["TopToolbar"]


@pytest.mark.parametrize(("feature", "context", "page"), _cases())
def test_probe_success_path_sends_nothing(browser: Browser, feature: str, context: str, page: str, tmp_path: Path) -> None:
    sels = _probe_table()[feature][context]
    out = _run_probe(browser, page, {feature: sels}, tmp_path)
    assert out["calls"] == []
    assert out["result"] == {"sent": 0, "tries": 0}


@pytest.mark.parametrize("page", ["light-toolbar", "dark-bottom-question", "light-reviewer-question-basic"])
def test_probe_fallback_reports_after_late_bridge(browser: Browser, page: str, tmp_path: Path) -> None:
    out = _run_probe(browser, page, {"reviewer": ["#qa-or-outer-missing", "body"], "theme": ["body"]}, tmp_path)
    assert len(out["calls"]) == 1
    assert out["calls"][0].startswith("amu:probe:")
    report = json.loads(out["calls"][0][len("amu:probe:") :])
    assert report == {"feature": "reviewer", "missing": ["#qa-or-outer-missing"]}
    assert out["result"]["sent"] == 1
    assert out["result"]["tries"] >= 1
