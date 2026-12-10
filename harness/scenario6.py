"""Scenario 6 (reversibility): kill switches, disable + restart, re-enable, uninstall + restart.

Kill switches are saved the way the add-on ConfigEditor saves (writeConfig + config-updated action),
disable/delete through the AddonManager functions the Add-ons dialog calls (harness driver add-on).
Usage: uv run python -m harness.scenario6 <run>
"""

from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path
from typing import Any

from harness import base as basemod
from harness.paths import ADDON_SRC, FIXTURES, HOME
from harness.reviewer_driver import click_deck, wait_answer, wait_question
from harness.session import Session

PKG = "anki_tipunchlabs_ui"
V5_JS = """(() => ({
  links: [...document.querySelectorAll('link[href*="anki_tipunchlabs_ui"]')].map(l => l.getAttribute('href').split('/').pop()),
  scripts: [...document.querySelectorAll('script[src*="anki_tipunchlabs_ui"]')].length,
  elements: document.querySelectorAll('[class*=amu], [id^=amu]').length,
  probeGlobal: typeof window.amuProbe !== 'undefined',
  bodyFont: getComputedStyle(document.body).fontFamily,
}))()"""
ALL_ON = {"features": {"theme": True, "deck_screen": True, "reviewer": True}, "deck_screen_today_block": True}


def tour(s: Session, label: str) -> dict[str, Any]:
    """Visit deck list, overview, reviewer question+answer; record V5 probes and screenshots."""
    res: dict[str, Any] = {}
    s.pointer_home()
    time.sleep(1.2)
    res["toolbar"] = s.eval("toolbar", V5_JS)
    res["deckbrowser"] = s.eval("deckbrowser", V5_JS)
    res["deckbrowser-bottom"] = s.eval("bottom", V5_JS)
    s.shot(f"{label}-1-decks")
    click_deck(s, "Python")
    s.wait_for(lambda: "overview" in s.roles(), 20, "overview")
    time.sleep(1.0)
    res["overview"] = s.eval("overview", V5_JS)
    s.shot(f"{label}-2-overview")
    x, y = s.element_screen_xy("overview", "#study")
    s.x.click(x, y)
    wait_question(s)
    s.pointer_home()
    s.x.key("Return")
    wait_answer(s)
    time.sleep(0.6)
    res["reviewer"] = s.eval("reviewer", V5_JS)
    res["bottom-answer"] = s.eval("bottom", V5_JS)
    s.shot(f"{label}-3-answer")
    s.pointer_home()
    s.x.key("d")
    s.wait_for(lambda: "deckbrowser" in s.roles(), 20, "deck browser")
    time.sleep(0.8)
    s.log("v5", label=label, probes=res)
    return res


def _trash_entries() -> list[str]:
    info = HOME / ".local" / "share" / "Trash" / "info"
    return sorted(p.name for p in info.glob(f"{PKG}*.trashinfo")) if info.is_dir() else []


def run(run_name: str, version: str = "26.09.5") -> dict[str, Any]:
    """Scenario 6 end to end on one disposable base (several launches)."""
    rep: dict[str, Any] = {"states": {}}
    s = Session(run_name, FIXTURES / "F" / "collection.anki2", addons=None, driver=True, version=version)
    base: Path = s.base
    pre = basemod.listing(base)
    (s.out / "listing-0-before-install.txt").write_text("\n".join(pre) + "\n")
    shutil.copytree(ADDON_SRC, base / "addons21" / PKG, ignore=shutil.ignore_patterns("__pycache__", "meta.json"))
    (s.out / "listing-1-after-install.txt").write_text("\n".join(basemod.listing(base)) + "\n")
    rep["trash_before"] = _trash_entries()
    with s:
        s.start()
        rep["states"]["all-on"] = tour(s, "a-all-on")
        for feature in ("theme", "deck_screen", "reviewer"):
            conf = json.loads(json.dumps(ALL_ON))
            conf["features"][feature] = False
            s.drive("write_config", addon=PKG, conf=conf)
            time.sleep(2.0)
            rep["states"][f"{feature}-off"] = tour(s, f"b-{feature}-off")
        conf = json.loads(json.dumps(ALL_ON))
        conf["features"] = {k: False for k in conf["features"]}
        s.drive("write_config", addon=PKG, conf=conf)
        time.sleep(2.0)
        rep["states"]["all-off"] = tour(s, "c-all-off")
        s.drive("write_config", addon=PKG, conf=ALL_ON)
        time.sleep(2.0)
        rep["states"]["all-on-again"] = tour(s, "d-all-on-again")
        rep["disable"] = s.drive("toggle_enabled", addon=PKG, enable=False)
        rep["exit1"] = s.quit()
    with Session(f"{run_name}-r1-disabled", None, reuse_base=base, driver=True, version=version) as s1:
        s1.start()
        rep["states"]["disabled-after-restart"] = tour(s1, "e-disabled")
        rep["enable"] = s1.drive("toggle_enabled", addon=PKG, enable=True)
        rep["exit2"] = s1.quit()
    with Session(f"{run_name}-r2-enabled", None, reuse_base=base, driver=True, version=version) as s2:
        s2.start()
        rep["states"]["re-enabled-after-restart"] = tour(s2, "f-re-enabled")
        rep["delete"] = s2.drive("delete_addon", addon=PKG)
        rep["exit3"] = s2.quit()
    with Session(f"{run_name}-r3-uninstalled", None, reuse_base=base, driver=True, version=version) as s3:
        s3.start()
        rep["states"]["uninstalled-after-restart"] = tour(s3, "g-uninstalled")
        rep["exit4"] = s3.quit()
    post = basemod.listing(base)
    (s.out / "listing-2-after-uninstall.txt").write_text("\n".join(post) + "\n")
    rep["trash_after"] = _trash_entries()
    pre_names = {r.split(" ", 2)[2] for r in pre}
    post_names = {r.split(" ", 2)[2] for r in post}
    rep["listing_added"] = sorted(post_names - pre_names)
    rep["listing_removed"] = sorted(pre_names - post_names)
    rep["listing_size_changed"] = sorted(
        r.split(" ", 2)[2] for r in post if r not in pre and r.split(" ", 2)[2] in pre_names
    )
    (s.out / "scenario6-report.json").write_text(json.dumps(rep, indent=2))
    return rep


if __name__ == "__main__":
    r = run(sys.argv[1], *(sys.argv[2:3]))
    for state, pages in r["states"].items():
        print(state, {p: (v["links"], v["elements"]) for p, v in pages.items()})
    print("added", r["listing_added"])
    print("removed", r["listing_removed"])
    print("size_changed", r["listing_size_changed"])
    print("trash", r["trash_before"], "->", r["trash_after"])
