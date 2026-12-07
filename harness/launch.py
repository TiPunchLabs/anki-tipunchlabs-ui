"""Preflighted launcher for disposable Anki instances on the private Xvfb display.

Every start goes through `harness.preflight.run_preflight`; the result of each rule is written to
the run's evidence log, and Anki is never executed when a rule fails. Processes are niced, wrapped in
`timeout`, and stopped only by their recorded PID.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import time
from dataclasses import asdict
from pathlib import Path

from harness.paths import ANKI_BINARIES, BASES_ROOT, DISPLAY, HOME, PROJECT, RUNS_EVIDENCE, XVFB_SCREEN
from harness.preflight import run_preflight
from harness.software_gl import SOFTWARE_ENV

XVFB_PIDFILE = PROJECT / "scratch" / "xvfb-72.pid"
ENV_PASSTHROUGH = ("HOME", "USER", "LOGNAME", "PATH", "LANG", "SHELL")


class PreflightError(RuntimeError):
    """Raised when the launch preflight rejects a start."""


def git_state() -> dict[str, str | bool]:
    """Return HEAD sha and dirty flag of the repository, stamped into every run log."""
    head = subprocess.run(["git", "-C", str(PROJECT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = bool(
        subprocess.run(
            ["git", "-C", str(PROJECT), "status", "--porcelain", "--", "addon", "harness", "tests"],
            capture_output=True,
            text=True,
        ).stdout.strip()
    )
    return {"head": head, "dirty": dirty}


def xvfb_running() -> int | None:
    """Return the recorded Xvfb PID when it is alive and owns display :72."""
    if not XVFB_PIDFILE.exists():
        return None
    pid = int(XVFB_PIDFILE.read_text().strip())
    try:
        cmdline = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    except FileNotFoundError:
        return None
    if any(c.endswith(b"Xvfb") for c in cmdline) and DISPLAY.encode() in cmdline:
        return pid
    return None


def start_xvfb() -> int:
    """Start Xvfb on :72 (idempotent) and record its PID."""
    pid = xvfb_running()
    if pid:
        return pid
    if Path("/tmp/.X11-unix/X72").exists():
        raise RuntimeError("display :72 is in use by a process this harness did not start")
    XVFB_PIDFILE.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(
        [
            "nice",
            "-n",
            "19",
            "timeout",
            "21600",
            "Xvfb",
            DISPLAY,
            "-screen",
            "0",
            XVFB_SCREEN,
            "-nolisten",
            "tcp",
            "-noreset",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    XVFB_PIDFILE.write_text(str(proc.pid))
    for _ in range(50):
        if Path("/tmp/.X11-unix/X72").exists():
            return proc.pid
        time.sleep(0.1)
    raise RuntimeError("Xvfb did not create its socket")


def stop_xvfb() -> None:
    """Stop the recorded Xvfb process by PID."""
    pid = xvfb_running()
    if pid:
        os.kill(pid, signal.SIGTERM)
    XVFB_PIDFILE.unlink(missing_ok=True)


def build_env(base: str, key: str, xdg_root: Path, devtools_port: int | None) -> dict[str, str]:
    """Whitelisted environment for the disposable instance: basics only, plus the shared software-GL pins."""
    env = {k: os.environ[k] for k in ENV_PASSTHROUGH if k in os.environ}
    env.update(
        {
            "DISPLAY": DISPLAY,
            "QT_QPA_PLATFORM": "xcb",
            "ANKI_BASE": base,
            "ANKI_SINGLE_INSTANCE_KEY": key,
            "XDG_CACHE_HOME": str(xdg_root / "cache"),
            "XDG_CONFIG_HOME": str(xdg_root / "config"),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUNBUFFERED": "1",
            "LANG": "C.UTF-8",
            **SOFTWARE_ENV,
        }
    )
    if devtools_port:
        env["QTWEBENGINE_REMOTE_DEBUGGING"] = f"127.0.0.1:{devtools_port}"
    return env


class AnkiProcess:
    """A started disposable Anki instance, stoppable only through its recorded PID."""

    def __init__(self, run: str, popen: subprocess.Popen[bytes], run_dir: Path, devtools_port: int | None):
        self.run = run
        self.popen = popen
        self.pid = popen.pid
        self.run_dir = run_dir
        self.devtools_port = devtools_port

    def alive(self) -> bool:
        """Return True while the wrapper process (and so Anki) has not exited."""
        return self.popen.poll() is None

    def wait(self, timeout: float) -> int | None:
        """Wait for exit; return the exit code or None on timeout."""
        try:
            return self.popen.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            return None

    def terminate(self) -> None:
        """Send SIGTERM to the recorded wrapper PID (timeout forwards it to Anki)."""
        if self.alive():
            os.kill(self.pid, signal.SIGTERM)
        self._log_event("terminate-sent")

    def _log_event(self, event: str) -> None:
        with (self.run_dir / "events.log").open("a") as fh:
            fh.write(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {event}\n")


def start_anki(
    run: str,
    version: str = "26.09.5",
    devtools_port: int | None = None,
    timeout_s: int = 1800,
    env_source: dict[str, str] | None = None,
) -> AnkiProcess:
    """Preflight, then start Anki. `ANKI_BASE`/`ANKI_SINGLE_INSTANCE_KEY` come from `env_source`."""
    source = os.environ if env_source is None else env_source
    run_dir = RUNS_EVIDENCE / run
    run_dir.mkdir(parents=True, exist_ok=True)
    binary = ANKI_BINARIES.get(version)
    checks, cmd = run_preflight(
        dict(source),
        bases_root=BASES_ROOT,
        home=HOME,
        binary=binary if binary else Path("/nonexistent"),
        allowed_binaries=ANKI_BINARIES,
    )
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with (run_dir / "preflight.log").open("a") as fh:
        for c in checks:
            fh.write(f"{stamp} {'PASS' if c.ok else 'FAIL'} {c.name}: {c.detail}\n")
        fh.write(f"{stamp} RESULT {'PASS' if cmd else 'FAIL'}\n")
    if cmd is None:
        raise PreflightError(f"preflight failed for run {run}: {[asdict(c) for c in checks if not c.ok]}")
    if not xvfb_running():
        raise RuntimeError("Xvfb :72 is not running (harness-owned)")
    xdg_root = Path(cmd[-1]).parent / f"{Path(cmd[-1]).name}.xdg"
    env = build_env(cmd[-1], source["ANKI_SINGLE_INSTANCE_KEY"], xdg_root, devtools_port)
    if source.get("AMU_DRIVER_DIR"):
        env["AMU_DRIVER_DIR"] = source["AMU_DRIVER_DIR"]
    full_cmd = ["nice", "-n", "19", "timeout", "--signal=TERM", "--kill-after=20", str(timeout_s), *cmd]
    log = (run_dir / "anki.log").open("ab")
    popen = subprocess.Popen(full_cmd, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    meta = {
        "run": run,
        "version": version,
        "started_utc": stamp,
        "wrapper_pid": popen.pid,
        "command": full_cmd,
        "env": {k: v for k, v in env.items() if k not in ("HOME", "PATH", "USER", "LOGNAME", "SHELL")},
        "git": git_state(),
    }
    (run_dir / f"launch-{popen.pid}.json").write_text(json.dumps(meta, indent=2))
    proc = AnkiProcess(run, popen, run_dir, devtools_port)
    proc._log_event(f"started wrapper_pid={popen.pid}")
    return proc
