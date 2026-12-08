"""Capability gate: Anki version, hook presence and known conflicting add-ons -> enabled features."""

from __future__ import annotations

from dataclasses import dataclass, field

from anki.utils import int_version
from aqt import gui_hooks, mw

TESTED_MIN = 260900
TESTED_MAX = 261199  # 26.09.x tested; 26.11 betas are the watch item.

REQUIRED_HOOKS: dict[str, tuple[str, ...]] = {
    "theme": ("webview_will_set_content", "webview_did_receive_js_message", "state_did_change"),
    "deck_screen": (
        "webview_will_set_content",
        "deck_browser_will_render_content",
        "webview_did_receive_js_message",
        "state_did_change",
    ),
    "reviewer": ("webview_will_set_content", "webview_did_receive_js_message", "state_did_change"),
    # S4b calendar heatmap: a block of the deck screen, with its own step-back.
    "heatmap": (
        "webview_will_set_content",
        "deck_browser_will_render_content",
        "webview_did_receive_js_message",
        "state_did_change",
    ),
    # S4a review extras (session progress, header, shortcuts help, mark/star): they also need the reviewer.
    "review_extras": (
        "top_toolbar_will_set_left_tray_content",
        "top_toolbar_will_set_right_tray_content",
        "reviewer_did_show_question",
        "reviewer_did_show_answer",
        "operation_did_execute",
        "state_did_change",
    ),
}

KNOWN_CONFLICTS = {"1063901297": "Modern Stats Dashboard", "1771074083": "Review Heatmap"}
# Modern Stats Dashboard draws its own dashboard into the deck browser through the same hook: the deck screen
# steps back (native deck list, theme and reviewer unchanged) rather than stacking two dashboards. Review Heatmap
# (AnkiWeb 1771074083) draws its own heatmap there: only our heatmap steps back.
STEP_BACK = {"Modern Stats Dashboard": ("deck_screen",), "Review Heatmap": ("heatmap",)}


@dataclass
class Capabilities:
    """What this Anki offers, and which features may run."""

    version: int
    in_tested_range: bool
    missing_hooks: dict[str, list[str]] = field(default_factory=dict)
    conflicts: list[str] = field(default_factory=list)
    allowed: set[str] = field(default_factory=set)
    stepped_back: list[str] = field(default_factory=list)


def svelte_reviewer_enabled() -> bool:
    """The experimental Svelte reviewer (Anki #4289, flag SVELTE_REVIEWER from 26.11) replaces the page this
    add-on styles: when it is on, the reviewer feature stays off and the review screen native."""
    from anki.collection import ExperimentFlag

    flag = getattr(ExperimentFlag, "SVELTE_REVIEWER", None)
    if flag is None or mw.col is None:
        return False
    try:
        return bool(mw.col.experiment_enabled(flag))
    except Exception:  # noqa: BLE001 - unknown flag on this backend: treat as off
        return False


def detect() -> Capabilities:
    """Inspect the running Anki and decide which features are allowed."""
    ver = int_version()
    caps = Capabilities(version=ver, in_tested_range=TESTED_MIN <= ver <= TESTED_MAX)
    for feature, hooks in REQUIRED_HOOKS.items():
        missing = [h for h in hooks if not hasattr(gui_hooks, h)]
        if missing:
            caps.missing_hooks[feature] = missing
        else:
            caps.allowed.add(feature)
    if ver < TESTED_MIN:
        caps.allowed.clear()
    elif ver > TESTED_MAX:
        caps.allowed &= {"theme"}
    mgr = mw.addonManager
    for dir_name, label in KNOWN_CONFLICTS.items():
        if dir_name in mgr.allAddons() and mgr.isEnabled(dir_name):
            caps.conflicts.append(label)
    apply_step_back(caps)
    return caps


def apply_step_back(caps: Capabilities) -> None:
    """Withdraw the features that would collide with an enabled conflicting add-on."""
    for label in caps.conflicts:
        for feature in STEP_BACK.get(label, ()):
            if feature in caps.allowed:
                caps.allowed.discard(feature)
                caps.stepped_back.append(feature)
