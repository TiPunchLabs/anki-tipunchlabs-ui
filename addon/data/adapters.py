"""Read-only data adapters over public collection APIs: per-deck due counts and studied today.

Only reads: `deck_due_tree()` (the same tree the native deck browser renders) and one SELECT on
`revlog` that mirrors rslib `storage/revlog/studied_today.sql` @26.09.5.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# rslib RevlogReviewKind: Manual = 4, Rescheduled = 5 (excluded by the native query).
_EXCLUDED_REVLOG_KINDS = (4, 5)


@dataclass(frozen=True)
class DeckCounts:
    """Due counts of one deck, limits applied, as shown in the native deck list."""

    deck_id: int
    name: str
    new: int
    learning: int
    review: int


@dataclass(frozen=True)
class StudiedToday:
    """Cards answered today and seconds spent, as counted by the native 'studied today' line."""

    cards: int
    seconds: float


def deck_counts(col: Any) -> list[DeckCounts]:
    """Flatten the deck due tree into per-deck counts (full names, depth-first order)."""
    out: list[DeckCounts] = []

    def walk(node: Any, prefix: str) -> None:
        for child in node.children:
            name = f"{prefix}::{child.name}" if prefix else child.name
            out.append(
                DeckCounts(child.deck_id, name, child.new_count, child.learn_count, child.review_count)
            )
            walk(child, name)

    walk(col.sched.deck_due_tree(), "")
    return out


def due_totals(col: Any) -> tuple[int, int, int]:
    """Sum of top-level decks (new, learning, review): what the whole collection has due today."""
    root = col.sched.deck_due_tree()
    return (
        sum(c.new_count for c in root.children),
        sum(c.learn_count for c in root.children),
        sum(c.review_count for c in root.children),
    )


def studied_today(col: Any) -> StudiedToday:
    """Count today's revlog entries exactly as the backend does for the native line."""
    start_ms = (col.sched.day_cutoff - 86_400) * 1000
    row = col.db.first(
        "select count(), coalesce(sum(time) / 1000.0, 0.0) from revlog where id > ? and type != ? and type != ?",
        start_ms,
        *_EXCLUDED_REVLOG_KINDS,
    )
    return StudiedToday(int(row[0]), float(row[1]))
