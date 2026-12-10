"""Controller: capability gate, kill switches, hook registration and the DOM probe channel."""

from __future__ import annotations

import html
import json
import time
from pathlib import Path
from typing import Any

import aqt
from aqt import gui_hooks, mw
from aqt.deckbrowser import DeckBrowser, DeckBrowserContent
from aqt.operations import QueryOp
from aqt.qt import QAction, qconnect
from aqt.reviewer import Reviewer, ReviewerBottomBar
from aqt.theme import theme_manager
from aqt.toolbar import TopToolbar
from aqt.utils import showInfo, tooltip, tr
from aqt.webview import WebContent

from . import card_style, compat, dashboard, features, ground, i18n, review_ui
from .data import adapters, indicators

PROBE_PREFIX = "amu:probe:"
LOG_PREFIX = "[anki-tipunchlabs-ui]"
# D-S3-SCOPE-PULL: one switch per pulled indicator (config key -> indicator)
EXTRA_SWITCHES = {
    "indicator_activity_7d": "activity",
    "indicator_retention_7d": "retention",
    "indicator_session_estimate": "estimate",
    "indicator_mature_per_deck": "mature",
}
HEATMAP_SWITCH = "dashboard_heatmap"  # S4b calendar heatmap, computed with the indicators (same budget)
STEP_BACK_NOTICES = {"deck_screen": "notice_step_back", "heatmap": "notice_step_back_heatmap"}
RENDER_BUDGET_MS = 50.0  # main-thread work the deck screen adds to a render (fixture F)
EXTRAS_BUDGET_MS = 300.0  # background query of the pulled indicators (fixture F)


