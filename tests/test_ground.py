"""R8: the card-ground gate keeps every chrome text token >= 4.5:1 on any adopted ground."""

from __future__ import annotations

import random

import pytest

from addon import ground
from harness.contrast import TEXT, THRESHOLD, ratio, resolve, themes


def _worst(theme: str, bg: tuple[int, int, int]) -> float:
    t = themes()[theme]
    bgf = tuple(float(v) for v in bg)
    unders = (bgf, resolve(t, "--amu-hover", bgf))
    return min(ratio(resolve(t, name, u), u) for u in unders for name in TEXT)


def _samples() -> list[tuple[int, int, int]]:
    rng = random.Random(8)
    grid = [(r, g, b) for r in range(0, 256, 17) for g in range(0, 256, 17) for b in range(0, 256, 17)]
    return grid + [(rng.randrange(256), rng.randrange(256), rng.randrange(256)) for _ in range(20000)]


@pytest.mark.parametrize(("theme", "night"), [("dark", True), ("light", False)])
def test_every_adoptable_ground_keeps_contrast(theme: str, night: bool) -> None:
    adopted = [c for c in _samples() if ground.adoptable(c, night)]
    assert adopted
    bad = [(c, round(_worst(theme, c), 2)) for c in adopted if _worst(theme, c) < THRESHOLD]
    assert not bad, bad[:10]


def test_native_card_grounds_are_adopted() -> None:
    assert ground.adoptable((44, 44, 44), night=True) == "44 44 44"
    assert ground.adoptable((255, 255, 255), night=False) == "255 255 255"
    assert ground.adoptable((0, 0, 0), night=True) == "0 0 0"


def test_mismatched_grounds_keep_the_theme_ground() -> None:
    assert ground.adoptable((255, 255, 255), night=True) is None
    assert ground.adoptable((44, 44, 44), night=False) is None
    assert ground.adoptable((128, 128, 128), night=True) is None


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ('amu:ground:{"bg": "rgb(44, 44, 44)"}', (44, 44, 44)),
        ('amu:ground:{"bg": "rgba(255, 255, 255, 1)"}', (255, 255, 255)),
        ('amu:ground:{"bg": "rgba(0, 0, 0, 0)"}', None),
        ('amu:ground:{"bg": "rgb(300, 0, 0)"}', None),
        ('amu:ground:{"bg": "red"}', None),
        ('amu:ground:{"bg": 3}', None),
        ("amu:ground:not json", None),
        ('amu:probe:{"bg": "rgb(1, 2, 3)"}', None),
        ("amu:ground:" + "x" * 300, None),
    ],
)
def test_reports_are_parsed_strictly(message: str, expected: tuple[int, int, int] | None) -> None:
    assert ground.parse(message) == expected


def test_apply_js_sets_and_clears_an_inline_ground() -> None:
    assert "setProperty('--amu-ground', \"44 44 44\")" in ground.apply_js("44 44 44")
    assert "removeProperty('--amu-ground')" in ground.apply_js(None)
