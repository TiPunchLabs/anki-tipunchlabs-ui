"""WCAG 2.x contrast of every text/background token pair used by the add-on, both themes.

Reads addon/web/tokens.css (light block `html:root`, dark block `html:root.night-mode`), composites the
alpha-ink tokens over each background they can sit on (ground, card, hover wash over card and ground)
and checks text on the accent fill with --amu-on-accent. Threshold 4.5:1 for every pair.
Usage: uv run python -m harness.contrast  (prints a table, exits 1 on any failure)
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

TOKENS = Path(__file__).resolve().parents[1] / "addon" / "web" / "tokens.css"
THRESHOLD = 4.5
TEXT = ("--amu-text", "--amu-text-muted", "--amu-text-light", "--amu-accent", "--amu-new", "--amu-learn", "--amu-review")
RGB = tuple[float, float, float]
# Native Anki 26.09.5 card page grounds the reviewer bars adopt (S3b, addon/ground.py): --canvas per theme.
NATIVE_CARD_GROUND: dict[str, RGB] = {"light": (255.0, 255.0, 255.0), "dark": (44.0, 44.0, 44.0)}


def _block(css: str, selector: str) -> dict[str, str]:
    m = re.search(re.escape(selector) + r"\s*\{(.*?)\}", css, re.DOTALL)
    if not m:
        raise ValueError(selector)
    return dict(re.findall(r"(--amu-[\w-]+):\s*([^;]+);", m.group(1)))


def themes(css: str | None = None) -> dict[str, dict[str, str]]:
    """Token values per theme (dark overrides light)."""
    css = css if css is not None else TOKENS.read_text()
    light = _block(css, "html:root")
    dark = {**light, **_block(css, "html:root.night-mode")}
    return {"light": light, "dark": dark}


def _hex(v: str) -> RGB:
    v = v.strip().lstrip("#")
    return tuple(int(v[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _triplet(v: str) -> RGB:
    return tuple(float(x) for x in v.split())  # type: ignore[return-value]


def resolve(tokens: dict[str, str], name: str, under: RGB) -> RGB:
    """Colour of a token painted over `under` (alpha composited)."""
    v = tokens[name].strip()
    if v.startswith("#"):
        return _hex(v)
    m = re.fullmatch(r"rgb\(var\((--amu-[\w-]+)\)(?:\s*/\s*([\d.]+))?\)", v)
    if not m:
        raise ValueError(f"{name}: {v}")
    base = _triplet(tokens[m.group(1)])
    a = float(m.group(2) or 1)
    return tuple(base[i] * a + under[i] * (1 - a) for i in range(3))  # type: ignore[return-value]


def ratio(a: RGB, b: RGB) -> float:
    """WCAG contrast ratio."""

    def lum(c: RGB) -> float:
        f = [(x / 255) / 12.92 if x / 255 <= 0.03928 else (((x / 255) + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * f[0] + 0.7152 * f[1] + 0.0722 * f[2]

    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def pairs() -> list[tuple[str, str, str, float]]:
    """(theme, text token, background, ratio) for every pair in use."""
    out = []
    for theme, t in themes().items():
        ground = _triplet(t["--amu-ground"])
        card = _hex(t["--amu-card"])
        native = NATIVE_CARD_GROUND[theme]
        backgrounds = {
            "ground": ground,
            "card": card,
            "hover/ground": resolve(t, "--amu-hover", ground),
            "hover/card": resolve(t, "--amu-hover", card),
            # S3b R8: the reviewer bars adopt the native card page ground
            "adopted native card ground": native,
            "hover/adopted native card ground": resolve(t, "--amu-hover", native),
        }
        for bg_name, bg in backgrounds.items():
            for name in TEXT:
                out.append((theme, name, bg_name, ratio(resolve(t, name, bg), bg)))
        for fill in ("--amu-accent", "--amu-accent-hover"):
            out.append((theme, "--amu-on-accent", fill, ratio(_hex(t["--amu-on-accent"]), _hex(t[fill]))))
    return out


def main() -> int:
    """Print the table; return 1 when a pair is below the threshold."""
    rows = pairs()
    print(f"{'theme':6} {'text':18} {'background':14} ratio  status")
    for theme, name, bg, r in rows:
        print(f"{theme:6} {name:18} {bg:14} {r:5.2f}  {'PASS' if r >= THRESHOLD else 'FAIL'}")
    failed = [r for r in rows if r[3] < THRESHOLD]
    print(f"{len(rows)} pairs, {len(failed)} below {THRESHOLD}:1")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
