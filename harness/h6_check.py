"""H-S2-6: add-on figures against native figures in the same live page, then headless against the adapters.

Live: the add-on today block (data-*) vs the native #studiedToday text and the sum of the native
top-level row counts. Headless: adapters.deck_counts / studied_today vs the scheduler and the backend
message on a copy of F. Usage: uv run python -m harness.h6_check <run>
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile

from anki.collection import Collection

from harness.paths import ADDON_SRC, FIXTURES, SCRATCH
from harness.scenario1 import DECK_ROWS_JS
from harness.session import Session

sys.path.insert(0, str(ADDON_SRC.parent))
from addon.data import adapters  # noqa: E402

TODAY_JS = """(() => { const t = document.getElementById('amu-today');
  return {amu: t ? {...t.dataset} : null,
          native: (document.getElementById('studiedToday') || {}).innerText || null}; })()"""


def live(run: str) -> dict:
    """Read both the add-on block and the native figures from one rendered deck list."""
    with Session(run, FIXTURES / "F" / "collection.anki2", addons={"anki_tipunchlabs_ui": ADDON_SRC}) as s:
        s.start()
        rows = s.eval("deckbrowser", DECK_ROWS_JS)
        today = s.eval("deckbrowser", TODAY_JS)
        s.quit()
    plain = re.sub(r"[\u2068\u2069]", "", today["native"] or "")  # Fluent bidi isolation marks
    m = re.search(r"Studied (\d+) cards? in ([\d.]+) (minutes|seconds|hours)", plain)
    amu = today["amu"]
    sums = [sum(r["counts"][i] for r in rows) for i in range(3)]
    return {
        "rows": rows,
        "today": today,
        "checks": {
            "cards_equal": m is not None and int(m.group(1)) == int(amu["cards"]),
            "minutes_equal_2dp": m is not None
            and m.group(3) == "minutes"
            and f"{float(amu['seconds']) / 60:.2f}" == m.group(2),
            "due_now_equal_top_level_sums": [int(amu["new"]), int(amu["learn"]), int(amu["review"])] == sums,
            "top_level_sums": sums,
        },
    }


def headless() -> dict:
    """Every deck: adapter counts vs col.sched.counts() after selecting the deck; studied-today vs backend."""
    (SCRATCH / "snap-tmp").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=SCRATCH / "snap-tmp") as tmp:
        shutil.copy2(FIXTURES / "F" / "collection.anki2", tmp)
        col = Collection(f"{tmp}/collection.anki2")
        try:
            out = []
            for dc in adapters.deck_counts(col):
                col.decks.select(dc.deck_id)
                native = list(col.sched.counts())
                out.append(
                    {
                        "deck": dc.name,
                        "adapter": [dc.new, dc.learning, dc.review],
                        "native": native,
                        "equal": [dc.new, dc.learning, dc.review] == native,
                    }
                )
            st = adapters.studied_today(col)
            msg = col._backend.studied_today_message(cards=st.cards, seconds=st.seconds)
            native_msg = col.studied_today()
        finally:
            col.close(downgrade=False)
    return {
        "decks": out,
        "all_equal": all(d["equal"] for d in out),
        "studied_today": {
            "adapter": [st.cards, st.seconds],
            "message_from_adapter": msg,
            "native_message": native_msg,
            "equal": msg == native_msg,
        },
    }


if __name__ == "__main__":
    res = {"live": live(sys.argv[1]), "headless": headless()}
    from harness.paths import RUNS_EVIDENCE

    (RUNS_EVIDENCE / sys.argv[1] / "h6-report.json").write_text(json.dumps(res, indent=2, ensure_ascii=False))
    print(json.dumps(res["live"]["checks"]), res["live"]["today"])
    print(
        "headless all_equal", res["headless"]["all_equal"], len(res["headless"]["decks"]), res["headless"]["studied_today"]
    )
