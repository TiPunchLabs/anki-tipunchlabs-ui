"""Read-only 7-day indicators (D-S3-SCOPE-PULL): activity, true retention, session estimate, mature share.

Anki-free: every function takes a Collection and only runs SELECTs or public read APIs. The windows and
filters mirror Anki's own Statistics screen (rslib stats/graphs @26.09.5): the 7 days are today and the six
days before, cut at the scheduler's day rollover; tests check each figure against `graphs()` and `find_cards`.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

DAYS = 7
DAY_MS = 86_400_000
MATURE_IVL = 21
HEATMAP_WEEKS = 52  # full weeks before the current one: a year of columns, Monday first
# rslib RevlogReviewKind: Learning 0, Review 1, Relearning 2, Filtered 3, Manual 4, Rescheduled 5. The Reviews
# graph and studied_today count every entry but Manual and Rescheduled, ease-0 ones included (an ease filter
# here made the strip lower than the graph when such entries exist; found by the S4b year-long oracle).
_REVIEW_SQL = "type not in (4, 5)"


@dataclass(frozen=True)
class Retention:
    """Passed and failed review-kind answers over the window (Anki's true retention)."""

    passed: int
    failed: int

    @property
    def ratio(self) -> float | None:
        total = self.passed + self.failed
        return self.passed / total if total else None


@dataclass(frozen=True)
class Mature:
    """Cards with an interval of at least 21 days among all cards of a deck and its sub-decks."""

    deck_id: int
    name: str
    mature: int
    cards: int

    @property
    def pct(self) -> int | None:
        return round(100 * self.mature / self.cards) if self.cards else None


@dataclass
class Extras:
    """The pulled indicators that were asked for; `None` when switched off or not computable."""

    activity: list[int] | None = None
    retention: Retention | None = None
    secs_per_card: float | None = None
    estimate_min: int | None = None
    mature: list[Mature] | None = None
    heatmap: Heatmap | None = None
    timings_ms: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class Heatmap:
    """Answers per scheduler day, oldest first, today last; `first` is the calendar date of the first day."""

    first: date
    counts: list[int]

    @property
    def days(self) -> list[date]:
        return [self.first + timedelta(days=i) for i in range(len(self.counts))]


def window_start_ms(col: Any, days: int = DAYS) -> int:
    """First revlog id (ms) of the window: `days` scheduler days ending with today."""
    return (col.sched.day_cutoff - 86_400 * days) * 1000


def activity(col: Any, days: int = DAYS) -> list[int]:
    """Answers per day, oldest first, today last (the Reviews graph count: manual and rescheduled entries
    are not answers)."""
    start = window_start_ms(col, days)
    counts = [0] * days
    for day, n in col.db.all(
        f"select (id - ?) / {DAY_MS}, count() from revlog where id >= ? and {_REVIEW_SQL} group by 1", start, start
    ):
        if 0 <= day < days:
            counts[int(day)] = int(n)
    return counts


def retention(col: Any, days: int = DAYS) -> Retention:
    """True retention as the Statistics screen counts it: answers to cards whose previous interval was in
    days (learning steps are stored as negative seconds); passed = Hard/Good/Easy, failed = Again."""
    row = col.db.first(
        "select coalesce(sum(ease > 1), 0), coalesce(sum(ease = 1), 0) from revlog"
        " where id >= ? and ease > 0 and lastIvl > 0",
        window_start_ms(col, days),
    )
    return Retention(int(row[0]), int(row[1]))


def secs_per_card(col: Any, days: int = DAYS) -> float | None:
    """Mean recorded answer time over the window (Anki stores times already capped by the deck limit)."""
    row = col.db.first(
        f"select count(), coalesce(sum(time), 0) from revlog where id >= ? and {_REVIEW_SQL}", window_start_ms(col, days)
    )
    return row[1] / 1000.0 / row[0] if row[0] else None


def estimate_minutes(due_cards: int, per_card: float | None) -> int | None:
    """Cards due now times the recent seconds per card: an estimate, not a prediction of every step."""
    if per_card is None:
        return None
    return round(due_cards * per_card / 60)


def mature_by_deck(col: Any, decks: list[tuple[int, str]]) -> list[Mature]:
    """Mature share of each given deck, sub-decks included, cards counted in their home deck (filtered
    decks lend cards, they do not own them), like a `deck:` search."""
    per_home: dict[int, tuple[int, int]] = {
        int(did): (int(n), int(m))
        for did, n, m in col.db.all(
            f"select case when odid != 0 then odid else did end, count(), sum(ivl >= {MATURE_IVL}) from cards group by 1"
        )
    }
    out: list[Mature] = []
    for did, name in decks:
        ids = col.decks.deck_and_child_ids(did)
        cards = sum(per_home.get(int(i), (0, 0))[0] for i in ids)
        mature = sum(per_home.get(int(i), (0, 0))[1] for i in ids)
        out.append(Mature(int(did), name, mature, cards))
    return out


def scheduler_today(day_cutoff: int, rollover_hour: int) -> date:
    """Calendar date of the current scheduler day. `day_cutoff` is the next rollover (local time); noon of the
    current day is `12 - rollover_hour` hours from its start, so a daylight-saving hour either side cannot change
    the date."""
    return (datetime.fromtimestamp(day_cutoff - 86_400) + timedelta(hours=12 - rollover_hour)).date()


def heatmap_days(today: date, weeks: int = HEATMAP_WEEKS) -> int:
    """Days shown: `weeks` full weeks plus the current week up to today (Monday first)."""
    return weeks * 7 + today.weekday() + 1


def heatmap(col: Any, weeks: int = HEATMAP_WEEKS) -> Heatmap:
    """A year of answers per day for the calendar heatmap: the same count, filter and day rollover as the
    7-day strip and Anki's Reviews graph. One grouped SELECT over the window's revlog id range (the primary
    key), so at most one row per day comes back."""
    rollover = int(col.get_preferences().scheduling.rollover)
    today = scheduler_today(col.sched.day_cutoff, rollover)
    days = heatmap_days(today, weeks)
    return Heatmap(today - timedelta(days=days - 1), activity(col, days))


def compute(
    col: Any,
    want: set[str],
    due_cards: int,
    top_decks: list[tuple[int, str]],
    clock: Callable[[], float] = time.perf_counter,
) -> Extras:
    """Compute the switched-on indicators, timing each one (runs in a background QueryOp)."""
    ex = Extras()

    def timed(key: str, fn: Callable[[], Any]) -> Any:
        t0 = clock()
        val = fn()
        ex.timings_ms[key] = round((clock() - t0) * 1000, 2)
        return val

    if "activity" in want:
        ex.activity = timed("activity", lambda: activity(col))
    if "retention" in want:
        ex.retention = timed("retention", lambda: retention(col))
    if "estimate" in want:
        ex.secs_per_card = timed("estimate", lambda: secs_per_card(col))
        ex.estimate_min = estimate_minutes(due_cards, ex.secs_per_card)
    if "mature" in want:
        ex.mature = timed("mature", lambda: mature_by_deck(col, top_decks))
    if "heatmap" in want:
        ex.heatmap = timed("heatmap", lambda: heatmap(col))
    return ex
