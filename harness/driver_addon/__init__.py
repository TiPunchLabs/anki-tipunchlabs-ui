"""Harness driver add-on (test-only, never shipped). Used in scenarios 1, 6 and 8 and the probe check only.

Polls a command folder given by AMU_DRIVER_DIR and performs Qt-level actions through the same
functions the native dialogs call: Preferences theme combo, ConfigEditor save (writeConfig + the
add-on's config-updated action), Add-ons dialog toggle and delete, a window's close() (what a window
manager's close button does; :72 has none). It never writes to the collection; S3b reads card and
collection state to observe what native shortcuts did.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import aqt
from aqt import gui_hooks, mw
from aqt.qt import QTimer

INBOX = Path(os.environ.get("AMU_DRIVER_DIR", "")) if os.environ.get("AMU_DRIVER_DIR") else None
_timer: QTimer | None = None


def _state() -> dict:
    mgr = mw.addonManager
    return {
        "state": mw.state,
        "theme": int(mw.pm.theme()) if mw.pm else None,
        "addons": {d: mgr.isEnabled(d) for d in mgr.allAddons()},
    }


def _prefs_theme(index: int) -> dict:
    dlg = aqt.dialogs.open("Preferences", mw)
    dlg.form.theme.setCurrentIndex(index)
    dlg.accept()
    return {"theme_index": index}


def _write_config(addon: str, conf: dict) -> dict:
    mgr = mw.addonManager
    mgr.writeConfig(addon, conf)
    act = mgr.configUpdatedAction(addon)
    if act:
        act(conf)
    return {"written": True, "action_called": bool(act)}


def _add_probe_selector(feature: str, context: str, selector: str) -> dict:
    """Test-only: add a selector the page cannot have to one feature's probe (forced fallback)."""
    import sys

    feats = sys.modules["anki_modern_ui.features"]
    f = next(x for x in feats.ALL if x.name == feature)
    f.probes[context] = (*f.probes.get(context, ()), selector)
    return {"feature": feature, "context": context, "probes": list(f.probes[context])}


def _controller_state() -> dict:
    """Test-only: the add-on controller's active features and probe failures."""
    import sys

    ctl = sys.modules["anki_modern_ui.main"].controller
    return {
        "active": [f.name for f in ctl.active()],
        "probe_failed": sorted(ctl.probe_failed),
        "conflicts": list(ctl.caps.conflicts),
        "stepped_back": list(getattr(ctl.caps, "stepped_back", [])),
        "timings": dict(getattr(ctl, "timings", {})),
        "notices_shown": list(ctl.config().get("notices_shown", [])),
    }


def _gl_state() -> dict:
    """Test-only: the rendering path Anki chose (profile video driver, Qt Quick graphics API, GL vendor env)."""
    out: dict = {}
    try:
        out["video_driver"] = str(mw.pm.video_driver())
    except Exception as exc:  # noqa: BLE001 - informative only
        out["video_driver"] = repr(exc)
    try:
        from PyQt6.QtQuick import QQuickWindow

        out["qquick_graphics_api"] = str(QQuickWindow.graphicsApi())
    except Exception as exc:  # noqa: BLE001 - informative only
        out["qquick_graphics_api"] = repr(exc)
    out["env"] = {
        k: os.environ.get(k)
        for k in (
            "QT_QUICK_BACKEND",
            "QTWEBENGINE_CHROMIUM_FLAGS",
            "LIBGL_ALWAYS_SOFTWARE",
            "__GLX_VENDOR_LIBRARY_NAME",
            "ANKI_SOFTWAREOPENGL",
        )
    }
    return out


def _card(cid: int) -> dict:
    """Test-only, read-only: scheduling state of one card and its note."""
    c = mw.col.get_card(cid)
    n = c.note()
    return {
        "cid": c.id,
        "nid": n.id,
        "notetype": n.note_type()["name"],
        "queue": c.queue,
        "type": c.type,
        "flags": c.user_flag(),
        "due": c.due,
        "tags": sorted(n.tags),
        "reps": c.reps,
    }


def _is_window(w: object) -> bool:
    """A visible top-level window other than the main window; tooltips and popups are not windows."""
    from aqt.qt import Qt

    return w.isVisible() and w is not mw and w.windowType() not in (Qt.WindowType.ToolTip, Qt.WindowType.Popup)


def _windows() -> list[str]:
    from aqt.qt import QApplication

    return sorted(w.windowTitle() for w in QApplication.topLevelWidgets() if _is_window(w))


def _review_state() -> dict:
    """Test-only, read-only: main window and reviewer state, current card, collection counts, open windows."""
    from aqt.qt import QApplication

    r = mw.reviewer
    out: dict = {
        "state": mw.state,
        "reviewer_state": getattr(r, "state", None) if mw.state == "review" else None,
        "auto_advance": bool(getattr(r, "auto_advance_enabled", False)),
        "revlog": mw.col.db.scalar("select count() from revlog"),
        "notes": mw.col.note_count(),
        "cards": mw.col.card_count(),
        "windows": _windows(),
        "popup": bool(QApplication.activePopupWidget()),
        "undo": mw.col.undo_status().undo,
        "last_ease": mw.col.db.scalar("select ease from revlog order by id desc limit 1"),
    }
    if mw.state == "review" and r.card is not None:
        out["card"] = _card(r.card.id)
    return out


def _close_window(title: str) -> dict:
    """Close one top-level window by title, through its close() (the window manager's close path)."""
    from aqt.qt import QApplication

    found = [w for w in QApplication.topLevelWidgets() if _is_window(w) and w.windowTitle() == title]
    for w in found:
        w.close()
    return {"closed": len(found), "windows": _windows()}


