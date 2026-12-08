"""S3b offline comparator: card pages may differ only by the add-on's own links and scripts."""

from __future__ import annotations

from typing import Any

from harness import s3b_compare


def _rep(bg: str, links: list[str], ok: bool = True) -> dict[str, Any]:
    page = {"bodyBg": bg, "qaHtml_sha256": "h", "amuLinks": links, "amuScripts": links}
    probe = {"card_page": page, "bottom": {}, "toolbar": {}}
    sides = {"light": probe, "dark": probe}
    step = {"captured": True, "notetype": "Basic", "question": sides, "answer": sides}
    sc = {
        "shortcut": "e",
        "key": "e",
        "ok": ok,
        "before": {"card": {"due": 1}},
        "after": {},
        "new_windows": ["Edit Current"],
        "last_ease": None,
    }
    return {"walk": {"steps": [step]}, "shortcuts": [sc]}


def test_addon_lists_are_ignored_and_everything_else_compared() -> None:
    n, a = _rep("rgb(1, 1, 1)", []), _rep("rgb(1, 1, 1)", ["ground.js"])
    r = s3b_compare.compare_cards(n, a)
    assert (r["pages"], r["differences"], r["viewport_dependent"]) == (4, {}, {})
    a2 = _rep("rgb(2, 2, 2)", [])
    assert s3b_compare.compare_cards(n, a2)["differences"]["light/Basic/question"] == ["bodyBg"]


def test_shortcuts_need_same_effect_and_ok() -> None:
    assert s3b_compare.compare_shortcuts(_rep("x", []), _rep("x", []))["all_ok"] is True
    assert s3b_compare.compare_shortcuts(_rep("x", []), _rep("x", [], ok=False))["all_ok"] is False
    assert s3b_compare.compare_shortcuts({}, {})["all_ok"] is False
    later = _rep("x", [])
    later["shortcuts"][0]["before"]["card"]["due"] = 2
    assert s3b_compare.compare_shortcuts(_rep("x", []), later)["all_ok"] is True


def _screen(card_bg: str, night: bool, bar_bg: str, ground: str | None, toolbar: str | None) -> dict[str, Any]:
    return {
        "card_page": {"bodyBg": card_bg},
        "bottom": {"night": night, "bodyBg": bar_bg, "amuGround": ground},
        "toolbar": {"amuGround": toolbar},
    }


def _one(probe: dict[str, Any]) -> dict[str, Any]:
    return {"walk": {"steps": [{"captured": True, "notetype": "B", "question": {"dark": probe}}]}}


def test_r8_bars_follow_an_adoptable_card_ground() -> None:
    good = _screen("rgb(44, 44, 44)", True, "rgb(44, 44, 44)", "44 44 44", "44 44 44")
    seam = _screen("rgb(44, 44, 44)", True, "rgb(0, 0, 0)", None, None)
    kept = _screen("rgb(255, 255, 255)", True, "rgb(0, 0, 0)", None, None)
    assert s3b_compare.check_ground(_one(good))["ok"] is True
    assert s3b_compare.check_ground(_one(seam))["ok"] is False
    assert s3b_compare.check_ground(_one(kept))["ok"] is True


def test_viewport_sized_output_is_reported_apart() -> None:
    def one(vp: list[int], html: str, masked: str, pos: int) -> dict[str, Any]:
        page = {
            "bodyBg": "x",
            "amuLinks": [],
            "amuScripts": [],
            "viewport": vp,
            "qaHtml_sha256": html,
            "qaHtml_masked_sha256": masked,
            "bodyStyle": f"opacity: 1; background-position-y: -{pos}px;",
        }
        return {"walk": {"steps": [{"captured": True, "notetype": "IO", "question": {"light": {"card_page": page}}}]}}

    n = one([1280, 700], "h", "m", 37)
    r = s3b_compare.compare_cards(n, one([1280, 650], "h2", "m", 52))
    assert r["differences"] == {}
    assert list(r["viewport_dependent"]) == ["light/IO/question"]
    r = s3b_compare.compare_cards(n, one([1280, 650], "h2", "other", 52))
    assert r["differences"] == {"light/IO/question": ["qaHtml_masked_sha256", "qaHtml_sha256"]}
