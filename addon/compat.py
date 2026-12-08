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
}

KNOWN_CONFLICTS = {"1063901297": "Modern Stats Dashboard"}


@dataclass
class Capabilities:
    """What this Anki offers, and which features may run."""

    version: int
    in_tested_range: bool
    missing_hooks: dict[str, list[str]] = field(default_factory=dict)
    conflicts: list[str] = field(default_factory=list)
    allowed: set[str] = field(default_factory=set)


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
    return caps
