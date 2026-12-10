"""S4a judge on synthetic reports (no Anki): what each check refuses."""

from __future__ import annotations

from typing import Any

from harness import s4a_judge as j


def _probe(done: int, studied: int, baseline: int, counts: list[int], **toolbar: Any) -> dict[str, Any]:
    t = {"done": done, "remaining": sum(counts), "progress": f"{done} / {done + sum(counts)}", **toolbar}
    return {"toolbar": t, "oracle": {"studied_today": studied, "baseline": baseline, "counts": counts}}


def _progress_report(deltas: dict[str, int]) -> dict[str, Any]:
    return {"probes": {f"progress-{k}": _probe(2 + d, 40 + 2 + d, 40, [5, 1, 9]) for k, d in deltas.items()}}


def test_progress_follows_the_oracle_and_the_expected_sequence() -> None:
    assert j.check_progress(_progress_report(j.PROGRESS_DELTAS)) == []
    wrong = dict(j.PROGRESS_DELTAS, **{"undo-answer": 3})  # an undo that would not count down
    assert any("undo-answer" in p for p in j.check_progress(_progress_report(wrong)))
    assert j.check_progress({}) == ["progress not probed"]


def test_geometry_requires_equal_bars_with_and_without_the_extras() -> None:
    probe = {"toolbar": {"innerHeight": 53}, "bottom": {"innerHeight": 117}, "card": {"viewport": [1280, 609]}}
    taller = {**probe, "toolbar": {"innerHeight": 60}}
    assert j.check_geometry({"probes": {"kill-all-entry": probe, "kill-restored": probe}}) == []
    assert j.check_geometry({"probes": {"kill-all-entry": probe, "kill-restored": taller}})
    assert j.check_geometry({"probes": {}})


def test_card_page_may_only_carry_the_reviewer_reporters() -> None:
    def rep(card: dict[str, Any]) -> dict[str, Any]:
        t = {
            "visible": dict.fromkeys(("deck", "counts", "progress", "mark"), True),
            "deck": "A / B",
            "counts": ["1", "0", "2"],
        }
        p = {"toolbar": t, "oracle": {"deck": "A::B", "counts": [1, 0, 2]}, "card": card,
             "bottom": {"help": {"text": "?", "editRow": True, "inside": True}, "ansCounts": ["1", "0", "2"]}}  # fmt: skip
        return {"probes": dict.fromkeys(j.SCREENS, p)}

    assert j.check_screens(rep({"amuScripts": ["ground.js", "probe.js"], "amuLinks": [], "amuNodes": 0})) == []
    assert j.check_screens(rep({"amuScripts": ["review_extras.js"], "amuLinks": [], "amuNodes": 0}))
    assert j.check_screens(rep({"amuScripts": [], "amuLinks": ["x.css"], "amuNodes": 0}))
    assert j.check_screens(rep({"amuScripts": [], "amuLinks": [], "amuNodes": 1}))


def test_native_help_key_must_be_a_no_op() -> None:
    a = {"help": {"key_opened": True, "windows_before": [], "windows_after": ["Anki TiPunchLabs UI: shortcuts"]}}
    n_ok = {"help": {"key_opened": False, "windows_before": [], "windows_after": [], "unchanged": True}}
    n_bad = {"help": {"key_opened": False, "windows_before": [], "windows_after": ["Study Deck"], "unchanged": True}}
    assert not any("native" in p for p in j.check_help(n_ok, a))
    assert any("native" in p for p in j.check_help(n_bad, a))
    a_study = {"help": {**a["help"], "windows_after": ["Anki TiPunchLabs UI: shortcuts", "Study Deck"]}}
    assert any("opened" in p for p in j.check_help(n_ok, a_study))


def test_kill_switch_must_remove_only_its_own_extra() -> None:
    def probe(on: list[str], vis: dict[str, bool], help_: bool) -> dict[str, Any]:
        return {"oracle": {"on": on}, "toolbar": {"visible": vis, "slots": [], "amuLinks": []},
                "bottom": {"help": {"text": "?"} if help_ else None, "amuLinks": [], "amuScripts": []}}  # fmt: skip

    every = dict.fromkeys(("deck", "counts", "progress", "mark"), True)
    probes = {}
    for extra in j.EXTRAS:
        vis = {k: not (extra in j.VISIBLE and k in j.VISIBLE[extra]) for k in every}
        probes[f"kill-{extra}"] = probe(sorted(set(j.EXTRAS) - {extra}), vis, extra != "shortcuts_help")
    probes["kill-all-live"] = probe([], {}, False)
    probes["kill-all-entry"] = probe([], {}, False)
    probes["kill-reviewer-entry"] = probe([], {}, False)
    probes["kill-restored"] = probe(sorted(j.EXTRAS), every, True)
    assert j.check_kill({"probes": probes}) == []
    probes["kill-mark_star"]["toolbar"]["visible"]["progress"] = False  # the wrong extra went away
    assert j.check_kill({"probes": probes}) == ["mark_star off: progress visible=False"]


def test_progress_counts_type_in_cards_skipped_with_good() -> None:
    """A Good given to skip a type-in card on the way (fixture order) is an answer: expected, not a fault."""
    deltas = dict(j.PROGRESS_DELTAS)
    for k in ("bury", "undo-bury"):
        deltas[k] += 1
    rep = _progress_report(deltas)
    assert any("bury" in p for p in j.check_progress(rep))
    for k in ("bury", "undo-bury"):
        rep["probes"][f"progress-{k}"]["skips"] = 1
    assert j.check_progress(rep) == []