class Controller:
    """Holds the session state; hooks are registered only while at least one feature is active."""

    def __init__(self) -> None:
        self.module = __name__.split(".")[0]
        self.package = mw.addonManager.addonFromModule(__name__)
        self.caps = compat.detect()
        self.probe_failed: set[str] = set()
        self.registered = False
        self.review_ground: str | None = None
        self.dash_gen = 0
        self.timings: dict[str, Any] = {}
        self.review = review_ui.ReviewUI(self.package, self.config, self.log)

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
        mw.addonManager.set_config_help_action(self.module, self.config_help)
        self.log(
            f"version={self.caps.version} tested={self.caps.in_tested_range} allowed={sorted(self.caps.allowed)}"
            f" missing={self.caps.missing_hooks} conflicts={self.caps.conflicts}"
        )
        if self.caps.conflicts:
            gui_hooks.main_window_did_init.append(self._warn_conflicts)
        self._add_about_action()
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
        reviewer = self._is_active("reviewer") and "review_extras" in self.caps.allowed
        self.review.sync(reviewer, self._is_active("theme"))
        self.log(
            f"active={[f.name for f in self.active()]} review_extras={sorted(self.review.on)}"
            f" hooks_registered={self.registered}"
        )

    def refresh_screens(self) -> None:
        """Redraw the toolbar and the current main screen so CSS changes take effect."""
        if mw.col is None:
            return
        mw.toolbar.draw()
        mw.reset()
        # mw.reset() only marks the deck browser and overview for a refresh when the main window has focus;
        # a kill switch saved from the config dialog must redraw the screen now.
        if mw.state == "deckBrowser":
            mw.deckBrowser.refresh()
        elif mw.state == "overview":
            mw.overview.refresh()

    def on_config_updated(self, _conf: Any) -> None:
        """Kill switches: re-evaluate features after the config dialog saved."""
        self.sync_hooks()
        if not self._is_active("reviewer"):
            self.review_ground = None
        self.refresh_screens()
        self.review.push()
        self._push_card_style()

    def _card_code_on(self) -> bool:
        """S4c code blocks: their own switch (default off), on the review screen the reviewer feature owns."""
        return self._is_active("reviewer") and card_style.wanted(self.config())

    def _push_card_style(self) -> None:
        """Add or remove the code-block stylesheet on the card page shown now (the switch takes effect live)."""
        web = getattr(getattr(mw, "reviewer", None), "web", None)
        if mw.state != "review" or web is None:
            return
        url = f"/_addons/{self.package}/{card_style.CSS}" if self._card_code_on() else None
        web.eval(card_style.toggle_js(url))

    def _warn_conflicts(self) -> None:
        """One-time, non-blocking notice per conflicting add-on (remembered in this add-on's config)."""
        conf = self.config()
        shown = list(conf.get("notices_shown", []))
        new = [c for c in self.caps.conflicts if c not in shown]
        self.log(f"conflicts={self.caps.conflicts} stepped_back={self.caps.stepped_back} notice={bool(new)}")
        if not new:
            return
        steps = "".join(i18n.t(STEP_BACK_NOTICES[f]) for f in self.caps.stepped_back if f in STEP_BACK_NOTICES)
        tooltip(i18n.t("notice", names=", ".join(new)) + steps, period=8000)
        conf["notices_shown"] = shown + new
        mw.addonManager.writeConfig(self.module, conf)

    # about ---------------------------------------------------------------------------------
    def about_text(self) -> str:
        """Honest version line: this add-on's version (its manifest) and the running Anki."""
        try:
            manifest = json.loads((Path(__file__).parent / "manifest.json").read_text(encoding="utf-8"))
            version = str(manifest.get("human_version", "unknown"))
        except (OSError, ValueError):
            version = "unknown"
        heat = ["heatmap"] if self._heatmap_on(self.config()) else []
        code = ["card_code_blocks"] if self._card_code_on() else []
        active = ", ".join([f.name for f in self.active()] + heat + sorted(self.review.on) + code) or i18n.t("none")
        tested = i18n.t("yes" if self.caps.in_tested_range else "no")
        lines = [
            f"Anki TiPunchLabs UI {version}",
            i18n.t("about_anki", anki=aqt.appVersion, tested=tested),
            i18n.t("about_active", active=active),
        ]
        if self.caps.conflicts:
            lines.append(i18n.t("about_conflicts", names=", ".join(self.caps.conflicts)))
        if self.caps.stepped_back:
            lines.append(i18n.t("about_stepped_back", features=", ".join(self.caps.stepped_back)))
        return "\n".join(lines)

    def config_help(self) -> str:
        """The config dialog's help in Anki's interface language (config.fr.md for French, config.md otherwise)."""
        folder = Path(__file__).parent
        path = folder / "config.fr.md" if i18n.current() == "fr" else folder / "config.md"
        try:
            return path.read_text(encoding="utf-8")
        except OSError:
            return ""

    def _add_about_action(self) -> None:
        action = QAction(i18n.t("menu_about"), mw)
        qconnect(action.triggered, lambda: showInfo(self.about_text(), title="Anki TiPunchLabs UI"))
        mw.form.menuTools.addAction(action)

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
            if feature.name == "reviewer" and isinstance(context, Reviewer) and card_style.wanted(self.config()):
                web_content.head += card_style.link_html(f"/_addons/{self.package}/{card_style.CSS}")
            if feature.name == "reviewer" and isinstance(context, ReviewerBottomBar) and self.review_ground:
                web_content.head += f"<script>{ground.apply_js(self.review_ground)}</script>"
            sels = feature.probes.get(type(context).__name__)
            if sels:
                expected[feature.name] = list(sels)
        self.review.inject(web_content, context)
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

    def _heatmap_on(self, conf: dict[str, Any]) -> bool:
        """The heatmap is a deck-screen block: its own switch, and not stepped back for Review Heatmap."""
        return self._is_active("deck_screen") and bool(conf.get(HEATMAP_SWITCH, True)) and "heatmap" in self.caps.allowed

    def on_state_change(self, new_state: str, _old_state: str) -> None:
        """Keep the toolbar's current-screen marker in step with the main window (theme feature only);
        outside review the toolbar returns to the theme ground (R8)."""
        if new_state != "review" and self.review_ground is not None:
            self.review_ground = None
            self._push_ground()
        if self._is_active("theme") and mw.toolbar and mw.toolbar.web:
            mw.toolbar.web.eval(self._state_js(new_state))
        self.review.on_state_change(new_state)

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
        """Dashboard (deck_screen feature only): header, tiles and deck card title from native figures; the
        pulled 7-day indicators are filled in by a background query."""
        if not self._is_active("deck_screen") or mw.col is None:
            return
        t0 = time.perf_counter()
        conf = self.config()
        col = mw.col
        tree = col.sched.deck_due_tree()
        tops = [(int(n.deck_id), n.name) for n in tree.children]
        new = sum(n.new_count for n in tree.children)
        learn = sum(n.learn_count for n in tree.children)
        review = sum(n.review_count for n in tree.children)
        today = adapters.studied_today(col)
        current, current_name = self.study_target(tree, int(col.decks.get_current_id()))
        fig = dashboard.Figures(
            new=new,
            learning=learn,
            review=review,
            studied_cards=today.cards,
            studied_seconds=today.seconds,
            decks=len(tops),
            current_deck=current_name,
            current_deck_id=int(current) if current_name is not None else None,
        )
        labels = self.labels()
        want = [key for cfg, key in EXTRA_SWITCHES.items() if conf.get(cfg, True)]
        content.tree = dashboard.caption(labels) + content.tree
        content.stats += dashboard.stats(fig, labels, tiles=conf.get("deck_screen_today_block", True))
        content.stats += dashboard.extras_placeholder(want, labels)
        heat = self._heatmap_on(conf)
        if heat:
            content.stats += dashboard.heatmap_placeholder(labels)
        self.timings["render_main_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        self.timings["render_budget_ms"] = RENDER_BUDGET_MS
        if want or heat:
            self._query_extras(set(want) | ({"heatmap"} if heat else set()), new + learn + review, tops, labels)

    @classmethod
    def study_target(cls, tree: Any, current: int) -> tuple[int, str | None]:
        """Deck the primary action studies: the current deck when the list shows it, otherwise (a fresh profile
        selects the hidden Default deck) the first top-level deck with cards due, else the first one."""
        shown = cls._deck_nodes(tree)
        name = next((n for did, n in shown if did == current), None)
        if name is not None:
            return current, name
        tops = list(tree.children)
        due = [n for n in tops if n.new_count + n.learn_count + n.review_count] or tops
        return (int(due[0].deck_id), due[0].name) if due else (current, None)

    @staticmethod
    def _deck_nodes(tree: Any) -> list[tuple[int, str]]:
        """Every deck shown in the tree (id, full name)."""
        out: list[tuple[int, str]] = []

        def walk(node: Any, prefix: str) -> None:
            for child in node.children:
                name = f"{prefix}::{child.name}" if prefix else child.name
                out.append((int(child.deck_id), name))
                walk(child, name)

        walk(tree, "")
        return out

    def labels(self) -> dashboard.Labels:
        """Anki's own translations where one exists; the add-on's own strings in Anki's interface language."""
        own = {k: i18n.t(k) for k in dashboard.OWN_LABELS}
        try:
            native = {
                "due": tr.decks_review_header(),
                "new": tr.actions_new(),
                "learning": tr.decks_learn_header(),
                "studied": tr.statistics_today_title(),
                "study": tr.decks_study(),
            }
        except AttributeError:
            native = {}
        return dashboard.Labels(**own, **native)

    def _query_extras(self, want: set[str], due: int, tops: list[tuple[int, str]], labels: dashboard.Labels) -> None:
        """Compute the pulled indicators and the heatmap off the UI thread (the heatmap's HTML too); drop stale
        results (a newer render)."""
        self.dash_gen += 1
        gen = self.dash_gen
        order = [k for k in dashboard.EXTRAS_KEYS if k in want]
        heat = "heatmap" in want

        def op(col: Any) -> tuple[indicators.Extras, str]:
            t0 = time.perf_counter()
            ex = indicators.compute(col, want, due, tops)
            block = dashboard.heatmap(ex.heatmap, labels) if heat else ""
            ex.timings_ms["total"] = round((time.perf_counter() - t0) * 1000, 2)
            return ex, block

        def fill(block: str, block_id: str) -> None:
            if gen != self.dash_gen or mw.col is None or mw.state != "deckBrowser":
                return
            mw.deckBrowser.web.eval(dashboard.replace_js(block, block_id))

        def success(res: tuple[indicators.Extras, str]) -> None:
            ex, heat_block = res
            self.timings["extras_ms"] = ex.timings_ms
            self.timings["extras_budget_ms"] = EXTRAS_BUDGET_MS
            if ex.timings_ms.get("total", 0) > EXTRAS_BUDGET_MS:
                self.log(f"indicators over budget: {ex.timings_ms}")
            if order:
                fill(dashboard.extras(ex, order, labels), dashboard.EXTRAS_ID)
            if heat:
                fill(heat_block, dashboard.HEATMAP_ID)

        def failure(exc: Exception) -> None:
            self.log(f"indicators failed: {exc!r}")
            if order:
                fill(dashboard.extras(None, order, labels, failed=True), dashboard.EXTRAS_ID)
            if heat:
                fill(dashboard.heatmap(None, labels, failed=True), dashboard.HEATMAP_ID)

        QueryOp(parent=mw, op=op, success=success).failure(failure).run_in_background()

    def on_js_message(self, handled: tuple[bool, Any], message: str, _context: Any) -> tuple[bool, Any]:
        """Probe and ground channels. Card JavaScript can call pycmd too, so payloads are validated strictly."""
        if message.startswith(ground.PREFIX):
            rgb = ground.parse(message)
            if rgb is not None and self._is_active("reviewer") and mw.state == "review":
                self.on_ground_report(rgb)
            return (True, None)
        if self.review.on_message(message, _context):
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
