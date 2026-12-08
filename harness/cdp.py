"""Minimal Chrome DevTools Protocol client for the disposable instance's QtWebEngine pages.

Read-only use: evaluate expressions to inspect DOM, computed styles and element geometry. Inputs go
through XTEST (harness.x11) so they follow Anki's real Qt shortcut and focus paths.
"""

from __future__ import annotations

import itertools
import json
import time
import urllib.request
from typing import Any

import websocket


def list_pages(port: int) -> list[dict[str, Any]]:
    """Return the DevTools target list (one entry per webview page)."""
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5) as resp:
        return json.loads(resp.read())


def wait_for_devtools(port: int, timeout: float = 60) -> list[dict[str, Any]]:
    """Poll until the DevTools endpoint answers."""
    end = time.time() + timeout
    while time.time() < end:
        try:
            return list_pages(port)
        except OSError:
            time.sleep(0.5)
    raise TimeoutError("DevTools endpoint did not come up")


class Page:
    """A DevTools websocket session on one page."""

    _ids = itertools.count(1)

    def __init__(self, ws_url: str) -> None:
        self.ws = websocket.create_connection(ws_url, timeout=15, suppress_origin=True)

    def call(self, method: str, **params: Any) -> dict[str, Any]:
        """Send one CDP command and return its result."""
        msg_id = next(self._ids)
        self.ws.send(json.dumps({"id": msg_id, "method": method, "params": params}))
        while True:
            data = json.loads(self.ws.recv())
            if data.get("id") == msg_id:
                if "error" in data:
                    raise RuntimeError(f"CDP {method}: {data['error']}")
                return data["result"]

    def eval(self, expression: str) -> Any:
        """Evaluate a JS expression and return its JSON value."""
        res = self.call("Runtime.evaluate", expression=expression, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in res:
            raise RuntimeError(f"JS error: {res['exceptionDetails']}")
        return res["result"].get("value")

    def close(self) -> None:
        """Close the websocket."""
        self.ws.close()


def pages_by_role(port: int) -> dict[str, dict[str, Any]]:
    """Map Anki's main-window webviews to roles using a DOM probe on each target."""
    roles: dict[str, dict[str, Any]] = {}
    for target in list_pages(port):
        if target.get("type") != "page" or "webSocketDebuggerUrl" not in target:
            continue
        p = Page(target["webSocketDebuggerUrl"])
        try:
            probe = p.eval(
                "(() => { const b = document.body; if (!b) return 'none';"
                " const g = id => document.getElementById(id);"
                " if (g('decks') && g('browse')) return 'toolbar';"
                " if (g('qa')) return 'reviewer';"
                " if (document.querySelector('tr.deck')) return 'deckbrowser';"
                " if (g('study') || document.querySelector('.congrats, #congrats')) return 'overview';"
                " if (g('outer')) return 'bottom';"
                " if (document.querySelector('.amu-help')) return 'help';"
                " return 'other:' + location.pathname; })()"
            )
            target["h"] = p.eval("window.innerHeight")
        except Exception as exc:  # noqa: BLE001 - diagnostic mapping only
            probe = f"error:{exc}"
        finally:
            p.close()
        target["role"] = probe
        roles.setdefault(str(probe), target)
    return roles
