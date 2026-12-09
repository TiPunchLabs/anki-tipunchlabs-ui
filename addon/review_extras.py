"""S4a review extras: session progress, review header, shortcuts help and mark/star.

Each extra has its own top-level switch (a new key nested under `features` would be hidden by the `features`
dict an earlier version saved, Anki merging the config one level deep). An extra runs only while the reviewer
feature is active (its kill switch, the capability gate and the Svelte-reviewer step-back all return the review
screen to native), and the three drawn in the toolbar also need the theme, which owns the toolbar.

Nothing is added to the card page. The header, the progress and the star sit in the toolbar's own trays
(documented tray hooks), in the same row as the links, so the bar keeps its height and the card its viewport.
The help is a separate dialog opened by `?`, a key Anki 26.09.5 binds nowhere (reviewer, global and menu
shortcuts checked), and by a button in the bottom bar's left cell. Every figure is Anki's own: the deck of the
current card, the scheduler's queue counts (the numbers on Show answer), answers from today's revlog, the note's
`marked` tag; the star calls the reviewer's own Mark note action.

S4c adds the tag chips: the current note's tags, read-only, in the left tray after the deck. Off by default
(opt-in), unlike the S4a extras. The tags are sent as data and set as text, never as HTML.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

SWITCHES = {
    "session_progress": "review_session_progress",
    "review_header": "review_header",
    "shortcuts_help": "review_shortcuts_help",
    "mark_star": "review_mark_star",
    "tag_chips": "review_tag_chips",
}
OPT_IN = frozenset({"tag_chips"})  # off unless switched on; every other extra defaults on
TOOLBAR_EXTRAS = ("session_progress", "review_header", "mark_star", "tag_chips")
MAX_CHIPS = 3
MSG_MARK = "amu:review:mark"
MSG_HELP = "amu:review:help"
HELP_KEY = "?"
MARKED_TAG = "marked"


@dataclass(frozen=True)
class Progress:
    """Session progress from native figures: answers since the review screen opened, cards left in the queue."""

    done: int
    remaining: int

    @property
    def total(self) -> int:
        """Done plus remaining (the session as known now; learning cards may come back)."""
        return self.done + self.remaining

    @property
    def ratio(self) -> float:
        """Share done, 0..1."""
        return self.done / self.total if self.total else 0.0


def wanted(conf: dict[str, Any]) -> set[str]:
    """Extras switched on in the config (S4a extras default on, OPT_IN extras default off)."""
    return {name for name, key in SWITCHES.items() if conf.get(key, name not in OPT_IN)}


def allowed(want: set[str], reviewer: bool, theme: bool) -> set[str]:
    """Extras that may run: the reviewer must be active; the toolbar extras also need the theme."""
    if not reviewer:
        return set()
    return {e for e in want if theme or e not in TOOLBAR_EXTRAS}


def progress(studied_now: int, baseline: int, counts: tuple[int, int, int]) -> Progress:
    """Done = today's answers minus those counted when the review screen opened (undo removes its revlog row,
    so it counts down too); remaining = the scheduler's queue counts."""
    return Progress(max(0, studied_now - baseline), sum(counts))


def tag_chips(tags: list[str], star: bool, limit: int = MAX_CHIPS) -> dict[str, Any] | None:
    """The chips of a note's tags in the note's own order: hierarchical tags read `a / b`; `marked` is left to the
    star when the star is shown. At most `limit` chips, then a `+n` count; `all` lists every tag (tooltip).
    None when nothing is left to show."""
    shown = [t for t in tags if t and not (star and t.lower() == MARKED_TAG)]
    if not shown:
        return None
    names = [t.replace("::", " / ") for t in shown]
    return {"chips": names[:limit], "more": max(0, len(names) - limit), "all": ", ".join(names)}


