"""Features: each one injects its stylesheets into a fixed set of webview contexts.

Screen features own their screens: when one is off (switch, gate or failed probe), nothing of the
add-on is injected into the contexts it owns, so its kill switch returns that screen to native even
while the global theme stays on. The theme owns the toolbar, the overview and its bottom bar, and lays
its foundations under the generic bottom toolbar. The deck screen and the reviewer carry those
foundations themselves, so they look the same whatever the theme switch says. The card page receives
no stylesheet, except the S4c code-block one while its opt-in switch is on (card_style, added by the controller).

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
    context_js: dict[type, tuple[str, ...]] = field(default_factory=dict)
    on_render: Callable[[Any, Any], None] | None = None

    def css_for(self, context: Any) -> tuple[str, ...]:
        """Stylesheets for this context: the shared ones, then those scoped to the context's screen."""
        extra = [rel for kind, rels in self.context_css.items() if isinstance(context, kind) for rel in rels]
        return (*self.css, *extra)

    def js_for(self, context: Any) -> tuple[str, ...]:
        """Scripts scoped to the context's screen."""
        return tuple(rel for kind, rels in self.context_js.items() if isinstance(context, kind) for rel in rels)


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
    ),
    css=(*BASE_CSS, "web/theme.css"),
    probes={
        "TopToolbar": (".header", ".toolbar", "#decks", "#browse"),
        "DeckBrowser": ("#studiedToday",),
        "Overview": ("#study",),
    },
    owns=(TopToolbar, Overview, OverviewBottomBar),
    context_css={TopToolbar: ("web/toolbar.css",), Overview: ("web/overview.css",)},
)

DECK_SCREEN = Feature(
    name="deck_screen",
    contexts=(DeckBrowser, DeckBrowserBottomBar),
    css=(*BASE_CSS, "web/theme.css"),
    context_css={DeckBrowser: ("web/deck_screen.css", "web/dashboard.css")},
    probes={"DeckBrowser": ("tr.deck", "a.deck", ".gears", "#studiedToday")},
    owns=(DeckBrowser, DeckBrowserBottomBar),
)

# The card page gets no stylesheet by default, only the read-only ground reporter (R8); the opt-in code-block
# stylesheet is added by the controller (card_style). The bottom bar carries
# its own foundations, so the review screen looks the same whatever the theme switch says.
REVIEWER = Feature(
    name="reviewer",
    contexts=(Reviewer, ReviewerBottomBar),
    css=(),
    context_css={ReviewerBottomBar: (*BASE_CSS, "web/theme.css", "web/reviewer.css")},
    context_js={Reviewer: ("web/ground.js",)},
    probes={
        "Reviewer": ("#qa", "#_flag", "#_mark"),
        "ReviewerBottomBar": ("#outer", "#innertable", "#middle"),
    },
    owns=(Reviewer, ReviewerBottomBar),
)

ALL = (THEME, DECK_SCREEN, REVIEWER)
