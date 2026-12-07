"""Deck-screen blocks of the S3a prototype (V2 header, V3 tiles, V4 card title, V5 primary action).

Pure functions, no Anki import: they return the two strings that `deck_browser_will_render_content`
can carry. `caption()` is prepended to `content.tree` (the tree string starts right after the native
`<table>` tag, so a `<caption>` titles the deck table); `stats()` is appended to `content.stats` (after
`#studiedToday`), and prototype/web/dashboard.css moves it above the table with flex `order`.
S3c wires these with native figures from data/adapters.py; the prototype feeds them the figures read
from the captured native page. The optional block (pending D-S3-SCOPE-PULL) is separate and never wired.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape


@dataclass(frozen=True)
class Figures:
    """Native figures shown on the deck screen."""

    new: int
    learning: int
    review: int
    studied_cards: int
    studied_minutes: int
    decks: int
    current_deck: str | None
    current_deck_id: str | None


@dataclass(frozen=True)
class Labels:
    """Strings of the added blocks; S3c takes them from Anki's translations where one exists."""

    title: str = "Decks"
    card_title: str = "My decks"
    due: str = "Due"
    new: str = "New"
    learning: str = "Learning"
    studied: str = "Studied today"
    cards: str = "cards"
    minutes: str = "min"
    decks: str = "decks"
    to_study: str = "to study today"
    study: str = "Study"


def caption(labels: Labels = Labels()) -> str:
    """Title of the deck card (V4), as the first child of the native deck table."""
    return f'<caption class="amu-card-title">{escape(labels.card_title)}</caption>'


def stats(fig: Figures, labels: Labels = Labels()) -> str:
    """Page header with the primary action (V2, V5) and the four indicator tiles (V3)."""
    total = fig.new + fig.learning + fig.review
    sub = f"{fig.decks} {labels.decks} · {total} {labels.to_study}"
    if fig.current_deck_id:
        action = (
            f'<button class="amu-primary" onclick="return pycmd(\'open:{escape(fig.current_deck_id)}\')">'
            f'{escape(labels.study)}<span class="amu-primary__deck">{escape(fig.current_deck or "")}</span></button>'
        )
    else:
        action = ""
    tiles = [
        ("review", labels.due, str(fig.review), ""),
        ("new", labels.new, str(fig.new), ""),
        ("learn", labels.learning, str(fig.learning), ""),
        (
            "today",
            labels.studied,
            str(fig.studied_cards),
            f'<span class="amu-tile__unit">{escape(labels.cards)} · {fig.studied_minutes} {escape(labels.minutes)}</span>',
        ),
    ]
    tile_html = "".join(
        f'<div class="amu-tile amu-tile--{kind}"><span class="amu-tile__label">{escape(label)}</span>'
        f'<span class="amu-tile__figure">{value}{unit}</span></div>'
        for kind, label, value, unit in tiles
    )
    return (
        '<header class="amu-head"><div class="amu-head__text">'
        f'<h1 class="amu-head__title">{escape(labels.title)}</h1>'
        f'<p class="amu-head__sub">{escape(sub)}</p></div>'
        f'<div class="amu-head__actions">{action}</div></header>'
        f'<section class="amu-tiles" aria-label="{escape(labels.title)}">{tile_html}</section>'
    )


def optional_block(retention_7d: str, estimate_min: int, week: list[int], mature: list[tuple[str, int]]) -> str:
    """Pending D-S3-SCOPE-PULL: 7-day activity strip, 7-day true retention, time estimate, per-deck mature %.

    Prototype only, sample values, visibly separated and labelled; nothing here is wired.
    """
    peak = max(week) or 1
    strip = "".join(
        f'<span class="amu-week__day" style="--amu-level:{round(n / peak, 2)}" title="{n}"><i>{n}</i></span>' for n in week
    )
    rows = "".join(
        f'<li><span>{escape(name)}</span><span class="amu-mature__bar" style="--amu-pct:{pct}%"></span><b>{pct}%</b></li>'
        for name, pct in mature
    )
    return (
        '<section class="amu-optional"><p class="amu-optional__flag">Optional · pending owner decision '
        "D-S3-SCOPE-PULL · sample values</p>"
        '<div class="amu-optional__grid">'
        f'<div class="amu-tile"><span class="amu-tile__label">Last 7 days</span><div class="amu-week">{strip}</div></div>'
        f'<div class="amu-tile"><span class="amu-tile__label">True retention 7 d</span>'
        f'<span class="amu-tile__figure">{escape(retention_7d)}</span></div>'
        f'<div class="amu-tile"><span class="amu-tile__label">Estimated session</span>'
        f'<span class="amu-tile__figure">~{estimate_min}<span class="amu-tile__unit">min</span></span></div>'
        f'<div class="amu-tile"><span class="amu-tile__label">Mature per deck</span><ul class="amu-mature">{rows}</ul></div>'
        "</div></section>"
    )
