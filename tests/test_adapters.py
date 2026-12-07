"""H-S2-6 headless part: adapters equal the native figures on every fixture deck (exact match)."""

from __future__ import annotations

import shutil
from pathlib import Path

from anki.collection import Collection

from addon.data import adapters


def _open_copy(fixture_dir: Path, tmp_path: Path) -> Collection:
    shutil.copy2(fixture_dir / "collection.anki2", tmp_path / "collection.anki2")
    return Collection(str(tmp_path / "collection.anki2"))


def test_deck_counts_match_native_overview_counts(fixture_dir: Path, tmp_path: Path) -> None:
    col = _open_copy(fixture_dir, tmp_path)
    try:
        rows = adapters.deck_counts(col)
        assert len(rows) >= 10
        for row in rows:
            col.decks.select(row.deck_id)
            native = col.sched.counts()
            assert (row.new, row.learning, row.review) == tuple(native), row.name
    finally:
        col.close()


def test_due_totals_equal_sum_of_top_level_decks(fixture_dir: Path, tmp_path: Path) -> None:
    col = _open_copy(fixture_dir, tmp_path)
    try:
        tops = [r for r in adapters.deck_counts(col) if "::" not in r.name]
        assert adapters.due_totals(col) == (
            sum(r.new for r in tops),
            sum(r.learning for r in tops),
            sum(r.review for r in tops),
        )
    finally:
        col.close()


def test_studied_today_matches_native_message(fixture_dir: Path, tmp_path: Path) -> None:
    col = _open_copy(fixture_dir, tmp_path)
    try:
        today = adapters.studied_today(col)
        assert today.cards > 0
        expected = col._backend.studied_today_message(cards=today.cards, seconds=today.seconds)
        assert col.studied_today() == expected
    finally:
        col.close()


def test_studied_today_follows_a_native_answer(fixture_dir: Path, tmp_path: Path) -> None:
    col = _open_copy(fixture_dir, tmp_path)
    try:
        before = adapters.studied_today(col)
        col.decks.select(col.decks.id_for_name("Python"))
        card = col.sched.getCard()
        assert card is not None
        col.sched.answerCard(card, 3)
        after = adapters.studied_today(col)
        assert after.cards == before.cards + 1
        assert col.studied_today() == col._backend.studied_today_message(
            cards=after.cards, seconds=after.seconds
        )
    finally:
        col.close()
