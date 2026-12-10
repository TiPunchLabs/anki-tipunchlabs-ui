"""Live check of the DOM probe (F4): no report when anchors exist, fallback when one is missing.

Add-on mode plus the test-only driver add-on. Phase 1 tours every screen and reads the probe result
each page records (window.amuProbeResult). Phase 2 adds a selector the bottom bar cannot have to the
reviewer feature's probe (harness side, no production switch), reopens the reviewer and checks that
the probe report disabled the feature. The page already shown keeps its styles (refresh_screens does
not rebuild the reviewer web view mid-review); the next reviewer render must be native.
Usage: uv run python -m harness.probe_check <run> [version]
"""

from __future__ import annotations

import json
import sys
import time
from typing import Any

from harness.paths import ADDON_SRC, FIXTURES
from harness.reviewer_driver import open_deck_and_study, wait_answer
from harness.scenario6 import V5_JS
from harness.session import Session

RESULT_JS = "(() => window.amuProbeResult === undefined ? null : window.amuProbeResult)()"
FORCED = "#amu-forced-missing-anchor"


def _probe_results(s: Session, roles: list[str]) -> dict[str, Any]:
    """Wait for each page's probe to settle (bounded) and return its recorded result."""
    out: dict[str, Any] = {}
    for role in roles:
        end = time.time() + 15
        res = s.eval(role, RESULT_JS)
        while res is None and time.time() < end:
            time.sleep(0.3)
            res = s.eval(role, RESULT_JS)
        out[role] = res
    return out


def _back_to_decks(s: Session) -> None:
    s.pointer_home()
    s.x.key("d")
    s.wait_for(lambda: "deckbrowser" in s.roles(), 20, "deck browser")
    time.sleep(1.0)


def run(run_name: str, version: str = "26.09.5") -> dict[str, Any]:
    """Both probe paths in one disposable instance; writes probe-check-report.json."""
    rep: dict[str, Any] = {"run": run_name, "version": version}
    with Session(
        run_name,
        FIXTURES / "F" / "collection.anki2",
        addons={"anki_tipunchlabs_ui": ADDON_SRC},
        driver=True,
        version=version,
    ) as s:
        s.start()
        rep["state_start"] = s.drive("controller_state")["result"]
        rep["success_decks"] = _probe_results(s, ["toolbar", "deckbrowser"])
        s.shot("p1-decks")
        open_deck_and_study(s, "Python")
        s.pointer_home()
        s.x.key("Return")
        wait_answer(s)
        rep["success_review"] = _probe_results(s, ["reviewer", "bottom"])
        rep["v5_before"] = {r: s.eval(r, V5_JS) for r in ("reviewer", "bottom")}
        s.shot("p1-answer")
        rep["state_after_success"] = s.drive("controller_state")["result"]
        _back_to_decks(s)
        rep["forced"] = s.drive("add_probe_selector", feature="reviewer", context="ReviewerBottomBar", selector=FORCED)[
            "result"
        ]
        open_deck_and_study(s, "Python")
        s.wait_for(lambda: "reviewer" in s.drive("controller_state")["result"]["probe_failed"], 20, "probe report")
        time.sleep(2.0)
        rep["state_after_forced"] = s.drive("controller_state")["result"]
        rep["v5_same_page"] = {r: s.eval(r, V5_JS) for r in ("reviewer", "bottom")}
        s.shot("p2-question-same-page")
        _back_to_decks(s)
        open_deck_and_study(s, "Python")
        s.pointer_home()
        s.x.key("Return")
        wait_answer(s)
        time.sleep(0.8)
        rep["v5_after"] = {r: s.eval(r, V5_JS) for r in ("reviewer", "bottom")}
        s.shot("p2-answer-after-fallback")
        _back_to_decks(s)
        rep["exit"] = s.quit()
    log = (s.out / "anki.log").read_text(errors="replace")
    rep["probe_failed_lines"] = [ln for ln in log.splitlines() if "probe failed" in ln]
    rep["pass_success_path"] = (
        rep["state_after_success"]["probe_failed"] == []
        and all((v or {}).get("sent", 0) == 0 for k, v in {**rep["success_decks"], **rep["success_review"]}.items())
        and len(rep["v5_before"]["reviewer"]["links"]) > 0
    )
    rep["pass_fallback_path"] = (
        rep["state_after_forced"]["probe_failed"] == ["reviewer"]
        and "reviewer" not in rep["state_after_forced"]["active"]
        and len(rep["probe_failed_lines"]) == 1
        and FORCED in rep["probe_failed_lines"][0]
        and all(not v["links"] and not v["probeGlobal"] for v in rep["v5_after"].values())
    )
    (s.out / "probe-check-report.json").write_text(json.dumps(rep, indent=2))
    return rep


if __name__ == "__main__":
    r = run(sys.argv[1], *(sys.argv[2:3]))
    print(json.dumps({k: r[k] for k in ("pass_success_path", "pass_fallback_path", "probe_failed_lines", "exit")}))
