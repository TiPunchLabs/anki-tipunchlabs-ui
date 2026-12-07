"""XTEST input and screenshots, bound to the private display :72 only."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

from Xlib import XK, X, display
from Xlib.ext import xtest

from harness.paths import DISPLAY

_KEYSYM_ALIASES = {
    " ": "space",
    "space": "space",
    "enter": "Return",
    "return": "Return",
    "tab": "Tab",
    "esc": "Escape",
    "escape": "Escape",
    "*": "asterisk",
    "ctrl": "Control_L",
    "shift": "Shift_L",
    "alt": "Alt_L",
}


class X72:
    """XTEST driver that refuses to act on any display other than :72."""

    def __init__(self) -> None:
        self.d = display.Display(DISPLAY)
        self._assert_display()

    def _assert_display(self) -> None:
        name = self.d.get_display_name()
        if name != DISPLAY:
            raise RuntimeError(f"refusing to inject input on display {name!r}")
        if not self.d.has_extension("XTEST"):
            raise RuntimeError("XTEST missing on :72")

    def _keycode(self, key: str) -> int:
        sym_name = _KEYSYM_ALIASES.get(key.lower(), key) if len(key) > 1 or key in _KEYSYM_ALIASES else key
        keysym = XK.string_to_keysym(sym_name)
        if keysym == 0:
            raise ValueError(f"unknown key {key!r}")
        code = self.d.keysym_to_keycode(keysym)
        if code == 0:
            raise ValueError(f"no keycode for {key!r}")
        return code

    def key(self, combo: str, delay: float = 0.05) -> None:
        """Press a key or a `ctrl+1`-style combination through XTEST."""
        self._assert_display()
        parts = combo.split("+") if combo != "+" else ["+"]
        codes = [self._keycode(p) for p in parts]
        needs_shift = combo == "*"
        if needs_shift:
            codes = [self._keycode("shift"), *codes]
        for c in codes:
            xtest.fake_input(self.d, X.KeyPress, c)
            self.d.sync()
            time.sleep(delay)
        for c in reversed(codes):
            xtest.fake_input(self.d, X.KeyRelease, c)
            self.d.sync()
            time.sleep(delay)

    def move(self, x: int, y: int) -> None:
        """Move the pointer to absolute screen coordinates."""
        self._assert_display()
        xtest.fake_input(self.d, X.MotionNotify, x=int(x), y=int(y))
        self.d.sync()
        time.sleep(0.05)

    def click(self, x: int, y: int, button: int = 1) -> None:
        """Move then click a mouse button."""
        self.move(x, y)
        xtest.fake_input(self.d, X.ButtonPress, button)
        self.d.sync()
        time.sleep(0.05)
        xtest.fake_input(self.d, X.ButtonRelease, button)
        self.d.sync()
        time.sleep(0.05)

    def drag(self, x0: int, y0: int, x1: int, y1: int, steps: int = 20) -> None:
        """Press at (x0, y0), move in steps, release at (x1, y1)."""
        self.move(x0, y0)
        xtest.fake_input(self.d, X.ButtonPress, 1)
        self.d.sync()
        time.sleep(0.15)
        for i in range(1, steps + 1):
            self.move(x0 + (x1 - x0) * i // steps, y0 + (y1 - y0) * i // steps)
            time.sleep(0.03)
        time.sleep(0.15)
        xtest.fake_input(self.d, X.ButtonRelease, 1)
        self.d.sync()
        time.sleep(0.1)

    def focused_window_name(self) -> str:
        """Return the WM name of the window holding X input focus (diagnostic)."""
        w = self.d.get_input_focus().focus
        try:
            return str(w.get_wm_name())
        except Exception:  # noqa: BLE001 - focus may be PointerRoot/None (ints)
            return repr(w)


def screenshot(path: Path) -> None:
    """Capture the whole :72 root window with ImageMagick `import`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["import", "-display", DISPLAY, "-window", "root", str(path)],
        check=True,
        timeout=30,
    )
