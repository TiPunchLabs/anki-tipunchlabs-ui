"""Controller: capability gate, kill switches, hook registration and the DOM probe channel."""

from __future__ import annotations

import html
import json
from typing import Any

from aqt import gui_hooks, mw
from aqt.deckbrowser import DeckBrowser, DeckBrowserContent
from aqt.reviewer import ReviewerBottomBar
from aqt.theme import theme_manager
from aqt.toolbar import TopToolbar
from aqt.utils import tooltip
from aqt.webview import WebContent

from . import compat, features, ground
from .data import adapters

PROBE_PREFIX = "amu:probe:"
LOG_PREFIX = "[anki-modern-ui]"


class Controller:
    """Holds the session state; hooks are registered only while at least one feature is active."""

    def __init__(self) -> None:
        self.module = __name__.split(".")[0]
        self.package = mw.addonManager.addonFromModule(__name__)
        self.caps = compat.detect()
        self.probe_failed: set[str] = set()
        self.registered = False
        self.review_ground: str | None = None

    # configuration -------------------------------------------------------------------------
    def config(self) -> dict[str, Any]:
        """Return the add-on config (Anki reads config.json merged with the user's meta.json)."""
        return mw.addonManager.getConfig(self.module) or {}

    def active(self) -> list[features.Feature]:
        """Features that are allowed, switched on and not disabled by a failed probe."""
        switches = self.config().get("features", {})
        return [
            f
            for f in features.ALL
            if f.name in self.caps.allowed
            and switches.get(f.name, False)
            and f.name not in self.probe_failed
            and not (f.name == "reviewer" and compat.svelte_reviewer_enabled())
        ]

    # lifecycle -----------------------------------------------------------------------------
    def start(self) -> None:
        """Register web exports and hooks according to the current state."""
        mw.addonManager.setWebExports(self.module, r"web/.*\.(css|js|woff2)$")
        mw.addonManager.setConfigUpdatedAction(self.module, self.on_config_updated)
        self.log(
            f"version={self.caps.version} tested={self.caps.in_tested_range} allowed={sorted(self.caps.allowed)}"
            f" missing={self.caps.missing_hooks} conflicts={self.caps.conflicts}"
        )
        if self.caps.conflicts:
            gui_hooks.main_window_did_init.append(self._warn_conflicts)
        self.sync_hooks()

    def sync_hooks(self) -> None:
        """Register hooks if any feature is active, unregister them all otherwise."""
        want = bool(self.active())
        if want and not self.registered:
            gui_hooks.webview_will_set_content.append(self.on_set_content)
            gui_hooks.deck_browser_will_render_content.append(self.on_deck_browser_render)
            gui_hooks.webview_did_receive_js_message.append(self.on_js_message)
            gui_hooks.state_did_change.append(self.on_state_change)
            self.registered = True
        elif not want and self.registered:
            gui_hooks.webview_will_set_content.remove(self.on_set_content)
            gui_hooks.deck_browser_will_render_content.remove(self.on_deck_browser_render)
            gui_hooks.webview_did_receive_js_message.remove(self.on_js_message)
            gui_hooks.state_did_change.remove(self.on_state_change)
            self.registered = False
        self.log(f"active={[f.name for f in self.active()]} hooks_registered={self.registered}")

    def refresh_screens(self) -> None:
        """Redraw the toolbar and the current main screen so CSS changes take effect."""
        if mw.col is None:
            return
        mw.toolbar.draw()
        mw.reset()

    def on_config_updated(self, _conf: Any) -> None:
        """Kill switches: re-evaluate features after the config dialog saved."""
        self.sync_hooks()
        if not self._is_active("reviewer"):
            self.review_ground = None
        self.refresh_screens()

    def _warn_conflicts(self) -> None:
        names = ", ".join(self.caps.conflicts)
        tooltip(f"Anki Modern UI: possible conflict with {names}", period=6000)

    # hooks ---------------------------------------------------------------------------------
    def on_set_content(self, web_content: WebContent, context: Any) -> None:
        """Append stylesheets and the probe for every active feature targeting this context."""
        expected: dict[str, list[str]] = {}
        active = self.active()
        if any(f.owns and f not in active and isinstance(context, f.owns) for f in features.ALL):
            return
        for feature in active:
            if not isinstance(context, feature.contexts):
                continue
            for rel in feature.css_for(context):
                url = f"/_addons/{self.package}/{rel}"
                if url not in web_content.css:
                    web_content.css.append(url)
            for rel in feature.js_for(context):
                url = f"/_addons/{self.package}/{rel}"
                if url not in web_content.js:
                    web_content.js.append(url)
            if feature.name == "theme" and isinstance(context, TopToolbar):
                web_content.head += f"<script>{self._state_js(mw.state)}</script>"
                if self.review_ground and mw.state == "review" and self._is_active("reviewer"):
                    web_content.head += f"<script>{ground.apply_js(self.review_ground)}</script>"
            if feature.name == "reviewer" and isinstance(context, ReviewerBottomBar) and self.review_ground:
                web_content.head += f"<script>{ground.apply_js(self.review_ground)}</script>"
            sels = feature.probes.get(type(context).__name__)
            if sels:
                expected[feature.name] = list(sels)
        if expected:
            web_content.head += f"<script>window.amuProbe = {json.dumps(expected)};</script>"
            probe = f"/_addons/{self.package}/web/probe.js"
            if probe not in web_content.js:
                web_content.js.append(probe)

    @staticmethod
    def _state_js(state: str) -> str:
        """JS that records the main-window state on the toolbar page (toolbar.css marks the current link)."""
        return f"document.documentElement.dataset.amuState = {json.dumps(str(state))};"

    def _is_active(self, name: str) -> bool:
        return name in {f.name for f in self.active()}

    def on_state_change(self, new_state: str, _old_state: str) -> None:
        """Keep the toolbar's current-screen marker in step with the main window (theme feature only);
        outside review the toolbar returns to the theme ground (R8)."""
        if new_state != "review" and self.review_ground is not None:
            self.review_ground = None
            self._push_ground()
        if self._is_active("theme") and mw.toolbar and mw.toolbar.web:
            mw.toolbar.web.eval(self._state_js(new_state))

    def _push_ground(self) -> None:
        """Send the adopted card ground (or its removal) to the reviewer bottom bar and the toolbar."""
        js = ground.apply_js(self.review_ground)
        reviewer = getattr(mw, "reviewer", None)
        if reviewer is not None and getattr(reviewer, "bottom", None) is not None and mw.state == "review":
            reviewer.bottom.web.eval(js)
        if self._is_active("theme") and mw.toolbar and mw.toolbar.web:
            mw.toolbar.web.eval(js)

    def on_ground_report(self, rgb: tuple[int, int, int]) -> None:
        """R8: adopt the card page's ground in the bars when the theme's text keeps its contrast on it."""
        triplet = ground.adoptable(rgb, night=theme_manager.night_mode)
        if triplet != self.review_ground:
            self.review_ground = triplet
            self.log(f"review ground {rgb} night={theme_manager.night_mode} adopted={triplet}")
        self._push_ground()

    def on_deck_browser_render(self, _browser: DeckBrowser, content: DeckBrowserContent) -> None:
        """Append the 'today' block built from native figures (deck_screen feature only)."""
        if "deck_screen" not in {f.name for f in self.active()}:
            return
        if not self.config().get("deck_screen_today_block", True) or mw.col is None:
            return
        today = adapters.studied_today(mw.col)
        new, learn, review = adapters.due_totals(mw.col)
        minutes = round(today.seconds / 60)
        content.stats += (
            '<section id="amu-today" class="amu-today" '
            f'data-cards="{today.cards}" data-seconds="{today.seconds:.3f}" '
            f'data-new="{new}" data-learn="{learn}" data-review="{review}">'
            '<div class="amu-today__item"><span class="amu-label">Today</span>'
            f'<span class="amu-value">{today.cards}</span><span class="amu-unit">cards</span></div>'
            '<div class="amu-today__item"><span class="amu-label">Time</span>'
            f'<span class="amu-value">{minutes}</span><span class="amu-unit">min</span></div>'
            '<div class="amu-today__item"><span class="amu-label">Due now</span>'
            f'<span class="amu-value"><span class="new-count">{new}</span> · '
            f'<span class="learn-count">{learn}</span> · <span class="review-count">{review}</span></span>'
            "</div></section>"
        )

    def on_js_message(self, handled: tuple[bool, Any], message: str, _context: Any) -> tuple[bool, Any]:
        """Probe and ground channels. Card JavaScript can call pycmd too, so payloads are validated strictly."""
        if message.startswith(ground.PREFIX):
            rgb = ground.parse(message)
            if rgb is not None and self._is_active("reviewer") and mw.state == "review":
                self.on_ground_report(rgb)
            return (True, None)
        if not message.startswith(PROBE_PREFIX):
            return handled
        try:
            report = json.loads(message[len(PROBE_PREFIX) :])
            feature = str(report["feature"])
            missing = [str(s) for s in report["missing"]][:20]
        except (ValueError, KeyError, TypeError):
            return (True, None)
        if feature not in {f.name for f in features.ALL} or not missing:
            return (True, None)
        if feature not in self.probe_failed:
            self.probe_failed.add(feature)
            self.log(f"probe failed feature={feature} missing={html.escape(','.join(missing))}; disabled")
            self.sync_hooks()
            mw.progress.single_shot(50, self.refresh_screens, False)
        return (True, None)

    def log(self, msg: str) -> None:
        """Write a line to Anki's stdout."""
        print(f"{LOG_PREFIX} {msg}", flush=True)


controller: Controller | None = None


def setup() -> None:
    """Entry point called from __init__."""
    global controller
    controller = Controller()
    controller.start()