def help_sections(
    tr: Any,
    answer_key: Callable[[int], str | None],
    flags: list[tuple[int, str]],
    own: Callable[[str], str],
) -> list[tuple[str, list[tuple[str, str]]]]:
    """The native reviewer and global shortcuts of Anki 26.09.5 with Anki's own labels (reviewer._shortcutKeys,
    reviewer._contextMenu, main.setupKeys). Answer keys come from the profile (they are configurable), flags
    from the collection's flag list. Keys not listed: Ctrl+: (debug console), the Korean-layout duplicates and `s`
    (Anki gives it no label). The long card group comes last, so the overlay's two columns balance."""
    with_dots = tr.actions_with_ellipsis
    answer = [
        (k, label)
        for ease, label in (
            (1, tr.studying_again()),
            (2, tr.studying_hard()),
            (3, tr.studying_good()),
            (4, tr.studying_easy()),
        )
        if (k := answer_key(ease))
    ]
    return [
        (
            own("help_answer"),
            [
                ("Space / Enter", tr.studying_show_answer()),
                *answer,
                ("u", tr.undo_undo()),
            ],
        ),
        (
            own("help_audio"),
            [
                ("r / F5", tr.actions_replay_audio()),
                ("5", tr.studying_pause_audio()),
                ("6", tr.studying_audio_5s()),
                ("7", tr.studying_audio_and5s()),
                ("Shift+V", tr.studying_record_own_voice()),
                ("v", tr.studying_replay_own_voice()),
                ("Shift+A", tr.actions_auto_advance()),
            ],
        ),
        (
            own("help_global"),
            [
                ("d", tr.actions_decks()),
                ("a", tr.actions_add()),
                ("b", tr.qt_misc_browse()),
                ("t", tr.qt_misc_stats()),
                ("y", tr.qt_misc_sync()),
                (HELP_KEY, own("help_title")),
            ],
        ),
        (
            own("help_card"),
            [
                ("e", tr.studying_edit()),
                ("m", tr.studying_more()),
                ("*", tr.studying_mark_note()),
                *((f"Ctrl+{i}", label) for i, label in flags),
                ("-", tr.studying_bury_card()),
                ("=", tr.studying_bury_note()),
                ("@", tr.actions_suspend_card()),
                ("!", tr.studying_suspend_note()),
                ("Ctrl+Alt+N", with_dots(action=tr.actions_forget_card())),
                ("Ctrl+Shift+D", with_dots(action=tr.actions_set_due_date())),
                ("Ctrl+Alt+E", with_dots(action=tr.actions_create_copy())),
                ("Ctrl+Delete", tr.studying_delete_note()),
                ("o", tr.actions_options()),
                ("i", tr.actions_card_info()),
                ("Ctrl+Alt+I", tr.actions_previous_card_info()),
            ],
        ),
    ]


def help_keys(sections: list[tuple[str, list[tuple[str, str]]]]) -> list[str]:
    """Every single key sequence the help lists ('a / b' rows split)."""
    out: list[str] = []
    for _title, rows in sections:
        for keys, _label in rows:
            for k in keys.split(" / "):
                out.append(k.strip())
    return out


def help_html(sections: list[tuple[str, list[tuple[str, str]]]], title: str, note: str, key_names: dict[str, str]) -> str:
    """Body of the help dialog: one hairline card per group, keys in mono (`key_names` gives Anki's own name of a
    key, e.g. Space in the interface language). Text is escaped."""
    import html

    parts = [f'<main class="amu-help"><h1>{html.escape(title)}</h1><div class="amu-help-grid">']
    for name, rows in sections:
        parts.append(f"<section><h2>{html.escape(name)}</h2><dl>")
        for keys, label in rows:
            kbd = "".join(f"<kbd>{html.escape(key_names.get(k.strip(), k.strip()))}</kbd>" for k in keys.split(" / "))
            parts.append(f"<dt>{kbd}</dt><dd>{html.escape(label)}</dd>")
        parts.append("</dl></section>")
    parts.append(f'</div><p class="amu-help-note">{html.escape(note)}</p></main>')
    return "".join(parts)


def tray_html(kind: str, extra: str) -> str:
    """Empty tray slot of one extra; review_extras.js fills it while the review screen is shown."""
    return f'<span class="amu-rv amu-rv-{extra}" data-amu-rv="{extra}" data-amu-tray="{kind}"></span>'


def update_js(state: dict[str, Any] | None) -> str:
    """JS that hands the review state (or None outside review) to the toolbar script."""
    return f"window.amuReview && window.amuReview.update({json.dumps(state, ensure_ascii=False)});"
