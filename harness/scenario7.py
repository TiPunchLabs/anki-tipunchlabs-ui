"""Scenario 7 (informative): Modern Stats Dashboard (copied read-only from the owner's add-on folder,
without its meta.json user config) alone, then together with Anki TiPunchLabs UI.
Usage: uv run python -m harness.scenario7 <run-prefix>
"""

from __future__ import annotations

import json
import shutil
import sys
import time

from harness.paths import ADDON_SRC, FIXTURES, HOME, SCRATCH
from harness.reviewer_driver import click_deck
from harness.scenario1 import PAGE_PROBE_JS
from harness.session import Session

MSD_ID = "1063901297"


def copy_msd() -> object:
    """Copy the add-on folder once into scratch (read-only source, meta.json and caches excluded)."""
    dest = SCRATCH / "msd-copy" / MSD_ID
    if not dest.exists():
        shutil.copytree(
            HOME / ".local" / "share" / "Anki2" / "addons21" / MSD_ID,
            dest,
            ignore=shutil.ignore_patterns("meta.json", "__pycache__", "user_files"),
        )
    return dest


def run(prefix: str) -> dict:
    """Two launches: MSD alone, MSD + Anki TiPunchLabs UI."""
    msd = copy_msd()
    rep: dict = {}
    for label, addons in (("msd-only", {MSD_ID: msd}), ("msd-plus-amu", {MSD_ID: msd, "anki_tipunchlabs_ui": ADDON_SRC})):
        with Session(f"{prefix}-{label}", FIXTURES / "F" / "collection.anki2", addons=addons) as s:
            s.start()
            time.sleep(2.5)
            s.pointer_home()
            s.shot("1-decks")
            r = {"deckbrowser": s.eval("deckbrowser", PAGE_PROBE_JS)}
            r["deckbrowser_html_len"] = s.eval("deckbrowser", "document.body.innerHTML.length")
            r["studied_today_nodes"] = s.eval("deckbrowser", "document.querySelectorAll('#studiedToday, #amu-today').length")
            click_deck(s, "Python")
            time.sleep(2.0)
            s.shot("2-overview")
            r["roles_after_click"] = sorted(s.roles())
            r["exit"] = s.quit()
            log = (s.out / "anki.log").read_text(errors="replace")
            r["traceback_lines"] = [ln for ln in log.splitlines() if "Traceback" in ln or "Error" in ln][:20]
            r["amu_log"] = [ln for ln in log.splitlines() if "anki-tipunchlabs-ui" in ln]
            rep[label] = r
            (s.out / "scenario7-report.json").write_text(json.dumps(r, indent=2))
    return rep


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1]), indent=2)[:3000])
