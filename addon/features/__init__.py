"""Features: each one injects its stylesheets into a fixed set of webview contexts.

Screen features own their screens: when one is off (switch, gate or failed probe), nothing of the
add-on is injected into the contexts it owns, so its kill switch returns that screen to native even
while the global theme stays on. The theme owns the toolbar, the overview and its bottom bar; it also
lays its foundations (tokens, buttons, bottom bars) under the screens of the other features. The deck
screen carries those foundations itself, so it looks the same whatever the theme switch says.

Only documented hooks are used. A feature is active when the capability gate allows it, its config
switch is on and its DOM probe has not reported a missing selector during this session.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from aqt.deckbrowser import DeckBrowser, DeckBrowserBottomBar
from aqt.overview import Overview, OverviewBottomBar
from aqt.reviewer import Reviewer, ReviewerBottomBar
from aqt.toolbar import BottomToolbar, TopToolbar


@dataclass
class Feature:
    """Static description of a feature: where it applies, what it injects, what it expects."""

    name: str
    contexts: tuple[type, ...]
    css: tuple[str, ...]
    probes: dict[str, tuple[str, ...]] = field(default_factory=dict)
    owns: tuple[type, ...] = ()
    context_css: dict[type, tuple[str, ...]] = field(default_factory=dict)
    on_render: Callable[[Any, Any], None] | None = None

    def css_for(self, context: Any) -> tuple[str, ...]:
        """Stylesheets for this context: the shared ones, then those scoped to the context's screen."""
        extra = [rel for kind, rels in self.context_css.items() if isinstance(context, kind) for rel in rels]
        return (*self.css, *extra)


BASE_CSS = ("web/fonts.css", "web/tokens.css")

THEME = Feature(
    name="theme",
    contexts=(
        TopToolbar,
        BottomToolbar,
        DeckBrowser,
        DeckBrowserBottomBar,
        Overview,
        OverviewBottomBar,
        Reviewer,
        ReviewerBottomBar,
    ),
    css=(*BASE_CSS, "web/theme.css"),
    probes={
        "TopToolbar": (".header", ".toolbar", "#decks", "#browse"),
        "DeckBrowser": ("#studiedToday",),
        "Overview": ("#study",),
        "Reviewer": ("#qa", "#_flag", "#_mark"),
        "ReviewerBottomBar": ("#outer", "#middle"),
    },
    owns=(TopToolbar, Overview, OverviewBottomBar),
    context_css={TopToolbar: ("web/toolbar.css",), Overview: ("web/overview.css",)},
)

DECK_SCREEN = Feature(
    name="deck_screen",
    contexts=(DeckBrowser, DeckBrowserBottomBar),
    css=(*BASE_CSS, "web/theme.css"),
    context_css={DeckBrowser: ("web/deck_screen.css",)},
    probes={"DeckBrowser": ("tr.deck", "a.deck", ".gears", "#studiedToday")},
    owns=(DeckBrowser, DeckBrowserBottomBar),
)

REVIEWER = Feature(
    name="reviewer",
    contexts=(Reviewer, ReviewerBottomBar),
    css=(*BASE_CSS, "web/reviewer.css"),
    probes={"ReviewerBottomBar": ("#outer", "#innertable", "#middle")},
    owns=(Reviewer, ReviewerBottomBar),
)

ALL = (THEME, DECK_SCREEN, REVIEWER)
