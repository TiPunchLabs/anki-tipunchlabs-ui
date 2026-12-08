"""S3d large-collection timing (S3c review-1 carry): the dashboard's background indicators and the main-thread
part of the deck-screen render, measured on a synthetic collection of realistic size.

The collection is built in scratch only (never a profile): 30,000 cards in 60 decks (12 top-level decks with
4 sub-decks each) and 300,000 revlog rows over two years, of which a realistic share falls in the last 7 days.
Timings are taken cold (just opened) and warm (repeated), with the add-on's own functions, no Anki window.
Usage: uv run python -m harness.bench_large <out-dir> [--cards N] [--revlog N]
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import time
from pathlib import Path
from typing import Any

from anki.collection import Collection

from addon import dashboard
from addon.data import adapters, indicators

SEED = 20261208
TOPS = 12
SUBS = 4
WANT = {"activity", "retention", "estimate", "mature", "heatmap"}  # S4b: the heatmap joins the same background op


def build(path: Path, cards: int, revlog: int, seed: int = SEED, span_days: int = 730) -> dict[str, Any]:
    """Fresh synthetic collection: Basic notes spread over the decks, card states and a revlog history set by
    SQL in this scratch file only."""
    rng = random.Random(seed)
    col = Collection(str(path))
    try:
        dids = []
        for t in range(TOPS):
            dids.append(col.decks.id(f"Top{t:02d}"))
            dids += [col.decks.id(f"Top{t:02d}::Sub{s}") for s in range(SUBS)]
        basic = col.models.by_name("Basic")
        t0 = time.perf_counter()
        for i in range(cards):
            note = col.new_note(basic)
            note["Front"], note["Back"] = f"q{i}", f"a{i}"
            col.add_note(note, dids[i % len(dids)])
        add_s = time.perf_counter() - t0
        today = col.sched.today
        rows = []
        for (cid,) in col.db.all("select id from cards"):
            r = rng.random()
            if r < 0.15:
                continue  # stays new
            ivl = int(rng.choice((1, 3, 7, 15, 25, 60, 120, 300)))
            due = today + rng.randint(-5, ivl)
            rows.append((ivl, due, cid))
        col.db.executemany("update cards set type = 2, queue = 2, ivl = ?, due = ? where id = ?", rows)
        cids = [c for (c,) in col.db.all("select id from cards")]
        cutoff_ms = col.sched.day_cutoff * 1000
        span_ms = (span_days - 7) * 86_400_000
        recent = revlog // 50  # about 2 % in the last 7 days (~860 answers a day)
        ids: set[int] = set()
        while len(ids) < revlog - recent:
            ids.add(cutoff_ms - 7 * 86_400_000 - rng.randrange(span_ms))
        while len(ids) < revlog:
            ids.add(cutoff_ms - rng.randrange(7 * 86_400_000))
        rl = []
        for rid in sorted(ids):
            ease = rng.choices((1, 2, 3, 4), (12, 8, 70, 10))[0]
            kind = rng.choices((0, 1, 2, 4), (20, 70, 8, 2))[0]
            last = -600 if kind == 0 else rng.choice((1, 3, 7, 15, 30))
            rl.append(
                (rid, rng.choice(cids), -1, ease, rng.choice((1, 3, 7, 15, 30)), last, 2500, rng.randint(2000, 25000), kind)
            )
        col.db.executemany("insert into revlog values (?,?,?,?,?,?,?,?,?)", rl)
        stats = {
            "cards": col.db.scalar("select count() from cards"),
            "revlog": col.db.scalar("select count() from revlog"),
            "revlog_7d": col.db.scalar("select count() from revlog where id >= ?", cutoff_ms - 7 * 86_400_000),
            "revlog_371d": col.db.scalar("select count() from revlog where id >= ?", cutoff_ms - 371 * 86_400_000),
            "span_days": span_days,
            "decks": len(dids),
            "top_decks": TOPS,
            "add_notes_s": round(add_s, 1),
        }
    finally:
        col.close()
    return stats


def _ms(fn: Any) -> tuple[float, Any]:
    t0 = time.perf_counter()
    val = fn()
    return round((time.perf_counter() - t0) * 1000, 2), val


def measure(path: Path, warm_runs: int = 5) -> dict[str, Any]:
    """Cold (first after open) then warm (median of repeats) timings of the render hook's main-thread work and of
    the four background indicators, as main.py calls them."""
    col = Collection(str(path))
    try:

        def main_thread() -> int:
            tree = col.sched.deck_due_tree()
            adapters.studied_today(col)
            return sum(n.new_count + n.learn_count + n.review_count for n in tree.children)

        def extras() -> indicators.Extras:
            """What main.py's background op does: the indicators, then the heatmap's HTML."""
            tree = col.sched.deck_due_tree()
            tops = [(int(n.deck_id), n.name) for n in tree.children]
            ex = indicators.compute(col, WANT, 100, tops)
            ex.timings_ms["heatmap_html"] = _ms(lambda: dashboard.heatmap(ex.heatmap))[0]
            return ex

        cold_main, _ = _ms(main_thread)
        cold_extras_total, ex = _ms(extras)
        cold_per = dict(ex.timings_ms)
        warm_main = [_ms(main_thread)[0] for _ in range(warm_runs)]
        warm = [extras() for _ in range(warm_runs)]
        warm_per = {k: statistics.median(w.timings_ms[k] for w in warm) for k in warm[0].timings_ms}
        return {
            "cold": {
                "main_thread_ms": cold_main,
                "extras_ms": cold_per,
                "extras_sum_ms": round(sum(cold_per.values()), 2),
                "extras_incl_tree_ms": cold_extras_total,
            },
            "warm_median": {
                "main_thread_ms": statistics.median(warm_main),
                "extras_ms": warm_per,
                "extras_sum_ms": round(sum(warm_per.values()), 2),
            },
            "values": {
                "activity": ex.activity,
                "retention": [ex.retention.passed, ex.retention.failed] if ex.retention else None,
                "secs_per_card": ex.secs_per_card,
                "mature_decks": len(ex.mature or []),
                "heatmap_days": len(ex.heatmap.counts) if ex.heatmap else None,
                "heatmap_total": sum(ex.heatmap.counts) if ex.heatmap else None,
            },
        }
    finally:
        col.close()


def main(argv: list[str] | None = None) -> int:
    """Build the collection once in <out-dir>, then measure; write bench.json."""
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--cards", type=int, default=30_000)
    ap.add_argument("--revlog", type=int, default=300_000)
    ap.add_argument("--span-days", type=int, default=730, help="revlog history length (365: every row in the heatmap)")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=False)
    path = args.out / "collection.anki2"
    built = build(path, args.cards, args.revlog, span_days=args.span_days)
    result = {"collection": built, **measure(path), "budget_ms": {"main_thread": 50, "extras": 300}}
    (args.out / "bench.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
