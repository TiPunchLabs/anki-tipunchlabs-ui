"""S4a review extras in a running Anki: toolbar trays, the `?` shortcut, the help dialog and the mark message.

Pure rules (switches, figures, help content) live in review_extras; this module wires them to documented hooks.
The controller calls `sync` whenever its features change and routes the shared hooks (content, JS messages,
state changes) here.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from aqt import gui_hooks, mw
from aqt.qt import QDialog, QKeySequence, QShortcut, QVBoxLayout, qconnect
from aqt.reviewer import ReviewerBottomBar
from aqt.toolbar import TopToolbar
from aqt.utils import tr
from aqt.webview import AnkiWebView, WebContent

from . import i18n
from . import review_extras as rx
from .data import adapters

TOOLBAR_CSS = ("web/review_extras.css",)
TOOLBAR_JS = ("web/review_extras.js",)
BAR_CSS = ("web/review_help_button.css",)
BAR_JS = ("web/review_help_button.js",)
HELP_CSS = ("web/fonts.css", "web/tokens.css", "web/review_help.css")
HELP_BUTTON_JS = "window.amuHelpButton && window.amuHelpButton();"
REMOVE_HELP_BUTTON_JS = "(function(){var b=document.getElementById('amu-help'); if (b) b.remove();})();"
HOOKS = (
    ("top_toolbar_will_set_left_tray_content", "_left_tray"),
    ("top_toolbar_will_set_right_tray_content", "_right_tray"),
    ("reviewer_did_show_question", "_on_card_shown"),
    ("reviewer_did_show_answer", "_on_card_shown"),
    ("operation_did_execute", "_on_op"),
)


class HelpContext:
    """webview_will_set_content context of the help dialog's page."""


