"""R8 (S3a): the reviewer bars adopt the ground of the card page, read and never changed.

The card page reports its computed body background (web/ground.js); this module validates the report
and decides whether the bars may use it. A ground is adopted only when every chrome text token of the
current theme keeps at least 4.5:1 on it (tests/test_ground.py samples the bounds below against the
tokens); otherwise the bars keep the theme ground and the seam stays, as native Anki would show it.
"""

from __future__ import annotations

import json
import re

PREFIX = "amu:ground:"
# Relative-luminance bounds of an adoptable card ground, per theme (see the module docstring).
DARK_MAX_LUMINANCE = 0.026  # native night card page #2c2c2c = 0.0252 is in; grey 46 = 0.0273 is out
LIGHT_MIN_LUMINANCE = 0.86  # native day card page #ffffff = 1.0 is in

_RGB = re.compile(r"^rgba?\((\d{1,3}), (\d{1,3}), (\d{1,3})(?:, (0|1|0?\.\d+))?\)$")


def parse(message: str) -> tuple[int, int, int] | None:
    """Return the opaque RGB ground of a `amu:ground:` report, or None for anything else.

    Card templates can call pycmd too: the payload is parsed strictly and translucent grounds are refused.
    """
    if not message.startswith(PREFIX) or len(message) > 200:
        return None
    try:
        bg = json.loads(message[len(PREFIX) :])["bg"]
    except (ValueError, KeyError, TypeError):
        return None
    m = _RGB.match(bg) if isinstance(bg, str) else None
    if not m or (m.group(4) is not None and float(m.group(4)) != 1.0):
        return None
    rgb = tuple(int(v) for v in m.groups()[:3])
    if any(v > 255 for v in rgb):
        return None
    return rgb  # type: ignore[return-value]


def luminance(rgb: tuple[int, int, int]) -> float:
    """WCAG relative luminance of an sRGB colour."""

    def lin(v: int) -> float:
        c = v / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def adoptable(rgb: tuple[int, int, int], night: bool) -> str | None:
    """The `--amu-ground` triplet for the bars, or None when the theme ground must stay."""
    lum = luminance(rgb)
    ok = lum <= DARK_MAX_LUMINANCE if night else lum >= LIGHT_MIN_LUMINANCE
    return " ".join(str(v) for v in rgb) if ok else None


def apply_js(triplet: str | None) -> str:
    """JS for a bar page: set or clear the adopted ground (inline, so every derived token follows)."""
    if triplet is None:
        return (
            "document.documentElement.style.removeProperty('--amu-ground');"
            "delete document.documentElement.dataset.amuGround;"
        )
    t = json.dumps(triplet)
    return (
        f"document.documentElement.style.setProperty('--amu-ground', {t});document.documentElement.dataset.amuGround = {t};"
    )
