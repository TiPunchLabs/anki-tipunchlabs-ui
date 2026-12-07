"""Driver command protocol (S3a c1 failure): commands appear atomically and a half-written answer is re-read."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from harness.session import Session


def _session(tmp_path: Path) -> Session:
    s = Session.__new__(Session)
    s.driver_dir = tmp_path
    s._cmd = 0
    s.log = lambda *a, **k: None  # type: ignore[method-assign]
    return s


def test_command_files_are_never_seen_half_written(tmp_path: Path) -> None:
    seen: list[str] = []

    def driver() -> None:
        end = time.time() + 5
        while time.time() < end and not seen:
            for f in tmp_path.glob("cmd-*.json"):
                seen.append(f.read_text())
                (tmp_path / f.name.replace("cmd-", "out-")).write_text(json.dumps({"ok": True, "result": 1}))
            time.sleep(0.001)

    t = threading.Thread(target=driver)
    t.start()
    assert _session(tmp_path).drive("state", timeout=5)["result"] == 1
    t.join()
    assert json.loads(seen[0]) == {"op": "state"}
    assert not list(tmp_path.glob(".*.tmp"))


def test_half_written_answer_is_read_again(tmp_path: Path) -> None:
    def driver() -> None:
        while not list(tmp_path.glob("cmd-*.json")):
            time.sleep(0.01)
        out = tmp_path / "out-0001.json"
        out.write_text("")
        time.sleep(0.3)
        out.write_text(json.dumps({"ok": True, "result": "done"}))

    t = threading.Thread(target=driver)
    t.start()
    assert _session(tmp_path).drive("state", timeout=5)["result"] == "done"
    t.join()