class HelpDialog(QDialog):
    """Overlay listing the native shortcuts; Esc or closing returns the keyboard to the card."""

    def __init__(self, body: str, title: str, css: list[str]) -> None:
        super().__init__(mw)
        self.setWindowTitle(title)
        self.setObjectName("amuShortcutsHelp")
        self.web = AnkiWebView(parent=self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.web)
        self.web.stdHtml(body, css=css, context=HelpContext())
        geo = mw.geometry()
        w, h = min(900, geo.width() - 60), min(740, geo.height() - 40)
        self.setGeometry(geo.x() + (geo.width() - w) // 2, geo.y() + (geo.height() - h) // 2, w, h)
        qconnect(self.finished, self._on_finished)

    def _on_finished(self, _code: int) -> None:
        self.web.cleanup()
        if mw.state == "review":
            mw.activateWindow()
            mw.web.setFocus()


class ReviewUI:
    """Runtime of the four extras: which run, what they draw, how they react."""

    def __init__(self, package: str, conf: Callable[[], dict[str, Any]], log: Callable[[str], None]) -> None:
        self.package = package
        self.conf = conf
        self.log = log
        self.on: set[str] = set()
        self.hooked = False
        self.baseline: int | None = None
        self.shortcut: QShortcut | None = None
        self.dialog: HelpDialog | None = None

    # switches --------------------------------------------------------------------------------
    def sync(self, reviewer: bool, theme: bool) -> None:
        """Recompute the running extras; (un)register their hooks; bind `?` only while help runs in review."""
        self.on = rx.allowed(rx.wanted(self.conf()), reviewer, theme)
        want = bool(self.on)
        if want and not self.hooked:
            for hook, meth in HOOKS:
                getattr(gui_hooks, hook).append(getattr(self, meth))
        elif not want and self.hooked:
            for hook, meth in HOOKS:
                getattr(gui_hooks, hook).remove(getattr(self, meth))
        self.hooked = want
        self._bind_key()
        if mw.state == "review":
            self.push()
            # The help button follows its switch live (on again: back if the bar loaded the script at this review
            # entry; otherwise it appears at the next one).
            bottom = getattr(getattr(mw.reviewer, "bottom", None), "web", None)
            if bottom is not None:
                bottom.eval(HELP_BUTTON_JS if "shortcuts_help" in self.on else REMOVE_HELP_BUTTON_JS)

    def _bind_key(self) -> None:
        """`?` is a QShortcut of our own, enabled only while the help extra runs on the review screen; disabled,
        Qt skips it and the key reaches the page as natively (a type-in answer gets its `?`)."""
        enable = "shortcuts_help" in self.on and mw.state == "review"
        if self.shortcut is None and enable:
            self.shortcut = QShortcut(QKeySequence(rx.HELP_KEY), mw)
            self.shortcut.setAutoRepeat(False)
            qconnect(self.shortcut.activated, self.show_help)
        if self.shortcut is not None:
            self.shortcut.setEnabled(enable)

    # content ---------------------------------------------------------------------------------
    def inject(self, web_content: WebContent, context: Any) -> None:
        """Stylesheets and scripts of the running extras for this page (none on the card page)."""
        css: tuple[str, ...] = ()
        js: tuple[str, ...] = ()
        if isinstance(context, TopToolbar) and self.on & set(rx.TOOLBAR_EXTRAS):
            css, js = TOOLBAR_CSS, TOOLBAR_JS
        elif isinstance(context, ReviewerBottomBar) and "shortcuts_help" in self.on:
            css, js = BAR_CSS, BAR_JS
            label = f"{i18n.t('help_button')} ({rx.HELP_KEY})"
            web_content.head += f"<script>window.amuHelpLabel = {_js(label)};</script>"
        for rel in css:
            url = f"/_addons/{self.package}/{rel}"
            if url not in web_content.css:
                web_content.css.append(url)
        for rel in js:
            url = f"/_addons/{self.package}/{rel}"
            if url not in web_content.js:
                web_content.js.append(url)

    def _left_tray(self, items: list[str], _toolbar: Any) -> None:
        if "review_header" in self.on:
            items.append(rx.tray_html("left", "deck"))
        if "tag_chips" in self.on:
            items.append(rx.tray_html("left", "tags"))

    def _right_tray(self, items: list[str], _toolbar: Any) -> None:
        for extra, slot in (("review_header", "counts"), ("session_progress", "progress"), ("mark_star", "mark")):
            if extra in self.on:
                items.append(rx.tray_html("right", slot))

    # state -----------------------------------------------------------------------------------
    def on_state_change(self, new_state: str) -> None:
        """A review session starts when the review screen opens; leaving it clears the toolbar."""
        if new_state == "review":
            self.baseline = adapters.studied_today(mw.col).cards if mw.col is not None else 0
        else:
            self.baseline = None
            if self.dialog is not None:
                self.dialog.reject()
        self._bind_key()
        self.push()

    def _on_card_shown(self, _card: Any) -> None:
        self.push()

    def _on_op(self, _changes: Any, _handler: Any) -> None:
        if mw.state == "review":
            self.push()

    def state(self) -> dict[str, Any] | None:
        """What the toolbar shows now, from native figures; None outside review or without a card."""
        card = getattr(mw.reviewer, "card", None)
        if mw.state != "review" or card is None or mw.col is None or not self.on & set(rx.TOOLBAR_EXTRAS):
            return None
        col = mw.col
        show_counts = bool(col.get_config("dueCounts", True))  # Preferences: show remaining card count
        out: dict[str, Any] = {}
        if "review_header" in self.on:
            out["deck"] = col.decks.name(card.current_deck_id())
            out["counts"] = list(col.sched.counts()) if show_counts else None
        if "session_progress" in self.on and show_counts:
            if self.baseline is None:
                self.baseline = adapters.studied_today(col).cards
            p = rx.progress(adapters.studied_today(col).cards, self.baseline, col.sched.counts())
            out["progress"] = {
                "done": p.done,
                "remaining": p.remaining,
                "ratio": round(p.ratio, 4),
                "label": i18n.t("progress_title", done=p.done, total=p.total),
                "detail": i18n.t("progress_detail", done=p.done, remaining=p.remaining),
            }
        if "tag_chips" in self.on:
            chips = rx.tag_chips(list(col.get_note(card.nid).tags), star="mark_star" in self.on)
            if chips is not None:
                chips["title"] = i18n.t("tags_title", tags=chips["all"])
            out["tags"] = chips
        if "mark_star" in self.on:
            marked = col.get_note(card.nid).has_tag(rx.MARKED_TAG)
            out["mark"] = {"on": marked, "title": f"{tr.studying_mark_note()} (*)"}
        return out

    def push(self) -> None:
        """Send the current state to the toolbar (queued by Anki until the toolbar page has loaded)."""
        toolbar = getattr(mw, "toolbar", None)
        if toolbar is None or getattr(toolbar, "web", None) is None:
            return
        try:
            st = self.state()
        except Exception as exc:  # noqa: BLE001 - a display extra never breaks the review
            self.log(f"review extras state failed: {exc!r}")
            st = None
        toolbar.web.eval(rx.update_js(st))

    # messages --------------------------------------------------------------------------------
    def on_message(self, message: str, context: Any) -> bool:
        """Star click (toolbar) and help button (bottom bar). Card JavaScript can call pycmd too: a message
        counts only from the page it was drawn on, on the review screen, with its extra running."""
        if message == rx.MSG_MARK:
            if isinstance(context, TopToolbar) and "mark_star" in self.on and mw.state == "review":
                if getattr(mw.reviewer, "card", None) is not None:
                    mw.reviewer.toggle_mark_on_current_note()
                mw.web.setFocus()
            return True
        if message == rx.MSG_HELP:
            if isinstance(context, ReviewerBottomBar) and "shortcuts_help" in self.on and mw.state == "review":
                self.show_help()
            return True
        return False

    # help ------------------------------------------------------------------------------------
    def sections(self) -> list[tuple[str, list[tuple[str, str]]]]:
        """Help content from live sources: profile answer keys, the collection's flags, Anki's labels."""
        flags = [(f.index, f.label) for f in mw.flags.all()]
        return rx.help_sections(tr, mw.pm.get_answer_key, flags, i18n.t)

    def show_help(self) -> None:
        """Open the shortcuts overlay (one at a time)."""
        if "shortcuts_help" not in self.on or mw.state != "review":
            return
        if self.dialog is not None and self.dialog.isVisible():
            self.dialog.activateWindow()
            return
        body = rx.help_html(self.sections(), i18n.t("help_title"), i18n.t("help_note"), {"Space": tr.studying_space()})
        css = [f"/_addons/{self.package}/{rel}" for rel in HELP_CSS]
        self.dialog = HelpDialog(body, i18n.t("help_window"), css)
        qconnect(self.dialog.finished, lambda _c: setattr(self, "dialog", None))
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()
        self.dialog.web.setFocus()  # Esc reaches the dialog wherever it was opened from


def _js(value: str) -> str:
    import json

    return json.dumps(value, ensure_ascii=False)
