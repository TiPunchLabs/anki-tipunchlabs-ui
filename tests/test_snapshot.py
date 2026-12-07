"""Normalizer: identical copies compare equal; real mutations are detected; volatile keys ignored."""

from __future__ import annotations

import shutil
from pathlib import Path

from anki.collection import Collection

from harness import snapshot


def _copy(fixture_dir: Path, dest: Path) -> Path:
    dest.mkdir()
    shutil.copy2(fixture_dir / "collection.anki2", dest / "collection.anki2")
    return dest


def test_identical_copies_are_equal(fixture_dir: Path, tmp_path: Path) -> None:
    a = snapshot.take(_copy(fixture_dir, tmp_path / "a"), tmp_path / "a.json")
    b = snapshot.take(_copy(fixture_dir, tmp_path / "b"), tmp_path / "b.json")
    assert snapshot.compare(a, b) == []
    assert a["logical_sha256"] == b["logical_sha256"]


def test_volatile_navigation_keys_are_ignored(fixture_dir: Path, tmp_path: Path) -> None:
    a = snapshot.take(_copy(fixture_dir, tmp_path / "a"), tmp_path / "a.json")
    d = _copy(fixture_dir, tmp_path / "b")
    col = Collection(str(d / "collection.anki2"))
    col.decks.select(col.decks.id_for_name("Python"))
    col.close()
    b = snapshot.take(d, tmp_path / "b.json")
    assert snapshot.compare(a, b) == []


def test_answer_mark_flag_are_detected(fixture_dir: Path, tmp_path: Path) -> None:
    a = snapshot.take(_copy(fixture_dir, tmp_path / "a"), tmp_path / "a.json")
    d = _copy(fixture_dir, tmp_path / "b")
    col = Collection(str(d / "collection.anki2"))
    col.decks.select(col.decks.id_for_name("Python"))
    card = col.sched.getCard()
    col.sched.answerCard(card, 3)
    col.set_user_flag_for_cards(1, [card.id])
    col.tags.bulk_add([card.nid], "marked")
    col.close()
    b = snapshot.take(d, tmp_path / "b.json")
    diffs = snapshot.compare(a, b)
    assert diffs
    effect = snapshot.net_effect(a, b)
    assert effect["revlog_rows_delta"] == 1
    assert effect["flag_changes"] == {card.id: 1}
    assert list(effect["tag_changes"]) == [card.nid]
