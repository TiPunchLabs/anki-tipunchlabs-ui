"""Owner demo: open a disposable Anki 26.09.5 with the POC add-on and fixture F on the laptop screen.

The instance lives entirely under scratch/ (own ANKI_BASE, own XDG dirs, unique single-instance key),
goes through the same launch preflight as the S2 harness, forces software rendering (Mesa GLX/EGL, lavapipe, Chromium --disable-gpu),
and is the only process this script ever signals (by its recorded PID).
Usage: uv run python -m harness.demo [--dry-run] [--theme light|dark]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from harness import base as basemod
from harness.paths import ADDON_SRC, ANKI_BINARIES, BASES_ROOT, FIXTURES, HOME, SCRATCH
from harness.preflight import run_preflight

VERSION = "26.09.5"
MONITOR = "eDP-1"
ADDON_NAME = "anki_modern_ui"
FIXTURE_F = FIXTURES / "F"
RUNS_ROOT = SCRATCH / "demo-runs"
ENV_PASSTHROUGH = ("HOME", "USER", "LOGNAME", "PATH", "SHELL", "XAUTHORITY", "XDG_RUNTIME_DIR")

# Software rendering on every path Anki 26.09.5 can take. `gldriver6=software` in the base makes
# aqt.setupGL pick VideoDriver.Software (QQuickWindow software API, Chromium --disable-gpu); the
# variables below also pin Qt, Chromium and glvnd to software or Mesa paths. This does not guarantee that
# no NVIDIA library or DRM node is touched (Anki loads libGL.so.1; Mesa may use the only DRM device).
SOFTWARE_ENV = {
    "QTWEBENGINE_CHROMIUM_FLAGS": "--disable-gpu",
    "QT_QUICK_BACKEND": "software",
    "ANKI_SOFTWAREOPENGL": "1",
    "LIBGL_ALWAYS_SOFTWARE": "1",
    "__GLX_VENDOR_LIBRARY_NAME": "mesa",
    "__EGL_VENDOR_LIBRARY_FILENAMES": "/usr/share/glvnd/egl_vendor.d/50_mesa.json",
    "VK_DRIVER_FILES": "/usr/share/vulkan/icd.d/lvp_icd.json",
    "VK_ICD_FILENAMES": "/usr/share/vulkan/icd.d/lvp_icd.json",
}

_MONITOR_LINE = re.compile(r"^\s*\d+:\s+\+?\*?\S+\s+(\d+)/\d+x(\d+)/\d+([+-]\d+)([+-]\d+)\s+(\S+)\s*$")
_ANKI_CMD = re.compile(r"(^|/)anki(\s|$)|/usr/local/share/anki/")


def parse_monitor(listmonitors: str, name: str) -> tuple[int, int, int, int] | None:
    """Return (x, y, width, height) of monitor `name` from `xrandr --listmonitors` output."""
    for line in listmonitors.splitlines():
        m = _MONITOR_LINE.match(line)
        if m and m.group(5) == name:
            w, h, x, y = (int(m.group(i)) for i in range(1, 5))
            return x, y, w, h
    return None


def build_env(base: Path, key: str, display: str, source: dict[str, str]) -> dict[str, str]:
    """Whitelisted environment of the demo instance: real X display, own XDG dirs, software rendering."""
    env = {k: source[k] for k in ENV_PASSTHROUGH if k in source}
    xdg_root = base.parent / f"{base.name}.xdg"
    env.update(
        {
            "DISPLAY": display,
            "QT_QPA_PLATFORM": "xcb",
            "ANKI_BASE": str(base),
            "ANKI_SINGLE_INSTANCE_KEY": key,
            "XDG_CACHE_HOME": str(xdg_root / "cache"),
            "XDG_CONFIG_HOME": str(xdg_root / "config"),
            "XDG_DATA_HOME": str(xdg_root / "data"),
            "PYTHONDONTWRITEBYTECODE": "1",
            "LANG": "C.UTF-8",
            **SOFTWARE_ENV,
        }
    )
    return env


def anki_processes() -> dict[int, str]:
    """Every running process whose command line looks like Anki (read-only /proc scan)."""
    found: dict[int, str] = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            cmd = (entry / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace").strip()
        except OSError:
            continue
        if cmd and _ANKI_CMD.search(cmd.split(" ", 1)[0]):
            found[int(entry.name)] = cmd
    return found


def descendants(pid: int) -> list[int]:
    """`pid` and all its live descendants, from /proc/*/stat parent links."""
    children: dict[int, list[int]] = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry / "stat").read_text()
        except OSError:
            continue
        ppid = int(stat.rsplit(")", 1)[1].split()[1])
        children.setdefault(ppid, []).append(int(entry.name))
    out, todo = [], [pid]
    while todo:
        p = todo.pop()
        out.append(p)
        todo.extend(children.get(p, []))
    return out


def is_ours(pid: int, base: Path) -> bool:
    """True only when `pid` is still the Anki process started on our own base (guards PID reuse)."""
    try:
        argv = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    except OSError:
        return False
    return str(base).encode() in argv


def place_on_monitor(
    pid: int, alive: Callable[[], bool], display: str, geom: tuple[int, int, int, int], timeout: float = 90
) -> dict:
    """Move the instance's top-level windows onto `geom` and maximize them there; return what was done."""
    from Xlib import X, protocol
    from Xlib import display as xdisplay

    d = xdisplay.Display(display)
    root = d.screen().root
    atoms = {n: d.intern_atom(n) for n in ("_NET_CLIENT_LIST", "_NET_WM_PID", "_NET_WM_STATE", "_NET_WM_NAME")}
    max_v = d.intern_atom("_NET_WM_STATE_MAXIMIZED_VERT")
    max_h = d.intern_atom("_NET_WM_STATE_MAXIMIZED_HORZ")
    gx, gy, gw, gh = geom
    deadline = time.monotonic() + timeout
    placed: dict[int, dict] = {}
    while time.monotonic() < deadline and alive():
        pids = set(descendants(pid))
        prop = root.get_full_property(atoms["_NET_CLIENT_LIST"], X.AnyPropertyType)
        for wid in prop.value if prop else []:
            if wid in placed:
                continue
            w = d.create_resource_object("window", wid)
            wpid = w.get_full_property(atoms["_NET_WM_PID"], X.AnyPropertyType)
            if not wpid or wpid.value[0] not in pids:
                continue
            w.configure(x=gx + 40, y=gy + 40, width=min(1400, gw - 80), height=min(860, gh - 120))
            d.sync()
            time.sleep(0.5)
            ev = protocol.event.ClientMessage(
                window=w, client_type=atoms["_NET_WM_STATE"], data=(32, [1, max_v, max_h, 1, 0])
            )
            root.send_event(ev, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
            d.sync()
            time.sleep(1.0)
            pos = w.translate_coords(root, 0, 0)
            g = w.get_geometry()
            name = w.get_full_property(atoms["_NET_WM_NAME"], X.AnyPropertyType)
            x, y = -pos.x, -pos.y
            placed[wid] = {
                "window": hex(wid),
                "title": name.value.decode(errors="replace") if name else "",
                "x": x,
                "y": y,
                "width": g.width,
                "height": g.height,
                "on_monitor": gx <= x < gx + gw and gy <= y < gy + gh,
            }
        if any("Anki" in w["title"] for w in placed.values()):
            break
        time.sleep(0.3)
    d.close()
    return {"monitor_geometry": list(geom), "windows": list(placed.values())}


def owner_check(before: dict[int, str], label: str) -> str:
    """Report whether the Anki processes seen before launch are all still alive, unchanged."""
    now = anki_processes()
    gone = [p for p in before if p not in now or now[p] != before[p]]
    if not before:
        return f"{label}: no other Anki process was running"
    return f"{label}: {len(before)} other Anki process(es) {'all still running' if not gone else f'CHANGED {gone}'}"


def main(argv: list[str] | None = None) -> int:
    """Build a fresh disposable base, preflight it, launch Anki on eDP-1, wait for it to close."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="preflight and print the launch, start nothing")
    ap.add_argument("--theme", choices=sorted(basemod.THEMES), default="light")
    args = ap.parse_args(argv)

    display = os.environ.get("DISPLAY", "")
    if not display:
        print("DISPLAY is not set: run this from your desktop session.", file=sys.stderr)
        return 2
    xrandr = subprocess.run(["xrandr", "--listmonitors"], check=False, capture_output=True, text=True, env={**os.environ})
    geom = parse_monitor(xrandr.stdout, MONITOR)
    if geom is None:
        print(f"Monitor {MONITOR} not found in `xrandr --listmonitors`:\n{xrandr.stdout}", file=sys.stderr)
        return 2

    if not (FIXTURE_F / "collection.anki2").is_file():
        from harness import fixture

        print(f"Building fixture F in {FIXTURE_F} (one time)...")
        fixture.build(FIXTURE_F)

    run = "demo-" + time.strftime("%Y%m%d-%H%M%S")
    run_dir = RUNS_ROOT / run
    run_dir.mkdir(parents=True)
    base = basemod.make_base(run, FIXTURE_F / "collection.anki2", {ADDON_NAME: ADDON_SRC}, theme=args.theme)
    key = basemod.new_key(run)
    allowed = {VERSION: ANKI_BINARIES[VERSION]}
    checks, cmd = run_preflight(
        {"ANKI_BASE": str(base), "ANKI_SINGLE_INSTANCE_KEY": key},
        bases_root=BASES_ROOT,
        home=HOME,
        binary=ANKI_BINARIES[VERSION],
        allowed_binaries=allowed,
    )
    with (run_dir / "preflight.log").open("w") as fh:
        for c in checks:
            fh.write(f"{'PASS' if c.ok else 'FAIL'} {c.name}: {c.detail}\n")
        fh.write(f"RESULT {'PASS' if cmd else 'FAIL'}\n")
    print((run_dir / "preflight.log").read_text(), end="")
    if cmd is None:
        print("Preflight failed: Anki was not started.", file=sys.stderr)
        return 1

    env = build_env(Path(cmd[-1]), key, display, dict(os.environ))
    owners = anki_processes()
    meta = {
        "run": run,
        "command": cmd,
        "monitor": MONITOR,
        "monitor_geometry": list(geom),
        "env": {k: v for k, v in env.items() if k not in ("HOME", "PATH", "USER", "LOGNAME", "SHELL", "XAUTHORITY")},
        "other_anki_processes": owners,
    }
    cleanup = f"trash {base} {base.parent / (base.name + '.xdg')} {run_dir}"
    if args.dry_run:
        x = subprocess.run(["xwininfo", "-root"], check=False, env=env, capture_output=True, text=True)
        meta["x_display_reachable"] = x.returncode == 0
        (run_dir / "launch.json").write_text(json.dumps(meta, indent=2))
        print(json.dumps(meta, indent=2))
        print(f"Dry run: nothing started. Clean up with:\n  {cleanup}")
        return 0 if x.returncode == 0 else 1

    log = (run_dir / "anki.log").open("ab")
    proc = subprocess.Popen(cmd, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    meta["pid"] = proc.pid
    meta["started_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    (run_dir / "anki.pid").write_text(str(proc.pid))
    (run_dir / "launch.json").write_text(json.dumps(meta, indent=2))
    print(f"\nAnki demo started (PID {proc.pid}), opening on {MONITOR}.")
    print("To close: close the Anki window (or Ctrl+Q in it), or press Ctrl+C here.")

    return supervise(
        proc, base, run_dir, lambda: place_on_monitor(proc.pid, lambda: proc.poll() is None, display, geom), owners, cleanup
    )


def supervise(
    proc: subprocess.Popen[bytes],
    base: Path,
    run_dir: Path,
    place: Callable[[], dict],
    owners: dict[int, str],
    cleanup: str,
) -> int:
    """Place the window (best effort), wait for the recorded child, always print the close/cleanup text."""
    try:
        try:
            placement = place()
            (run_dir / "placement.json").write_text(json.dumps(placement, indent=2))
            if not any(w["on_monitor"] for w in placement["windows"]):
                print(f"Note: could not place the window on {MONITOR}; move it there by hand.")
        except Exception as exc:  # noqa: BLE001 - any X error must leave Anki supervised
            (run_dir / "placement-error.txt").write_text(repr(exc))
            print(f"Note: window placement failed ({exc!r}); move it to {MONITOR} by hand.")
        proc.wait()
    except KeyboardInterrupt:
        if is_ours(proc.pid, base):
            os.kill(proc.pid, signal.SIGTERM)
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            print(f"Anki (PID {proc.pid}) is still closing; it was sent SIGTERM.")
    finally:
        if proc.poll() is None:
            print(f"\nAnki demo (PID {proc.pid}) is still running: close its window, then run the cleanup below.")
        else:
            print(f"\nAnki demo closed (exit {proc.returncode}). {owner_check(owners, 'Owner check')}.")
        print(f"Your own Anki and its data were not used. To delete this demo:\n  {cleanup}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
