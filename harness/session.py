"""One disposable Anki run: base, preflighted launch, XTEST input, DevTools probes, clean quit, snapshot."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from Xlib import X

from harness import base as basemod
from harness import cdp, launch, snapshot
from harness.paths import DRIVER_SRC, RUNS_EVIDENCE
from harness.x11 import X72, screenshot

PROBE_PAGES = """(() => {
  const r = document.body ? document.body.getBoundingClientRect() : null;
  return {sx: window.screenX, sy: window.screenY, w: window.innerWidth, h: window.innerHeight};
})()"""


class Session:
    """Disposable instance on its own base; inputs via XTEST on :72, observations via DevTools."""

    def __init__(
        self,
        run: str,
        fixture: Path | None,
        addons: dict[str, Path] | None = None,
        theme: str = "light",
        version: str = "26.09.5",
        devtools_port: int = 9372,
        size: tuple[int, int] = (1280, 800),
        reuse_base: Path | None = None,
        driver: bool = False,
        lang: str = "en_US",
    ) -> None:
        self.run = run
        self.out = RUNS_EVIDENCE / run
        self.out.mkdir(parents=True, exist_ok=True)
        launch.start_xvfb()
        if driver:
            addons = {**(addons or {}), "amu_s2_driver": DRIVER_SRC}
        self.base = reuse_base or basemod.make_base(run, fixture, addons, theme, lang)
        self.driver_dir = (self.out / "driver") if driver else None
        if self.driver_dir:
            self.driver_dir.mkdir(exist_ok=True)
        self._cmd = 0
        self.key = basemod.new_key(run)
        self.version = version
        self.theme = theme
        self.port = devtools_port
        self.size = size
        self.proc: launch.AnkiProcess | None = None
        self.x = X72()
        self.steps: list[dict[str, Any]] = []
        (self.out / "base-listing-initial.txt").write_text("\n".join(basemod.listing(self.base)) + "\n")

    # lifecycle -------------------------------------------------------------------------------
    def __enter__(self) -> Session:
        return self

    def __exit__(self, *exc: object) -> None:
        if self.proc is not None and self.proc.alive():
            self.log("cleanup: instance alive at exit; SIGTERM by recorded PID")
            self.proc.terminate()
            self.proc.wait(40)

    def start(self, timeout_s: int = 1800) -> None:
        """Preflight and start Anki, then wait for the deck browser and size the window."""
        env = {"ANKI_BASE": str(self.base), "ANKI_SINGLE_INSTANCE_KEY": self.key}
        if self.driver_dir:
            env["AMU_DRIVER_DIR"] = str(self.driver_dir)
        self.proc = launch.start_anki(self.run, self.version, self.port, timeout_s, env_source=env)
        cdp.wait_for_devtools(self.port, timeout=120)
        self.wait_for(lambda: "deckbrowser" in self.roles(), 90, "deck browser")
        self.place_main_window()
        time.sleep(1.5)

    def quit(self, timeout: float = 90) -> int:
        """Quit through Ctrl+Q on the main window; fall back to SIGTERM by recorded PID."""
        assert self.proc is not None
        self.log("before-quit")
        extra = [n for n in self.window_titles() if not n.endswith("- Anki")]
        if extra:
            raise RuntimeError(f"windows other than the main window are open before quit: {extra}")
        self.pointer_home()
        self.x.key("ctrl+q")
        code = self.proc.wait(timeout)
        if code is None:
            self.log("quit-timeout; SIGTERM by PID")
            self.proc.terminate()
            code = self.proc.wait(30)
        self.log(f"exited code={code}")
        return -999 if code is None else code

    def snapshot(self, label: str) -> dict[str, Any]:
        """Snapshot the profile after exit (refuses while the process is alive)."""
        if self.proc is not None and self.proc.alive():
            raise RuntimeError("snapshot refused: instance still running")
        doc = snapshot.take(self.base / basemod.PROFILE, self.out / f"snapshot-{label}.json")
        return doc

    def drive(self, op: str, timeout: float = 30, **args: Any) -> dict[str, Any]:
        """Send one command to the harness driver add-on and wait for its answer."""
        assert self.driver_dir is not None, "driver not installed in this session"
        self._cmd += 1
        name = f"cmd-{self._cmd:04d}.json"
        tmp = self.driver_dir / f".{name}.tmp"
        tmp.write_text(json.dumps({"op": op, **args}))
        tmp.rename(self.driver_dir / name)  # atomic: the driver never sees a half-written command
        out = self.driver_dir / name.replace("cmd-", "out-")
        end = time.time() + timeout
        while time.time() < end:
            if out.exists():
                try:
                    res = json.loads(out.read_text())
                except ValueError:
                    time.sleep(0.1)
                    continue
                self.log("driver", op=op, args=args, result=res)
                if not res.get("ok"):
                    raise RuntimeError(f"driver op {op} failed: {res}")
                return res
            time.sleep(0.2)
        raise TimeoutError(f"driver op {op} timed out")

    # window and geometry -----------------------------------------------------------------
    def _top_windows(self) -> list[Any]:
        root = self.x.d.screen().root
        wins = []
        for w in root.query_tree().children:
            try:
                name = w.get_wm_name()
                attrs = w.get_attributes()
            except Exception:  # noqa: BLE001 - windows can vanish
                continue
            if name and attrs.map_state == X.IsViewable:
                wins.append(w)
        return wins

    def main_window(self) -> Any:
        """Return the X window of the Anki main window (title '<profile> - Anki')."""
        for w in self._top_windows():
            if str(w.get_wm_name()).endswith("- Anki"):
                return w
        raise RuntimeError("main window not found")

    def place_main_window(self) -> None:
        """Move/resize the main window (no window manager on :72, so the request applies directly)."""
        w = self.main_window()
        w.configure(x=0, y=0, width=self.size[0], height=self.size[1])
        self.x.d.sync()
        time.sleep(1.0)

    def window_by_title(self, title: str) -> Any | None:
        """Return the viewable top-level X window with this exact title, or None."""
        for w in self._top_windows():
            if str(w.get_wm_name()) == title:
                return w
        return None

    def window_rect(self, w: Any) -> tuple[int, int, int, int]:
        """Screen rectangle (x, y, width, height) of a top-level X window."""
        geo = w.get_geometry()
        tr = w.translate_coords(self.x.d.screen().root, 0, 0)
        return -tr.x, -tr.y, geo.width, geo.height

    def set_size(self, width: int, height: int) -> None:
        """Change the main window size (V2 checks at several sizes)."""
        self.size = (width, height)
        self.place_main_window()

    def pointer_home(self) -> None:
        """Park the pointer at the main window's top-right blank corner so it keeps X focus."""
        self.x.move(self.size[0] - 12, 30)

    # DevTools --------------------------------------------------------------------------------
    def roles(self) -> dict[str, dict[str, Any]]:
        """Map page roles to DevTools targets."""
        try:
            return cdp.pages_by_role(self.port)
        except OSError:
            return {}

    def page(self, role: str) -> cdp.Page:
        """Open a DevTools session on the page currently holding `role`."""
        roles = self.roles()
        if role not in roles:
            raise KeyError(f"no page with role {role}; have {list(roles)}")
        return cdp.Page(roles[role]["webSocketDebuggerUrl"])

    def eval(self, role: str, expr: str) -> Any:
        """Evaluate JS on a page by role."""
        p = self.page(role)
        try:
            return p.eval(expr)
        finally:
            p.close()

    def wait_for(self, cond: Any, timeout: float, what: str) -> None:
        """Poll `cond()` until true or raise."""
        end = time.time() + timeout
        while time.time() < end:
            try:
                if cond():
                    return
            except Exception:  # noqa: BLE001 - pages reload while we poll
                pass
            time.sleep(0.3)
        raise TimeoutError(f"timeout waiting for {what}")

    def page_origin(self, role: str) -> tuple[int, int]:
        """Screen origin of a webview: toolbar, main web and bottom bar are stacked full-width.

        QtWebEngine reports window.screenX/Y as 0, so origins come from the X geometry of the main
        window and the inner heights of the three pages.
        """
        roles = self.roles()
        geo = self.main_window().get_geometry()
        tr = self.main_window().translate_coords(self.x.d.screen().root, 0, 0)
        wx, wy = -tr.x, -tr.y
        bottom_h = roles["bottom"]["h"] if "bottom" in roles else 0
        main_role = next(r for r in roles if r in ("reviewer", "deckbrowser", "overview"))
        main_h = roles[main_role]["h"]
        toolbar_h = roles["toolbar"]["h"] if "toolbar" in roles else 0
        main_y = wy + geo.height - bottom_h - main_h
        if role == "bottom":
            return wx, wy + geo.height - bottom_h
        if role == "toolbar":
            return wx, main_y - toolbar_h
        return wx, main_y

    def element_screen_xy(self, role: str, selector: str) -> tuple[int, int]:
        """Screen coordinates of the centre of the first element matching `selector` on a page."""
        r = self.eval(
            role,
            "(() => { const e = document.querySelector(%s); if (!e) return null;"
            " e.scrollIntoView({block: 'center'}); const b = e.getBoundingClientRect();"
            " return {x: b.left + b.width / 2, y: b.top + b.height / 2}; })()" % json.dumps(selector),
        )
        if r is None:
            raise KeyError(f"{selector} not found on {role}")
        ox, oy = self.page_origin(role)
        return int(ox + r["x"]), int(oy + r["y"])

    # evidence --------------------------------------------------------------------------------
    def shot(self, name: str) -> Path:
        """Screenshot of the whole :72 screen into the run folder."""
        p = self.out / "screens" / f"{name}.png"
        screenshot(p)
        return p

    def window_titles(self) -> list[str]:
        """Titles of all viewable top-level windows on :72 (error dialogs would appear here)."""
        return sorted(str(w.get_wm_name()) for w in self._top_windows())

    def log(self, event: str, **data: Any) -> None:
        """Append a step record to the run's step log, with the viewable window titles."""
        try:
            data.setdefault("windows", self.window_titles())
        except Exception:  # noqa: BLE001 - windows can vanish while listing
            data.setdefault("windows", "unavailable")
        rec = {"t": time.strftime("%H:%M:%S"), "event": event, **data}
        self.steps.append(rec)
        with (self.out / "steps.jsonl").open("a") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
