"""AC5: every text/background token pair of the add-on is >= 4.5:1 in both themes (harness/contrast.py)."""

from __future__ import annotations

from harness import contrast


def test_every_token_pair_meets_aa() -> None:
    rows = contrast.pairs()
    low = [r for r in rows if r[3] < contrast.THRESHOLD]
    assert {r[0] for r in rows} == {"light", "dark"}
    assert low == [], low


def test_alpha_tokens_are_composited_over_their_background() -> None:
    t = contrast.themes()["light"]
    over_white = contrast.resolve(t, "--amu-text-light", (255, 255, 255))
    over_black = contrast.resolve(t, "--amu-text-light", (0, 0, 0))
    assert over_white != over_black


def test_dark_theme_is_the_ds_dark_ground() -> None:
    t = contrast.themes()
    assert t["dark"]["--amu-ground"] == "0 0 0" and t["dark"]["--amu-card"] == "#0a0a0a"
    assert t["light"]["--amu-ground"] == "244 242 237"
