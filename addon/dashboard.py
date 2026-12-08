"""Deck-screen dashboard blocks (S3c, from the S3a prototype V2-V5): header, indicator tiles, deck card
title, and the pulled 7-day indicators. Pure functions, no Anki import; every text is escaped.

`caption()` is prepended to `content.tree` (the tree is the body of the native `<table>`, so a `<caption>`
titles the deck table); `stats()` and `extras()` are appended to `content.stats` (after `#studiedToday`), and
web/dashboard.css orders the blocks. All figures come from data/adapters.py and data/indicators.py.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from html import escape

from .data.indicators import Extras

EXTRAS_ID = "amu-extras"
EXTRAS_KEYS = ("activity", "retention", "estimate", "mature")
# Labels that are the add-on's own strings (i18n.py); the others come from Anki's translations.
OWN_LABELS = ("title", "card_title", "decks", "to_study", "cards", "minutes", "activity", "retention", "estimate", "mature")


@dataclass(frozen=True)
class Figures:
    """Native figures shown on the deck screen."""

    new: int
    learning: int
    review: int
    studied_cards: int
    studied_seconds: float
    decks: int
    current_deck: str | None
    current_deck_id: int | None


@dataclass(frozen=True)
class Labels:
    """Strings of the added blocks; main.py passes Anki's own translations where one exists."""

    title: str = "Decks"
    card_title: str = "My decks"
    due: str = "Due"
    new: str = "New"
    learning: str = "Learn"
    studied: str = "Today"
    cards: str = "cards"
    minutes: str = "min"
    decks: str = "decks"
    to_study: str = "to study today"
    study: str = "Study"
    activity: str = "Reviews · 7 d"
    retention: str = "True retention · 7 d"
    estimate: str = "Session ≈ estimate"
    mature: str = "Mature · interval ≥ 21 d"
    none: str = "—"


def caption(labels: Labels = Labels()) -> str:
    """Title of the deck card (V4), as the first child of the native deck table."""
    return f'<caption class="amu-card-title">{escape(labels.card_title)}</caption>'


def _tile(kind: str, label: str, figure: str, unit: str = "") -> str:
    unit_html = f'<span class="amu-tile__unit">{unit}</span>' if unit else ""
    return (
        f'<div class="amu-tile amu-tile--{kind}"><span class="amu-tile__label">{escape(label)}</span>'
        f'<span class="amu-tile__figure">{figure}{unit_html}</span></div>'
    )


def stats(fig: Figures, labels: Labels = Labels(), tiles: bool = True) -> str:
    """Page header with the primary action (V2, V5) and the four indicator tiles (V3).

    The tile row keeps the S2 `#amu-today` data attributes (cards, seconds, new, learn, review)."""
    total = fig.new + fig.learning + fig.review
    sub = f"{fig.decks} {labels.decks} · {total} {labels.to_study}"
    action = ""
    if fig.current_deck_id is not None:
        action = (
            f'<button id="amu-study" class="amu-primary" onclick="return pycmd(\'open:{int(fig.current_deck_id)}\')">'
            f'{escape(labels.study)}<span class="amu-primary__deck">{escape(fig.current_deck or "")}</span></button>'
        )
    out = (
        '<header class="amu-head"><div class="amu-head__text">'
        f'<h1 class="amu-head__title">{escape(labels.title)}</h1>'
        f'<p class="amu-head__sub">{escape(sub)}</p></div>'
        f'<div class="amu-head__actions">{action}</div></header>'
    )
    if tiles:
        minutes = round(fig.studied_seconds / 60)
        out += (
            f'<section id="amu-today" class="amu-tiles" aria-label="{escape(labels.title)}" '
            f'data-cards="{fig.studied_cards}" data-seconds="{fig.studied_seconds:.3f}" '
            f'data-new="{fig.new}" data-learn="{fig.learning}" data-review="{fig.review}">'
            + _tile("review", labels.due, str(fig.review))
            + _tile("new", labels.new, str(fig.new))
            + _tile("learn", labels.learning, str(fig.learning))
            + _tile(
                "today",
                labels.studied,
                str(fig.studied_cards),
                f"{escape(labels.cards)} · {minutes} {escape(labels.minutes)}",
            )
            + "</section>"
        )
    return out


def extras_placeholder(want: list[str], labels: Labels = Labels()) -> str:
    """Block shown while the background query runs: same tiles, no figures yet (data-amu-ready=0)."""
    if not want:
        return ""
    names = {
        "activity": labels.activity,
        "retention": labels.retention,
        "estimate": labels.estimate,
        "mature": labels.mature,
    }
    body = "".join(_tile(k, names[k], '<span class="amu-pending">…</span>') for k in EXTRAS_KEYS if k in want)
    return f'<section id="{EXTRAS_ID}" class="amu-extras" data-amu-ready="0">{body}</section>'


def extras(ex: Extras | None, want: list[str], labels: Labels = Labels(), failed: bool = False) -> str:
    """The pulled indicators (data-amu-ready=1), with their values as data attributes for the probes."""
    if not want:
        return ""
    if ex is None:
        ex = Extras()
    none = escape(labels.none)
    tiles: list[str] = []
    data: dict[str, object] = {}
    if "activity" in want:
        days = ex.activity or []
        peak = max(days, default=0) or 1
        strip = "".join(
            f'<span class="amu-week__day" style="--amu-level:{round(n / peak, 2)}" title="{n}"><i>{n}</i></span>'
            for n in days
        )
        figure = f'<span class="amu-week">{strip}</span>' if days else none
        tiles.append(_tile("activity", labels.activity, figure, str(sum(days)) if days else ""))
        data["activity"] = days
    if "retention" in want:
        r = ex.retention
        ratio = r.ratio if r else None
        figure = f"{ratio * 100:.1f}%" if ratio is not None else none
        unit = f"{r.passed} / {r.passed + r.failed}" if r and ratio is not None else ""
        tiles.append(_tile("retention", labels.retention, figure, unit))
        data["retention"] = [r.passed, r.failed] if r else None
    if "estimate" in want:
        m = ex.estimate_min
        figure = f"≈{m}" if m is not None else none
        tiles.append(_tile("estimate", labels.estimate, figure, escape(labels.minutes) if m is not None else ""))
        data["estimate"] = m
        data["secs_per_card"] = round(ex.secs_per_card, 3) if ex.secs_per_card is not None else None
    if "mature" in want:
        rows = "".join(
            f'<li><span class="amu-mature__name">{escape(m.name)}</span>'
            f'<span class="amu-mature__bar" style="--amu-pct:{m.pct or 0}%"></span>'
            f"<b>{'' if m.pct is None else str(m.pct) + '%'}</b></li>"
            for m in ex.mature or []
        )
        figure = f'<ul class="amu-mature">{rows}</ul>' if rows else none
        tiles.append(_tile("mature", labels.mature, figure))
        data["mature"] = [[m.deck_id, m.mature, m.cards] for m in ex.mature or []]
    state = "error" if failed else "ok"
    payload = escape(json.dumps(data, separators=(",", ":")), quote=True)
    return (
        f'<section id="{EXTRAS_ID}" class="amu-extras" data-amu-ready="1" data-amu-state="{state}" '
        f'data-values="{payload}">{"".join(tiles)}</section>'
    )


def replace_js(block: str) -> str:
    """JS that swaps the placeholder for the computed block (the page is the deck browser)."""
    return (
        f"(() => {{ const e = document.getElementById({json.dumps(EXTRAS_ID)});"
        f" if (e) e.outerHTML = {json.dumps(block)}; }})();"
    )