def _close_popup() -> dict:
    from aqt.qt import QApplication

    p = QApplication.activePopupWidget()
    if p is not None:
        p.close()
    return {"closed": p is not None}


def _deck_state() -> dict:
    """Test-only, read-only: main-window state, current deck, deck names and collapsed flags, windows."""
    from aqt.qt import QApplication

    col = mw.col
    cur = col.decks.get_current_id()
    return {
        "state": mw.state,
        "current": [int(cur), col.decks.name(cur)],
        "decks": sorted(n.name for n in col.decks.all_names_and_ids()),
        "collapsed": {d["name"]: bool(d.get("collapsed")) for d in col.decks.all() if "::" not in d["name"]},
        "windows": _windows(),
        "popup": bool(QApplication.activePopupWidget()),
        "revlog": col.db.scalar("select count() from revlog"),
    }


def _oracle() -> dict:
    """Test-only, read-only: Anki's own figures for the S3c indicators (Statistics backend and search)."""
    col = mw.col
    tree = col.sched.deck_due_tree()
    g = col._backend.graphs(search="", days=7)
    w = g.true_retention.week
    reviews = {k: v.learn + v.relearn + v.young + v.mature + v.filtered for k, v in g.reviews.count.items()}
    mature = []
    for n in tree.children:
        q = f'deck:"{n.name}"'
        mature.append([int(n.deck_id), len(col.find_cards(q + " prop:ivl>=21")), len(col.find_cards(q))])
    return {
        "due": [
            sum(c.new_count for c in tree.children),
            sum(c.learn_count for c in tree.children),
            sum(c.review_count for c in tree.children),
        ],
        "studied_today": col.studied_today(),
        "activity": [reviews.get(d, 0) for d in range(-6, 1)],
        "retention": [w.young_passed + w.mature_passed, w.young_failed + w.mature_failed],
        "mature": mature,
        "top_decks": [[int(n.deck_id), n.name] for n in tree.children],
        "current": int(col.decks.get_current_id()),
    }


def _trigger_menu(text: str) -> dict:
    """Trigger a Tools menu action by its text, after this handler returns (a modal must not block the poll)."""
    acts = [a for a in mw.form.menuTools.actions() if a.text() == text]
    if acts:
        QTimer.singleShot(100, acts[0].trigger)
    return {"found": len(acts)}


def _window_text(title: str) -> dict:
    """Test-only, read-only: the text a message box shows (showInfo uses a QMessageBox)."""
    from aqt.qt import QApplication

    found = [w for w in QApplication.topLevelWidgets() if _is_window(w) and w.windowTitle() == title]
    return {"found": len(found), "text": found[0].text() if found and hasattr(found[0], "text") else None}


def _install_package(path: str) -> dict:
    """Test-only: install an .ankiaddon through AddonManager.install, the call Tools > Add-ons > Install from file
    makes for each chosen file (without its file dialog); active after a restart, like the native flow."""
    res = mw.addonManager.install(path)
    fields = {k: getattr(res, k) for k in ("name", "conflicts", "compatible", "errmsg") if hasattr(res, k)}
    return {"type": type(res).__name__, **{k: sorted(v) if isinstance(v, set) else v for k, v in fields.items()}}


def _handle(cmd: dict) -> dict:
    op = cmd["op"]
    if op == "state":
        return _state()
    if op == "prefs_theme":
        return _prefs_theme(int(cmd["index"]))
    if op == "write_config":
        return _write_config(cmd["addon"], cmd["conf"])
    if op == "toggle_enabled":
        mw.addonManager.toggleEnabled(cmd["addon"], enable=bool(cmd["enable"]))
        return _state()
    if op == "delete_addon":
        mw.addonManager.deleteAddon(cmd["addon"])
        return {"deleted": cmd["addon"]}
    if op == "add_probe_selector":
        return _add_probe_selector(cmd["feature"], cmd["context"], cmd["selector"])
    if op == "controller_state":
        return _controller_state()
    if op == "gl_state":
        return _gl_state()
    if op == "review_state":
        return _review_state()
    if op == "card":
        return _card(int(cmd["cid"]))
    if op == "close_window":
        return _close_window(str(cmd["title"]))
    if op == "close_popup":
        return _close_popup()
    if op == "deck_state":
        return _deck_state()
    if op == "oracle":
        return _oracle()
    if op == "trigger_menu":
        return _trigger_menu(str(cmd["text"]))
    if op == "install_package":
        return _install_package(str(cmd["path"]))
    if op == "window_text":
        return _window_text(str(cmd["title"]))
    return {"error": f"unknown op {op}"}


def _poll() -> None:
    if INBOX is None:
        return
    for f in sorted(INBOX.glob("cmd-*.json")):
        try:
            cmd = json.loads(f.read_text())
        except ValueError:
            continue  # not fully written yet: next poll
        try:
            result = {"ok": True, "result": _handle(cmd)}
        except Exception as exc:  # noqa: BLE001 - report to the harness, never crash Anki
            result = {"ok": False, "error": repr(exc)}
        f.rename(f.with_suffix(".done"))
        out = INBOX / f.name.replace("cmd-", "out-")
        tmp = INBOX / f".{out.name}.tmp"
        tmp.write_text(json.dumps(result))
        tmp.rename(out)


def _start() -> None:
    global _timer
    _timer = QTimer(mw)
    _timer.timeout.connect(_poll)
    _timer.start(250)


if INBOX is not None:
    gui_hooks.main_window_did_init.append(_start)
