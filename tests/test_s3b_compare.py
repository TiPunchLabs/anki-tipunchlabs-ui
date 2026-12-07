"""S3b offline comparator: card pages may differ only by the add-on's own links and scripts."""

from __future__ import annotations

from typing import Any

from harness import s3b_compare


def _rep(bg: str, links: list[str], ok: bool = True) -> dict[str, Any]:
    page = {"bodyBg": bg, "qaHtml_sha256": "h", "amuLinks": links, "amuScripts": links}
    step = {"captured": True, "notetype": "Basic", "question": {"card_page": page}, "answer": {"card_page": page}}
    sc = {
        "shortcut": "e",
        "key": "e",
        "ok": ok,
        "before": {},
        "after": {},
        "new_windows": ["Edit Current"],
        "last_ease": None,
    }
    return {"light-walk": {"steps": [step]}, "dark-walk": {"steps": [step]}, "shortcuts": [sc]}


def test_addon_lists_are_ignored_and_everything_else_compared() -> None:
    n, a = _rep("rgb(1, 1, 1)", []), _rep("rgb(1, 1, 1)", ["ground.js"])
    assert s3b_compare.compare_cards(n, a) == {"pages": 4, "differences": {}}
    a2 = _rep("rgb(2, 2, 2)", [])
    assert s3b_compare.compare_cards(n, a2)["differences"]["light/Basic/question"] == ["bodyBg"]


def test_shortcuts_need_same_effect_and_ok() -> None:
    assert s3b_compare.compare_shortcuts(_rep("x", []), _rep("x", []))["all_ok"] is True
    assert s3b_compare.compare_shortcuts(_rep("x", []), _rep("x", [], ok=False))["all_ok"] is False
    assert s3b_compare.compare_shortcuts({}, {})["all_ok"] is False
